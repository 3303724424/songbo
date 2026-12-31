const assert = require('node:assert/strict');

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

require('node:test')('播放器显示实际数据来源，暂停后继续基线且不重播开场语音', async () => {
  const gd = { session: { mode: 'questionnaire', dataMode: 'questionnaire', guideId: 'moon' } };
  const { load, storage, routes } = require('./page-fixture')(gd);
  const p = load('listening');
  assert.match(p.data.fitStyle, /scale/);
  p.onResize({ size: { windowWidth: 375, windowHeight: 812 } });
  assert.equal(p.data.fitStyle, '');
  p.renderView();
  assert.equal(p.data.view.title, '个性化定制颂钵');
  assert.equal(p.data.view.showBpmUnit, false);
  p.toggleGuide();
  assert.match(p.data.view.guideText, /月色沉湖/);
  gd.session.dataMode = 'real_device';
  p.renderView();
  assert.equal(p.data.view.heartRight, '等待心率数据');
  p.setData({ heartRate: 72, paused: false, backendState: 'baseline_collecting' });
  p.renderView();
  assert.equal(p.data.view.showBpmUnit, true);
  assert.equal(p.data.view.bpmText, '72');
  const events = [];
  p.pageActive = true;
  p.sessionId = 's1';
  p.audioKind = 'guide';
  p.baselineGuideEnded = true;
  p.audio = { play() { events.push('voice'); }, stop() {} };
  p.calibrationAudio = { pause() { events.push('pause'); }, play() { events.push('bowl'); }, destroy() {}, stop() {} };
  p.backgroundAudio = { pause() {}, play() { events.push('background'); }, stop() {}, destroy() {}, setVolume(v) { this.volume = v; } };
  await p.togglePlay();
  assert.equal(p.data.paused, true);
  await p.togglePlay();
  assert.deepEqual(events, ['pause', 'bowl', 'background']);
  const original = global.setTimeout;
  let timeout;
  try {
    global.setTimeout = (fn, ms) => { timeout = { fn, ms }; };
    p.toggleVolume();
    for (const kind of ['bowl', 'background']) {
      p.onVolumeChange({ currentTarget: { dataset: { kind } }, detail: { value: 52 } });
      assert.equal(storage['songbo_' + kind + '_volume'], .52);
    }
    assert.equal(p.backgroundAudio.volume, .52);
    assert.equal(p.calibrationAudio.volume, .52);
    assert.equal(timeout.ms, 5000);
    timeout.fn();
    assert.equal(p.data.showVolume, false);
  } finally { global.setTimeout = original; }
  p.sessionId = null;
  p.openEndConfirm();
  p.cancelEnd();
  assert.equal(p.data.showEndConfirm, false);
  await Promise.all([p.confirmEnd(), p.confirmEnd()]);
  assert.deepEqual(routes, ['/pages/review/review']);
});

const fs = require('node:fs');
const path = require('node:path');

function freshFixture(gd) {
  for (const id of ['../utils/backend-listening-controller', '../utils/backend-player-controller']) {
    delete require.cache[require.resolve(id)];
  }
  return require('./page-fixture')(gd);
}

function installAudioStub(wx) {
  const created = [];
  wx.createInnerAudioContext = () => {
    const audio = {
      src: '', loop: false, volume: 1, plays: 0, pauses: 0, stops: 0, destroyed: false,
      play() { this.plays++; },
      pause() { this.pauses++; },
      stop() { this.stops++; },
      destroy() { this.destroyed = true; },
      onCanplay() {}, onPlay() {}, onPause() {}, onWaiting() {}, onEnded() {}, onError() {}, onTimeUpdate() {}
    };
    created.push(audio);
    return audio;
  };
  return created;
}

function installCompanionStub(wx) {
  wx.request = options => {
    if (String(options.url).includes('/api/companion/')) {
      const kind = String(options.url).includes('nature') ? 'nature' : 'story';
      options.success({ statusCode: 200, data: { items: [{ index: 0, title: kind, sizeBytes: 1000 }] } });
      return;
    }
    throw new Error('Unexpected request ' + options.url);
  };
  wx.downloadFile = options => options.success({ statusCode: 200, tempFilePath: 'local-' + Math.random() + '.mp3' });
}

require('node:test')('体验进行中页模板静态接线：静音胶囊、音量键、换引导键与两个底部面板', () => {
  const wxml = fs.readFileSync(path.join(__dirname, '../pages/listening/listening.wxml'), 'utf8');
  const wxss = fs.readFileSync(path.join(__dirname, '../pages/listening/listening.wxss'), 'utf8');
  const outputTag = (wxml.match(/<view class="player-output-pill[^>]*>/) || [''])[0];
  assert.match(outputTag, /bindtap="toggleMute"/);
  assert.match(outputTag, /aria-label="[^"]*静音/);
  assert.equal(/选择音量/.test(outputTag), false, '顶部胶囊必须控制静音，不再提示选择音量');
  const leftTag = (wxml.match(/<view id="player-guide-btn"[^>]*>/) || [''])[0];
  assert.match(leftTag, /bindtap="toggleVolume"/);
  assert.match(leftTag, /aria-label="调节音量"/);
  assert.equal(/toggleGuide/.test(leftTag), false, '左下小圆键不再切换开场引导');
  const rightTag = (wxml.match(/<view id="player-sound-btn"[^>]*>/) || [''])[0];
  assert.match(rightTag, /bindtap="openGuidePicker"/);
  assert.match(rightTag, /aria-label="更换开场引导"/);
  assert.equal(/switchSound/.test(wxml), false, '右键不再绑定旧背景声开关');
  assert.equal(/backgroundMuted/.test(wxml), false);
  assert.match(wxml, /class="player-sheet player-volume-panel"/);
  assert.match(wxml, /wx:if="\{\{showGuidePicker\}\}" class="player-sheet-mask" bindtap="closeGuidePicker"/);
  assert.match(wxml, /class="player-sheet player-guide-panel"/);
  assert.match(wxml, /bindtap="chooseGuide"/);
  assert.match(wxss, /\.player-output-pill\.is-muted/);
  assert.match(wxss, /\.player-guide-panel/);
});

require('node:test')('顶部静音开关将主音频、引导/校准与多路背景归零且不暂停不改计时', async () => {
  const gd = { session: { mode: 'questionnaire', dataMode: 'questionnaire', guideId: 'moon' } };
  const { load } = freshFixture(gd);
  const p = load('listening');
  const created = installAudioStub(global.wx);
  installCompanionStub(global.wx);
  p.pageActive = true;
  p.experienceEnded = false;
  p.backgroundKind = 'mixed';
  p.backgroundVolume = 0.4;
  await p.startBackground();
  const backgroundTracks = created.slice();
  assert.equal(backgroundTracks.length, 2, '混合背景必须创建两路音轨');
  assert.ok(backgroundTracks.every(track => track.volume === 0.4));

  p.bowlVolume = 0.8;
  p.baselineGuideEnded = false;
  p.audioKind = 'guide';
  p.audio = { volume: 0.8, plays: 0, pauses: 0, stops: 0, play() { this.plays++; }, pause() { this.pauses++; }, stop() { this.stops++; } };
  p.calibrationAudio = { volume: 0.8 * 0.57, plays: 0, pauses: 0, stops: 0, play() { this.plays++; }, pause() { this.pauses++; }, stop() { this.stops++; }, destroy() {} };
  p.data.paused = false;
  p.playing = true;
  p.data.elapsedText = '01:23';
  p.data.remaining = '08:37';
  p.data.progressPercent = 42;

  p.toggleMute();
  assert.equal(p.data.muted, true);
  assert.equal(p.audio.volume, 0, '主引导/颂钵音频必须静音');
  assert.equal(p.calibrationAudio.volume, 0, '基线校准音频必须静音');
  assert.ok(backgroundTracks.every(track => track.volume === 0), '多路背景声必须全部静音');
  assert.equal(p.audio.pauses + p.audio.stops, 0, '静音不得用暂停/停止冒充');
  assert.equal(p.calibrationAudio.pauses + p.calibrationAudio.stops, 0);
  assert.ok(backgroundTracks.every(track => track.pauses === 0 && track.stops === 0));
  assert.equal(p.data.paused, false);
  assert.equal(p.playing, true);
  assert.deepEqual([p.data.elapsedText, p.data.remaining, p.data.progressPercent], ['01:23', '08:37', 42]);

  p.audio = null;
  const newAudio = p.ensureAudio();
  assert.equal(newAudio.volume, 0, '静音期间新建主音频仍保持 0');
  p.backgroundAudio = null;
  p.backgroundStarted = false;
  p.backgroundKind = 'mixed';
  const mark = created.length;
  await p.startBackground();
  const mutedBackgroundTracks = created.slice(mark);
  assert.equal(mutedBackgroundTracks.length, 2);
  assert.ok(mutedBackgroundTracks.every(track => track.volume === 0), '静音期间新创建背景音轨仍为 0');

  p.toggleMute();
  assert.equal(p.data.muted, false);
  assert.equal(newAudio.volume, 0.8, '取消静音恢复主音频设定音量');
  assert.ok(Math.abs(p.calibrationAudio.volume - 0.8 * 0.57) < 1e-9, '取消静音恢复校准音频原有比例');
  assert.ok(mutedBackgroundTracks.every(track => track.volume === 0.4), '取消静音恢复背景声设定音量');
});

require('node:test')('静音期间调节总音量仅更新设定值，取消静音后按新设定恢复', () => {
  const gd = { session: { mode: 'questionnaire', dataMode: 'questionnaire', guideId: 'moon' } };
  const { load, storage } = freshFixture(gd);
  const p = load('listening');
  p.pageActive = true;
  p.audio = { volume: 0.8, play() {}, pause() {}, stop() {} };
  p.audioKind = 'bowl';
  p.calibrationAudio = { volume: 0.8, stop() {}, destroy() {} };
  p.backgroundAudio = { volume: 0.4, play() {}, pause() {}, stop() {}, destroy() {}, setVolume(value) { this.volume = value; } };
  p.bowlVolume = 0.8;
  p.backgroundVolume = 0.4;
  p.baselineGuideEnded = true;
  p.data.paused = false;
  p.toggleMute();
  assert.equal(p.data.muted, true);
  assert.equal(p.audio.volume, 0);
  assert.equal(p.backgroundAudio.volume, 0);
  try {
    p.onVolumeChange({ currentTarget: { dataset: { kind: 'bowl' } }, detail: { value: 35 } });
    p.onVolumeChange({ currentTarget: { dataset: { kind: 'background' } }, detail: { value: 22 } });
    assert.equal(p.bowlVolume, 0.35);
    assert.equal(storage.songbo_bowl_volume, 0.35);
    assert.equal(p.data.bowlVolumePercent, 35);
    assert.equal(p.backgroundVolume, 0.22);
    assert.equal(storage.songbo_background_volume, 0.22);
    assert.equal(p.data.backgroundVolumePercent, 22);
    assert.equal(p.audio.volume, 0, '静音时调高设定值不得实际出声');
    assert.equal(p.calibrationAudio.volume, 0);
    assert.equal(p.backgroundAudio.volume, 0);
  } finally {
    clearTimeout(p.volumeHideTimer);
    p.volumeHideTimer = null;
  }
  p.toggleMute();
  assert.equal(p.data.muted, false);
  assert.equal(p.audio.volume, 0.35);
  assert.equal(p.calibrationAudio.volume, 0.35);
  assert.equal(p.backgroundAudio.volume, 0.22);
});

require('node:test')('开场引导选择器白名单更新，引导阶段切换音源且遵循播放/暂停状态', () => {
  const gd = { session: { mode: 'questionnaire', dataMode: 'questionnaire', guideId: 'moon' }, plan: { guideId: 'moon' } };
  const { load, app } = freshFixture(gd);
  const p = load('listening');
  p.pageActive = true;
  p.promptIfNotPlaying = () => {};
  p.openGuidePicker();
  assert.equal(p.data.showGuidePicker, true);
  assert.deepEqual(Array.from(p.data.guideChoices.map(item => item.label)), ['晨光入林', '月色沉湖', '炉火暖居', '随机组合']);
  assert.equal(p.data.guideChoices.find(item => item.selected).id, 'moon');
  p.closeGuidePicker();
  assert.equal(p.data.showGuidePicker, false);

  p.openGuidePicker();
  p.chooseGuide({ currentTarget: { dataset: { id: 'bogus' } } });
  assert.equal(app.globalData.session.guideId, 'moon', '非法引导 id 必须忽略');
  assert.equal(app.globalData.plan.guideId, 'moon');

  const bowlAudio = { src: 'bowl.mp3', volume: 0.7, plays: 0, pauses: 0, stops: 0, play() { this.plays++; }, pause() { this.pauses++; }, stop() { this.stops++; } };
  p.audio = bowlAudio;
  p.audioKind = 'bowl';
  p.data.paused = false;
  p.data.elapsedText = '02:00';
  p.data.remaining = '08:00';
  p.data.progressPercent = 20;
  p.openGuidePicker();
  p.chooseGuide({ currentTarget: { dataset: { id: 'fire' } } });
  assert.equal(app.globalData.session.guideId, 'fire');
  assert.equal(app.globalData.plan.guideId, 'fire');
  assert.equal(p.audio, bowlAudio);
  assert.equal(bowlAudio.src, 'bowl.mp3', '颂钵阶段不得替换当前音频');
  assert.equal(bowlAudio.plays, 0);
  assert.equal(p.data.paused, false);
  assert.deepEqual([p.data.elapsedText, p.data.remaining, p.data.progressPercent], ['02:00', '08:00', 20]);
  assert.equal(p.data.showGuidePicker, false);
  assert.equal(p.data.guideChoices.find(item => item.selected).id, 'fire');
  assert.match(p.data.view.guideText, /炉火暖居/);

  const guideAudio = { src: 'old-guide', volume: 0.6, plays: 0, pauses: 0, stops: 0, play() { this.plays++; }, pause() { this.pauses++; }, stop() { this.stops++; } };
  p.audio = guideAudio;
  p.audioKind = 'guide';
  p.bowlVolume = 0.6;
  p.data.paused = false;
  p.playing = true;
  p.openGuidePicker();
  p.chooseGuide({ currentTarget: { dataset: { id: 'morning' } } });
  assert.equal(app.globalData.session.guideId, 'morning');
  assert.match(guideAudio.src, /\/api\/audio\/guide\/morning$/);
  assert.equal(guideAudio.plays, 1, '正在播放引导时应立即切换到新引导');
  assert.equal(guideAudio.volume, 0.6, '切换引导时维持原有有效音量');

  p.data.paused = true;
  p.playing = false;
  p.openGuidePicker();
  p.chooseGuide({ currentTarget: { dataset: { id: 'random' } } });
  assert.equal(app.globalData.session.guideId, 'random');
  assert.match(guideAudio.src, /\/api\/audio\/guide\/random$/);
  assert.equal(guideAudio.plays, 1, '暂停中的引导切换后不得强制恢复播放');

  p.toggleMute();
  p.data.paused = false;
  p.playing = true;
  p.openGuidePicker();
  p.chooseGuide({ currentTarget: { dataset: { id: 'moon' } } });
  assert.equal(app.globalData.session.guideId, 'moon');
  assert.match(guideAudio.src, /\/api\/audio\/guide\/moon$/);
  assert.equal(guideAudio.plays, 2);
  assert.equal(guideAudio.volume, 0, '静音期间切换引导仍保持 0');
  p.toggleMute();
  assert.equal(guideAudio.volume, 0.6, '取消静音后恢复引导音量');
});
