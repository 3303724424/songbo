const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');

const ROOT = path.join(__dirname, '..');
const read = rel => fs.readFileSync(path.join(ROOT, rel), 'utf8');
const homeWxml = read('pages/home/home.wxml');
const homeWxss = read('pages/home/home.wxss');
const homeJs = read('pages/home/home.js');
const { quickGoals } = require('../utils/prototype-data');
const persistence = require('../utils/prototype-persistence');

const ENTRY_TITLE = '开启今日五音体验';
const ENTRY_DESC = '从此刻出发，找到适合你的声音';
const ENTRY_ICON = '/assets/prototype/original/quick-play.png';
const SURVEY_ROUTE = '/pages/devices/devices?flow=survey';

function cssRule(css, selector) {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const match = css.match(new RegExp(`${escaped}\\s*\\{([^}]*)\\}`));
  assert.ok(match, `应存在样式规则 ${selector}`);
  return match[1];
}

function cssSelectors(css) {
  const clean = css.replace(/\/\*[\s\S]*?\*\//g, '');
  return [...clean.matchAll(/(?:^|\})\s*([^{}@]+)\{/g)].map(match => match[1].trim()).filter(Boolean);
}

function hexToRgb(hex) {
  const clean = hex.replace('#', '');
  return [0, 2, 4].map(index => parseInt(clean.slice(index, index + 2), 16));
}

function luminance([r, g, b]) {
  const channel = value => {
    const ratio = value / 255;
    return ratio <= 0.03928 ? ratio / 12.92 : Math.pow((ratio + 0.055) / 1.055, 2.4);
  };
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

function blend([r, g, b, a], [br, bg, bb]) {
  return [r * a + br * (1 - a), g * a + bg * (1 - a), b * a + bb * (1 - a)];
}

function contrast(rgbA, rgbB) {
  const lumA = luminance(rgbA);
  const lumB = luminance(rgbB);
  const lighter = Math.max(lumA, lumB);
  const darker = Math.min(lumA, lumB);
  return (lighter + 0.05) / (darker + 0.05);
}

function parseRgba(value) {
  const match = value.match(/rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([\d.]+)\s*\)/);
  assert.ok(match, `应可解析 rgba 颜色：${value}`);
  return [Number(match[1]), Number(match[2]), Number(match[3]), Number(match[4])];
}

// 读取 8bit RGBA PNG，返回画布尺寸与可见内容（alpha≥16）bbox，用于按真实素材计算圆环渲染位置。
function pngAlphaBbox(file) {
  const buf = fs.readFileSync(file);
  assert.equal(buf.toString('latin1', 1, 4), 'PNG', '应为 PNG 素材');
  const idat = [];
  let width = 0;
  let height = 0;
  let bitDepth = 0;
  let colorType = 0;
  let offset = 8;
  while (offset < buf.length) {
    const length = buf.readUInt32BE(offset);
    const type = buf.toString('latin1', offset + 4, offset + 8);
    const data = buf.subarray(offset + 8, offset + 8 + length);
    if (type === 'IHDR') {
      width = data.readUInt32BE(0);
      height = data.readUInt32BE(4);
      bitDepth = data[8];
      colorType = data[9];
    } else if (type === 'IDAT') {
      idat.push(data);
    } else if (type === 'IEND') {
      break;
    }
    offset += 12 + length;
  }
  assert.equal(bitDepth, 8, 'quick-play.png 应为 8bit 素材');
  assert.equal(colorType, 6, 'quick-play.png 应为 RGBA（colorType=6）');
  const channels = 4;
  const raw = zlib.inflateSync(Buffer.concat(idat));
  const stride = width * channels;
  const pixels = Buffer.alloc(stride * height);
  let pos = 0;
  for (let y = 0; y < height; y++) {
    const filter = raw[pos++];
    for (let x = 0; x < stride; x++) {
      const byte = raw[pos++];
      const left = x >= channels ? pixels[y * stride + x - channels] : 0;
      const up = y > 0 ? pixels[(y - 1) * stride + x] : 0;
      const upLeft = y > 0 && x >= channels ? pixels[(y - 1) * stride + x - channels] : 0;
      let value;
      if (filter === 0) {
        value = byte;
      } else if (filter === 1) {
        value = byte + left;
      } else if (filter === 2) {
        value = byte + up;
      } else if (filter === 3) {
        value = byte + ((left + up) >> 1);
      } else if (filter === 4) {
        const p = left + up - upLeft;
        const pa = Math.abs(p - left);
        const pb = Math.abs(p - up);
        const pc = Math.abs(p - upLeft);
        const predictor = pa <= pb && pa <= pc ? left : pb <= pc ? up : upLeft;
        value = byte + predictor;
      } else {
        throw new Error(`不支持的 PNG 行过滤器：${filter}`);
      }
      pixels[y * stride + x] = value & 0xff;
    }
  }
  let minX = width;
  let maxX = -1;
  let minY = height;
  let maxY = -1;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      if (pixels[y * stride + x * channels + 3] >= 16) {
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }
  assert.ok(maxX >= minX && maxY >= minY, 'quick-play.png 应包含可见的非透明内容');
  return { width, height, bbox: { minX, maxX, minY, maxY } };
}

function quickEntryBlock() {
  const match = homeWxml.match(/<view\s+class="quick-entry"[\s\S]*?<text class="quick-entry-arrow"[^>]*>›<\/text>\s*<\/view>/);
  assert.ok(match, '应存在完整的 .quick-entry 单入口按钮块');
  return match[0];
}

test('首页只有一个整体入口按钮 .quick-entry，内部均为不可点击的装饰元素', () => {
  assert.equal((homeWxml.match(/class="quick-entry"/g) || []).length, 1, '只应有一个 .quick-entry 整体入口');
  const block = quickEntryBlock();

  const rootTag = block.match(/<view\s+class="quick-entry"[^>]*>/)[0];
  assert.ok(rootTag.includes('bindtap="goSurvey"'), '整块唯一点击命中绑定 goSurvey');
  assert.ok(rootTag.includes('hover-class="quick-entry-hover"'), '整块按下态绑定 quick-entry-hover');
  assert.ok(rootTag.includes('hover-start-time="0"'), '按下反馈及时触发');
  assert.ok(rootTag.includes('aria-role="button"'), '保留整体按钮可访问语义');
  assert.ok(
    rootTag.includes('aria-label="{{quickEntry.title}}，{{quickEntry.description}}"'),
    'aria-label 引用总标题与总说明'
  );

  assert.equal((block.match(/\bbindtap=/g) || []).length, 1, '入口块内只能有一处 bindtap');
  assert.equal((block.match(/\bcatchtap=/g) || []).length, 0, '入口块内不得有独立 catchtap');
  assert.equal((block.match(/\bbindtap="goSurvey"/g) || []).length, 1, '唯一 bindtap 必须是 goSurvey');
  assert.equal((block.match(/aria-role="button"/g) || []).length, 1, '只有整块具备 button 语义');

  assert.equal((block.match(/<image\b/g) || []).length, 1, '内部只保留一个图标 image');
  assert.ok(block.includes('<image class="quick-entry-icon" src="{{quickEntry.icon}}" mode="aspectFit" />'), '图标使用 quickEntry.icon');
  assert.ok(block.includes('class="quick-entry-icon-wrap" aria-hidden="true"'), '图标徽章为装饰容器');
  assert.ok(block.includes('class="quick-entry-copy"'), '存在总文案容器');
  assert.ok(block.includes('<text class="quick-entry-title">{{quickEntry.title}}</text>'), '总标题绑定 quickEntry.title');
  assert.ok(block.includes('<text class="quick-entry-desc">{{quickEntry.description}}</text>'), '总说明绑定 quickEntry.description');
  assert.ok(block.includes('<text class="quick-entry-arrow" aria-hidden="true">›</text>'), '右侧只有一个装饰箭头');

  assert.ok(!homeWxml.includes('quick-row'), '不再保留 .quick-row 容器');
  assert.ok(!homeWxml.includes('quick-item'), '不再保留 .quick-item 项');
  assert.ok(!homeWxml.includes('wx:for="{{quickGoals}}"'), '不再遍历三项 quickGoals');
  assert.ok(!homeWxml.includes('selectedGoalKey'), '不再引用 selectedGoalKey');
  assert.ok(!homeWxml.includes('is-selected'), '不再有单项选中态类名');
  assert.ok(!block.includes('data-key=') && !block.includes('data-goal='), '不再携带快捷项 dataset key/goal');
  assert.ok(!homeWxml.includes('goGoal'), '不再绑定旧 goGoal');
  assert.ok(!homeWxml.includes('class="quick-label"') && !homeWxml.includes('class="quick-en"') && !homeWxml.includes('class="quick-icon"'), '不再保留三组旧类名');
  for (const text of ['放松减压', '恢复专注', '舒缓助眠', 'RELAX', 'FOCUS', 'SLEEP']) {
    assert.ok(!homeWxml.includes(text), `WXML 不应再出现旧三项文案：${text}`);
  }
});

test('home.js 只定义统一入口文案与图标，已清理多选/延时确认逻辑', () => {
  assert.match(homeJs, /const\s+QUICK_ENTRY\s*=\s*Object\.freeze\(\{/, '应声明冻结的 QUICK_ENTRY 对象');
  assert.ok(homeJs.includes('icon: quickGoals[0].icon'), '图标取自 quickGoals[0].icon');
  assert.ok(homeJs.includes(`title: '${ENTRY_TITLE}'`), '总标题文案准确');
  assert.ok(homeJs.includes(`description: '${ENTRY_DESC}'`), '总说明文案准确');
  assert.equal(quickGoals[0].icon, ENTRY_ICON, '复用现有 quick-play.png，不新增素材');
  assert.ok(fs.existsSync(path.join(ROOT, ENTRY_ICON.slice(1))), '图标素材存在');
  assert.ok(homeJs.includes('quickEntry: QUICK_ENTRY'), 'data.quickEntry 直接引用 QUICK_ENTRY');

  const dataBlock = homeJs.match(/data\s*:\s*\{([\s\S]*?)\n\s*\},/);
  assert.ok(dataBlock, '应可定位 data 定义块');
  assert.ok(!/\bquickGoals\b/.test(dataBlock[1]), 'data 不再放入整个 quickGoals 列表');
  assert.ok(!/selectedGoalKey/.test(dataBlock[1]), 'data 不再声明 selectedGoalKey');

  for (const token of ['QUICK_GOAL_CONFIRM_MS', '_quickGoalPending', '_quickGoalNavTimer', '_cancelQuickGoalNavigation', 'goGoal', 'selectedGoalKey', 'setTimeout', 'setInterval']) {
    assert.ok(!homeJs.includes(token), `home.js 不应再出现 ${token}`);
  }
});

test('统一入口整块高亮，标题/说明层级与对比度达标，旧样式已移除', () => {
  const entryRule = cssRule(homeWxss, '.quick-entry');
  assert.match(entryRule, /position:\s*absolute/, '入口绝对定位于安全区');
  assert.match(entryRule, /left:\s*34rpx;[^}]*right:\s*34rpx;[^}]*top:\s*517rpx/, '保持 left34/right34/top517 安全区');
  assert.match(entryRule, /height:\s*108rpx/, '保持约108rpx高度');
  assert.match(entryRule, /box-sizing:\s*border-box/, '使用 border-box');
  assert.match(entryRule, /display:\s*flex/, '横向 flex 布局');
  assert.match(entryRule, /align-items:\s*center/, '内部垂直居中');
  assert.match(entryRule, /border-radius:\s*24rpx/, '圆角约24rpx');
  assert.match(entryRule, /border:\s*1rpx solid rgba\(255,\s*232,\s*184,\s*\.62\)/, '半透明玻璃暖金描边');
  assert.match(entryRule, /box-shadow:\s*inset\s+0\s+1rpx\s+0\s+rgba\(255,\s*246,\s*220,\s*\.30\),\s*0\s+10rpx\s+22rpx\s+rgba\(4,\s*26,\s*18,\s*\.22\)/, '克制内高光与外投影服务玻璃质感');
  assert.match(entryRule, /-webkit-backdrop-filter:\s*blur\(18rpx\)\s+saturate\(1\.08\)/, '提供 -webkit-backdrop-filter 兼容毛玻璃');
  assert.match(entryRule, /(?:^|;)\s*backdrop-filter:\s*blur\(18rpx\)\s+saturate\(1\.08\)/, '标准 backdrop-filter 毛玻璃声明');
  assert.ok(!/\bopacity\s*:/.test(entryRule), '入口主规则不得使用整元素 opacity，仅靠 rgba 半透明');
  assert.equal((entryRule.match(/(?:^|;)\s*background\s*:/g) || []).length, 1, '整块只有一层完整玻璃背景');
  const gradient = entryRule.match(/background:\s*linear-gradient\([^;]*\)/);
  assert.ok(gradient, '使用暖绿玻璃渐变作为单一背景');
  assert.ok(!/#[0-9A-Fa-f]{3,8}/.test(gradient[0]), '渐变内不得残留不透明 hex 色标');
  const stops = [...gradient[0].matchAll(/rgba\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*[\d.]+\s*\)/g)]
    .map(match => parseRgba(match[0]));
  assert.ok(stops.length >= 3, '玻璃渐变应包含至少 3 个 rgba 色标');
  for (const stop of stops) {
    const alpha = stop[3];
    assert.ok(alpha > 0 && alpha < 1, `玻璃背景色标必须真正半透明（alpha=${alpha}）`);
    assert.ok(alpha >= 0.68 && alpha <= 0.82, `玻璃背景 alpha 应在约 0.68–0.82（实际 ${alpha}）`);
  }
  assert.ok(!/#2B5D48|#1F4838|#163A2D/i.test(entryRule), '旧不透明深绿背景色已从入口主规则移除');
  assert.ok(!homeWxss.includes('linear-gradient(145deg, #2B5D48'), '旧不透明深绿渐变已移除');
  const underlays = [[18, 44, 30], [30, 70, 50], [50, 85, 62]];
  const glassBackgrounds = [];
  for (const stop of stops) {
    for (const underlay of underlays) glassBackgrounds.push(blend(stop, underlay));
  }

  const iconWrapRule = cssRule(homeWxss, '.quick-entry-icon-wrap');
  assert.match(iconWrapRule, /position:\s*relative/, '图标占位盒保持 relative 以承载绝对定位原图');
  assert.match(iconWrapRule, /flex:\s*none/, '占位盒不参与压缩');
  assert.match(iconWrapRule, /width:\s*72rpx;[^}]*height:\s*72rpx/, '占位盒保持约72rpx×72rpx 布局占位');
  const wrapBg = iconWrapRule.match(/background:\s*([^;]+);/);
  assert.ok(wrapBg, '占位盒应显式声明背景');
  assert.equal(wrapBg[1].trim(), 'transparent', '占位盒背景必须完全透明，不再绘制深底');
  assert.match(iconWrapRule, /border:\s*0\s*;/, '占位盒无边框，不再有金边');
  assert.match(iconWrapRule, /border-radius:\s*0\s*;/, '占位盒不再绘制圆形');
  assert.match(iconWrapRule, /box-shadow:\s*none\s*;/, '占位盒无内暗影/外发光/投影');
  assert.match(iconWrapRule, /overflow:\s*visible\s*;/, '占位盒不裁切放大的原图透明画布');
  assert.ok(!/gradient\(/i.test(iconWrapRule), '占位盒不含任何渐变装饰');
  assert.ok(!/radial-gradient/i.test(homeWxss), '不再使用径向渐变绘制徽章');
  assert.ok(!/#133F31|#0E3328|#0B281E/i.test(homeWxss), '旧深色径向背景色已从 home.wxss 移除');
  assert.ok(!/border:\s*2rpx\s+solid\s+#F3D59A/i.test(homeWxss), '旧 2rpx 暖金边框已移除');
  assert.ok(!/rgba\(255,\s*231,\s*176,\s*\.26\)/.test(homeWxss), '旧半透明浅暖金底已移除');
  assert.ok(!/rgba\(255,\s*238,\s*200,\s*\.5\)/.test(homeWxss), '旧 1rpx 浅边已移除');
  assert.ok(!/rgba\(243,\s*213,\s*154/.test(homeWxss), '旧金环光晕 rgba 已移除');
  assert.ok(!/inset\s+0\s+2rpx\s+5rpx\s+rgba\(0,\s*0,\s*0,\s*\.28\)/.test(homeWxss), '旧内暗影已移除');
  assert.ok(!/0\s+2rpx\s+6rpx\s+rgba\(0,\s*0,\s*0,\s*\.22\)/.test(homeWxss), '旧外投影已移除');

  const iconRule = cssRule(homeWxss, '.quick-entry-icon');
  const iconSize = iconRule.match(/width:\s*(\d+(?:\.\d+)?)rpx;[^}]*height:\s*(\d+(?:\.\d+)?)rpx/);
  assert.ok(iconSize, '图标应声明宽高');
  const iconW = Number(iconSize[1]);
  const iconH = Number(iconSize[2]);
  assert.ok(Math.abs(iconW - 144) <= 1, `图标宽应约144rpx（实际 ${iconW}）`);
  assert.ok(Math.abs(iconH - 93) <= 1, `图标高应约93rpx（实际 ${iconH}）`);
  assert.ok(
    Math.abs(iconW / iconH - 76 / 49) < 0.02,
    '图标严格等比 76:49，不裁剪不拉伸'
  );
  assert.match(iconRule, /position:\s*absolute/, '原图绝对定位于占位盒内，不改变按钮布局');
  const iconLeft = iconRule.match(/left:\s*(-?\d+(?:\.\d+)?)rpx/);
  const iconTop = iconRule.match(/top:\s*(-?\d+(?:\.\d+)?)rpx/);
  assert.ok(iconLeft && Number(iconLeft[1]) < 0, 'left 为负偏移，用于对齐原图自带圆环');
  assert.ok(iconTop && Number(iconTop[1]) < 0, 'top 为负偏移，用于对齐原图自带圆环');
  assert.match(iconRule, /display:\s*block/, '原图块级显示');
  assert.ok(!/transform\s*:\s*scale/.test(iconRule), '不使用 transform scale 放大，避免布局与清晰度风险');
  assert.ok(!/filter\s*:/.test(iconRule), '原图不添加滤镜/反色');

  const png = pngAlphaBbox(path.join(ROOT, ENTRY_ICON.slice(1)));
  assert.equal(png.width, 76, '源图画布宽76px');
  assert.equal(png.height, 49, '源图画布高49px');
  const pxToRpxX = iconW / png.width;
  const pxToRpxY = iconH / png.height;
  const renderedRingW = (png.bbox.maxX - png.bbox.minX + 1) * pxToRpxX;
  const renderedRingH = (png.bbox.maxY - png.bbox.minY + 1) * pxToRpxY;
  assert.ok(
    Math.abs(renderedRingW - 72) <= 1.5,
    `原图自带圆环渲染外径应≈72rpx（实际 ${renderedRingW.toFixed(2)}）`
  );
  assert.ok(
    Math.abs(renderedRingH - 72) <= 1.5,
    `原图自带圆环纵向渲染外径应≈72rpx（实际 ${renderedRingH.toFixed(2)}）`
  );
  const ringOffsetX = Number(iconLeft[1]) + png.bbox.minX * pxToRpxX;
  const ringOffsetY = Number(iconTop[1]) + png.bbox.minY * pxToRpxY;
  assert.ok(
    Math.abs(ringOffsetX) <= 2,
    `圆环左缘应与72rpx占位盒左缘重合（偏差 ${ringOffsetX.toFixed(2)}rpx）`
  );
  assert.ok(
    Math.abs(ringOffsetY) <= 2,
    `圆环上缘应与72rpx占位盒上缘重合（偏差 ${ringOffsetY.toFixed(2)}rpx）`
  );

  const iconRgb = [248, 248, 240];
  let minIconContrast = Infinity;
  for (const bg of glassBackgrounds) {
    const ratio = contrast(iconRgb, bg);
    minIconContrast = Math.min(minIconContrast, ratio);
    assert.ok(
      ratio >= 4.5,
      `玻璃合成背景下浅色线稿对比度应≥4.5:1（实际 ${ratio.toFixed(2)}）`
    );
  }
  assert.ok(
    minIconContrast >= 4.5,
    `浅色线稿对全部玻璃合成背景的最低对比度应≥4.5:1（实际 ${minIconContrast.toFixed(2)}）`
  );

  const copyRule = cssRule(homeWxss, '.quick-entry-copy');
  assert.match(copyRule, /display:\s*flex;[^}]*flex-direction:\s*column;[^}]*flex:\s*1;[^}]*min-width:\s*0/, '文案列自适应且允许换行');

  const titleRule = cssRule(homeWxss, '.quick-entry-title');
  assert.match(titleRule, /font-family:\s*"Noto Serif SC"/, '标题使用项目衬线');
  assert.match(titleRule, /font-size:\s*31rpx/, '标题约31rpx');
  assert.match(titleRule, /line-height:\s*42rpx/, '标题行高约42rpx');
  assert.match(titleRule, /font-weight:\s*600/, '标题字重约600');
  assert.match(titleRule, /letter-spacing:\s*1rpx/, '标题字距约1rpx');
  assert.match(titleRule, /color:\s*#FFFBF0/, '标题近白暖色');

  const descRule = cssRule(homeWxss, '.quick-entry-desc');
  assert.match(descRule, /font-family:\s*"Noto Sans SC"/, '说明使用无衬线');
  const descSizeMatch = descRule.match(/font-size:\s*(23|24)rpx/);
  assert.ok(descSizeMatch, '说明字号约23–24rpx');
  const descSize = Number(descSizeMatch[1]);
  assert.ok(descSize < 31, '标题与说明保持清晰字号层级');
  assert.match(descRule, /line-height:\s*32rpx/, '说明行高约32rpx');
  const descColorMatch = descRule.match(/color:\s*rgba\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*[\d.]+\s*\)/);
  assert.ok(descColorMatch, '说明使用暖白高对比颜色');
  const descRgba = parseRgba(descColorMatch[0]);
  assert.ok(descRgba[3] >= 0.88, '说明文字不透明度足够高');
  const titleRgb = hexToRgb('#FFFBF0');
  const arrowRgb = hexToRgb('#FFE4AD');
  let minTitleContrast = Infinity;
  let minDescContrast = Infinity;
  let minArrowContrast = Infinity;
  for (const bg of glassBackgrounds) {
    const titleRatio = contrast(titleRgb, bg);
    const descRatio = contrast(blend(descRgba, bg), bg);
    const arrowRatio = contrast(arrowRgb, bg);
    minTitleContrast = Math.min(minTitleContrast, titleRatio);
    minDescContrast = Math.min(minDescContrast, descRatio);
    minArrowContrast = Math.min(minArrowContrast, arrowRatio);
    assert.ok(titleRatio >= 4.5, `标题与玻璃合成背景对比度≥4.5（实际 ${titleRatio.toFixed(2)}）`);
    assert.ok(descRatio >= 4.5, `说明合色与玻璃合成背景对比度≥4.5（实际 ${descRatio.toFixed(2)}）`);
    assert.ok(arrowRatio >= 4.5, `箭头与玻璃合成背景对比度≥4.5（实际 ${arrowRatio.toFixed(2)}）`);
  }
  assert.ok(minTitleContrast >= 4.5, `标题最低对比度≥4.5（实际 ${minTitleContrast.toFixed(2)}）`);
  assert.ok(minDescContrast >= 4.5, `说明最低对比度≥4.5（实际 ${minDescContrast.toFixed(2)}）`);
  assert.ok(minArrowContrast >= 4.5, `箭头最低对比度≥4.5（实际 ${minArrowContrast.toFixed(2)}）`);

  const arrowRule = cssRule(homeWxss, '.quick-entry-arrow');
  assert.match(arrowRule, /font-size:\s*36rpx/, '箭头约36rpx');
  assert.match(arrowRule, /color:\s*#FFE4AD/, '箭头提亮暖金色');
  assert.ok(!/#F8D9A0/i.test(arrowRule), '旧箭头暖金色已替换');

  const hoverRule = cssRule(homeWxss, '.quick-entry-hover');
  assert.match(hoverRule, /opacity:\s*\.92/, '按下仅轻微透明反馈');
  assert.match(hoverRule, /transform:\s*scale\(\.985\)/, '按下仅轻微缩放反馈');
  assert.ok(!/background|box-shadow|border/.test(hoverRule), '按下态不产生任何局部高亮');
  const hoverSelectors = cssSelectors(homeWxss).filter(selector => selector.includes('quick-entry-hover'));
  assert.deepEqual(hoverSelectors, ['.quick-entry-hover'], '按下态只作用于整块单一按钮');

  assert.ok(!homeWxss.includes('.quick-row'), '旧 .quick-row 样式已删除');
  assert.ok(!homeWxss.includes('.quick-item'), '旧 .quick-item 样式已删除');
  assert.ok(!homeWxss.includes('.is-selected'), '旧单项选中样式已删除');
  assert.ok(!/\.quick-label(?![-\w])/.test(homeWxss) && !/\.quick-en(?![\w-])/.test(homeWxss) && !/\.quick-icon(?![-\w])/.test(homeWxss), '旧三项局部样式已删除');
  assert.ok(!homeWxss.includes('!important'), '按下反馈无需 !important 覆盖');
});

test('初始化仅暴露统一入口，点击整体同步进入问卷且不预设目标', () => {
  const fixture = require('./page-fixture');
  const preferences = { goal: '恢复专注', duration: '10 分钟', theme: 'warm' };
  const { app, routes, storage, load } = fixture({ preferences: { ...preferences } });
  storage[persistence.KEYS.preferences] = { sentinel: true };
  const page = load('home');

  assert.deepEqual(page.data.quickEntry, {
    icon: ENTRY_ICON,
    title: ENTRY_TITLE,
    description: ENTRY_DESC
  }, 'data.quickEntry 与总文案完全一致');
  assert.ok(!('quickGoals' in page.data), 'data 不再暴露 quickGoals 列表');
  assert.ok(!('selectedGoalKey' in page.data), 'data 不再暴露 selectedGoalKey');
  assert.deepEqual(Object.keys(page.data).filter(key => /select/i.test(key)), [], 'data 无任何选择态字段');
  assert.deepEqual(app.globalData.preferences, preferences, '初始化不改写 preferences');

  routes.length = 0;
  page.goSurvey();
  assert.equal(app.globalData.surveyPreset, null, '通用入口清空一次性预选');
  assert.deepEqual(routes, [SURVEY_ROUTE], '整块点击同步跳转问卷入口一次');
  assert.deepEqual(app.globalData.preferences, preferences, '无旧字段时保留 preferences 原样');
  assert.deepEqual(storage[persistence.KEYS.preferences], { sentinel: true }, '无 quickGoalKey 时不重写存储');
  page.onUnload();
});

test('goSurvey 迁移清理历史 quickGoalKey，保留其它偏好且同步跳转', () => {
  const fixture = require('./page-fixture');
  const legacyPreferences = { goal: '恢复专注', quickGoalKey: 'focus', duration: '10 分钟', theme: 'warm' };
  const { app, routes, storage, load } = fixture({ preferences: { ...legacyPreferences } });
  persistence.savePreferences({ ...legacyPreferences });
  assert.deepEqual(storage[persistence.KEYS.preferences], legacyPreferences, '前置：旧版已落盘 quickGoalKey');

  const page = load('home');
  routes.length = 0;
  page.goSurvey();

  assert.deepEqual(app.globalData.preferences, {
    goal: '恢复专注', duration: '10 分钟', theme: 'warm'
  }, '内存 preferences 删除 quickGoalKey 并保留其余字段');
  assert.deepEqual(storage[persistence.KEYS.preferences], {
    goal: '恢复专注', duration: '10 分钟', theme: 'warm'
  }, '落盘同步清理 quickGoalKey 并保留其余字段');
  assert.equal(Object.prototype.hasOwnProperty.call(storage[persistence.KEYS.preferences], 'quickGoalKey'), false, 'storage 不再含 quickGoalKey');
  assert.equal(app.globalData.surveyPreset, null, '不写入任何目标预选');
  assert.deepEqual(routes, [SURVEY_ROUTE], '迁移清理后同步跳转问卷入口');
  page.onUnload();
});

test('历史 quickGoalKey 迁移存储抛错不阻断内存清理与跳转', () => {
  const fixture = require('./page-fixture');
  const legacyPreferences = { goal: '准备入睡', quickGoalKey: 'sleep', duration: '20 分钟' };
  const { app, routes, load } = fixture({ preferences: { ...legacyPreferences } });
  const page = load('home');
  const originalSetStorageSync = global.wx.setStorageSync;
  global.wx.setStorageSync = () => { throw new Error('QUOTA_EXCEEDED'); };
  try {
    routes.length = 0;
    assert.doesNotThrow(() => page.goSurvey());
    assert.deepEqual(app.globalData.preferences, { goal: '准备入睡', duration: '20 分钟' }, '存储失败仍清理内存中的旧字段');
    assert.equal(app.globalData.surveyPreset, null, '存储失败仍清空预选');
    assert.deepEqual(routes, [SURVEY_ROUTE], '存储失败仍正常跳转');
  } finally {
    global.wx.setStorageSync = originalSetStorageSync;
    page.onUnload();
  }
});

test('onShow / onHide / onUnload 保持原有行为且不再恢复任何选中态', () => {
  const fixture = require('./page-fixture');
  const { app, load } = fixture({ preferences: { goal: '恢复专注', quickGoalKey: 'focus' } });
  const page = load('home');
  let tabState = null;
  page.getTabBar = () => ({ setData(next) { tabState = next; } });
  let pauseCalls = 0;
  let destroyCalls = 0;
  page.preview = { pause() { pauseCalls += 1; }, destroy() { destroyCalls += 1; } };

  page.onShow();
  assert.deepEqual(tabState, { selected: 0, hidden: false }, 'onShow 保持 tabBar selected/hidden 更新');
  assert.ok(['早上好', '下午好', '晚上好'].includes(page.data.greeting), 'onShow 保持问候语更新');
  assert.ok(!('selectedGoalKey' in page.data), 'onShow 不恢复任何选中态');
  assert.equal(page.data.quickEntry.title, ENTRY_TITLE, '入口总标题保持固定');

  page.onHide();
  assert.equal(pauseCalls, 1, 'onHide 仅暂停试听');
  page.onUnload();
  assert.equal(destroyCalls, 1, 'onUnload 仅销毁试听');
});
