const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const fixture = require('./page-fixture');

const PDF = new Uint8Array([0x25, 0x50, 0x44, 0x46, 0x2D, 0x31, 0x2E, 0x37, 0x0A]).buffer;
const { load, routes } = fixture({ session: {} });
const calls = { requests: [], writes: [], opens: [], loading: [], hidden: [], toasts: [] };
let mode = 'success';
wx.env = { USER_DATA_PATH: 'wxfile://usr' };
wx.showLoading = opts => { calls.loading.push(opts); };
wx.hideLoading = () => { calls.hidden.push(true); };
wx.showToast = opts => { calls.toasts.push(opts); };
wx.getFileSystemManager = () => ({
  writeFile(opts) { calls.writes.push(opts); opts.success({}); }
});
wx.openDocument = opts => { calls.opens.push(opts); opts.success({}); };
wx.request = opts => {
  calls.requests.push(opts);
  if (mode === 'network') return opts.fail({ errMsg: 'request:fail connect ECONNREFUSED' });
  if (mode === 'badpdf') return opts.success({ statusCode: 200, data: new TextEncoder().encode('<html>bad gateway</html>').buffer });
  if (mode === 'deferred') return;
  return opts.success({ statusCode: 200, data: PDF.slice(0) });
};
function reset() {
  calls.requests.length = 0; calls.writes.length = 0; calls.opens.length = 0;
  calls.loading.length = 0; calls.hidden.length = 0; calls.toasts.length = 0;
  routes.length = 0; mode = 'success';
}

test('records page exposes a real PDF download action for the selected archive record and opens returned file', async () => {
  reset();
  const page = load('records');
  assert.equal(page.data.downloadingPdf, false);
  assert.equal(typeof page.downloadArchivePdf, 'function');
  assert.equal(page.data.archive.primary.id, 'demo-gui-10');
  const pending = page.downloadArchivePdf();
  assert.equal(page.data.downloadingPdf, true, 'busy state is set before awaiting network');
  assert.equal(page.data.pdfError, '');
  await pending;
  assert.equal(page.data.downloadingPdf, false);
  assert.equal(page.data.pdfError, '');
  assert.equal(calls.requests.length, 1);
  assert.equal(calls.requests[0].url, 'http://127.0.0.1:8005/api/reports/pdf');
  assert.equal(calls.requests[0].method, 'POST');
  assert.equal(calls.requests[0].responseType, 'arraybuffer');
  const sent = calls.requests[0].data;
  assert.equal(sent.id, 'demo-gui-10');
  assert.equal(sent.dataMode, 'simulated_device');
  assert.equal(sent.durationSeconds, 600);
  assert.equal(sent.feedback, '更放松一些');
  assert.deepEqual(sent.fiveTonePlan, { trackId: '01_gong' });
  assert.deepEqual(sent.heartRateTimeline, []);
  assert.deepEqual(sent.timeline, []);
  assert.equal(typeof sent.at, 'number');
  assert.equal(calls.loading.length, 1);
  assert.equal(calls.loading[0].title, '正在生成报告');
  assert.equal(calls.hidden.length, 1);
  assert.equal(calls.writes.length, 1);
  assert.equal(calls.opens.length, 1);
  assert.equal(calls.opens[0].fileType, 'pdf');
  assert.equal(calls.opens[0].showMenu, true);
  assert.equal(page._lastPdfPath, calls.opens[0].filePath);
  assert.equal(calls.toasts.at(-1).title, 'PDF 报告已生成');
});

test('switching archived record changes the payload sent to PDF service', async () => {
  reset();
  const page = load('records');
  page.selectRecord({ currentTarget: { dataset: { id: 'demo-yu-20' } } });
  assert.equal(page.data.archive.primary.id, 'demo-yu-20');
  await page.downloadArchivePdf();
  assert.equal(calls.requests.length, 1);
  assert.equal(calls.requests[0].data.id, 'demo-yu-20');
  assert.equal(calls.requests[0].data.dataMode, 'questionnaire');
  assert.equal(calls.requests[0].data.fiveTonePlan.trackId, '03_yu');
  assert.equal(calls.requests[0].data.durationSeconds, 1200);
});

test('network or malformed server response is shown inline and via toast without throwing from page handler', async () => {
  reset();
  const page = load('records');
  mode = 'network';
  await page.downloadArchivePdf();
  assert.equal(page.data.downloadingPdf, false);
  assert.equal(page.data.pdfError, '无法连接报告服务，请确认后端已启动');
  assert.equal(calls.toasts.at(-1).title, page.data.pdfError);
  assert.equal(calls.hidden.length, 1);
  assert.equal(calls.writes.length, 0);
  mode = 'badpdf';
  await page.downloadArchivePdf();
  assert.equal(page.data.pdfError, '报告服务返回的文件不是有效 PDF');
  assert.equal(calls.writes.length, 0);
  // Switching record clears stale inline error; a later success clears it too.
  page.selectRecord({ currentTarget: { dataset: { id: 'demo-yu-20' } } });
  assert.equal(page.data.pdfError, '');
});

test('double tap while request is in flight is ignored and releases guard on completion', async () => {
  reset();
  mode = 'deferred';
  const page = load('records');
  const first = page.downloadArchivePdf();
  assert.equal(calls.requests.length, 1);
  assert.equal(page.data.downloadingPdf, true);
  const second = page.downloadArchivePdf();
  await second;
  assert.equal(calls.requests.length, 1, 'second tap does not start a concurrent export');
  calls.requests[0].success({ statusCode: 200, data: PDF.slice(0) });
  await first;
  assert.equal(page.data.downloadingPdf, false);
  assert.equal(page._pdfBusy, false);
  assert.equal(calls.hidden.length, 1);
  assert.equal(calls.opens.length, 1);
});

test('records template wires actual click/loading/error states while preserving replay and review prototype contract', () => {
  const root = path.join(__dirname, '..');
  const wxml = fs.readFileSync(path.join(root, 'pages/records/records.wxml'), 'utf8');
  const css = fs.readFileSync(path.join(root, 'pages/records/records.wxss'), 'utf8');
  assert.match(wxml, /bindtap="downloadArchivePdf"/);
  assert.match(wxml, /下载档案报告 PDF/);
  assert.match(wxml, /downloadingPdf \? '正在生成 PDF…'/);
  assert.match(wxml, /wx:if="\{\{pdfError\}\}"/);
  assert.match(wxml, /bindtap="toggleReplay"/);
  assert.match(wxml, /bindtap="selectRecord"/);
  assert.match(css, /\.archive-download-btn\s*\{[^}]*height:\s*82rpx;[^}]*background:\s*linear-gradient/s);
  assert.match(css, /\.archive-pdf-error\s*\{/);
  const reviewWxml = fs.readFileSync(path.join(root, 'pages/review/review.wxml'), 'utf8');
  assert.doesNotMatch(reviewWxml, /下载本次体验报告 PDF|downloadReport/);
});
