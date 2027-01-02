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
  assert.equal(plainRpx(actions['padding-top']), 20);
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

test('复测页页脚垂直节奏与首屏预算：放大正文后以局部留白重新分配高度', () => {
  const feedbackTitle = styleFor('.review-feedback-title');
  const feedbackRule = styleFor('.review-rule--feedback');
  const consent = styleFor('.review-consent');
  const status = styleFor('.review-status');
  const actions = styleFor('.review-actions');
  const panel = styleFor('.review-panel');
  const tensionHead = styleFor('.review-tension-head');

  assert.equal(plainRpx(feedbackTitle['margin-top']), 40, '反馈标题上留白由 48rpx 收紧到 40rpx，为放大字号留预算');
  assert.equal(plainRpx(feedbackRule['margin-top']), 26, '反馈分隔线由 28rpx 微调到 26rpx');
  assert.equal(plainRpx(consent['margin-top']), 24, '同意框由 32rpx 收紧到 24rpx');
  assert.equal(plainRpx(consent['margin-bottom']), 12, '同意框底间距保持 12rpx，不再增加');
  assert.equal(plainRpx(status['margin-top']), 10, '状态小字由 12rpx 收紧到 10rpx');
  assert.equal(plainRpx(actions['padding-top']), 20, '动作区上内边距保持 20rpx');
  assert.equal(plainRpx(tensionHead['margin-top']), 36, '紧张标题区留白由 48rpx 收紧到 36rpx，为数值与标题放大让位');
  assert.equal(plainRpx(panel.padding.split(/\s+/)[0]), 40, '面板上内边距由 44rpx 微调到 40rpx');

  // 静态垂直预算（非 DOM 测量）：以上一版 390×844 实测按钮 bottom=806.98px 为基线。
  // 正文与标题放大带来的净高度变化（rpx）：
  // meta +3；rule -2；tension-head -12；tension-title +9；tension-row -2；values +10；
  // chart margin -2；chart height +10；chart-labels -1；feedback rule -2；
  // feedback-title margin -8、行高 +5.52；feedback height +6；consent margin -8、行高 +3；
  // status margin -2、行高 +0.8；panel padding-top -4。
  const netDeltaRpx = 3 - 2 - 12 + 9 - 2 + 10 - 2 + 10 - 1 - 2 - 8 + 5.52 + 6 - 8 + 3 - 2 + 0.8 - 4;
  assert.ok(Math.abs(netDeltaRpx - 4.32) < 0.001, '放大比例后的净高度变化应约 +4.32rpx');
  const netDeltaPx = netDeltaRpx * (390 / 750);
  const expectedBottom = 806.98 + netDeltaPx;
  assert.ok(expectedBottom >= 804 && expectedBottom <= 810,
    `放大比例后按钮 bottom 预计约 ${expectedBottom.toFixed(2)}px，仍在 810px 安全线内`);
  assert.ok(expectedBottom <= 844, '收紧后深绿按钮应完整落入 844px 首屏');

  // 动作区自身尺寸/gap/对齐保持不变：wrapper = padding-top 20 + 2×104 + gap 24 = 252rpx。
  assert.equal(plainRpx(actions['padding-top']) + 2 * plainRpx(styleFor('.review-primary').height) + plainRpx(actions.gap), 252);
  assert.equal(plainRpx(actions.width), 600);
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

test('复测页整体比例与层级：主视觉与标题放大，按钮尺寸保持不动', () => {
  const valueStyle = styleFor('.review-tension-before');
  const afterStyle = styleFor('.review-tension-after');
  const feedbackTitle = styleFor('.review-feedback-title');
  const tensionTitle = styleFor('.review-tension-title');
  const tensionEn = styleFor('.review-tension-en');
  const arrow = styleFor('.review-tension-arrow');
  const badge = styleFor('.review-tension-badge');
  const chartLabels = styleFor('.review-chart-labels');
  const offlineTitle = styleFor('.review-offline-title');
  const offlineLine = styleFor('.review-offline-line');
  const kicker = styleFor('.review-kicker');
  const title = styleFor('.review-title');
  const subtitle = styleFor('.review-subtitle');
  const meta = styleFor('.review-meta');
  const feedback = styleFor('.review-feedback');
  const consentBox = styleFor('.review-consent-box');
  const consentText = styleFor('.review-consent-text');
  const status = styleFor('.review-status');
  const primary = styleFor('.review-primary');
  const actions = styleFor('.review-actions');

  const valueSize = plainRpx(valueStyle['font-size']);
  const feedbackTitleSize = plainRpx(feedbackTitle['font-size']);
  const tensionTitleSize = plainRpx(tensionTitle['font-size']);
  const buttonSize = plainRpx(primary['font-size']);

  assert.equal(plainRpx(afterStyle['font-size']), valueSize, 'before/after 数值保持同字号');
  assert.equal(valueSize, 92);
  assert.equal(feedbackTitleSize, 46);
  assert.equal(tensionTitleSize, 42);
  assert.equal(buttonSize, 32);
  assert.ok(valueSize > feedbackTitleSize && feedbackTitleSize > tensionTitleSize && tensionTitleSize > buttonSize,
    '主视觉数值92 > 反馈标题46 > 紧张标题42 > 按钮32');
  assert.equal(feedbackTitle['font-weight'], '700');
  assert.equal(feedback['font-weight'], '600');

  // 标题/正文/辅助信息相对上一版整体上调，层级更接近按钮比例。
  assert.equal(kicker['font-size'], '24rpx');
  assert.equal(kicker['line-height'], '32rpx');
  assert.equal(title['font-size'], '46rpx');
  assert.equal(title['line-height'], '60rpx');
  assert.equal(subtitle['font-size'], '25rpx');
  assert.equal(subtitle['line-height'], '35rpx');
  assert.equal(meta['font-size'], '24rpx');
  assert.equal(meta['letter-spacing'], '.6rpx');
  assert.equal(tensionEn['font-size'], '19rpx');
  assert.equal(tensionEn['letter-spacing'], '2.2rpx');
  assert.equal(arrow['font-size'], '50rpx');
  assert.equal(arrow['margin'], '0 26rpx');
  assert.equal(badge.height, '64rpx');
  assert.equal(badge.padding, '0 28rpx');
  assert.equal(badge['font-size'], '25rpx');
  assert.equal(styleFor('.review-tension-chart').height, '154rpx');
  assert.equal(styleFor('.review-tension-svg').height, '154rpx');
  assert.equal(chartLabels['font-size'], '24rpx');
  assert.equal(offlineTitle['font-size'], '42rpx');
  assert.equal(offlineLine['font-size'], '28rpx');
  assert.equal(feedback['font-size'], '26rpx');
  assert.equal(feedback.height, '80rpx');
  assert.equal(consentBox.width, '36rpx');
  assert.equal(consentBox.height, '36rpx');
  assert.equal(consentText['font-size'], '25rpx');
  assert.equal(status['font-size'], '22rpx');
  assert.ok(plainRpx(feedback['font-size']) > 24 && plainRpx(consentText['font-size']) > 23
    && plainRpx(status['font-size']) > 20 && plainRpx(chartLabels['font-size']) > 22
    && plainRpx(meta['font-size']) > 22 && plainRpx(offlineLine['font-size']) > 26,
  '旧小字号均应明显提升');

  // 按钮规则必须保持原尺寸/间距/字重，不随内容一起放大或改小。
  assert.equal(primary.height, '104rpx');
  assert.equal(primary['font-size'], '32rpx');
  assert.equal(primary['font-weight'], '600');
  assert.equal(primary['letter-spacing'], '1.4rpx');
  assert.equal(actions.width, '600rpx');
  assert.equal(actions.gap, '24rpx');
});

test('复测页辅助文字对比度达到WCAG AA，按钮色值保持不变', () => {
  const toRgb = hex => {
    const value = String(hex).trim().replace('#', '');
    const full = value.length === 3 ? value.split('').map(c => c + c).join('') : value;
    assert.equal(full.length, 6, `expected 6-digit hex color, got: ${hex}`);
    return [0, 2, 4].map(i => parseInt(full.slice(i, i + 2), 16));
  };
  const luminance = rgb => {
    const [r, g, b] = rgb.map(channel => {
      const ratio = channel / 255;
      return ratio <= 0.03928 ? ratio / 12.92 : Math.pow((ratio + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const contrast = (colorA, colorB) => {
    const lumA = luminance(toRgb(colorA));
    const lumB = luminance(toRgb(colorB));
    const lighter = Math.max(lumA, lumB);
    const darker = Math.min(lumA, lumB);
    return (lighter + 0.05) / (darker + 0.05);
  };
  const minContrast = (foreground, backgrounds) => Math.min(...backgrounds.map(bg => contrast(foreground, bg)));

  const paperBackgrounds = ['#F3E7D6', '#F4E9DA', '#F6EBDF', '#F1E5D6'];
  const textCases = [
    ['.review-meta', '#665544'],
    ['.review-tension-en', '#8A4A20'],
    ['.review-chart-labels', '#665544'],
    ['.review-offline-line', '#665544'],
    ['.review-consent-text', '#5F5143'],
    ['.review-status', '#6B5F52']
  ];
  for (const [selector, expectedColor] of textCases) {
    const style = styleFor(selector);
    assert.equal(style.color.toUpperCase(), expectedColor, `${selector} 颜色应为 ${expectedColor}`);
    const ratio = minContrast(expectedColor, paperBackgrounds);
    assert.ok(ratio >= 4.5, `${selector} 对米纸背景最不利对比度应 ≥4.5:1（实际 ${ratio.toFixed(2)}）`);
  }

  const badge = styleFor('.review-tension-badge');
  assert.equal(badge.color.toUpperCase(), '#8A4A20');
  assert.equal(badge.background.toUpperCase(), '#EFDFC5', '徽章底色保持不变');
  const badgeRatio = contrast('#8A4A20', '#EFDFC5');
  assert.ok(badgeRatio >= 4.5, `徽章文字对 #EFDFC5 对比度应 ≥4.5:1（实际 ${badgeRatio.toFixed(2)}）`);

  // 按钮色值/渐变/描边/阴影与按下态保持原样。
  const primary = styleFor('.review-primary');
  assert.equal(primary.color.toUpperCase(), '#FFF7E6');
  assert.match(primary.background, /linear-gradient\(135deg,\s*#304D3A\s+0%,\s*#1F3B2B\s+62%,\s*#1A3326\s+100%\)/);
  assert.match(primary['box-shadow'], /0 10rpx 22rpx rgba\(20,\s*50,\s*32,\s*\.22\)/);
  const download = styleFor('.review-download');
  assert.equal(download.background, 'transparent');
  assert.equal(download.color.toUpperCase(), '#1F493C');
  assert.equal(download.border, '2rpx solid #1F493C');
  assert.equal(download['box-shadow'], 'none');
  const pressed = styleFor('.review-primary-pressed');
  assert.equal(pressed.opacity, '.86');
  assert.equal(pressed.transform, 'scale(.995)');
});

test('复测页三列反馈选项放大后仍不溢出且触控高度充足', () => {
  const row = styleFor('.review-feedback-row');
  const feedback = styleFor('.review-feedback');
  const panel = styleFor('.review-panel');
  const panelHorizontalPadding = plainRpx(panel.padding.split(/\s+/)[1]);
  const containerWidth = 750 - 2 * panelHorizontalPadding;
  assert.equal(containerWidth, 674, '面板内容宽 750 - 2×38 = 674rpx');

  const gap = plainRpx(row.gap);
  assert.equal(gap, 12);
  assert.equal(plainRpx(row['margin-top']), 24, '反馈选项行上间距保持 24rpx');
  const columnWidth = (containerWidth - 2 * gap) / 3;
  assert.ok(Math.abs(columnWidth - 216.67) < 0.01, '三列每列可用宽度约 216.67rpx');

  const fontSize = plainRpx(feedback['font-size']);
  assert.equal(fontSize, 26);
  const paddingMatch = feedback.padding.match(/^0\s+([\d.]+)rpx$/);
  assert.ok(paddingMatch, '反馈选项左右 padding 应保持 0 4rpx');
  const horizontalPadding = 2 * Number(paddingMatch[1]);
  const borderMatch = feedback.border.match(/^([\d.]+)rpx\s+solid\s+/);
  assert.ok(borderMatch, '反馈选项应保留 1rpx 描边');
  const borderWidth = 2 * Number(borderMatch[1]);

  // 最长文案“不适合/想避开”为 7 个中文字符。
  const maxChars = 7;
  const textWidth = maxChars * fontSize;
  const requiredWidth = textWidth + horizontalPadding + borderWidth;
  assert.equal(textWidth, 182);
  assert.equal(requiredWidth, 192);
  assert.ok(requiredWidth <= columnWidth,
    `7字反馈选项所需 ${requiredWidth}rpx 应 ≤ 单列 ${columnWidth.toFixed(2)}rpx，不换行不溢出`);

  assert.equal(feedback['white-space'], 'nowrap');
  assert.equal(feedback['border-radius'], '18rpx');
  assert.equal(feedback.height, '80rpx');
  const height = plainRpx(feedback.height);
  assert.ok(height >= fontSize && height >= 72, '反馈选项高度应高于字号并满足触控可读下限');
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
