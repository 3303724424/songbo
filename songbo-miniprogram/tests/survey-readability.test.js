const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '..');
const survey = require('../utils/prototype-survey');
const css = fs.readFileSync(path.join(root, 'pages/survey/survey.wxss'), 'utf8');
const wxml = fs.readFileSync(path.join(root, 'pages/survey/survey.wxml'), 'utf8');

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

function scaledBase(value, expectedScale) {
  const match = String(value || '').trim()
    .match(/^calc\(\s*([\d.]+)rpx\s*\*\s*var\(--(fit|type)-scale\s*,\s*1\)\s*\)$/);
  assert.ok(match, `expected responsive calc(...rpx * var(--${expectedScale}-scale, 1)), got: ${value}`);
  assert.equal(match[2], expectedScale, `expected ${expectedScale}-scale, got: ${value}`);
  return Number(match[1]);
}

function scaledValue(value, fit, type) {
  const base = scaledBase(value, /fit-scale/.test(String(value)) ? 'fit' : 'type');
  return base * (/fit-scale/.test(String(value)) ? fit : type);
}

function plainRpx(value) {
  const match = String(value || '').trim().match(/^([\d.]+)rpx$/);
  assert.ok(match, `expected plain rpx length, got: ${value}`);
  return Number(match[1]);
}

function srgbToLinear(channel) {
  const value = channel / 255;
  return value <= 0.03928 ? value / 12.92 : Math.pow((value + 0.055) / 1.055, 2.4);
}

function luminance(hex) {
  const raw = hex.replace('#', '');
  const channels = [0, 2, 4].map(index => parseInt(raw.slice(index, index + 2), 16));
  return 0.2126 * srgbToLinear(channels[0])
    + 0.7152 * srgbToLinear(channels[1])
    + 0.0722 * srgbToLinear(channels[2]);
}

function contrastRatio(foreground, background) {
  const first = luminance(foreground);
  const second = luminance(background);
  const lighter = Math.max(first, second);
  const darker = Math.min(first, second);
  return (lighter + 0.05) / (darker + 0.05);
}

const fitCases = [
  { fit: 1, type: 1 },
  { fit: survey.viewportFit({ windowWidth: 390, windowHeight: 844 }).fitScale,
    type: survey.viewportFit({ windowWidth: 390, windowHeight: 844 }).typeScale },
  { fit: 1.18, type: Math.round((1 + (1.18 - 1) * 0.5) * 10000) / 10000 }
];

test('Q1 六项方向卡：垂直几何跟随 fitScale，三行底部始终早于分隔线，后续说明不重叠', () => {
  const directions = styleFor('.survey-directions');
  const direction = styleFor('.survey-direction');
  const label = styleFor('.survey-direction__label');
  const icon = styleFor('.survey-direction__icon');
  const rule = styleFor('.survey-rule--direction');
  const hint = styleFor('.survey-direction-hint');
  const sub = styleFor('.survey-direction-sub');
  const welcome = styleFor('.survey-welcome');
  const bottomAction = styleFor('.survey-action--bottom');

  assert.equal(direction.display, 'flex');
  assert.equal(direction['flex-direction'], 'column');
  assert.equal(direction['justify-content'], 'center');
  assert.equal(direction['box-sizing'], 'border-box');
  assert.equal(plainRpx(direction.width), 329);
  assert.equal(scaledBase(direction.height, 'fit'), 124, 'Q1 card height must track fitScale, not the smaller typeScale');
  assert.doesNotMatch(direction.height, /type-scale/, 'Q1 card height must not fall back to the insufficient old typeScale height');
  assert.match(direction.padding, /^calc\(\s*8rpx\s*\*\s*var\(--fit-scale\s*,\s*1\)\s*\)\s+10rpx$/,
    'Q1 card vertical padding should scale with fitScale and keep 10rpx horizontal padding');

  assert.equal(scaledBase(directions.top, 'fit'), 152);
  assert.equal(plainRpx(directions.width), 674);
  assert.equal(plainRpx(directions['column-gap']), 13.5);
  assert.equal(scaledBase(directions['row-gap'], 'fit'), 12);
  assert.equal(scaledBase(rule.top, 'fit'), 571);
  assert.equal(scaledBase(hint.top, 'fit'), 596);
  assert.equal(scaledBase(sub.top, 'fit'), 642);
  assert.equal(scaledBase(welcome.top, 'fit'), 710);
  assert.equal(scaledBase(welcome.height, 'fit'), 149.3);
  assert.equal(scaledBase(bottomAction.top, 'fit'), 891.7);

  assert.equal(label['font-weight'], '500');
  assert.equal(label['white-space'], 'normal');
  assert.equal(label['overflow-wrap'], 'break-word');
  assert.equal(label['max-width'], '100%');
  assert.equal(scaledBase(label['font-size'], 'type'), 25);
  assert.equal(scaledBase(label['line-height'], 'type'), 33.2);
  assert.equal(label.color.toUpperCase(), '#253A23');
  assert.equal(styleFor('.survey-direction.is-selected .survey-direction__label').color.toUpperCase(), '#FFF7E6');
  assert.equal(styleFor('.survey-direction.is-selected').background.toUpperCase(), '#2C4029');
  assert.equal(scaledBase(icon.height, 'type'), 36);

  const columnWidth = plainRpx(direction.width);
  const columnGap = plainRpx(directions['column-gap']);
  const containerWidth = plainRpx(directions.width);
  assert.ok(columnWidth * 2 + columnGap <= containerWidth + 1e-6,
    `two Q1 columns + gap (${columnWidth * 2 + columnGap}rpx) must fit container ${containerWidth}rpx`);

  for (const { fit, type } of fitCases) {
    const directionsTop = scaledValue(directions.top, fit, type);
    const cardHeight = scaledValue(direction.height, fit, type);
    const rowGap = scaledValue(directions['row-gap'], fit, type);
    const threeRowsBottom = directionsTop + cardHeight * 3 + rowGap * 2;
    const ruleTop = scaledValue(rule.top, fit, type);
    const hintTop = scaledValue(hint.top, fit, type);
    const hintLine = scaledValue(hint['line-height'], fit, type);
    const subTop = scaledValue(sub.top, fit, type);
    const subLine = scaledValue(sub['line-height'], fit, type);
    const welcomeTop = scaledValue(welcome.top, fit, type);
    const welcomeHeight = scaledValue(welcome.height, fit, type);
    const buttonTop = scaledValue(bottomAction.top, fit, type);

    // Three rows of six 2-line cards must stay above the divider and following copy.
    assert.ok(threeRowsBottom < ruleTop,
      `fit=${fit}: three Q1 rows bottom ${threeRowsBottom.toFixed(2)} must be < rule top ${ruleTop.toFixed(2)}`);
    assert.ok(ruleTop < hintTop, `fit=${fit}: rule ${ruleTop} must be < hint ${hintTop}`);
    assert.ok(hintTop + hintLine < subTop,
      `fit=${fit}: hint bottom ${(hintTop + hintLine).toFixed(2)} must be < sub ${subTop.toFixed(2)}`);
    assert.ok(subTop + subLine < welcomeTop,
      `fit=${fit}: sub bottom ${(subTop + subLine).toFixed(2)} must be < welcome ${welcomeTop.toFixed(2)}`);
    assert.ok(welcomeTop + welcomeHeight < buttonTop,
      `fit=${fit}: welcome bottom ${(welcomeTop + welcomeHeight).toFixed(2)} must be < bottom action ${buttonTop.toFixed(2)}`);

    // 16 CJK chars are the longest Q1 label; 25rpx*typeScale must keep it within two lines.
    const labelFont = scaledValue(label['font-size'], fit, type);
    const labelLine = scaledValue(label['line-height'], fit, type);
    const iconHeight = scaledValue(icon.height, fit, type);
    const iconGap = scaledValue(icon['margin-bottom'] || 'calc(1rpx * var(--fit-scale, 1))', fit, type);
    const contentWidth = columnWidth - 2 - 20; // 1rpx border + 10rpx horizontal padding on both sides
    const maxCharsPerLine = Math.floor(contentWidth / labelFont);
    assert.ok(Math.ceil(16 / maxCharsPerLine) <= 2,
      `fit=${fit}: longest 16-char label should fit in 2 lines, got ${maxCharsPerLine} chars/line`);
    const twoLineContentHeight = iconHeight + iconGap + labelLine * 2;
    assert.ok(twoLineContentHeight + 8 * fit * 2 + 2 <= cardHeight + 1e-6,
      `fit=${fit}: icon + 2-line label (${twoLineContentHeight.toFixed(2)}) must fit inside Q1 card ${cardHeight.toFixed(2)}`);
  }
});

test('Q7/Q8 多行标题：两行题头底部始终早于 hint，hint 底部始终早于选项区', () => {
  const qtitle = styleFor('.survey-qtitle');
  const hint = styleFor('.survey-hint');
  const discomfort = styleFor('.survey-discomfort');
  const sounds = styleFor('.survey-sounds');

  assert.equal(plainRpx(qtitle['max-width']), 548);
  assert.equal(scaledBase(qtitle.top, 'fit'), 82);
  assert.equal(scaledBase(qtitle['font-size'], 'type'), 31.2);
  assert.equal(scaledBase(qtitle['line-height'], 'type'), 42);
  assert.equal(scaledBase(hint.top, 'fit'), 190);
  assert.equal(scaledBase(hint['font-size'], 'type'), 23.8);
  assert.equal(scaledBase(hint['line-height'], 'type'), 33);
  assert.equal(scaledBase(discomfort.top, 'fit'), 264.06);
  assert.equal(scaledBase(sounds.top, 'fit'), 264.06);

  // Q7/Q8 long titles should require two lines at most, and their copy remains readable.
  const q7Title = survey.QUESTIONS[6].title;
  const q8Title = survey.QUESTIONS[7].title;
  for (const { fit, type } of fitCases) {
    const titleTop = scaledValue(qtitle.top, fit, type);
    const titleLine = scaledValue(qtitle['line-height'], fit, type);
    const titleFont = scaledValue(qtitle['font-size'], fit, type);
    const titleBottom = titleTop + titleLine * 2;
    const hintTop = scaledValue(hint.top, fit, type);
    const hintLine = scaledValue(hint['line-height'], fit, type);
    const contentTop = scaledValue(discomfort.top, fit, type);
    const maxCharsPerLine = Math.floor(548 / titleFont);

    assert.ok(Math.ceil(q7Title.length / maxCharsPerLine) <= 2,
      `fit=${fit}: Q7 title (${q7Title.length} chars) should stay within 2 lines`);
    assert.ok(Math.ceil(q8Title.length / maxCharsPerLine) <= 2,
      `fit=${fit}: Q8 title (${q8Title.length} chars) should stay within 2 lines`);
    assert.ok(titleBottom < hintTop,
      `fit=${fit}: two-line title bottom ${titleBottom.toFixed(2)} must be < hint top ${hintTop.toFixed(2)}`);
    assert.ok(hintTop + hintLine < contentTop,
      `fit=${fit}: hint bottom ${(hintTop + hintLine).toFixed(2)} must be < content top ${contentTop.toFixed(2)}`);
  }

  const discomfortChoice = styleFor('.survey-choice--discomfort');
  const soundMain = styleFor('.survey-sound-main');
  assert.equal(discomfortChoice['font-weight'], '400');
  assert.equal(soundMain['font-weight'], '400');
  assert.equal(scaledBase(discomfortChoice['font-size'], 'type'), 26.15);
  assert.equal(scaledBase(discomfortChoice['line-height'], 'type'), 37);
  assert.equal(scaledBase(soundMain['font-size'], 'type'), 26.15);
  assert.equal(scaledBase(soundMain['line-height'], 'type'), 37);
});

test('问卷全套次级文字与铜棕文字使用高对比色，不再保留低对比旧色', () => {
  assert.equal(/#776853/i.test(css), false, 'survey.wxss 不应再保留低对比次级色 #776853');
  assert.equal(/#995526/i.test(css), false, 'survey.wxss 不应再保留旧铜棕色 #995526');
  assert.match(css, /#665544/i, 'survey.wxss 应使用更深的 #665544 次级文字色');
  assert.match(css, /#8A4A20/i, 'survey.wxss 应使用更深的 #8A4A20 铜棕文字色');

  const secondarySelectors = [
    '.survey-direction-sub',
    '.survey-hint',
    '.survey-lunch-note',
    '.survey-duration-summary',
    '.survey-match-meta',
    '.survey-match-device',
    '.survey-sheet-note'
  ];
  for (const selector of secondarySelectors) {
    assert.equal(styleFor(selector).color.toUpperCase(), '#665544', `${selector} 应使用 #665544`);
    assert.equal(styleFor(selector).opacity, undefined, `${selector} 不应通过 opacity 降低小字清晰度`);
  }

  const copperSelectors = [
    '.survey-qcount',
    '.survey-welcome__en',
    '.survey-duration-en',
    '.survey-duration-custom__entry',
    '.survey-match-count',
    '.survey-match-en',
    '.survey-sheet-en'
  ];
  for (const selector of copperSelectors) {
    assert.equal(styleFor(selector).color.toUpperCase(), '#8A4A20', `${selector} 应使用 #8A4A20`);
  }

  const paperBackgrounds = ['#f3e7d6', '#f6ebdf', '#f1e5d6'];
  for (const background of paperBackgrounds) {
    assert.ok(contrastRatio('#665544', background) >= 4.5,
      `#665544 on ${background} should reach WCAG AA small-text contrast 4.5:1`);
    assert.ok(contrastRatio('#8A4A20', background) >= 4.5,
      `#8A4A20 on ${background} should reach WCAG AA small-text contrast 4.5:1`);
    assert.ok(contrastRatio('#253a23', background) >= 4.5,
      `#253a23 on ${background} should stay high contrast`);
  }
  assert.ok(contrastRatio('#fff7e6', '#2c4029') >= 4.5, 'selected Q1 label #fff7e6 on #2c4029 should stay high contrast');
  assert.ok(contrastRatio('#fff6e7', '#2c4029') >= 4.5, 'selected option #fff6e7 on #2c4029 should stay high contrast');
});

test('Q1 恢复固定绝对定位布局，防止 direction flex 规则级联覆盖回潮', () => {
  // WXML：根面板必须是固定 class，不得再按题型动态加 direction 修饰类。
  assert.match(wxml, /<view class="survey-panel">/);
  assert.doesNotMatch(wxml, /survey-panel--direction/);
  assert.doesNotMatch(wxml, /kind\s*===\s*'direction'\s*\?\s*'survey-panel--direction'/);
  assert.doesNotMatch(css, /\.survey-panel--direction/);

  // Q1 两列网格保留本地 left 偏移与固定 674 宽度：750 - (37.1 + 674) = 38.9 右边距。
  const directions = styleFor('.survey-directions');
  assert.equal(directions.position, 'absolute');
  assert.equal(plainRpx(directions.left), 37.1);
  assert.equal(plainRpx(directions.width), 674);
  assert.equal(directions.margin, undefined, 'Q1 两列用 left 偏移居中，不应用 margin auto');
  assert.ok(Math.abs(750 - (37.1 + 674) - 38.9) < 1e-6);

  // 共享按钮基础定位与 Q1 各主要元素仍全部是绝对定位。
  assert.equal(styleFor('.survey-action').position, 'absolute');
  for (const selector of [
    '.survey-qtitle',
    '.survey-directions',
    '.survey-rule',
    '.survey-direction-hint',
    '.survey-direction-sub',
    '.survey-welcome'
  ]) {
    assert.equal(styleFor(selector).position, 'absolute', `${selector} 应保持绝对定位`);
  }

  // 级联防线：旧的静态单测只检查精确选择器，会漏掉“后代选择器覆盖 position/margin/flex”。
  // 任何包含 .survey-action--bottom 的选择器都不得把底部按钮改成 static/fixed 或加 flex 布局覆盖。
  const bottomActionRules = rules.filter(rule => rule.selector.includes('.survey-action--bottom'));
  assert.ok(bottomActionRules.length > 0, '应存在 .survey-action--bottom 定位规则');
  for (const rule of bottomActionRules) {
    const d = rule.declarations;
    assert.notEqual(d.position, 'static', `${rule.selector} 不得改为 static 流布局`);
    assert.notEqual(d.position, 'fixed', `${rule.selector} 不得改为 fixed`);
    assert.equal(d.display, undefined, `${rule.selector} 不得新增 display/flex 覆盖`);
    assert.equal(d['flex-direction'], undefined, `${rule.selector} 不得新增 flex-direction`);
    assert.equal(d['flex-shrink'], undefined, `${rule.selector} 不得新增 flex-shrink`);
    assert.equal(d.flex, undefined, `${rule.selector} 不得新增 flex 覆盖`);
    assert.equal(d.margin, undefined, `${rule.selector} 不得通过 margin 参与普通流`);
    assert.equal(d['margin-top'], undefined, `${rule.selector} 不得新增 margin-top`);
  }
});
