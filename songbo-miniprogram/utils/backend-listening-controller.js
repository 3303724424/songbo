const app = getApp();
const { computePlayerFit } = require('./prototype-player-fit');
const proto = require('./prototype-listening');
const core = require('./backend-player-controller');

function clock(seconds) {
  const n = Math.max(0, Math.floor(Number(seconds) || 0));
  return `${String(Math.floor(n / 60)).padStart(2, '0')}:${String(n % 60).padStart(2, '0')}`;
}

function elapsedFromText(text) {
  const match = /^(\d+):(\d{2})$/.exec(String(text || ''));
  return match ? Number(match[1]) * 60 + Number(match[2]) : null;
}

function closestVolumeId(value) {
  const percent = Math.max(0, Math.min(100, Number(value) || 0));
  let best = proto.LISTENING_COPY.volumeOptions[2];
  let distance = Infinity;
  proto.LISTENING_COPY.volumeOptions.forEach(option => {
    const d = Math.abs(option.value - percent);
    if (d < distance) { distance = d; best = option; }
  });
  return best.id;
}

function sheetOptions(kind, selectedId) {
  if (kind === 'volume') {
    return proto.LISTENING_COPY.volumeOptions.map(item => ({ id: item.id, label: item.label, selected: item.id === selectedId }));
  }
  if (kind === 'guide') {
    return proto.LISTENING_COPY.guideOptions.map(item => ({ id: item.id, label: item.label, selected: item.id === selectedId }));
  }
  return proto.LISTENING_COPY.soundOptions.map(item => ({ id: item.id, label: item.label, selected: item.id === selectedId }));
}

// 后端继续负责会话、音频、计时与干预；这里把后端运行态转换为原型的视图字段，
// 保持原稿的标题、状态卡、按钮、抽屉与文案，不把后端原始状态名直接暴露到界面。
function view(page) {
  const session = app.globalData.session || {};
  const monitoring = ['simulated_device', 'real_device'].includes(session.dataMode);
  const connected = monitoring;
  const hasSession = Boolean(session.backendSessionId || session.mode === 'customized' || session.mode === 'questionnaire');
  const heartRate = Number(page.data.heartRate);
  const hasHeart = monitoring && Number.isFinite(heartRate) && heartRate > 0;
  const elapsed = elapsedFromText(page.data.elapsedText);
  const rawElapsed = elapsed !== null ? elapsed : Math.max(0, Number(session.elapsedSeconds) || 0);
  const durationMinutes = Math.max(1, Number(session.durationMinutes) || 10);
  const phaseId = connected
    && ['baseline_collecting', 'steady', 'relaxation_suggested', 'idle', ''].includes(page.data.backendState || '')
    ? 'baseline' : 'bath';
  const finished = ['post_session', 'ended'].includes(page.data.backendState || '');
  const running = hasSession ? (!page.data.paused && !finished) : true;
  const phaseElapsed = connected && phaseId === 'bath' ? Math.max(0, rawElapsed - 180) : rawElapsed;
  const pseudo = {
    connected, phaseId, elapsed: phaseElapsed, totalElapsed: rawElapsed, running, finished,
    signalReady: hasHeart, guideId: page.guideId || (app.globalData.plan || {}).guideId || 'morning',
    soundId: page.soundId || 'bowl', volume: Math.round((Number(page.bowlVolume) || 0.6) * 100),
    phaseDurations: { baseline: 180, bath: durationMinutes * 60, closing: 300 }
  };
  const derived = proto.deriveView(pseudo);
  const bpmText = connected ? (hasHeart ? String(Math.round(heartRate)) : '—') : '—';
  return {
    ...derived,
    title: derived.title,
    trackLine: proto.LISTENING_COPY.trackLine,
    bpmText,
    showBpmUnit: connected,
    heartRight: connected
      ? (session.dataMode === 'real_device' ? '手环已连接 · 真实' : proto.LISTENING_COPY.connectedRight)
      : proto.LISTENING_COPY.disconnectedRight,
    heartSub: connected
      ? (phaseId === 'baseline' ? proto.LISTENING_COPY.baselineCollecting : proto.LISTENING_COPY.baselineReady)
      : proto.LISTENING_COPY.offlineSub,
    status: connected
      ? (phaseId === 'baseline' ? '正在采集基线，请安静休息' : (running ? (rawElapsed <= 3 ? '静息基线已建立，开始聆听《归心》' : '正在聆听 · 宫音《归心》') : proto.LISTENING_COPY.baselineReady))
      : (hasSession ? proto.LISTENING_COPY.offlineSub : proto.LISTENING_COPY.offlineSub),
    phaseText: derived.phaseText,
    elapsedText: derived.elapsedText,
    remainingText: derived.remainingText,
    progress: derived.progress,
    running, endLabel: proto.LISTENING_COPY.endLabel, volumeLabel: proto.LISTENING_COPY.volumeLabel,
    confirmTitle: proto.LISTENING_COPY.confirmTitle,
    confirmLine1: proto.LISTENING_COPY.confirmLine1,
    confirmLine2: proto.LISTENING_COPY.confirmLine2,
    confirmContinue: proto.LISTENING_COPY.confirmContinue,
    confirmEnd: proto.LISTENING_COPY.confirmEnd,
    guideVisible: Boolean(page.data.guideVisible), guideText: proto.LISTENING_COPY.guideText
  };
}

const controller = {
  ...core,
  data: {
    ...core.data, statusBarHeight: 20, view: {}, showEndConfirm: false,
    activeSheet: '', sheetTitle: '', sheetEn: '', sheetNote: '', sheetOptions: [], sheetSelectedId: '',
    audioError: false, audioErrorMessage: '', audioLoading: false, fitStyle: '', guideVisible: false
  },
  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      this.setData({ statusBarHeight: info.statusBarHeight || 20, fitStyle: computePlayerFit(info.windowWidth, info.windowHeight).style });
    } catch (error) { /* use default */ }
    this.guideId = (app.globalData.plan || {}).guideId || 'morning';
    this.soundId = 'bowl';
  },
  onResize({ size }) {
    this.setData({ fitStyle: computePlayerFit(size.windowWidth, size.windowHeight).style });
    core.onResize.call(this);
  },
  onShow() {
    core.onShow.call(this);
    this.renderView();
    clearInterval(this.viewTimer);
    this.viewTimer = setInterval(() => this.renderView(), 1000);
  },
  onReady() { if (this.visuals) this.visuals.show(); },
  onHide() {
    clearInterval(this.viewTimer);
    this.closeSheet();
    core.onHide.call(this);
  },
  onUnload() {
    clearInterval(this.viewTimer);
    this.closeSheet();
    core.onUnload.call(this);
  },
  renderView() {
    this.setData({ view: view(this), audioError: Boolean(this.data.audioErrorMessage) });
  },
  async togglePlay() {
    if (this.data.audioLoading || this.ending) return;
    this.setData({ audioLoading: true, audioError: false, audioErrorMessage: '' });
    try { await core.toggle.call(this); }
    catch (error) {
      this.setData({ paused: true, audioError: true, audioErrorMessage: error.message || '音频加载失败' });
    } finally {
      this.setData({ audioLoading: false });
      this.renderView();
    }
  },
  retryAudio() { return this.togglePlay(); },
  openSheet(kind) {
    if (this.ending) return;
    let selectedId = '', title = '', en = '', note = '';
    if (kind === 'volume') {
      selectedId = closestVolumeId((Number(this.bowlVolume) || 0.6) * 100);
      title = '音量'; en = 'VOLUME'; note = '选择适合自己的音量。';
    } else if (kind === 'guide') {
      selectedId = ['morning', 'moon', 'fire'].indexOf(this.guideId) >= 0 ? this.guideId : 'off';
      title = '开场引导'; en = 'SOUND JOURNEY'; note = '开场结束后，自动续播纯颂钵伴奏。';
    } else {
      selectedId = this.soundId || 'bowl';
      title = '切换声音'; en = 'SOUND JOURNEY'; note = '开场结束后，自动续播纯颂钵伴奏。';
    }
    this.setData({ activeSheet: kind, sheetTitle: title, sheetEn: en, sheetNote: note,
      sheetSelectedId: selectedId, sheetOptions: sheetOptions(kind, selectedId) });
  },
  closeSheet() { this.setData({ activeSheet: '', sheetOptions: [], sheetSelectedId: '' }); },
  selectSheetOption(e) {
    const id = e && e.currentTarget && e.currentTarget.dataset ? e.currentTarget.dataset.id : '';
    if (!id || !this.data.activeSheet) return;
    this.setData({ sheetSelectedId: id, sheetOptions: sheetOptions(this.data.activeSheet, id) });
  },
  completeSheet() {
    const kind = this.data.activeSheet;
    const id = this.data.sheetSelectedId;
    if (!kind || !id) return;
    if (kind === 'volume') {
      const option = proto.LISTENING_COPY.volumeOptions.find(item => item.id === id);
      if (!option) return;
      const value = Math.max(0, Math.min(1, option.value / 100));
      this.bowlVolume = value;
      this.setData({ bowlVolumePercent: option.value });
      try { wx.setStorageSync('songbo_bowl_volume', value); } catch (error) { /* ignore */ }
      if (this.audio) { try { this.audio.volume = value; } catch (error) { /* ignore */ } }
      if (this.calibrationAudio) { try { this.calibrationAudio.volume = value; } catch (error) { /* ignore */ } }
    } else if (kind === 'guide') {
      if (id === 'off') { this.guideId = 'off'; this.setData({ guideVisible: false }); }
      else if (['morning', 'moon', 'fire'].includes(id)) {
        this.guideId = id;
        if (app.globalData.session) app.globalData.session.guideId = id;
        this.setData({ guideVisible: true });
      } else return;
    } else if (kind === 'sound') {
      if (!proto.LISTENING_COPY.soundOptions.some(item => item.id === id)) return;
      this.soundId = id;
      // 后端当前提供颂钵与背景声两层：选择“纯颂钵”时关闭背景声，其他选项保留后端伴听。
      if (id === 'bowl' && typeof this.stopBackground === 'function') this.stopBackground();
    }
    this.closeSheet();
    this.renderView();
  },
  toggleGuide() { if (this.data.activeSheet === 'guide') this.closeSheet(); else this.openSheet('guide'); },
  switchSound() { if (this.data.activeSheet === 'sound') this.closeSheet(); else this.openSheet('sound'); },
  toggleVolume() { if (this.data.activeSheet === 'volume') this.closeSheet(); else this.openSheet('volume'); },
  showOutputHint() { wx.showToast({ title: '当前为外放输出', icon: 'none' }); },
  openEndConfirm() { this.closeSheet(); this.setData({ showEndConfirm: true }); },
  cancelEnd() { this.setData({ showEndConfirm: false }); },
  confirmEnd() {
    this.setData({ showEndConfirm: false });
    return core.endExperience.call(this).catch(error => wx.showToast({ title: error.message, icon: 'none' }));
  },
  goBack() { this.openEndConfirm(); },
  noop() {}
};

module.exports = controller;
