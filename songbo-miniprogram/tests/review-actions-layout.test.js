const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '..');
const read = rel => fs.readFileSync(path.join(root, rel), 'utf8');
const wxml = read('pages/review/review.wxml');
const css = read('pages/review/review.wxss');
const js = read('pages/review/review.js');

function parseRules(text) {
  const cleaned = text.replace(/\/\*[\s\S]*?\*\//g, '');
  const rules = [];
  const re = /([^{}]+)\{([^{}]*)\}/g;
  let match;
  while ((match = re.exec(cleaned))) {
    const selectors = match[1].split(',').map(item => item.trim()).filter(Boolean);
    const declarations = {};
    for (const part of match[2].split(';')) {
      const index = part.indexOf(':');
      if (index === -1) continue;
      const property = part.slice(0, index).trim().toLowerCase();
      const value = part.slice(index + 1).trim();
      if (property) declarations[property] = value;
    }
    for (const selector of selectors) rules.push({ selector, declarations });
  }
  return rules;
}

const rules = parseRules(css);
function styleFor(selector) {
  const style = {};
  for (const rule of rules) {
    if (rule.selector === selector) Object.assign(style, rule.declarations);
  }
  return style;
}

function plainRpx(value) {
  const match = String(value || '').trim().match(/^([\d.]+)rpx$/);
  assert.ok(match, `expected plain rpx length, got: ${value}`);
  return Number(match[1]);
}

test('复测页底部动作区：唯一 wrapper 包裹两按钮，顺序、绑定与文案保持不变', () => {
  assert.equal((wxml.match(/<view class="review-actions">/g) || []).length, 1,
    'review-actions 必须是唯一动作区容器');
  const wrapperMatch = wxml.match(/<view class="review-actions">[\s\S]*?<\/view>\s*<\/view>/);
  assert.ok(wrapperMatch, 'review-actions 应包裹原有两个按钮并正确闭合');
  const wrapper = wrapperMatch[0];

  const downloadTag = '<view class="review-primary review-download" bindtap="downloadReport" hover-class="review-primary-pressed">下载本次体验报告 PDF</view>';
  const primaryTag = '<view class="review-primary" bindtap="pressPrimary" hover-class="review-primary-pressed">{{primaryLabel}}</view>';
  assert.ok(wrapper.includes(downloadTag), '下载举报按钮的 class/bindtap/hover-class/文案不得改变');
  assert.ok(wrapper.includes(primaryTag), '主按钮的 class/bindtap/hover-class/文案不得改变');
  assert.ok(wrapper.indexOf(downloadTag) < wrapper.indexOf(primaryTag), '应先 download outline，后 primary 主按钮');
  assert.equal((wxml.match(/bindtap="downloadReport"/g) || []).length, 1);
  assert.equal((wxml.match(/bindtap="pressPrimary"/g) || []).length, 1);
});

test('复测页动作区布局：统一列向堆叠、同宽同轴、明确间距与稳定底部对齐', () => {
  const actions = styleFor('.review-actions');
  assert.equal(actions['align-self'], 'center');
  assert.equal(actions.flex, 'none');
  assert.equal(actions.display, 'flex');
  assert.equal(actions['flex-direction'], 'column');
  assert.equal(actions['align-items'], 'stretch');
  assert.equal(plainRpx(actions.gap), 24);
  assert.equal(plainRpx(actions.width), 600);
  assert.equal(actions['max-width'], '100%');
  assert.equal(actions.margin, 'auto auto 0', '由唯一 wrapper 承担底部对齐：上 auto、左右 auto、下 0');
  assert.equal(plainRpx(actions['padding-top']), 28);
  assert.equal(actions['box-sizing'], 'border-box');

  // 旧布局把 margin-top:auto 分散在两个按钮上；现在按钮不得再各自设自动外边距。
  const primary = styleFor('.review-primary');
  assert.equal(primary['margin-top'], undefined, '.review-primary 不应再设 margin-top');
  assert.equal(primary.margin, undefined, '.review-primary 不应再设 margin');
  assert.equal(primary.flex, 'none');
  assert.equal(primary.width, '100%');
  assert.equal(primary.height, '104rpx');
  assert.equal(primary.padding, '0 32rpx');
  assert.equal(primary['box-sizing'], 'border-box');
  assert.equal(primary['white-space'], 'nowrap');
  assert.equal(primary['border-radius'], '999rpx');
  assert.equal(primary.display, 'flex');
  assert.equal(primary['align-items'], 'center');
  assert.equal(primary['justify-content'], 'center');
  assert.equal(primary.color.toUpperCase(), '#FFF7E6');
  assert.equal(primary['font-size'], '32rpx');
  assert.equal(primary['font-weight'], '600');
  assert.equal(primary['letter-spacing'], '1.4rpx');
  assert.equal(primary['line-height'], '1.25');
  assert.match(primary.background, /linear-gradient\(135deg,\s*#304D3A\s+0%,\s*#1F3B2B\s+62%,\s*#1A3326\s+100%\)/);
  assert.match(primary['box-shadow'], /0 10rpx 22rpx rgba\(20,\s*50,\s*32,\s*\.22\)/);

  const pressed = styleFor('.review-primary-pressed');
  assert.equal(pressed.opacity, '.86');
  assert.equal(pressed.transform, 'scale(.995)');
});

test('复测页下载按钮仅覆盖配色/边框/阴影，继承主按钮尺寸与边框盒模型', () => {
  const download = styleFor('.review-download');
  const primary = styleFor('.review-primary');
  assert.equal(download.background, 'transparent');
  assert.equal(download.color.toUpperCase(), '#1F493C');
  assert.equal(download.border, '2rpx solid #1F493C');
  assert.equal(download['box-shadow'], 'none');

  const forbidden = [
    'width', 'min-width', 'max-width', 'height', 'min-height', 'max-height',
    'padding', 'padding-top', 'padding-right', 'padding-bottom', 'padding-left',
    'margin', 'margin-top', 'margin-right', 'margin-bottom', 'margin-left',
    'font', 'font-family', 'font-size', 'font-weight', 'line-height', 'letter-spacing',
    'border-radius', 'box-sizing', 'display', 'flex', 'align-items', 'justify-content',
    'white-space'
  ];
  for (const property of forbidden) {
    assert.equal(download[property], undefined,
      `.review-download 不得覆盖 ${property}，必须继承 .review-primary 的尺寸/间距/字重/圆角`);
  }
  // outline 的 2rpx 边框依赖 border-box 才不撑大外尺寸。
  assert.equal(primary['box-sizing'], 'border-box');
  assert.equal(download['box-sizing'], undefined);
  assert.equal(primary.width, '100%');
  assert.equal(primary.height, '104rpx');
});

test('复测页两按钮最终几何同宽同高，尺寸收敛且满足触控与间距下限', () => {
  const actions = styleFor('.review-actions');
  const primary = styleFor('.review-primary');
  // 两按钮共享 .review-primary（WXML 中 download = review-primary review-download），
  // wrapper 列向 stretch + 按钮 width:100% + border-box 保证外宽外高严格一致。
  assert.equal(actions['flex-direction'], 'column');
  assert.equal(actions['align-items'], 'stretch');
  assert.equal(primary.width, '100%');
  assert.equal(primary['box-sizing'], 'border-box');

  const newWidth = plainRpx(actions.width);
  const newHeight = plainRpx(primary.height);
  const newGap = plainRpx(actions.gap);
  const oldWidth = 674;
  const oldHeight = 120;

  assert.ok(newWidth < oldWidth, 'wrapper 宽度应从旧 674rpx 收敛');
  assert.ok(newHeight < oldHeight, '按钮高度应从旧 120rpx 收敛');
  assert.ok(newWidth * newHeight < oldWidth * oldHeight, '单按钮占用面积应较旧 120×674 明确下降');
  assert.ok(newGap >= 20, '两按钮间距应 ≥ 20rpx');
  assert.ok(newHeight >= 96, '按钮高度仍应 ≥ 96rpx 触控推荐高度');
  assert.ok(newHeight <= 120, '按钮高度不应超过旧基线');
});

test('复测页下载报告 JS 绑定与现有 review-report 行为测试保持不动', () => {
  assert.match(js, /const report = require\('\.\.\/\.\.\/utils\/report-download'\)/);
  assert.match(js, /async downloadReport\(\)/);
  assert.match(js, /await report\.download\(record\)/);
  assert.match(js, /async pressPrimary\(\)/);

  const reportTestPath = path.join(root, 'tests/review-report.test.js');
  assert.ok(fs.existsSync(reportTestPath), 'review-report.test.js 必须保留');
  const reportTest = fs.readFileSync(reportTestPath, 'utf8');
  assert.match(reportTest, /page\.downloadReport\(\)/);
  assert.match(reportTest, /pdf:record-1/);
  assert.match(reportTest, /无手环记录不伪造紧绷程度/);
});
