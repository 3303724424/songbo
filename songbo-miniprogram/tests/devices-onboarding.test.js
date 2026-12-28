const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const copy = require('../utils/prototype-device-plan').DEVICE_PAGE_COPY;

test('设备前置到问卷之前：三段流程第一段设备准备为当前', () => {
  const root = path.join(__dirname, '..');
  const wxml = fs.readFileSync(path.join(root, 'pages/devices/devices.wxml'), 'utf8');
  const start = wxml.indexOf('class="onboarding-steps device-steps"');
  const end = wxml.indexOf('<view class="device-card">', start);
  assert.ok(start >= 0 && end > start, 'device-steps exists before device-card');
  const block = wxml.slice(start, end);
  const segments = [...block.matchAll(/<view class="onboarding-segment([^"]*)"><\/view>/g)].map(match => match[1].trim());
  assert.deepEqual(segments, ['is-current', '', '']);
  assert.deepEqual([...block.matchAll(/<text class="onboarding-label([^"]*)">([^<]+)<\/text>/g)].map(match => [match[2], match[1].trim()]), [
    ['设备准备', 'is-current'], ['五音匹配', ''], ['方案确认', '']
  ]);
  assert.match(block, /第 1 步，共 3 步，设备准备/);
  const shared = fs.readFileSync(path.join(root, 'styles/prototype.wxss'), 'utf8');
  assert.match(shared, /\.onboarding-segment\.is-current\s*\{[^}]*background:\s*#9A572E/);
  assert.match(shared, /\.onboarding-segment\.is-done\s*\{[^}]*background:\s*#C5A272/);
  assert.match(shared, /\.onboarding-segment\s*\{[^}]*background:\s*rgba\(130,\s*118,\s*88,\s*\.22\)/);
});

test('设备页前置后的文案不再提前宣称方案已生成或已经采集基线', () => {
  // 合并远端“手环改动”后，页面运行时 COPY 与共享常量统一为远端新引导；旧时序宣称仍被禁止。
  assert.equal(copy.lead, '选择是否连接手环，然后填写问卷。');
  assert.equal(copy.syncLabel, '继续填写问卷');
  for (const stale of ['已按你的感受生成', '已生成', '开始采集基线']) {
    assert.equal(Object.values(copy).some(value => typeof value === 'string' && value.includes(stale)), false, `stale copy: ${stale}`);
  }
  assert.match(copy.skipLabel, /暂不连接，继续/);
  assert.match(copy.privacyText, /不用于医疗诊断/);
});
