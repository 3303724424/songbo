const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

// 合并远端“手环改动”后，档案页已从本机原型列表升级为真实的体验记录库：
// 每条后端/本机保存的体验记录都带自己的曲线与报告数据，按钮直接下载该条真实报告。
// 纯下载器的字节校验、错误处理、文件打开由 report-download.test.js 覆盖；
// 档案数据到后端 PDF 的兼容与 adapter 旧测试保留在 archive-report.test.js 供旧数据引用。
const root = path.join(__dirname, '..');
const read = rel => fs.readFileSync(path.join(root, rel), 'utf8');

test('真实体验记录页为每条记录接上 PDF 下载（远端新实现与本地下载器合并）', () => {
  const wxml = read('pages/records/records.wxml');
  const js = read('pages/records/records.js');
  assert.match(wxml, /wx:for="\{\{records\}\}"[^>]*class="archive-record-card"/);
  assert.match(wxml, /data-id="\{\{item\.id\}\}"\s+bindtap="downloadReport">下载体验报告 PDF/);
  assert.match(js, /const report = require\('\.\.\/\.\.\/utils\/report-download'\)/);
  assert.match(js, /async downloadReport\(e\)/);
  assert.match(js, /const record = this\.history\.find\(r => r\.id === e\.currentTarget\.dataset\.id\)/);
  assert.match(js, /await report\.download\(record\)/);
  assert.match(js, /wx\.showToast\(\{ title: error\.message, icon: 'none' \}\)/);
  assert.equal((wxml.match(/bindtap="downloadReport"/g) || []).length, 1);
});

test('下载器仍是加固后的 PDF 校验实现，不只存在旧未接线工具', () => {
  const helper = read('utils/report-download.js');
  for (const token of ['isPdfBytes', 'responseType: \'arraybuffer\'', '报告服务返回的文件不是有效 PDF', '报告数据过大', '报告曲线数据不正确', 'wx.openDocument', 'showMenu: true']) {
    assert.ok(helper.includes(token), `hardened downloader covers ${token}`);
  }
});
