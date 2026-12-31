const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '..');
const survey = require('../utils/prototype-survey');
const previewFactory = require('../utils/prototype-preview');
const surveyWxml = fs.readFileSync(path.join(root, 'pages/survey/survey.wxml'), 'utf8');

// ── 配置：出处为最新原型 26:468～478、26:507～510、26:514。────────────────────
assert.equal(survey.QUESTIONS.length, 8);
assert.deepEqual(Array.from(survey.QUESTIONS, q => q.id), ['Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'Q6', 'Q7', 'Q8']);
assert.deepEqual(survey.DIRECTIONS.map(d => d.id + ':' + d.code), ['explore:A', 'meditate:B', 'focus:C', 'relax:D', 'recharge:E', 'sleep:F']);
assert.deepEqual(Array.from(survey.SCALE_OPTIONS, o => o.label), ['完全不符合', '不太符合', '一般', '比较符合', '非常符合']);
assert.deepEqual(survey.QUESTIONS[6].options.map(o => o.id), ['excess', 'balanced', 'low']);
assert.deepEqual(survey.QUESTIONS[7].options.map(o => o.id), ['low', 'clear', 'nature']);
assert.equal(survey.COPY.direction.title, '此刻最希望获得什么？');
assert.equal(survey.COPY.direction.hintTitle, '接下来，请按最近的真实感受选择。');
assert.equal(survey.COPY.direction.hintSub, '没有标准答案，选最接近你的那一项即可。');
assert.equal(survey.COPY.direction.welcome, '在声音中，遇见更好的自己');
assert.equal(survey.COPY.hero.direction.heading, '先为此刻，选一个方向。');
assert.equal(survey.COPY.hero.direction.lead, '共 8 题，约 35–45 秒，选好后自动跳转。');
assert.equal(survey.COPY.hero.direction.presetLead, '已带入首页选择，可修改后继续。');
assert.equal(survey.COPY.hero.feeling.heading, '感受此刻的自己。');
assert.equal(survey.COPY.hero.sound.heading, '选择你喜欢的声音。');
assert.equal(survey.COPY.hero.duration.heading, '这次有多长时间？');
assert.equal(survey.COPY.hero.duration.lead, '选择本次聆听时长；连接手环后会在开场引导期间同步采集基线。');
assert.equal(survey.COPY.hero.complete.heading, '你的五音方案已生成');
assert.equal(survey.COPY.hero.complete.lead, '根据本次 8 道题的回答，为你生成了颂钵方案。');
assert.equal(survey.COPY.duration.lunchNote,
  '午休小憩时长为 40 分钟；连接手环后会在开场引导期间采集基线。');
assert.equal(survey.COPY.duration.summaryLast, '上次选择  ·  10 分钟快速放松');
assert.equal(survey.COPY.duration.summaryLunch, '本次选择  ·  午休小憩，聆听 40 分钟');
assert.equal(survey.COPY.custom.note, '设置本次聆听时长。');
assert.equal(survey.COPY.complete.cardTitle, '个性化定制颂钵');
const defaultFeedback = survey.completionFeedback();
assert.equal(survey.MATCH_RESULT_BASE, '你偏爱温润、安稳的听感，适合从宫音开始。');
assert.equal(survey.MATCH_RESULT_LONG, '你偏爱温润、安稳的听感，适合从宫音开始。温润的宫音像一圈轻柔的声波，缓慢铺开，陪你放下纷扰，在一呼一吸间找回安定与松弛。');
assert.ok(defaultFeedback.length > survey.MATCH_RESULT_BASE.length, '完成页默认反馈应显著长于原短句');
assert.ok(defaultFeedback.includes('宫音') && defaultFeedback.includes('一呼一吸'), '默认反馈需包含宫音与呼吸延展');
assert.ok(defaultFeedback.startsWith('你偏爱温润、安稳的听感，适合从宫音开始。'));
assert.equal(survey.COPY.complete.feedback, defaultFeedback);
assert.equal(survey.COPY.complete.feedback.includes('已根据本次问卷生成推荐。'), false);
assert.equal(survey.COPY.safety, undefined, '原型外的安全停止改版文案已移除');
assert.equal(survey.COPY.complete.deviceNote, '连接手环可查看心率变化，不连接也可以聆听。');
assert.deepEqual(Array.from(survey.QUESTIONS[1].statement), Array.from('喜欢利落推进、舒展开阔的感觉；久坐后爱伸个大懒腰、吹吹风，有想法就想马上动起来。'));
assert.equal(survey.QUESTIONS[2].statement, '反应敏锐、热情明亮，容易被新鲜有趣的事点亮；哪怕安静坐着，脑海里也常有跳跃的灵感。');
assert.equal(survey.QUESTIONS[3].statement, '做事周全踏实，习惯把前因后果理顺；喜欢温暖安稳的节奏，吃饱饭后总想慢下来小憩一会儿。');
assert.equal(survey.QUESTIONS[4].statement, '很在意环境的整洁和分寸感，喜欢把空间与思绪归置利落；容易被细腻、清透、有留白感的事物触动。');
assert.equal(survey.QUESTIONS[5].statement, '享受独处和留余地，习惯先安静观察、蓄好力再出发；偏爱深邃沉静、有包裹感的安全氛围。');

for (const asset of [
  '/assets/prototype/survey-hero.jpg', '/assets/prototype/survey-welcome-leaf.png',
  '/assets/prototype/audio-quiet.jpg'
]) {
  assert.ok(fs.existsSync(path.join(root, asset.slice(1))), `missing survey asset ${asset}`);
}
for (const direction of survey.DIRECTIONS) {
  for (const icon of [direction.icon, direction.iconActive]) {
    assert.ok(fs.existsSync(path.join(root, `assets/prototype/original/${icon}.png`)), `missing OpenPencil direction icon ${icon}`);
  }
}

// ── 纯本地状态：预选、草稿、时长固定顺序、固定匹配样稿。───────────────────────────
assert.equal(survey.directionForPreset('放松安定'), 'relax');
assert.equal(survey.directionForPreset('恢复专注'), 'focus');
assert.equal(survey.directionForPreset('准备入睡'), 'sleep');
assert.equal(survey.directionForPreset('冥想'), 'meditate');
assert.equal(survey.directionForPreset('relax'), 'relax');
assert.equal(survey.directionForPreset({ goalKey: 'sleep', goal: '准备入睡' }), 'sleep', '兼容 Batch 1 首页对象预选');
assert.equal(survey.directionForPreset({ goalKey: 'focus', goal: '恢复专注' }), 'focus');
assert.equal(survey.directionForPreset('尽快安静下来'), '');

const fresh = survey.createDraft({});
assert.equal(fresh.step, 0);
assert.deepEqual(fresh.answers, {});
assert.equal(fresh.entryPreset, false);
assert.equal(fresh.selectedDurationId, '10');
assert.equal(fresh.customMinutes, 5);
const presetDraft = survey.createDraft({ directionId: '准备入睡' });
assert.equal(presetDraft.answers.Q1, 'sleep');
assert.equal(presetDraft.entryPreset, true);

assert.equal(survey.restoreDraft({ version: 2, status: 'in_progress' }), null);
assert.equal(survey.restoreDraft({ version: 1, status: 'completed', step: 9 }), null);
assert.equal(survey.restoreDraft({ version: 1, status: 'in_progress', step: 2, answers: { Q1: 'nope', Q2: 'D' } }), null);
assert.equal(survey.restoreDraft({ version: 1, status: 'in_progress', step: 2, answers: { Q1: 'relax' } }), null);
assert.deepEqual(survey.restoreDraft({
  version: 1, status: 'in_progress', step: 2, answers: { Q1: 'relax', Q2: 'D' },
  entryPreset: false, selectedDurationId: '10', customMinutes: 5
}).answers, { Q1: 'relax', Q2: 'D' });

const fixedDurationOrder = ['3', '10', '20', '60', '40'];
for (const durationId of ['3', '10', '20', '60', '40', 'custom-15']) {
  const options = survey.durationOptionsFor(durationId);
  assert.deepEqual(Array.from(options, o => o.id), fixedDurationOrder, `选择 ${durationId} 时时长顺序保持不变`);
  assert.notEqual(options, survey.DURATIONS, '每次返回全新数组，不改 DURATIONS 本体');
  assert.equal(options[4].id, '40', '午休项始终在最后一行');
  assert.equal(options[4].kind, 'lunch', '午休项 kind 语义不变');
  assert.ok(options[4].label.includes('推荐'), '午休推荐文案保持不变');
}
assert.notEqual(survey.durationOptionsFor('40'), survey.durationOptionsFor('40'), '连续调用返回不同数组实例');
const mutatedOptions = survey.durationOptionsFor('40');
mutatedOptions.pop();
assert.deepEqual(Array.from(survey.DURATIONS, o => o.id), fixedDurationOrder, '修改返回数组不得影响 DURATIONS 本体');
assert.deepEqual(Array.from(survey.durationOptionsFor('40'), o => o.id), fixedDurationOrder, '后续调用仍返回完整固定顺序');
assert.ok(surveyWxml.includes("item.kind==='lunch'?'is-wide':''"), 'WXML 仍按 kind 为午休项附加 is-wide 宽行样式');
assert.equal(survey.durationSummary('10', 5), '上次选择  ·  10 分钟快速放松');
assert.equal(survey.durationSummary('40', 5), '本次选择  ·  午休小憩，聆听 40 分钟');
assert.equal(survey.durationSummary('custom-15', 15), '本次选择  ·  自定义 15 分钟');
assert.equal(survey.durationSummary('20', 5), '本次选择  ·  20 分钟 · 短时疗愈');
for (const minutes of [1, 17, 60]) assert.equal(survey.isCustomDurationId(`custom-${minutes}`), true);
for (const id of ['custom-0', 'custom-61', 'custom-17.5', 'custom-017']) assert.equal(survey.isCustomDurationId(id), false);

// 完成页反馈：只对截图结果态这一句做白名单定向扩写，其它推荐理由一律原样返回。
assert.equal(survey.completionFeedback(), defaultFeedback);
assert.equal(survey.completionFeedback(''), defaultFeedback);
assert.equal(survey.completionFeedback('   '), defaultFeedback);
assert.equal(survey.completionFeedback(null), defaultFeedback);
assert.equal(survey.completionFeedback(undefined), defaultFeedback);
assert.equal(survey.completionFeedback(123), defaultFeedback);
assert.equal(survey.completionFeedback({}), defaultFeedback);
assert.equal(defaultFeedback, survey.MATCH_RESULT_LONG);
assert.equal(/诊断|治疗|疗效/.test(defaultFeedback), false, '扩写不应使用医疗化表述');
const shortReason = '你偏爱温润、安稳的听感，适合从宫音开始。';
const shortWithoutPeriod = '你偏爱温润、安稳的听感，适合从宫音开始';
assert.equal(survey.completionFeedback(shortReason), survey.MATCH_RESULT_LONG, '精确原句（带句号）返回完整长句');
assert.equal(survey.completionFeedback(shortWithoutPeriod), survey.MATCH_RESULT_LONG, '精确原句（无末尾句号）返回完整长句');
assert.equal(survey.completionFeedback(`  ${shortReason}  `), survey.MATCH_RESULT_LONG, '首尾空白不影响定向匹配');
assert.equal(survey.completionFeedback(`\n${shortWithoutPeriod}\t`), survey.MATCH_RESULT_LONG, '换行与制表空白不影响定向匹配');
assert.equal(survey.completionFeedback(survey.MATCH_RESULT_LONG), survey.MATCH_RESULT_LONG, '长句再次传入应幂等');
assert.equal(survey.completionFeedback(`${survey.MATCH_RESULT_LONG}  `), survey.MATCH_RESULT_LONG, '长句带空白时仍幂等不重复追加');
assert.equal(survey.completionFeedback(`  ${survey.MATCH_RESULT_LONG} `), survey.MATCH_RESULT_LONG, '长句带首尾空白仍幂等不重复追加');
for (const otherReason of ['问卷推荐角音', '你适合角音']) {
  const result = survey.completionFeedback(otherReason);
  assert.equal(result, otherReason, `其它理由应原样返回：${otherReason}`);
  assert.equal(result.length, otherReason.length, `其它理由不得追加：${otherReason}`);
  assert.equal(result.includes('一呼一吸'), false, `其它理由不得被扩写：${otherReason}`);
}
assert.equal(survey.completionFeedback('  问卷推荐角音， '), '  问卷推荐角音， ', '其它理由保持原始文本不被改写');
const keywordOtherReason = '建议多做一呼一吸的练习';
assert.equal(survey.completionFeedback(keywordOtherReason), keywordOtherReason, '含关键词的其它理由也必须原样返回，不得因关键词被改写');

const sample = {
  step: 8, answers: { Q1: 'relax', Q2: 'D', Q3: 'C', Q4: 'D', Q5: 'D', Q6: 'D', Q7: 'excess', Q8: 'clear' },
  selectedDurationId: '10', customMinutes: 5
};
assert.equal(survey.isComplete(sample), true);
assert.equal(survey.isComplete(Object.assign({}, sample, { answers: { Q1: 'relax' } })), false);
const lowEnergy = Object.assign({}, sample, { answers: Object.assign({}, sample.answers, { Q7: 'low' }) });
assert.equal(survey.isSafetyStopped, undefined, 'Q7 不再拦截为原型外安全停止态');
assert.equal(survey.isComplete(lowEnergy), true, 'Q7 三档都是合法答案，按原型继续进入 Q8');
const completion = survey.buildCompletion(sample);
assert.equal(completion.meta, '10 分钟 · 根据问卷推荐');
assert.equal(completion.feedback, defaultFeedback);
assert.equal(survey.buildCompletion(Object.assign({}, sample, { selectedDurationId: '40' })).meta, '40 分钟 · 根据问卷推荐');
assert.equal(survey.buildCompletion(Object.assign({}, sample, { selectedDurationId: 'custom-15', customMinutes: 15 })).minutes, 15);
// v6 高屏动态等比例：完成页依据可用高度舒展，而非把所有设备固定死在同一组像素。
const phoneFit = survey.viewportFit({ windowWidth: 390, windowHeight: 844 });
assert.equal(phoneFit.fitScale, 1.125, '390×844 面板1170rpx相对1040rpx基准应舒展12.5%');
assert.equal(phoneFit.typeScale, 1.0625, '字号按纵向余量的一半渐进放大，保持主次');
assert.equal(survey.viewportFit({ windowWidth: 360, windowHeight: 640 }).fitScale, 1, '矮屏保持基准不压缩文字');
assert.equal(survey.viewportFit(null).fitScale, 1, '无窗口信息时安全回退基准');
assert.equal(survey.viewportFit({ windowWidth: 400, windowHeight: 1200 }).fitScale, 1.18, '超长屏舒展开销封顶避免松散');
const legacy = survey.toLegacyState(sample, completion);
assert.deepEqual(legacy.survey.answers, { Q1: 'D', Q2: 'D', Q3: 'C', Q4: 'D', Q5: 'D', Q6: 'D', Q7: 'A', Q8: 'B' });
assert.equal(legacy.survey.discomfort, '没有');
assert.equal(legacy.preferences.goal, '放松安定');
assert.equal(legacy.preferences.duration, '10 分钟');
assert.equal(legacy.preferences.sound, '清脆空灵：透亮绵长的泛音，适合净心与轻盈提神');
assert.deepEqual(legacy.session, { beforeLevel: null, mode: 'bowl' });

// 试听 4 秒上限：计时到点暂停并清状态；切声、手动暂停、销毁都会撤销旧计时器。
(function testPreviewLimit() {
  let calls = [];
  let pending = [];
  let nextId = 1;
  const fakeAudio = {
    onEnded() {}, onError() {}, stop() { calls.push('stop'); }, seek(v) { calls.push(`seek:${v}`); },
    play() { calls.push('play'); }, pause() { calls.push('pause'); }, destroy() { calls.push('destroy'); }
  };
  global.wx = { createInnerAudioContext: () => fakeAudio, showToast() {} };
  const host = { data: { playingId: '' }, setData(next) { this.data = { ...this.data, ...next }; } };
  const timer = {
    setTimeoutFn(fn, ms) { const item = { id: nextId++, fn, ms, cleared: false }; pending.push(item); return item.id; },
    clearTimeoutFn(id) { const item = pending.find(entry => entry.id === id); if (item) item.cleared = true; }
  };
  const preview = previewFactory.createPreview(host, Object.assign({ maxPlayMs: 4000 }, timer));
  preview.toggle('q8-low');
  assert.equal(host.data.playingId, 'q8-low');
  assert.equal(pending[0].ms, 4000);
  pending[0].fn();
  assert.equal(host.data.playingId, '');
  assert.equal(calls.filter(item => item === 'pause').length, 1);
  preview.toggle('q8-low');
  preview.toggle('q8-clear');
  assert.equal(pending[1].cleared, true);
  assert.equal(host.data.playingId, 'q8-clear');
  preview.pause();
  assert.equal(pending[2].cleared, true);
  preview.toggle('q8-clear');
  preview.destroy();
  assert.equal(pending[3].cleared, true);
  assert.equal(host.data.playingId, '');
})();

// ── 页面状态机：不访问网络、不创建会话、仅 local storage / globalData 过渡字段。──────
let runtime;
let definition;
let timers = [];
let timerSeq = 1;
const realSetTimeout = global.setTimeout;
const realClearTimeout = global.clearTimeout;

function makeRuntime() {
  const storage = {};
  const calls = [];
  const audio = {
    onEnded(fn) { this._ended = fn; }, onError(fn) { this._error = fn; },
    stop() { calls.push('audio.stop'); }, seek(v) { calls.push(`audio.seek:${v}`); },
    play() { calls.push('audio.play'); }, pause() { calls.push('audio.pause'); }, destroy() { calls.push('audio.destroy'); }
  };
  return {
    storage, calls, audio,
    app: {
      globalData: {
        survey: { event: '没有补充', discomfort: '没有', level: 7 },
        preferences: { goal: '尽快安静下来', duration: '10 分钟', sound: '轻柔、留白多', extra: 'keep-me' },
        devices: { heartRate: false },
        session: { output: '外放', beforeLevel: 7, afterLevel: 4, mode: 'bowl', backendSessionId: null, backendStatus: null }
      }
    },
    wx: {
      getStorageSync(key) {
        return Object.prototype.hasOwnProperty.call(storage, key) ? JSON.parse(JSON.stringify(storage[key])) : '';
      },
      setStorageSync(key, value) { storage[key] = JSON.parse(JSON.stringify(value)); },
      createInnerAudioContext() { return audio; },
      showToast(opts) { calls.push(['showToast', opts]); },
      navigateTo(opts) { calls.push(['navigateTo', opts]); },
      navigateBack(opts) { calls.push(['navigateBack', opts]); },
      switchTab(opts) { calls.push(['switchTab', opts]); },
      showLoading() {}, hideLoading() {},
      request(options) {
        assert.match(options.url, /\/api\/questionnaire-plan$/);
        assert.equal(options.method, 'POST');
        assert.equal(Object.keys(options.data).length, 8);
        const reason = runtime && runtime.planReason !== undefined ? runtime.planReason : '问卷推荐角音';
        options.success({ statusCode: 200, data: { audioId: '02_jue', title: '角音《舒展》', reason } });
      }
    }
  };
}

global.setTimeout = (fn, ms) => {
  const item = { id: timerSeq++, fn, ms, cleared: false, fired: false };
  timers.push(item);
  return item.id;
};
global.clearTimeout = id => {
  const item = timers.find(entry => entry.id === id);
  if (item) item.cleared = true;
};
global.getApp = () => runtime.app;
global.getCurrentPages = () => [{ route: 'pages/home/home' }, { route: 'pages/survey/survey' }];
global.Page = value => { definition = value; };
global.wx = new Proxy({}, { get(_, key) { return runtime.wx[key]; } });

function makeHome() {
  runtime = makeRuntime();
  const file = path.join(root, 'pages/home/home.js');
  delete require.cache[require.resolve(file)];
  require(file);
  const home = { ...definition, data: JSON.parse(JSON.stringify(definition.data)) };
  home.setData = function (next) { this.data = { ...this.data, ...next }; };
  home.onLoad();
  return home;
}

function newPage(options) {
  runtime = makeRuntime();
  timers = [];
  if (options && options.preset) runtime.app.globalData.surveyPreset = options.preset;
  const file = path.join(root, 'pages/survey/survey.js');
  delete require.cache[require.resolve(file)];
  require(file);
  const page = { ...definition, data: JSON.parse(JSON.stringify(definition.data)) };
  page.setData = function (next) { this.data = { ...this.data, ...next }; };
  page.onLoad({});
  return page;
}
const ev = (key, value) => ({ currentTarget: { dataset: { [key]: value } } });
function liveTimers(ms) { return timers.filter(t => !t.cleared && !t.fired && t.ms === ms); }
function fire(ms) {
  for (const item of timers.filter(t => !t.cleared && !t.fired && t.ms === ms)) {
    item.fired = true;
    item.fn();
  }
}

(async function runPageChecks() {
  try {
    // 首页总入口只清空预选并跳转正式 Q1，不预设放松/专注/睡眠任一目标。
    const home = makeHome();
    home.goSurvey();
    assert.equal(runtime.app.globalData.surveyPreset, null);
    assert.equal(runtime.app.globalData.preferences.goal, '尽快安静下来', '首页总入口不新建任何目标');
    assert.equal(timers.length, 0, '总入口同步跳转，不创建定时器');
    assert.equal(runtime.calls.filter(item => Array.isArray(item) && item[0] === 'navigateTo').length, 1);
    assert.deepEqual(runtime.calls.find(item => Array.isArray(item) && item[0] === 'navigateTo')[1], { url: '/pages/devices/devices?flow=survey' });
    home.onUnload();

    let page = newPage();
    assert.equal(page.data.step, 0);
    assert.equal(page.data.kind, 'direction');
    assert.equal(page.data.counter, 'Q1 / 8');
    assert.equal(page.data.chrome.title, '当下感受');
    assert.equal(page.data.chrome.lead, survey.COPY.hero.direction.lead);
    assert.equal(page.data.selectedId, '');
    // V5：问卷进度改为跨页三阶段（WXML 共享组件），不再维护题内累计条数组；
    // 题内进度由 Q1/8 题号表达，三阶段条由 onboarding-progress.test.js 断言。
    assert.equal(page.data.counter, 'Q1 / 8');
    assert.equal(page.data.showCustom, false);
    assert.equal(runtime.storage.songbo_prototype_survey_v1.step, 0);

    // 首页预选：只消费一次，四个方向都在 Q1 显示选中并允许修改，不跳过 Q1。
    page = newPage({ preset: '准备入睡' });
    assert.equal(page.data.selectedId, 'sleep');
    assert.equal(page.data.chrome.lead, '已带入首页选择，可修改后继续。');
    assert.equal(runtime.app.globalData.surveyPreset, undefined);
    assert.equal(liveTimers(180).length, 0, 'prefilled Q1 waits for 下一题');
    page.choose(ev('id', 'focus'));
    assert.equal(page.data.selectedId, 'focus');
    assert.equal(page._draft.answers.Q1, 'focus');
    assert.equal(liveTimers(180).length, 0, 'changing a prefilled direction stays editable');
    page.nextDirection();
    assert.equal(page.data.step, 1);
    assert.equal(page.data.kind, 'scale');
    assert.equal(page.data.selectedId, '');
    page.back();
    assert.equal(page.data.step, 0);
    assert.equal(page.data.selectedId, 'focus');
    assert.equal(liveTimers(180).length, 0, 'returning to Q1 shows selected state with next button');
    page.nextDirection();
    assert.equal(page.data.step, 1);

    // 首次从无预选进入：Q1 点选先出现深绿选中，180ms 后自动到 Q2。
    page = newPage();
    page.choose(ev('id', 'relax'));
    assert.equal(page.data.selectedId, 'relax');
    assert.equal(liveTimers(180).length, 1);
    assert.equal(liveTimers(180)[0].ms, survey.ADVANCE_DELAY_MS);
    fire(180);
    assert.equal(page.data.step, 1);
    assert.equal(page.data.counter, 'Q2 / 8');
    assert.equal(page.data.chrome.heading, '感受此刻的自己。');
    assert.equal(page.data.selectedId, '');

    // Q2–Q8：立即显示选中，短暂停留后自动前进；答案可在返回时回显。
    page.choose(ev('id', 'D'));
    assert.equal(page.data.selectedId, 'D');
    assert.equal(page._draft.answers.Q2, 'D');
    assert.equal(page.data.step, 1);
    fire(180);
    assert.equal(page.data.step, 2);
    page.choose(ev('id', 'A'));
    fire(180);
    assert.equal(page.data.step, 3);
    page.choose(ev('id', 'B'));
    fire(180);
    assert.equal(page.data.step, 4);
    page.choose(ev('id', 'C'));
    fire(180);
    assert.equal(page.data.step, 5);
    page.choose(ev('id', 'D'));
    fire(180);
    assert.equal(page.data.step, 6);
    assert.equal(page.data.kind, 'discomfort');
    assert.equal(page.data.chrome.heading, '感受此刻的自己。');

    page.choose(ev('id', 'excess'));
    assert.equal(page.data.selectedId, 'excess');
    fire(180);
    assert.equal(page.data.step, 7);
    assert.equal(page.data.kind, 'sound');
    assert.equal(page.data.counter, 'Q8 / 8');
    assert.equal(page.data.chrome.heading, '选择你喜欢的声音。');

    // 试听本地音频，4 秒到点暂停；不选听感也能直接选择。
    const playsBefore = runtime.calls.filter(item => item === 'audio.play').length;
    page.previewTone(ev('id', 'low'));
    assert.equal(page.data.playingId, 'q8-low');
    assert.equal(page.data.selectedId, '', 'preview does not choose an option');
    assert.equal(runtime.calls.filter(item => item === 'audio.play').length, playsBefore + 1);
    assert.equal(liveTimers(4000).length, 1);
    fire(4000);
    assert.equal(page.data.playingId, '');
    assert.equal(liveTimers(180).length, 0, 'preview does not auto-advance');
    page.previewTone(ev('id', 'low'));
    assert.equal(page.data.playingId, 'q8-low');
    page.previewTone(ev('id', 'clear'));
    assert.equal(page.data.playingId, 'q8-clear', 'switching preview stops the previous item');
    assert.equal(liveTimers(4000).length, 1);
    page.choose(ev('id', 'clear'));
    assert.equal(page.data.selectedId, 'clear');
    assert.equal(page.data.playingId, '', 'choosing stops listening');
    assert.equal(liveTimers(4000).length, 0);
    fire(180);
    assert.equal(page.data.step, 8);
    assert.equal(page.data.kind, 'duration');
    assert.equal(page.data.chrome.title, '体验时长');
    assert.equal(page.data.chrome.kicker, 'LISTENING TIME');
    assert.equal(page.data.selectedDurationId, '10');
    assert.deepEqual(Array.from(page.data.durationOptions, o => o.id), ['3', '10', '20', '60', '40']);
    assert.equal(page.data.durationSummary, '上次选择  ·  10 分钟快速放松');

    // 40 分钟午休：固定留在最后一行，仅选中态变化；选择本身不会提交或调用接口。
    page.selectDuration(ev('id', '40'));
    assert.deepEqual(Array.from(page.data.durationOptions, o => o.id), ['3', '10', '20', '60', '40']);
    assert.equal(page.data.selectedDurationId, '40');
    assert.equal(page.data.durationOptions.filter(o => o.id === page.data.selectedDurationId).length, 1, '唯一选中项');
    assert.equal(page.data.durationOptions[4].kind, 'lunch', '午休项仍为宽行语义且在最后一行');
    assert.equal(page.data.durationSummary, '本次选择  ·  午休小憩，聆听 40 分钟');
    assert.equal(page.data.step, 8);
    assert.equal(runtime.app.globalData.survey.prototype, undefined);
    page.selectDuration(ev('id', '999'));
    assert.equal(page.data.selectedDurationId, '40', 'invalid duration ignored');

    // 在 40/60/20/3/10 间切换：顺序恒定、午休项不移动、始终唯一选中项。
    for (const durationId of ['60', '20', '3', '40', '10']) {
      page.selectDuration(ev('id', durationId));
      assert.equal(page.data.selectedDurationId, durationId);
      assert.deepEqual(Array.from(page.data.durationOptions, o => o.id), ['3', '10', '20', '60', '40'], `选择 ${durationId} 后位置不变`);
      assert.equal(page.data.durationOptions.filter(o => o.id === page.data.selectedDurationId).length, 1, `选择 ${durationId} 后唯一选中`);
      assert.equal(page.data.durationOptions[4].id, '40');
      assert.equal(page.data.durationOptions[4].kind, 'lunch');
      assert.equal(page.data.step, 8, '仅切换时长不提交问卷');
    }

    // 拖动即时显示分钟数；取消不写入，完成先应用回时长页。
    page.openCustom();
    assert.equal(page.data.showCustom, true);
    assert.equal(page.data.sheetMinutes, 5);
    assert.deepEqual(page.data.durationLimits, { min: 1, max: 60 });
    page.changeSheetMinutes({ detail: { value: 42 } });
    assert.equal(page.data.sheetMinutes, 42);
    assert.equal(page.data.selectedDurationId, '10');
    page.closeCustom();
    assert.equal(page.data.showCustom, false);
    assert.equal(page.data.selectedDurationId, '10');
    page.openCustom();
    page.back();
    assert.equal(page.data.showCustom, false, 'back closes sheet before leaving duration');
    assert.equal(page.data.step, 8);
    page.openCustom();
    assert.equal(page.data.sheetMinutes, 5, '取消后重新打开仍使用已保存时长');
    page.changeSheetMinutes({ detail: { value: 17 } });
    page.confirmCustom();
    assert.equal(page.data.showCustom, false);
    assert.equal(page.data.selectedDurationId, 'custom-17');
    assert.equal(page._draft.customMinutes, 17);
    assert.equal(page.data.durationSummary, '本次选择  ·  自定义 17 分钟');
    const restored = survey.restoreDraft(runtime.storage.songbo_prototype_survey_v1);
    assert.equal(survey.selectedMinutes(restored), 17);
    assert.equal(survey.sheetInitialMinutes(restored), 17);
    assert.equal(page.data.step, 8, 'custom completion applies; main confirm still submits');

    // 确认自定义时长后，推荐结果与全局体验配置使用相同的分钟数。
    await page.confirmDuration();
    assert.equal(page.data.step, 9);
    assert.equal(page.data.kind, 'complete');
    assert.equal(page.data.counter, '');
    assert.equal(page.data.chrome.title, '问卷完成');
    assert.equal(page.data.chrome.heading, '你的五音方案已生成');
    assert.equal(page.data.completed.count, '8 / 8');
    assert.equal(page.data.completed.meta, '17 分钟 · 根据问卷推荐');
    assert.equal(page.data.completed.cardTitle, '角音《舒展》');
    assert.equal(page.data.completed.feedback, '问卷推荐角音', '后端返回其它理由时必须原样展示，不得追加延展');
    assert.equal(page.data.completed.feedback.length, '问卷推荐角音'.length);
    assert.equal(page.data.completed.feedback.includes('一呼一吸'), false);
    assert.equal(page.data.completed.deviceNote, '连接手环可查看心率变化，不连接也可以聆听。');
    assert.deepEqual(page._draft.answers, { Q1: 'relax', Q2: 'D', Q3: 'A', Q4: 'B', Q5: 'C', Q6: 'D', Q7: 'excess', Q8: 'clear' });
    const gd = runtime.app.globalData;
    assert.deepEqual(gd.survey.answers, { Q1: 'D', Q2: 'D', Q3: 'A', Q4: 'B', Q5: 'C', Q6: 'D', Q7: 'A', Q8: 'B' });
    assert.equal(gd.survey.event, '没有补充');
    assert.equal(gd.survey.discomfort, '没有');
    assert.equal(gd.preferences.goal, '放松安定');
    assert.equal(gd.preferences.duration, '17 分钟');
    assert.equal(gd.preferences.sound, '清脆空灵：透亮绵长的泛音，适合净心与轻盈提神');
    assert.equal(gd.preferences.extra, 'keep-me');
    assert.equal(gd.session.beforeLevel, null);
    assert.equal(gd.session.mode, 'bowl');
    assert.equal(gd.session.output, '外放');
    assert.equal(gd.survey.prototype.durationId, 'custom-17');
    assert.equal(gd.survey.prototype.durationMinutes, 17);
    assert.equal(runtime.storage.songbo_prototype_survey_v1.status, 'completed');
    assert.equal(runtime.storage.songbo_prototype_survey_v1.step, 9);
    assert.equal(runtime.calls.some(item => Array.isArray(item) && ['navigateTo', 'navigateBack', 'switchTab'].includes(item[0])), false);

    // 试听后端返回的匹配音轨，再进入方案或设备页。
    page.toggleMatchPreview();
    assert.equal(page.data.playingId, 'match');
    assert.match(runtime.audio.src, /five-tone\/02_jue\/file$/);
    page.toggleMatchPreview();
    assert.equal(page.data.playingId, '');
    page.openPlan();
    page.openDevices();
    assert.deepEqual(runtime.calls.filter(item => Array.isArray(item)), [
      ['navigateTo', { url: '/pages/plan/plan' }],
      ['navigateTo', { url: '/pages/plan/plan' }]
    ]);

    // 返回：完成→时长→Q8 回显；再次确认 40 分钟重新请求方案。
    page.back();
    assert.equal(page.data.step, 8);
    assert.equal(page._draft.status, 'in_progress');
    page.back();
    assert.equal(page.data.step, 7);
    assert.equal(page.data.selectedId, 'clear');
    assert.equal(runtime.storage.songbo_prototype_survey_v1.step, 7);

    // 来电/切后台打断 180ms 选中停留时，回来继续自动前进而非卡住。
    page.choose(ev('id', 'clear'));
    assert.equal(liveTimers(180).length, 1);
    page.onHide();
    assert.equal(liveTimers(180).length, 0);
    assert.equal(page.data.step, 7);
    page.onShow();
    assert.equal(liveTimers(180).length, 1);
    fire(180);
    assert.equal(page.data.step, 8);

    page.selectDuration(ev('id', '40'));
    assert.equal(page.data.selectedDurationId, '40');
    page.back();
    assert.equal(page.data.step, 7);
    page.choose(ev('id', 'clear'));
    fire(180);
    assert.equal(page.data.selectedDurationId, '40', 'returning preserves duration selection');
    page.selectDuration(ev('id', '40'));
    runtime.planReason = '';
    await page.confirmDuration();
    assert.equal(page.data.step, 9);
    assert.equal(page.data.completed.minutes, 40);
    assert.equal(page.data.completed.meta, '40 分钟 · 根据问卷推荐');
    assert.equal(page.data.completed.feedback, defaultFeedback, '后端理由缺失时渲染完整扩写默认文案');
    assert.equal(runtime.app.globalData.preferences.duration, '40 分钟');

    // 后端返回截图目标原句时，完成结果态定向展示完整长句；与上例其它理由的保持原样形成对照。
    page.back();
    assert.equal(page.data.step, 8);
    runtime.planReason = shortReason;
    await page.confirmDuration();
    assert.equal(page.data.step, 9);
    assert.equal(page.data.completed.feedback, defaultFeedback, '后端返回目标原句时完成结果态应展示完整长句');
    assert.ok(page.data.completed.feedback.startsWith(shortReason));
    assert.ok(page.data.completed.feedback.includes('宫音') && page.data.completed.feedback.includes('一呼一吸'));
    assert.equal(/诊断|治疗|疗效/.test(page.data.completed.feedback), false);

    // Q7 与 OpenPencil 26:474 一致：三档普通选项，选中后短高亮并按既有节奏进入 Q8。
    page.goToStep(6);
    page.choose(ev('id', 'low'));
    assert.equal(page.data.step, 6);
    assert.equal(page.data.kind, 'discomfort');
    assert.equal(page.data.selectedId, 'low');
    assert.equal(page._draft.answers.Q7, 'low');
    assert.equal(liveTimers(180).length, 1, '应按原型自动前进到下一题');
    fire(180);
    assert.equal(page.data.step, 7);
    assert.equal(page.data.kind, 'sound');
    // 兼容字段仍保留完整原文，不作医疗判断。
    const lowEnergyDraft = JSON.parse(JSON.stringify(sample));
    lowEnergyDraft.answers.Q7 = 'low';
    const lowEnergyLegacy = survey.toLegacyState(lowEnergyDraft, completion);
    assert.equal(lowEnergyLegacy.survey.discomfort, '没有');
    assert.equal(lowEnergyLegacy.survey.answers.Q7, 'C');
    page.onUnload();
    assert.equal(runtime.calls.includes('audio.destroy'), true);
  } finally {
    global.setTimeout = realSetTimeout;
    global.clearTimeout = realClearTimeout;
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
