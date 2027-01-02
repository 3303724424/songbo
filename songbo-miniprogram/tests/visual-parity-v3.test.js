const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '..');
const read = rel => fs.readFileSync(path.join(root, rel), 'utf8');

test('复测页按批注强化反馈标题与主按钮，并用弹性列消除大屏底部死白', () => {
  const css = read('pages/review/review.wxss');
  assert.match(css, /\.review-page\s*\{[^}]*display:\s*flex;[^}]*flex-direction:\s*column/s);
  assert.match(css, /\.review-panel\s*\{[^}]*flex:\s*1;[^}]*display:\s*flex;[^}]*flex-direction:\s*column/s);
  assert.match(css, /\.review-feedback-title\s*\{[^}]*font-size:\s*42rpx;[^}]*font-weight:\s*700/s);
  assert.match(css, /\.review-feedback\s*\{[^}]*font-size:\s*24rpx;[^}]*font-weight:\s*600/s);
  assert.match(css, /\.review-actions\s*\{[^}]*display:\s*flex;[^}]*flex-direction:\s*column;[^}]*gap:\s*24rpx;[^}]*width:\s*600rpx;[^}]*margin:\s*auto auto 0;/s);
  assert.match(css, /\.review-primary\s*\{[^}]*flex:\s*none;[^}]*width:\s*100%;[^}]*height:\s*104rpx;[^}]*font-size:\s*32rpx;[^}]*font-weight:\s*600;/s);
  assert.doesNotMatch(css, /\.review-primary\s*\{[^}]*margin-top:\s*auto/s, '旧的大按钮/独立自动外边距基线不应继续锁死');
});

test('问卷每个题型都消费 viewportFit 的 fitScale/typeScale，而非仅完成页响应式', () => {
  const css = read('pages/survey/survey.wxss');
  for (const selector of ['.survey-direction', '.survey-action--bottom', '.survey-choice--scale', '.survey-choice--discomfort', '.survey-sound-row', '.survey-duration-options', '.survey-action--confirm']) {
    const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const re = new RegExp(escaped + '[^}]*var\\(--(fit-scale|type-scale)', 's');
    assert.match(css, re, selector + ' should scale responsively');
  }
});

test('方案页三个指标恢复原型语义：叶片使用原稿线稿而非替代字符', () => {
  const wxml = read('pages/plan/plan.wxml');
  const css = read('pages/plan/plan.wxss');
  const svg = read('assets/prototype/icons/plan-leaf-guide.svg');
  assert.doesNotMatch(wxml, /❧/);
  assert.match(wxml, /plan-leaf-guide\.svg/);
  assert.match(wxml, /metric-pause/);
  assert.match(wxml, /metric-wave/);
  assert.match(css, /\.metric-leaf-icon\s*\{[^}]*width:\s*34rpx;[^}]*height:\s*34rpx/s);
  assert.match(svg, /M8 38C9 22 18 10 38 8c2 20-9 30-25 28/);
  assert.match(svg, /stroke="#F7E8C8"/);
});

test('首页搜索入口使用柔和圆形玻璃与矢量笔画，不再引用带方形底的旧切图', () => {
  const wxml = read('pages/home/home.wxml');
  const css = read('pages/home/home.wxss');
  assert.match(wxml, /home-search-surface/);
  assert.match(wxml, /home-search-ring/);
  assert.match(wxml, /home-search-handle/);
  assert.doesNotMatch(wxml, /original\/home-search\.png/);
  assert.match(css, /\.home-search-btn\s*\{[^}]*width:\s*84rpx;[^}]*height:\s*78rpx/s);
  assert.match(css, /\.home-search-surface\s*\{[^}]*border-radius:\s*50%;[^}]*backdrop-filter:\s*blur/s);
  assert.match(css, /\.home-search-ring\s*\{[^}]*border-radius:\s*50%/s);
});
