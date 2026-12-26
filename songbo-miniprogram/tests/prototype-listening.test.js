const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const listening = require('../utils/prototype-listening');

// ── 纯配置与本地状态机 ───────────────────────────────────────────
assert.equal(listening.LISTENING_COPY.headerTitle, '体验进行中');
assert.equal(listening.LISTENING_COPY.trackLine, '宫音《归心》   ·   主音 宫   ·   辅音 羽   ·   自然声');
assert.equal(listening.LISTENING_COPY.connectedRight, '手环已连接 · 模拟');
assert.equal(listening.LISTENING_COPY.waitingRight, '正在连接手环');
assert.equal(listening.LISTENING_COPY.disconnectedRight, '未连接手环');
assert.equal(listening.LISTENING_COPY.offlineSub, '未接入体征数据');
assert.equal(listening.LISTENING_COPY.endLabel, '结束体验');
assert.equal(listening.LISTENING_COPY.confirmLine1, '确定结束本次体验吗？');
assert.deepEqual(Array.from(listening.LISTENING_COPY.volumeOptions.map(x => x.label)), ['静音', '轻柔', '适中', '饱满']);
assert.deepEqual(Array.from(listening.LISTENING_COPY.guideOptions.map(x => x.label)), ['晨光入林', '月色沉湖', '炉火暖居', '关闭引导']);
assert.deepEqual(Array.from(listening.LISTENING_COPY.soundOptions.map(x => x.label)), ['晨光入林', '月色沉湖', '炉火暖居', '纯颂钵']);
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
assert.equal(state.totalElapsed, 0);
assert.equal(state.plannedTotalSeconds, 1080);
let view = listening.deriveView(state);
assert.equal(view.title, '静息基线');
assert.equal(view.phaseText, '1 / 3   ·   静息基线');
assert.equal(view.elapsedText, '00:00');
assert.equal(view.remainingText, '剩余  03:00');
assert.equal(view.waiting, true);
assert.equal(view.bpmText, '—');
assert.equal(view.showBpmUnit, true);
assert.equal(view.status, '等待手环信号');
assert.equal(view.heartRight, '正在连接手环', '等待态不得误报已连接');
assert.equal(view.heartSub, '等待心率信号');
assert.equal(view.guideLabel, '月色沉湖');
assert.equal(view.guideText.startsWith('你好，欢迎来到这段只属于自己的安静时光。'), true);
assert.equal(view.progress, 0);
assert.equal(listening.shouldPlayAudio(state), false, '等待/基线阶段保持安静');
assert.equal(listening.simulatedBpm(state), null);

state = listening.advance(state, 3);
view = listening.deriveView(state);
assert.equal(state.elapsed, 3);
assert.equal(state.totalElapsed, 3);
assert.equal(view.waiting, false);
assert.equal(view.bpmText, '73');
assert.equal(view.bpmValue, 73);
assert.equal(view.heartRight, '手环已连接 · 模拟');
assert.equal(view.heartSub, '静息基线采集中');
assert.equal(view.status, '正在采集基线，请安静休息');
assert.equal(listening.shouldPlayAudio(state), false, '基线阶段不播音');
state = listening.toggleRunning(state);
assert.equal(state.running, false);
assert.equal(listening.shouldPlayAudio(state), false);
assert.match(listening.deriveView(state).status, /静息基线已暂停/);
state = listening.toggleRunning(state);
assert.equal(state.running, true);

// 自动到 3:00 后进入 2/3 五音声浴；整次 elapsed 不清零。
state = listening.advance({ ...state, elapsed: 179 }, 1);
assert.equal(state.phaseId, 'bath');
assert.equal(state.elapsed, 0);
assert.equal(state.signalReady, true);
assert.equal(state.totalElapsed, 4);
assert.equal(state.running, true);
view = listening.deriveView(state);
assert.equal(view.phaseText, '2 / 3   ·   五音声浴');
assert.equal(view.bpmText, '72');
assert.equal(view.status, '静息基线已建立，开始聆听《归心》');
assert.equal(view.remainingText, '剩余  10:00');
assert.equal(listening.shouldPlayAudio(state), true);
assert.equal(listening.simulatedBpm({ ...state, elapsed: 30 }), 71);
assert.equal(listening.simulatedBpm({ ...state, elapsed: 180 }), 69);
assert.equal(listening.deriveView({ ...state, elapsed: 300 }).bpmText, '69');
assert.equal(listening.deriveView({ ...state, elapsed: 72, running: false }).status, '《归心》已暂停，轻触播放键继续');
assert.equal(listening.deriveView({ ...state, elapsed: 72 }).status, '正在聆听 · 宫音《归心》');

// 2/3 结束进入 3/3 静默收尾，音频停止，5 分钟后结束且不可复活。
state = listening.advance({ ...state, elapsed: 599 }, 1);
assert.equal(state.phaseId, 'closing');
assert.equal(state.elapsed, 0);
assert.equal(state.totalElapsed, 5);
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
assert.equal(listening.deriveView(state).status, '本次体验已完成');
assert.equal(listening.advance(state, 1).elapsed, 300, '完成后不再推进');
assert.equal(listening.toggleRunning(state).running, false, '完成后不可恢复运行');
const finishedCycle = listening.cyclePhase(state);
assert.equal(finishedCycle.finished, true);
assert.equal(finishedCycle.phaseId, 'closing');
assert.equal(finishedCycle.running, false, 'cyclePhase 不可复活完成态');
const completeSummary = listening.buildEndSummary(state);
assert.equal(completeSummary.finished, true);
assert.equal(completeSummary.completion, 1, '完成度按实际累计秒数计算，不能仅凭 finished 写死 100');
assert.equal(completeSummary.durationMinutes, 10);
// 按真实阶段时长逐段走完（不跳段）才得到 100%。
let fullRun = listening.initialState({ connected: true, guideId: 'off', volume: 60 });
fullRun = listening.advance(fullRun, 180);
fullRun = listening.advance(fullRun, 600);
fullRun = listening.advance(fullRun, 300);
assert.equal(fullRun.finished, true);
assert.equal(fullRun.totalElapsed, 1080);
assert.equal(listening.buildEndSummary(fullRun).completion, 100, '完整听完三阶段才是 100%');

// 无设备：跳过基线，阶段为 1/2；无 bpm 单位与伪造 BPM。
let offline = listening.initialState({ connected: false, guideId: 'morning' });
assert.equal(offline.phaseId, 'bath');
view = listening.deriveView(offline);
assert.equal(view.phaseText, '1 / 2   ·   五音声浴');
assert.equal(view.bpmText, '—');
assert.equal(view.showBpmUnit, false);
assert.equal(view.heartRight, '未连接手环');
assert.equal(view.heartSub, '未接入体征数据');
assert.equal(view.status, '未接入体征数据');
assert.equal(listening.shouldPlayAudio(offline), true);
assert.equal(listening.simulatedBpm(offline), null);
assert.equal(listening.deriveView({ ...offline, elapsed: 30, running: false }).status, '《归心》已暂停，轻触播放键继续');
offline = listening.advance({ ...offline, elapsed: 599 }, 1);
assert.equal(offline.phaseId, 'closing');
assert.equal(listening.shouldPlayAudio(offline), false);
assert.equal(listening.deriveView(offline).phaseText, '2 / 2   ·   静默收尾');
offline = listening.cyclePhase(offline);
assert.equal(offline.phaseId, 'bath', '无设备循环阶段不回到基线');
assert.equal(offline.running, true);

// 手动切换阶段：保留整次累计，1/3 → 2/3 → 3/3 → 1/3。
let cyc = listening.initialState({ connected: true, guideId: 'fire' });
cyc = { ...cyc, elapsed: 50, totalElapsed: 50, guideVisible: true };
cyc = listening.cyclePhase(cyc);
assert.equal(cyc.phaseId, 'bath');
assert.equal(cyc.elapsed, 0);
assert.equal(cyc.totalElapsed, 50);
assert.equal(cyc.guideVisible, false);
cyc = listening.cyclePhase(cyc);
assert.equal(cyc.phaseId, 'closing');
cyc = listening.cyclePhase(cyc);
assert.equal(cyc.phaseId, 'baseline');
assert.equal(cyc.signalReady, false);
assert.equal(listening.setVolume(cyc, 130).volume, 100);
assert.equal(listening.setVolume(cyc, -2).volume, 0);
assert.equal(listening.setVolume(cyc, 44).volume, 44);

// 所选时长贯通：自定义 15 分钟与提前结束的完成度。
let custom = listening.initialState({ connected: true, guideId: 'moon', bathMinutes: 15, closingMinutes: 5, durationMinutes: 15, durationId: 'custom-15' });
assert.equal(custom.phaseDurations.bath, 900);
assert.equal(custom.plannedTotalSeconds, 23 * 60);
assert.equal(listening.deriveView(custom).remainingText, '剩余  03:00');
custom = listening.advance(custom, 22);
const early = listening.buildEndSummary(custom);
assert.equal(early.durationMinutes, 15);
assert.equal(early.elapsedSeconds, 22);
assert.equal(early.completion, 2);
assert.equal(early.finished, false);
const offlineCustom = listening.initialState({ connected: false, bathMinutes: 15, closingMinutes: 5, durationMinutes: 15, durationId: 'custom-15' });
assert.equal(offlineCustom.plannedTotalSeconds, 20 * 60);
assert.equal(listening.deriveView(offlineCustom).remainingText, '剩余  15:00');
const lunch = listening.initialState({ connected: true, bathMinutes: 22, durationMinutes: 40, durationId: '40', isLunch: true });
assert.equal(lunch.phaseDurations.bath, 22 * 60);
assert.equal(lunch.plannedTotalSeconds, 30 * 60, '午休播放器只计可听三阶段 3+22+5=30 分钟');
assert.equal(lunch.isLunch, true);
const lunchOffline = listening.initialState({ connected: false, bathMinutes: 22, durationMinutes: 40, durationId: '40', isLunch: true });
assert.equal(lunchOffline.plannedTotalSeconds, 27 * 60, '无设备跳过基线，只计 22+5=27 分钟');
let lunchRun = listening.advance(lunch, 180);
lunchRun = listening.advance(lunchRun, 22 * 60);
lunchRun = listening.advance(lunchRun, 300);
assert.equal(lunchRun.finished, true);
assert.equal(lunchRun.totalElapsed, 1800);
assert.equal(listening.buildEndSummary(lunchRun).completion, 100, '午休三阶段完整听完应为 100%');

// ── 页面运行时：弹层、音频、持久化与异常 ─────────────────────────
function makeRuntime(app, options) {
  const opts = options || {};
  const calls = [];
  const toasts = [];
  const intervals = new Map();
  const timeouts = new Map();
  let intervalSeq = 1;
  let timeoutSeq = 1;
  let definition;
  let audioCreateCount = 0;
  const audio = {
    src: '', loop: false, volume: 0.6,
    onEnded(fn) { this._onEnded = fn; }, onError(fn) { this._onError = fn; },
    play() { calls.push(`audio.play:${this.src}`); }, pause() { calls.push('audio.pause'); },
    stop() { calls.push('audio.stop'); }, seek(v) { calls.push(`audio.seek:${v}`); },
    destroy() { calls.push('audio.destroy'); }
  };
  const storage = opts.storage || {};
  const wx = {
    getStorageSync(key) { return Object.prototype.hasOwnProperty.call(storage, key) ? JSON.parse(JSON.stringify(storage[key])) : ''; },
    setStorageSync(key, value) { storage[key] = JSON.parse(JSON.stringify(value)); },
    removeStorageSync(key) { delete storage[key]; },
    getSystemInfoSync: () => ({ statusBarHeight: 44 }),
    createInnerAudioContext() {
      audioCreateCount += 1;
      if (opts.audioInitFail) throw new Error('AUDIO_INIT_FAIL');
      return audio;
    },
    showToast(opts2) { toasts.push(opts2); calls.push(`toast:${opts2.title}`); },
    navigateBack() { calls.push('navigateBack'); },
    redirectTo(opts2) { calls.push(`redirectTo:${opts2.url}`); },
    reLaunch(opts2) { calls.push(`reLaunch:${opts2.url}`); },
    navigateTo(opts2) { calls.push(`navigateTo:${opts2.url}`); },
    switchTab(opts2) { calls.push(`switchTab:${opts2.url}`); },
    request() { throw new Error('listening page must not call wx.request'); }
  };
  if (opts.audioInitFail) wx.createInnerAudioContext = () => { audioCreateCount += 1; throw new Error('AUDIO_INIT_FAIL'); };
  global.wx = wx;
  const runtime = {
    app, calls, toasts, intervals, timeouts, storage, audio, wx,
    get audioCreateCount() { return audioCreateCount; },
    Page: p => { definition = p; },
    getApp: () => app,
    getCurrentPages: () => [{ route: 'pages/devices/devices' }, { route: 'pages/listening/listening' }],
    setInterval(fn, ms) { const id = intervalSeq++; intervals.set(id, { fn, ms, cleared: false }); return id; },
    clearInterval(id) { const item = intervals.get(id); if (item) item.cleared = true; },
    setTimeout(fn, ms) { const id = timeoutSeq++; timeouts.set(id, { fn, ms, cleared: false }); return id; },
    clearTimeout(id) { const item = timeouts.get(id); if (item) item.cleared = true; },
    require: request => {
      if (request === '../../utils/prototype-listening') return listening;
  if (request === '../../utils/prototype-persistence') return require('../utils/prototype-persistence');
  if (request === '../../utils/prototype-audio-config') return require('../utils/prototype-audio-config');
  if (request === '../../utils/prototype-player-fit') return require('../utils/prototype-player-fit');
      throw new Error(`unexpected require ${request}`);
    }
  };
  if (opts.audioInitFail) wx.createInnerAudioContext = () => { audioCreateCount += 1; throw new Error('AUDIO_INIT_FAIL'); };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../pages/listening/listening.js'), 'utf8'), runtime, { filename: 'listening.js' });
  const page = { ...definition, data: JSON.parse(JSON.stringify(definition.data)), setData(v) { this.data = { ...this.data, ...v }; } };
  function liveTimers() { return Array.from(intervals.values()).filter(item => !item.cleared); }
  function liveTimeouts() { return Array.from(timeouts.values()).filter(item => !item.cleared); }
  function tick() { const items = liveTimers(); assert.equal(items.length, 1); items[0].fn(); }
  return { runtime, page, calls, toasts, intervals, timeouts, audio, tick, liveTimers, liveTimeouts };
}

const CONNECTED_PLAN = { guideId: 'moon', bathMinutes: 10, nominalBaselineMinutes: 3, closingMinutes: 5, durationMinutes: 10, durationId: '10', isLunch: false, totalMinutesConnected: 18, totalMinutesOffline: 15 };

// 已连接模拟手环：等待→基线→声浴→暂停/恢复→收尾→完成→弹层→结束。
{
  const app = { globalData: { devices: { connected: true, simulated: true, synced: true }, plan: { ...CONNECTED_PLAN }, session: {} } };
  const rt = makeRuntime(app, { storage: {} });
  rt.page.onLoad();
  assert.equal(rt.page.data.statusBarHeight, 44);
  assert.equal(rt.page.data.view.title, '静息基线');
  assert.equal(rt.page.data.view.bpmText, '—');
  assert.equal(rt.page.data.view.heartRight, '正在连接手环');
  assert.equal(rt.page.data.view.guideLabel, '月色沉湖');
  assert.equal(rt.audio.src, '/assets/audio/bowl-gong.mp3');
  assert.equal(rt.audio.loop, true);
  assert.equal(rt.audio.volume, 0.6);
  assert.equal(rt.liveTimers().length, 1);
  assert.equal(rt.liveTimers()[0].ms, 1000);
  assert.equal(rt.page._playing, false);
  assert.equal(rt.calls.includes('audio.play:/assets/audio/bowl-gong.mp3'), false, '等待基线阶段不播音');
  assert.equal(rt.runtime.storage.songbo_prototype_active_session_v1.state.phaseId, 'baseline', '进行中会话应持久化');

  rt.tick(); rt.tick();
  assert.equal(rt.page.data.view.bpmText, '—');
  rt.tick();
  assert.equal(rt.page.data.view.bpmText, '73');
  assert.equal(rt.page.data.view.waiting, false);
  assert.equal(rt.calls.some(x => x.startsWith('audio.play')), false);

  rt.page.togglePlay();
  assert.equal(rt.page.data.view.paused, true);
  assert.equal(rt.page.data.view.running, false);
  assert.match(rt.page.data.view.status, /静息基线已暂停/);
  assert.equal(rt.liveTimers().length, 0);
  rt.page.togglePlay();
  assert.equal(rt.page.data.view.running, true);
  assert.equal(rt.liveTimers().length, 1);
  assert.equal(rt.calls.some(x => x.startsWith('audio.play')), false, '基线恢复仍不播音');

  // 直接进入声浴阶段，验证开始播音、暂停与恢复不重置。
  rt.page._state = { ...rt.page._state, phaseId: 'bath', elapsed: 0, signalReady: true };
  rt.page.renderView();
  rt.page.syncAudio(true);
  assert.equal(rt.page._playing, true);
  assert.equal(rt.calls.filter(x => x === 'audio.play:/assets/audio/bowl-gong.mp3').length, 1);
  const beforePause = rt.calls.filter(x => x === 'audio.stop' || x.startsWith('audio.seek:')).length;
  rt.page.togglePlay();
  assert.equal(rt.page.data.view.paused, true);
  assert.equal(rt.liveTimers().length, 0);
  assert.equal(rt.page._playing, false);
  rt.page.togglePlay();
  assert.equal(rt.page.data.view.running, true);
  assert.equal(rt.liveTimers().length, 1);
  assert.equal(rt.calls.filter(x => x === 'audio.stop' || x.startsWith('audio.seek:')).length, beforePause, '暂停恢复不得重新 seek/stop');
  assert.equal(rt.calls.filter(x => x === 'audio.play:/assets/audio/bowl-gong.mp3').length, 2);

  // 音量抽屉：草稿取消不生效，完成才生效。
  rt.page.openSheet('volume');
  assert.equal(rt.page.data.activeSheet, 'volume');
  assert.equal(rt.page.data.showVolume, true);
  assert.equal(rt.page.data.sheetTitle, '音量');
  assert.deepEqual(Array.from(rt.page.data.sheetOptions.map(x => x.label)), ['静音', '轻柔', '适中', '饱满']);
  assert.equal(rt.page.data.sheetSelectedId, 'normal');
  rt.page.selectSheetOption({ currentTarget: { dataset: { id: 'full' } } });
  rt.page.closeSheet();
  assert.equal(rt.page.data.view.volume, 60, '关闭抽屉不应用草稿');
  rt.page.openSheet('volume');
  rt.page.selectSheetOption({ currentTarget: { dataset: { id: 'full' } } });
  rt.page.completeSheet();
  assert.equal(rt.page.data.view.volume, 85);
  assert.equal(rt.page.data.activeSheet, '');
  assert.equal(rt.audio.volume, 0.85);
  rt.page.toggleVolume();
  assert.equal(rt.page.data.showVolume, true);
  rt.page.closeSheet();

  // 开场引导抽屉：切换后出现无标题字幕卡、换源；完成后自动回纯颂钵。
  rt.page.openSheet('guide');
  assert.equal(rt.page.data.sheetTitle, '开场引导');
  assert.deepEqual(Array.from(rt.page.data.sheetOptions.map(x => x.label)), ['晨光入林', '月色沉湖', '炉火暖居', '关闭引导']);
  assert.equal(rt.page.data.sheetSelectedId, 'moon');
  rt.page.selectSheetOption({ currentTarget: { dataset: { id: 'fire' } } });
  rt.page.completeSheet();
  assert.equal(rt.page.data.view.guideVisible, true);
  assert.equal(rt.page.data.view.guideId, 'fire');
  assert.equal(rt.page.data.view.guideLabel, '炉火暖居');
  assert.equal(rt.audio.src, '/assets/audio/guide-fire.mp3');
  assert.equal(rt.liveTimeouts().length, 0, '真实 onEnded 可用时不再用固定 8 秒计时器');
  assert.equal(typeof rt.audio._onEnded, 'function');
  rt.audio._onEnded();
  assert.equal(rt.page.data.view.guideVisible, false);
  assert.equal(rt.audio.src, '/assets/audio/bowl-gong.mp3', '开场结束自动续播纯颂钵');

  // 切换声音抽屉：四个选项，实际换源。
  rt.page.openSheet('sound');
  assert.equal(rt.page.data.sheetTitle, '切换声音');
  assert.deepEqual(Array.from(rt.page.data.sheetOptions.map(x => x.label)), ['晨光入林', '月色沉湖', '炉火暖居', '纯颂钵']);
  assert.equal(rt.page.data.sheetSelectedId, 'bowl');
  rt.page.selectSheetOption({ currentTarget: { dataset: { id: 'moon' } } });
  rt.page.completeSheet();
  assert.equal(rt.page.data.view.soundId, 'moon');
  assert.equal(rt.audio.src, '/assets/audio/guide-moon.mp3');
  rt.page.openSheet('sound');
  rt.page.selectSheetOption({ currentTarget: { dataset: { id: 'bowl' } } });
  rt.page.completeSheet();
  assert.equal(rt.audio.src, '/assets/audio/bowl-gong.mp3');
  rt.page.openSheet('guide');
  rt.page.selectSheetOption({ currentTarget: { dataset: { id: 'off' } } });
  rt.page.completeSheet();
  assert.equal(rt.page.data.view.guideVisible, false);
  assert.equal(rt.page.data.view.guideId, 'off');

  // 阶段切换：声浴→收尾停止播音；结束确认取消后不重播。
  rt.page.cycleStage();
  assert.equal(rt.page.data.view.phaseId, 'closing');
  assert.equal(rt.page._playing, false);
  assert.equal(rt.liveTimers().length, 1);
  rt.page.cycleStage();
  assert.equal(rt.page.data.view.phaseId, 'baseline');
  rt.page.cycleStage();
  assert.equal(rt.page.data.view.phaseId, 'bath');
  rt.page.syncAudio(true);
  const beforeEnd = rt.calls.filter(x => x === 'audio.stop' || x.startsWith('audio.seek:')).length;
  rt.page.openEndConfirm();
  assert.equal(rt.page.data.showEndConfirm, true);
  assert.equal(rt.liveTimers().length, 0);
  rt.page.cancelEnd();
  assert.equal(rt.page.data.showEndConfirm, false);
  assert.equal(rt.calls.filter(x => x === 'audio.stop' || x.startsWith('audio.seek:')).length, beforeEnd, '取消结束不重置播放进度');
  assert.equal(rt.liveTimers().length, 1);
  rt.page.confirmEnd();
  assert.equal(app.globalData.lastPrototypeSession.durationMinutes, 10);
  assert.equal(app.globalData.lastPrototypeSession.connected, true);
  assert.equal(rt.runtime.storage.songbo_prototype_last_session_v1.phaseId, rt.page._state.phaseId);
  assert.equal(rt.runtime.storage.songbo_prototype_active_session_v1, undefined, '结束后清理进行中会话');
  assert.ok(rt.calls.includes('redirectTo:/pages/review/review'));
  assert.equal(rt.liveTimers().length, 0);
  assert.equal(rt.calls.some(x => x === 'audio.pause'), true);
  rt.page.onUnload();
}

// 方案页选中的开场引导：连接手环时基线保持安静，进入五音声浴自动播引导，onEnded 后切回颂钵。
{
  const app = { globalData: { devices: { connected: true, simulated: true, synced: true }, plan: { ...CONNECTED_PLAN, guideId: 'fire' }, session: {} } };
  const rt = makeRuntime(app, { storage: {} });
  rt.page.onLoad();
  assert.equal(rt.page._state.guideQueued, true);
  assert.equal(rt.page.data.view.guideVisible, false, '基线阶段不显示也不播放开场引导');
  assert.equal(rt.audio.src, '/assets/audio/bowl-gong.mp3');
  assert.equal(rt.calls.some(x => x.startsWith('audio.play')), false);
  rt.page._state = { ...rt.page._state, elapsed: 179, signalReady: true, totalElapsed: 179 };
  rt.page.renderView();
  rt.tick();
  assert.equal(rt.page.data.view.phaseId, 'bath');
  assert.equal(rt.page.data.view.guideVisible, true);
  assert.equal(rt.page.data.view.guideId, 'fire');
  assert.equal(rt.audio.src, '/assets/audio/guide-fire.mp3');
  assert.equal(rt.audio.loop, false, '引导只播一遍');
  assert.equal(rt.page._playing, true);
  assert.equal(rt.liveTimeouts().length, 0, '有 onEnded 时不使用固定时长定时器');
  rt.audio._onEnded();
  assert.equal(rt.page.data.view.guideVisible, false);
  assert.equal(rt.audio.src, '/assets/audio/bowl-gong.mp3');
  assert.equal(rt.audio.loop, true, '回切颂钵后循环播放');
  rt.page.onUnload();
}

// 无设备播放：bpm 单位隐藏、1/2 阶段、实际播音、离线 summary。
{
  const app = { globalData: { devices: { connected: false, simulated: false, synced: false, skipped: true }, plan: { ...CONNECTED_PLAN, guideId: 'off', durationId: 'custom-15', durationMinutes: 15, bathMinutes: 15 }, session: {} } };
  const rt = makeRuntime(app, { storage: {} });
  rt.page.onLoad();
  assert.equal(rt.page.data.view.heartRight, '未连接手环');
  assert.equal(rt.page.data.view.heartSub, '未接入体征数据');
  assert.equal(rt.page.data.view.bpmText, '—');
  assert.equal(rt.page.data.view.showBpmUnit, false);
  assert.equal(rt.page.data.view.phaseText, '1 / 2   ·   五音声浴');
  assert.equal(rt.page._state.phaseDurations.bath, 900);
  assert.equal(rt.page._playing, true);
  assert.equal(rt.audio.src, '/assets/audio/bowl-gong.mp3');
  assert.equal(rt.liveTimers().length, 1);
  rt.page.openEndConfirm();
  rt.page.confirmEnd();
  const summary = app.globalData.lastPrototypeSession;
  assert.equal(summary.connected, false);
  assert.equal(summary.durationMinutes, 15);
  assert.equal(summary.bathMinutes, 15);
  assert.equal(summary.completion, 0);
  rt.page.onUnload();
}

// 音频初始化抛错：不冒泡、暂停计时、显示错误并可重试。
{
  const app = { globalData: { devices: { connected: false, skipped: true }, plan: { ...CONNECTED_PLAN }, session: {} } };
  const rt = makeRuntime(app, { storage: {}, audioInitFail: true });
  assert.doesNotThrow(() => rt.page.onLoad());
  assert.equal(rt.page.data.audioError, true);
  assert.match(rt.page.data.audioErrorMessage, /音频/);
  assert.equal(rt.page.data.view.running, false);
  assert.equal(rt.liveTimers().length, 0);
  assert.match(rt.toasts[rt.toasts.length - 1].title, /音频暂不可用/);
  rt.runtime.audio._onError = () => {};
  // 模拟恢复后重试（同一个测试运行时里让创建音频恢复成功）。
  rt.runtime.wx.createInnerAudioContext = () => rt.audio;
  rt.page.retryAudio();
  assert.equal(rt.page.data.audioError, false);
  assert.equal(rt.page.data.view.running, true);
  assert.equal(rt.page._playing, true);
  assert.equal(rt.liveTimers().length, 1);
  // 播放中 onError：停止计时并进入暂停态。
  rt.audio._onError(new Error('PLAY_FAIL'));
  assert.equal(rt.page.data.audioError, true);
  assert.equal(rt.page.data.view.running, false);
  assert.equal(rt.liveTimers().length, 0);
  rt.page.onUnload();
}

// 持久化恢复：同计划重新进入播放器恢复到上次 elapsed/totalElapsed。
{
  const storage = {
    songbo_prototype_devices_v1: { heartRate: false, connected: true, simulated: true, consent: true, synced: true, skipped: false, battery: 86, dataMode: 'simulated_device' },
    songbo_prototype_plan_v1: { ...CONNECTED_PLAN }
  };
  const app1 = { globalData: { devices: { connected: true, simulated: true, synced: true }, plan: { ...CONNECTED_PLAN }, session: {} } };
  const rt1 = makeRuntime(app1, { storage });
  rt1.page.onLoad();
  rt1.page._state = { ...rt1.page._state, phaseId: 'bath', elapsed: 123, totalElapsed: 306, signalReady: true };
  rt1.page.renderView();
  rt1.page.onHide();
  rt1.page.onUnload();
  const app2 = { globalData: {} };
  const rt2 = makeRuntime(app2, { storage });
  rt2.page.onLoad();
  assert.equal(app2.globalData.devices.connected, true, '冷启动后设备连接/同意状态应恢复');
  assert.equal(rt2.page.data.view.phaseId, 'bath');
  assert.equal(rt2.page.data.view.elapsed, 123);
  assert.equal(rt2.page._state.totalElapsed, 306);
  assert.equal(rt2.page._playing, true);
  rt2.page.onUnload();
}

// 静态边界：无网络/旧播放器；抽屉、字幕、错误条均在模板中。
for (const rel of ['../pages/listening/listening.js', '../utils/prototype-listening.js']) {
  const source = fs.readFileSync(path.join(__dirname, rel), 'utf8');
  for (const banned of ['wx.request', 'utils/api', '/api/sessions', '/api/questionnaire-plan', '/api/devices', 'openBluetoothAdapter']) {
    assert.ok(!source.includes(banned), `${rel} 不应包含 ${banned}`);
  }
}
const wxml = fs.readFileSync(path.join(__dirname, '../pages/listening/listening.wxml'), 'utf8');
for (const token of ['view.phaseText', 'view.bpmText', 'view.heartRight', 'bindtap="togglePlay"', 'bindtap="openEndConfirm"', 'bindtap="toggleVolume"', 'bindtap="cancelEnd"', 'bindtap="confirmEnd"', 'view.confirmLine1', 'activeSheet', 'sheetOptions', 'completeSheet', 'player-guide-body', 'view.showBpmUnit', 'retryAudio']) {
  assert.ok(wxml.includes(token), `播放器模板应包含：${token}`);
}
assert.ok(!wxml.includes('bindtap="cycleStage"'), '普通用户不得通过点击进度时间无提示跳过阶段');
const appJson = JSON.parse(fs.readFileSync(path.join(__dirname, '../app.json'), 'utf8'));
assert.ok(appJson.pages.includes('pages/listening/listening'));
assert.ok(!appJson.pages.includes('pages/player/player'), '旧播放器移出原型路由');

console.log('PASS: prototype listening state machine, drawers/audio switching, persistence, error handling and no-network boundary');
