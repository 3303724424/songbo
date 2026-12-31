const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.join(__dirname, '..');
const read = rel => fs.readFileSync(path.join(ROOT, rel), 'utf8');
const homeWxml = read('pages/home/home.wxml');
const homeWxss = read('pages/home/home.wxss');
const homeJs = read('pages/home/home.js');
const { quickGoals } = require('../utils/prototype-data');

const QUICK_GOALS = [
  { key: 'relax', label: '放松减压', en: 'RELAX', goal: '放松安定' },
  { key: 'focus', label: '恢复专注', en: 'FOCUS', goal: '恢复专注' },
  { key: 'sleep', label: '舒缓助眠', en: 'SLEEP', goal: '准备入睡' }
];

function cssRule(css, selector) {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const match = css.match(new RegExp(`${escaped}\\s*\\{([^}]*)\\}`));
  assert.ok(match, `应存在样式规则 ${selector}`);
  return match[1];
}

test('首页三个快捷目标共用一个连续圆角外框容器，不再使用逐项独立底图', () => {
  assert.equal((homeWxml.match(/class="quick-row"/g) || []).length, 1, '只应有一个 quick-row 外框容器');
  assert.equal((homeWxml.match(/class="quick-item"/g) || []).length, 1, '快捷项由同一 wx:for 模板渲染三项');
  assert.ok(homeWxml.includes('wx:for="{{quickGoals}}"'), '外框内仍遍历三个快捷目标');
  assert.ok(!homeWxml.includes('quick-bg'), 'WXML 中不应再保留逐项底图 quick-bg');
  assert.ok(!homeWxml.includes('item.glass'), 'WXML 中不应再引用逐项磨砂底图');

  assert.ok(!/\.quick-bg\b/.test(homeWxss), 'WXSS 中不应再保留旧逐项底图规则');

  const rowRule = cssRule(homeWxss, '.quick-row');
  assert.match(rowRule, /border-radius:\s*24rpx/, '外框为统一圆角容器');
  assert.match(rowRule, /background:\s*linear-gradient\(/, '外框使用单一暖玻璃背景');
  assert.match(rowRule, /border:\s*1rpx solid rgba\(255,\s*245,\s*220,\s*\.22\)/, '外框保留细边');
  assert.match(rowRule, /backdrop-filter:\s*blur\(12rpx\)/, '外框保留磨砂玻璃质感');
  assert.match(rowRule, /overflow:\s*hidden/, '外框裁切内部项，避免逐项圆角外露');
  assert.match(rowRule, /left:\s*34rpx;[^}]*right:\s*34rpx;[^}]*top:\s*517rpx/, '保持顶部绝对定位安全区');

  const itemRule = cssRule(homeWxss, '.quick-item');
  assert.match(itemRule, /(?:^|;)\s*background\s*:\s*transparent\s*(?:;|$)/, '单项背景透明');
  assert.match(itemRule, /(?:^|;)\s*border-radius\s*:\s*(?:0|0rpx)\s*(?:;|$)/, '单项不再有独立圆角边缘');
  const itemShadows = [...itemRule.matchAll(/(?:^|;)\s*box-shadow\s*:\s*([^;]*)/g)].map(match => match[1].trim());
  assert.ok(itemShadows.every(value => /^(?:none|0(?:rpx)?)$/i.test(value)), '单项不再有独立投影边框（仅允许 none）');
  assert.match(homeWxss, /\.quick-item\s*\+\s*\.quick-item\s*\{[^}]*border-left:\s*1rpx solid/, '仅保留极轻内部分隔线');
  assert.match(homeWxss, /\.quick-item\s*\{[^}]*height:\s*108rpx/, '每项热区铺满外框高度');
  assert.match(homeWxss, /\.quick-item\s*\{[^}]*flex:\s*1;[^}]*min-width:\s*0/, '三项等分且不产生水平溢出');
});

test('三项快捷目标的顺序、图标、中文/英文标签与数据键保持不变', () => {
  assert.deepEqual(
    quickGoals.map(item => ({
      key: item.key,
      label: item.label,
      en: item.en,
      goal: item.goal
    })),
    QUICK_GOALS
  );
  for (const item of quickGoals) {
    assert.ok(fs.existsSync(path.join(ROOT, item.icon.slice(1))), `缺少快捷图标 ${item.icon}`);
  }
  assert.ok(homeWxml.includes('src="{{item.icon}}"'), '保留每项原始图标');
  assert.ok(homeWxml.includes('class="quick-label">{{item.label}}'), '保留中文标签');
  assert.ok(homeWxml.includes('class="quick-en">{{item.en}}'), '保留英文标签');
  assert.ok(homeWxml.includes('data-key="{{item.key}}"'), '保留每项 key 数据键');
  assert.ok(homeWxml.includes('data-goal="{{item.goal}}"'), '保留每项 goal 数据键');
  assert.ok(homeWxml.includes('bindtap="goGoal"'), '每项仍绑定 goGoal');
  assert.ok(homeWxml.includes('aria-role="button"') && homeWxml.includes('aria-label="{{item.label}}"'), '保留可访问语义');
});

test('点击三项分别写入对应 goal / surveyPreset.goalKey 并跳转问卷入口', () => {
  const fixture = require('./page-fixture');
  const { app, routes, load } = fixture({});
  const page = load('home');
  for (const item of QUICK_GOALS) {
    routes.length = 0;
    page.goGoal({ currentTarget: { dataset: { key: item.key, goal: item.goal } } });
    assert.equal(app.globalData.preferences.goal, item.goal, `${item.key} 应写入对应 goal`);
    assert.deepEqual(app.globalData.surveyPreset, { goalKey: item.key, goal: item.goal }, `${item.key} 应写入一次性预选`);
    assert.deepEqual(routes, ['/pages/devices/devices?flow=survey'], `${item.key} 应跳转问卷入口`);
  }
  assert.ok(homeJs.includes('app.globalData.surveyPreset = { goalKey: key, goal }'), 'home.js 应写入每项 key 对应的 surveyPreset.goalKey');
  assert.ok(homeJs.includes("wx.navigateTo({ url: '/pages/devices/devices?flow=survey' })"), 'home.js 应跳转问卷入口');
  page.onUnload();
});
