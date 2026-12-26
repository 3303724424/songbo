const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const listening = require('../utils/prototype-listening');

// ── 纯配置与本地状态机 ───────────────────────────────────────────
assert.equal(listening.LISTENING_COPY.headerTitle, '体验进行中');
assert.equal(listening.LISTENING_COPY.trackLine, '宫音《归心》   ·   主音 宫   ·   辅音 羽   ·   自然声');
assert.equal(listening.LISTENING_COPY.connectedRight, '手环已连接 · 模拟');
assert.equal(listening.LISTENING_COPY.endLabel, '结束体验');
assert.equal(listening.LISTENING_COPY.confirmLine1, '确定结束本次体验吗？');
assert.equal(listening.formatClock(0), '00:00');
assert.equal(listening.formatClock(72), '01:12');
assert.equal(listening.formatClock(600), '10:00');
assert.equal(listening.formatClock(-3), '00:00');
assert.deepEqual(listening.PHASES.baseline.durationSeconds, 180);
assert.deepEqual(listening.PHASES.bath.durationSeconds, 600);
assert.deepEqual(listening.PHASES.closing.durationSeconds, 300);

let state = listening.initialState({ connected: true, guideId: 'moon', volume: 60 });
assert.equal(state.phaseId, 'baseline');
assert.equal(state.connected, true);
assert.equal(state.guideId, 'moon');
assert.equal(state.running, true);
assert.equal(state.finished, false);
let view = listening.deriveView(state);
assert.equal(view.title, '静息基线');
assert.equal(view.phaseText, '1 / 3   ·   静息基线');
assert.equal(view.elapsedText, '00:00');
assert.equal(view.remainingText, '剩余  03:00');
assert.equal(view.waiting, true);
assert.equal(view.bpmText, '—');
assert.equal(view.status, '等待手环信号');
assert.equal(view.heartRight, '手环已连接 · 模拟');
assert.equal(view.guideLabel, '月色沉湖');
assert.equal(view.guideText.startsWith('你好，欢迎来到这段只属于自己的安静时光。'), true);
assert.equal(view.progress, 0);
assert.equal(listening.shouldPlayAudio(state), true);
assert.equal(listening.simulatedBpm(state), null);

state = listening.advance(state, 3);
view = listening.deriveView(state);
assert.equal(state.elapsed, 3);
assert.equal(view.waiting, false);
assert.equal(view.bpmText, '73');
assert.equal(view.bpmValue, 73);
assert.equal(view.heartSub, '静息基线采集中');
assert.equal(view.status, '正在采集基线，请安静休息');
state = listening.toggleRunning(state);
assert.equal(state.running, false);
assert.equal(listening.shouldPlayAudio(state), false);
assert.match(listening.deriveView(state).status, /静息基线已暂停/);
state = listening.toggleRunning(state);
assert.equal(state.running, true);

// 自动到 3:00 后进入 2/3 五音声浴。
state = listening.advance({ ...state, elapsed: 179 }, 1);
assert.equal(state.phaseId, 'bath');
assert.equal(state.elapsed, 0);
assert.equal(state.running, true);
view = listening.deriveView(state);
assert.equal(view.phaseText, '2 / 3   ·   五音声浴');
assert.equal(view.bpmText, '72');
assert.equal(view.status, '静息基线已建立，开始聆听《归心》');
assert.equal(view.remainingText, '剩余  10:00');
assert.equal(listening.simulatedBpm({ ...state, elapsed: 30 }), 71);
assert.equal(listening.simulatedBpm({ ...state, elapsed: 180 }), 69);
assert.equal(listening.deriveView({ ...state, elapsed: 300 }).bpmText, '69');
assert.equal(listening.deriveView({ ...state, elapsed: 72, running: false }).status, '《归心》已暂停，轻触播放键继续');
assert.equal(listening.deriveView({ ...state, elapsed: 72 }).status, '正在聆听 · 宫音《归心》');

// 2/3 结束进入 3/3 静默收尾，音频停止，5 分钟后结束。
state = listening.advance({ ...state, elapsed: 599 }, 1);
assert.equal(state.phaseId, 'closing');
assert.equal(state.elapsed, 0);
assert.equal(listening.shouldPlayAudio(state), false);
view = listening.deriveView(state);
assert.equal(view.phaseText, '3 / 3   ·   静默收尾');
assert.equal(view.bpmText, '67');
assert.equal(view.heartSub, '静息基线 73 bpm');
assert.equal(view.status, '声浴已结束，静静感受余韵');
assert.equal(view.remainingText, '剩余  05:00');
state = listening.advance({ ...state, elapsed: 299 }, 1);
assert.equal(state.phaseId, 'closing');
assert.equal(state.elapsed, 300);
assert.equal(state.running, false);
assert.equal(state.finished, true);
assert.equal(listening.deriveView(state).status, '本次体验已完成（本地演示）');
assert.equal(listening.advance(state, 1).elapsed, 300, '完成后不再推进');
assert.equal(listening.toggleRunning(state).running, false, '完成后不可恢复运行');

// 无设备：跳过 1/3 基线，直接从 2/3 开始，无伪造 BPM。
let offline = listening.initialState({ connected: false, guideId: 'morning' });
assert.equal(offline.phaseId, 'bath');
view = listening.deriveView(offline);
assert.equal(view.bpmText, '--');
assert.equal(view.heartRight, '未连接手环 · 跳过基线');
assert.equal(view.heartSub, '仅聆听 · 不采集心率');
assert.equal(view.status, '未连接手环，已跳过静息基线，开始聆听《归心》');
assert.equal(listening.simulatedBpm(offline), null);
assert.equal(listening.deriveView({ ...offline, elapsed: 30, running: false }).status, '《归心》已暂停，轻触播放键继续');
offline = listening.advance({ ...offline, elapsed: 599 }, 1);
assert.equal(offline.phaseId, 'closing');
assert.equal(listening.shouldPlayAudio(offline), false);
offline = listening.cyclePhase(offline);
assert.equal(offline.phaseId, 'bath', '无设备循环阶段不回到基线');
assert.equal(offline.running, true);

// 手动切换阶段：1/3 → 2/3 → 3/3 → 1/3。
let cyc = listening.initialState({ connected: true, guideId: 'fire' });
cyc = { ...cyc, elapsed: 50, guideVisible: true };
cyc = listening.cyclePhase(cyc);
assert.equal(cyc.phaseId, 'bath');
assert.equal(cyc.elapsed, 0);
assert.equal(cyc.guideVisible, false);
cyc = listening.cyclePhase(cyc);
assert.equal(cyc.phaseId, 'closing');
cyc = listening.cyclePhase(cyc);
assert.equal(cyc.phaseId, 'baseline');
assert.equal(listening.setVolume(cyc, 130).volume, 100);
assert.equal(listening.setVolume(cyc, -2).volume, 0);
assert.equal(listening.setVolume(cyc, 44).volume, 44);
const summary = listening.buildEndSummary({ ...listening.initialState({ connected: true, guideId: 'moon' }), phaseId: 'closing', elapsed: 18 });
assert.equal(summary.demo, true);
assert.equal(summary.mode, 'local-demo');
assert.equal(summary.phaseTitle, '静默收尾');
assert.equal(summary.guideId, 'moon');
assert.equal(summary.heartRateRecorded, false);
assert.equal(summary.backendSessionId, null);
assert.equal(summary.elapsedSeconds, 18);

// ── 页面运行时：真实点击函数、定时器、音频生命周期、弹层 ─────────────
function makeRuntime(app) {
  const calls = [];
  const toasts = [];
  const intervals = new Map();
  let intervalSeq = 1;
  let definition;
  const audio = {
    src: '', loop: false, volume: 0.6,
    onEnded() {}, onError(fn) { this._onError = fn; },
    play() { calls.push('audio.play'); }, pause() { calls.push('audio.pause'); },
    stop() { calls.push('audio.stop'); }, seek(v) { calls.push(`audio.seek:${v}`); },
    destroy() { calls.push('audio.destroy'); }
  };
  const runtime = {
    app,
    calls,
    toasts,
    intervals,
    audio,
    Page: p => { definition = p; },
    getApp: () => app,
    getCurrentPages: () => [{ route: 'pages/devices/devices' }, { route: 'pages/listening/listening' }],
    setInterval(fn, ms) { const id = intervalSeq++; intervals.set(id, { fn, ms, cleared: false }); return id; },
    clearInterval(id) { const item = intervals.get(id); if (item) item.cleared = true; },
    require: request => {
      if (request === '../../utils/prototype-listening') return listening;
      throw new Error(`unexpected require ${request}`);
    },
    wx: {
      getSystemInfoSync: () => ({ statusBarHeight: 44 }),
      createInnerAudioContext: () => audio,
      showToast(opts) { toasts.push(opts); calls.push(`toast:${opts.title}`); },
      navigateBack() { calls.push('navigateBack'); },
      redirectTo(opts) { calls.push(`redirectTo:${opts.url}`); },
      reLaunch(opts) { calls.push(`reLaunch:${opts.url}`); },
      navigateTo(opts) { calls.push(`navigateTo:${opts.url}`); },
      switchTab(opts) { calls.push(`switchTab:${opts.url}`); },
      request() { throw new Error('listening page must not call wx.request'); }
    }
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../pages/listening/listening.js'), 'utf8'), runtime, { filename: 'listening.js' });
  const page = { ...definition, data: JSON.parse(JSON.stringify(definition.data)), setData(v) { this.data = { ...this.data, ...v }; } };
  function liveTimers() { return Array.from(intervals.values()).filter(item => !item.cleared); }
  function tick() { const items = liveTimers(); assert.equal(items.length, 1); items[0].fn(); }
  return { page, calls, toasts, intervals, audio, tick, liveTimers };
}

// 已连接模拟手环：等待信号→基线→声浴→收尾→完成→结束记录。
{
  const app = { globalData: { devices: { connected: true, simulated: true, synced: true }, plan: { guideId: 'moon' }, session: {} } };
  const rt = makeRuntime(app);
  rt.page.onLoad();
  assert.equal(rt.page.data.statusBarHeight, 44);
  assert.equal(rt.page.data.view.title, '静息基线');
  assert.equal(rt.page.data.view.bpmText, '—');
  assert.equal(rt.page.data.view.guideLabel, '月色沉湖');
  assert.equal(rt.audio.src, '/assets/singing-bowl-preview.wav');
  assert.equal(rt.audio.loop, true);
  assert.equal(rt.audio.volume, 0.6);
  assert.equal(rt.liveTimers().length, 1);
  assert.equal(rt.liveTimers()[0].ms, 1000);
  assert.equal(rt.calls.includes('audio.play'), true);
  assert.equal(rt.calls.filter(x => x === 'audio.seek:0').length, 1);

  rt.tick(); rt.tick();
  assert.equal(rt.page.data.view.bpmText, '—');
  rt.tick();
  assert.equal(rt.page.data.view.bpmText, '73');
  assert.equal(rt.page.data.view.waiting, false);

  rt.page.togglePlay();
  assert.equal(rt.page.data.view.paused, true);
  assert.equal(rt.page.data.view.running, false);
  assert.match(rt.page.data.view.status, /静息基线已暂停/);
  assert.equal(rt.calls[rt.calls.length - 1], 'audio.pause');
  rt.page.togglePlay();
  assert.equal(rt.page.data.view.running, true);
  assert.equal(rt.calls[rt.calls.length - 1], 'audio.play');

  rt.page.toggleGuide();
  assert.equal(rt.page.data.view.guideVisible, true);
  rt.page.toggleGuide();
  assert.equal(rt.page.data.view.guideVisible, false);
  rt.page.switchSound();
  assert.equal(rt.page.data.soundMode, 'nature');
  assert.match(rt.toasts[rt.toasts.length - 1].title, /自然声/);
  rt.page.switchSound();
  assert.equal(rt.page.data.soundMode, 'bowl');
  rt.page.showOutputHint();
  assert.match(rt.toasts[rt.toasts.length - 1].title, /外放/);

  rt.page.toggleVolume();
  assert.equal(rt.page.data.showVolume, true);
  rt.page.onVolumeChange({ detail: { value: 35 } });
  assert.equal(rt.page.data.volume, 35);
  assert.equal(rt.audio.volume, 0.35);

  rt.page.cycleStage();
  assert.equal(rt.page.data.view.phaseId, 'bath');
  assert.equal(rt.page.data.view.title, '五音声浴');
  assert.equal(rt.page.data.view.bpmText, '72');
  assert.equal(rt.page.data.view.elapsedText, '00:00');
  assert.equal(rt.page.data.view.remainingText, '剩余  10:00');
  rt.page.cycleStage();
  assert.equal(rt.page.data.view.phaseId, 'closing');
  assert.equal(rt.page.data.view.bpmText, '67');
  assert.equal(rt.calls[rt.calls.length - 1], 'audio.pause');
  rt.page.cycleStage();
  assert.equal(rt.page.data.view.phaseId, 'baseline');
  assert.equal(rt.page.data.view.bpmText, '73', '手动切回基线不再等待信号');

  // 模拟最后一秒结束。
  rt.page._state = { ...rt.page._state, phaseId: 'closing', elapsed: 299, running: true, finished: false, guideVisible: false };
  rt.page.renderView();
  rt.tick();
  assert.equal(rt.page.data.view.finished, true);
  assert.equal(rt.page.data.view.running, false);
  assert.equal(rt.page.data.view.status, '本次体验已完成（本地演示）');
  assert.match(rt.toasts[rt.toasts.length - 1].title, /本次体验已完成/);
  rt.page.togglePlay();
  assert.match(rt.toasts[rt.toasts.length - 1].title, /已完成/);

  // 生命周期：隐藏暂停并停表，回来若仍运行则恢复。
  rt.page._state = { ...rt.page._state, phaseId: 'bath', elapsed: 72, running: true, finished: false };
  rt.page.renderView();
  rt.page.onHide();
  assert.equal(rt.liveTimers().length, 0);
  assert.equal(rt.calls[rt.calls.length - 1], 'audio.pause');
  rt.page.onShow();
  assert.equal(rt.liveTimers().length, 1);
  assert.equal(rt.calls[rt.calls.length - 1], 'audio.play');

  // 结束确认：先暂停，再取消继续，再确认写本地摘要。
  rt.page.openEndConfirm();
  assert.equal(rt.page.data.showEndConfirm, true);
  assert.equal(rt.liveTimers().length, 0);
  assert.equal(rt.calls[rt.calls.length - 1], 'audio.pause');
  rt.page.cancelEnd();
  assert.equal(rt.page.data.showEndConfirm, false);
  assert.equal(rt.liveTimers().length, 1);
  assert.equal(rt.calls[rt.calls.length - 1], 'audio.play');
  rt.page._state = { ...rt.page._state, phaseId: 'bath', elapsed: 72, running: true, finished: false };
  rt.page.renderView();
  rt.page.openEndConfirm();
  rt.page.confirmEnd();
  assert.equal(app.globalData.session.demo, true);
  assert.equal(app.globalData.session.source, 'local-prototype-player');
  assert.equal(app.globalData.session.phaseId, 'bath');
  assert.equal(app.globalData.session.elapsedSeconds, 72);
  assert.equal(app.globalData.session.heartRateRecorded, false);
  assert.equal(app.globalData.lastPrototypeSession.guideId, 'moon');
  assert.equal(rt.calls.includes('redirectTo:/pages/review/review'), true);
  assert.match(rt.toasts[rt.toasts.length - 1].title, /已记录（本地演示）/);
  assert.equal(rt.liveTimers().length, 0);
  rt.page.onUnload();
  assert.equal(rt.calls[rt.calls.length - 1], 'audio.destroy');
}

// 未连接手环：跳过基线直接 2/3，BPM 显示占位且不伪造。
{
  const app = { globalData: { devices: { connected: false, simulated: false, skipped: true }, plan: { guideId: 'morning' }, session: {} } };
  const rt = makeRuntime(app);
  rt.page.onLoad();
  assert.equal(rt.page.data.view.phaseId, 'bath');
  assert.equal(rt.page.data.view.bpmText, '--');
  assert.equal(rt.page.data.view.status, '未连接手环，已跳过静息基线，开始聆听《归心》');
  assert.equal(rt.calls.includes('audio.play'), true);
  rt.page.cycleStage();
  assert.equal(rt.page.data.view.phaseId, 'closing');
  assert.equal(rt.calls[rt.calls.length - 1], 'audio.pause');
  rt.page.cycleStage();
  assert.equal(rt.page.data.view.phaseId, 'bath');
  rt.page.onUnload();
}

// 边界：新播放器仅本地，不引用旧后端/硬件/轮询；旧 player-polling 仍由既有测试单独覆盖。
for (const rel of ['../pages/listening/listening.js', '../utils/prototype-listening.js']) {
  const source = fs.readFileSync(path.join(__dirname, rel), 'utf8');
  for (const banned of ['wx.request', 'utils/api', '/api/sessions', '/api/questionnaire-plan', '/api/devices', 'openBluetoothAdapter']) {
    assert.ok(!source.includes(banned), `${rel} 不应包含 ${banned}`);
  }
}
const wxml = fs.readFileSync(path.join(__dirname, '../pages/listening/listening.wxml'), 'utf8');
for (const token of ['view.phaseText', 'view.bpmText', 'view.heartRight', 'bindtap="togglePlay"', 'bindtap="cycleStage"', 'bindtap="openEndConfirm"', 'bindtap="toggleVolume"', 'bindtap="cancelEnd"', 'bindtap="confirmEnd"', 'view.confirmLine1']) {
  assert.ok(wxml.includes(token), `播放器模板应包含：${token}`);
}
const appJson = JSON.parse(fs.readFileSync(path.join(__dirname, '../app.json'), 'utf8'));
assert.ok(appJson.pages.includes('pages/listening/listening'));
assert.ok(appJson.pages.includes('pages/player/player'), '旧播放器保留为兼容路由，不删除历史能力');

console.log('PASS: prototype listening state machine, simulated BPM, no-device skip, audio lifecycle, stage switch, volume and end confirmation');
