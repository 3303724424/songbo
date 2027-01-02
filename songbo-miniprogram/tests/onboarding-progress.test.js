const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '..');
const read = rel => fs.readFileSync(path.join(root, rel), 'utf8');
const wxml = rel => read(rel);
const STATES = ['设备准备', '五音匹配', '方案确认'];

function progressOf(file, marker) {
  const text = wxml(file);
  const start = text.indexOf(marker);
  assert.ok(start >= 0, `${file} marker ${marker}`);
  const rest = text.slice(start);
  const segments = [...rest.matchAll(/<view class="onboarding-segment([^"]*)"><\/view>/g)].slice(0, 3).map(m => m[1].trim() === 'is-current' ? 'current' : m[1].trim() === 'is-done' ? 'done' : 'upcoming');
  const labels = [...rest.matchAll(/<text class="onboarding-label([^"]*)">([^<]+)<\/text>/g)].slice(0, 3).map(m => ({ label: m[2], state: m[1].trim() === 'is-current' ? 'current' : m[1].trim() === 'is-done' ? 'done' : 'upcoming' }));
  assert.deepEqual(labels.map(x => x.label), STATES, `${file} stage names use canonical order`);
  assert.deepEqual(segments.map((_, i) => labels[i].state), segments, `${file} labels match bar states`);
  return { segments, labels, raw: rest.slice(0, rest.indexOf('</view>\n', rest.indexOf('onboarding-labels'))) };
}

test('方案A：设备准备是第1/3步，五音匹配是第2/3步，方案确认是第3/3步', () => {
  const device = progressOf('pages/devices/devices.wxml', 'class="onboarding-steps device-steps"');
  const survey = progressOf('pages/survey/survey.wxml', 'class="survey-progress onboarding-steps"');
  const plan = progressOf('pages/plan/plan.wxml', 'class="onboarding-steps plan-steps"');
  assert.deepEqual(device.segments, ['current', 'upcoming', 'upcoming']);
  assert.deepEqual(survey.segments, ['done', 'current', 'upcoming']);
  assert.deepEqual(plan.segments, ['done', 'done', 'current']);
  for (const [file, raw, num, name] of [
    ['pages/devices/devices.wxml', device.raw, 1, '设备准备'],
    ['pages/survey/survey.wxml', survey.raw, 2, '五音匹配'],
    ['pages/plan/plan.wxml', plan.raw, 3, '方案确认']
  ]) {
    const text = wxml(file);
    assert.match(text, new RegExp(`定制流程进度：第 ${num} 步，共 3 步，${name}`), `${file} accessible stage label`);
  }
});

test('设备状态切换不清空三段阶段；旧三段/面板内步骤样式已收敛为共享组件', () => {
  const devices = read('pages/devices/devices.wxml');
  assert.equal((devices.match(/class="onboarding-steps device-steps"/g) || []).length, 1);
  assert.ok(devices.indexOf('device-steps') < devices.indexOf('device-card'));
  assert.doesNotMatch(devices, /device-step\b/);
  const shared = read('styles/prototype.wxss');
  for (const rule of ['.onboarding-steps', '.onboarding-track', '.onboarding-segment', '.onboarding-segment.is-done', '.onboarding-segment.is-current', '.onboarding-label.is-current']) {
    assert.ok(shared.includes(rule), `shared component ${rule}`);
  }
});

test('问卷所有题型共用第2阶段并保留原有Q1/8题号，不再绘制8根累计题进度条', () => {
  const surveyWxml = read('pages/survey/survey.wxml');
  const surveyJs = read('pages/survey/survey.js');
  assert.equal((surveyWxml.match(/class="survey-progress onboarding-steps"/g) || []).length, 1);
  assert.doesNotMatch(surveyWxml, /survey-progress__bar|wx:if="\{\{showProgress\}\}"/);
  assert.doesNotMatch(surveyJs, /\bprogress:\s*\[\]|showProgress|activeCount/);
  assert.match(surveyJs, /counter: question \? `\$\{question\.id\} \/ \$\{TOTAL_QUESTIONS\}` : ''/);
  assert.match(surveyWxml, /class="survey-panel"/);
  assert.doesNotMatch(surveyWxml, /survey-panel--direction/);
  // Survey stage is outside kind-specific blocks, so Q1-Q8/duration/complete all show stage 2.
  assert.ok(surveyWxml.indexOf('survey-progress onboarding-steps') < surveyWxml.indexOf("kind==='direction'"));
  assert.ok(surveyWxml.lastIndexOf("kind==='complete'") > surveyWxml.indexOf('survey-progress onboarding-steps'));
});

test('方案页在面板顶部显示第3阶段，完成态视觉与弹性布局保留', () => {
  const plan = read('pages/plan/plan.wxml');
  assert.ok(plan.indexOf('onboarding-steps plan-steps') > plan.indexOf('proto-panel plan-panel'));
  assert.ok(plan.indexOf('onboarding-steps plan-steps') < plan.indexOf('plan-guide-head'));
  const css = read('pages/plan/plan.wxss');
  assert.match(css, /\.plan-steps\s*\{[^}]*margin:/);
  assert.match(css, /\.plan-panel\s*\{[^}]*padding:\s*32rpx/);
});
