const test = require('node:test');
const assert = require('node:assert/strict');

const downloader = require('../utils/report-download');
const PDF = new Uint8Array([0x25, 0x50, 0x44, 0x46, 0x2D, 0x31, 0x2E, 0x37, 0x0A]).buffer;

function environment(options = {}) {
  const calls = { show: 0, hide: 0, requests: [], writes: [], opens: [], toasts: [] };
  const sent = { ok: true };
  const wxMock = {
    env: { USER_DATA_PATH: 'wxfile://usr' },
    getStorageSync: key => key === 'songbo_api_base_url' ? 'http://127.0.0.1:8005' : '',
    showLoading: opts => { calls.show += 1; calls.loading = opts; },
    hideLoading: () => { calls.hide += 1; },
    showToast: opts => { calls.toasts.push(opts); },
    request(opts) {
      calls.requests.push(opts);
      if (options.request) return options.request(opts, calls);
      if (options.networkFail) return opts.fail({ errMsg: 'request:fail timeout' });
      return opts.success({ statusCode: options.status || 200, data: options.data === undefined ? PDF.slice(0) : options.data });
    },
    getFileSystemManager() {
      if (options.noFs) throw new Error('fs unavailable');
      return {
        writeFile(opts) {
          calls.writes.push(opts);
          if (options.writeFail) return opts.fail({ errMsg: 'exceeded storage' });
          return opts.success({});
        }
      };
    },
    openDocument(opts) {
      calls.opens.push(opts);
      if (options.openFail) return opts.fail({ errMsg: 'document not supported' });
      return opts.success({});
    }
  };
  if (options.noEnv) delete wxMock.env;
  if (options.noShow) delete wxMock.showLoading;
  if (options.noHide) delete wxMock.hideLoading;
  if (options.noOpen) delete wxMock.openDocument;
  if (options.badFs) wxMock.getFileSystemManager = () => ({});
  global.wx = wxMock;
  return calls;
}

test('isPdfBytes strictly accepts ArrayBuffer / view with %PDF- and rejects invalid payloads', () => {
  assert.equal(downloader.isPdfBytes(PDF), true);
  assert.equal(downloader.isPdfBytes(new Uint8Array(PDF)), true);
  const padded = new Uint8Array([1, 2, ...new Uint8Array(PDF), 0]);
  const view = new DataView(padded.buffer, 2, PDF.byteLength);
  assert.equal(downloader.isPdfBytes(view), true);
  assert.equal(downloader.isPdfBytes(new Uint8Array(PDF, 0, 4)), false);
  assert.equal(downloader.isPdfBytes(new TextEncoder().encode('{"detail":"not found"}').buffer), false);
  assert.equal(downloader.isPdfBytes('%PDF-1.7'), false);
  assert.equal(downloader.isPdfBytes(null), false);
  assert.equal(downloader.isPdfBytes(undefined), false);
});

test('download posts JSON, validates bytes, writes the PDF and opens document preview', async () => {
  const calls = environment();
  const record = { id: 'archive-1', title: '宫音《归心》', feedback: '更放松一些' };
  const filePath = await downloader.download(record);
  assert.match(filePath, /^wxfile:\/\/usr\/songbo-report-\d+\.pdf$/);
  assert.equal(calls.show, 1);
  assert.deepEqual(calls.loading, { title: '正在生成报告', mask: true });
  assert.equal(calls.hide, 1);
  assert.equal(calls.requests.length, 1);
  const request = calls.requests[0];
  assert.equal(request.url, 'http://127.0.0.1:8005/api/reports/pdf');
  assert.equal(request.method, 'POST');
  assert.deepEqual(request.data, record);
  assert.equal(request.responseType, 'arraybuffer');
  assert.equal(request.header['content-type'], 'application/json');
  assert.equal(request.timeout, 30000);
  assert.equal(calls.writes.length, 1);
  assert.equal(calls.writes[0].filePath, filePath);
  assert.equal(Buffer.compare(Buffer.from(calls.writes[0].data), Buffer.from(PDF)), 0);
  assert.equal(calls.opens.length, 1);
  assert.deepEqual(calls.opens[0], {
    filePath, fileType: 'pdf', showMenu: true,
    success: calls.opens[0].success, fail: calls.opens[0].fail
  });
});

test('invalid record rejects before loading or request', async () => {
  for (const bad of [null, undefined, [], 'record', 42]) {
    const calls = environment();
    await assert.rejects(downloader.download(bad), error => error.message === '报告数据不正确' && error.code === 'INVALID_RECORD');
    assert.deepEqual([calls.show, calls.hide, calls.requests.length, calls.writes.length], [0, 0, 0, 0]);
  }
});

test('non-200 statuses map to readable errors and never write or open', async () => {
  for (const [status, message, code] of [
    [413, '报告数据过大，暂时无法生成报告', 'REPORT_TOO_LARGE'],
    [422, '报告曲线数据不正确，暂时无法生成报告', 'REPORT_INVALID_CURVE'],
    [500, '报告生成失败（HTTP 500）', 'REPORT_HTTP_ERROR']
  ]) {
    const calls = environment({ status, data: new Uint8Array([1, 2, 3]).buffer });
    await assert.rejects(downloader.download({ id: 'x' }), error => error.message === message && error.statusCode === status && error.code === code);
    assert.equal(calls.hide, 1);
    assert.equal(calls.writes.length, 0);
    assert.equal(calls.opens.length, 0);
  }
});

test('HTTP 200 with JSON/non-PDF bytes rejects before touching the filesystem', async () => {
  const calls = environment({ status: 200, data: new TextEncoder().encode('{"detail":"error page"}').buffer });
  await assert.rejects(downloader.download({ id: 'x' }), error => error.message === '报告服务返回的文件不是有效 PDF' && error.code === 'INVALID_PDF');
  assert.equal(calls.show, 1);
  assert.equal(calls.hide, 1);
  assert.equal(calls.writes.length, 0);
  assert.equal(calls.opens.length, 0);
});

test('network failure and synchronous request throw settle once with friendly error and hide loading', async () => {
  let calls = environment({ networkFail: true });
  await assert.rejects(downloader.download({ id: 'x' }), error => error.message === '无法连接报告服务，请确认后端已启动' && error.code === 'REQUEST_FAILED');
  assert.equal(calls.hide, 1);
  calls = environment({ request() { throw new Error('socket exploded'); } });
  await assert.rejects(downloader.download({ id: 'x' }), /socket exploded/);
  assert.equal(calls.hide, 1);
});

test('storage unavailable / bad fs / write failure are separated and loading always hides', async () => {
  let calls = environment({ noEnv: true });
  await assert.rejects(downloader.download({ id: 'x' }), error => error.message === '无法访问本机存储，请稍后重试' && error.code === 'STORAGE_UNAVAILABLE');
  assert.equal(calls.hide, 1);
  assert.equal(calls.writes.length, 0);
  calls = environment({ noFs: true });
  await assert.rejects(downloader.download({ id: 'x' }), /无法访问本机存储/);
  assert.equal(calls.hide, 1);
  calls = environment({ badFs: true });
  await assert.rejects(downloader.download({ id: 'x' }), error => error.code === 'STORAGE_UNAVAILABLE');
  calls = environment({ writeFail: true });
  await assert.rejects(downloader.download({ id: 'x' }), error => error.message === '报告保存失败，请检查存储空间' && error.code === 'WRITE_FAILED' && error.filePath.endsWith('.pdf'));
  assert.equal(calls.hide, 1);
  assert.equal(calls.opens.length, 0);
});

test('openDocument failures keep the saved file path in diagnostics; missing APIs / loading hooks are tolerated', async () => {
  let calls = environment({ openFail: true });
  await assert.rejects(downloader.download({ id: 'x' }), error => error.message === '报告已保存，但无法打开预览' && error.code === 'OPEN_FAILED' && error.filePath.endsWith('.pdf'));
  assert.equal(calls.writes.length, 1);
  assert.equal(calls.hide, 1);
  calls = environment({ noOpen: true });
  await assert.rejects(downloader.download({ id: 'x' }), error => error.message === '当前微信环境不支持打开 PDF' && error.code === 'OPEN_DOCUMENT_UNAVAILABLE');
  assert.equal(calls.hide, 1);
  calls = environment({ noShow: true, noHide: true });
  const filePath = await downloader.download({ id: 'x' });
  assert.match(filePath, /\.pdf$/);
  assert.equal(calls.writes.length, 1);
});
