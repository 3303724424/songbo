const app = getApp();
const listening = require('../../utils/prototype-listening');
const persistence = require('../../utils/prototype-persistence');
const audioConfig = require('../../utils/prototype-audio-config');
const playerFit = require('../../utils/prototype-player-fit');

function closestVolumeId(volume) {
  const value = Number(volume) || 0;
  let best = listening.LISTENING_COPY.volumeOptions[2];
  let distance = Infinity;
  listening.LISTENING_COPY.volumeOptions.forEach(option => {
    const d = Math.abs(option.value - value);
    if (d < distance) { distance = d; best = option; }
  });
  return best.id;
}

function sheetOptions(kind, selectedId) {
  if (kind === 'volume') {
    return listening.LISTENING_COPY.volumeOptions.map(item => ({ id: item.id, label: item.label, selected: item.id === selectedId }));
  }
  if (kind === 'guide') {
    return listening.LISTENING_COPY.guideOptions.map(item => ({ id: item.id, label: item.label, selected: item.id === selectedId }));
  }
  return listening.LISTENING_COPY.soundOptions.map(item => ({ id: item.id, label: item.label, selected: item.id === selectedId }));
}

Page({
  data: {
    statusBarHeight: 20,
    view: {},
    volume: 60,
    soundMode: 'bowl',
    showEndConfirm: false,
    showVolume: false,
    activeSheet: '',
    sheetTitle: '',
    sheetEn: '',
    sheetNote: '',
    sheetOptions: [],
    sheetSelectedId: '',
    audioError: false,
    audioErrorMessage: '',
    audioLoading: false,
    fitStyle: ''
  },

  onLoad() {
    let statusBarHeight = 20;
    let fitStyle = '';
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      if (info) {
        if (info.statusBarHeight) statusBarHeight = info.statusBarHeight;
        fitStyle = playerFit.computePlayerFit(info.windowWidth, info.windowHeight).style;
      }
    } catch (error) { /* default height */ }
    this.setData({ statusBarHeight, fitStyle });
    persistence.hydrateApp(app);
    const devices = app.globalData.devices || {};
    const plan = app.globalData.plan || {};
    const connected = Boolean(devices.connected && devices.simulated && devices.synced);
    const plannedGuide = plan.guideId;
    const resolvedGuide = plannedGuide === 'random'
      ? ['morning', 'moon', 'fire'][Math.floor(Math.random() * 3)]
      : (plannedGuide || 'morning');
    const guidedStart = ['morning', 'moon', 'fire'].indexOf(resolvedGuide) >= 0;
    const sessionConfig = {
      connected,
      guideId: resolvedGuide,
      // 方案页选中的开场引导在声浴开始时生效；连接手环的静息基线阶段仍保持安静。
      guideQueued: guidedStart,
      volume: 60,
      bathMinutes: plan.bathMinutes || 10,
      nominalBaselineMinutes: plan.nominalBaselineMinutes || 3,
      closingMinutes: plan.closingMinutes || 5,
      durationMinutes: plan.durationMinutes || 10,
      durationId: plan.durationId || '10',
      isLunch: Boolean(plan.isLunch),
      soundId: 'bowl'
    };
    this._state = this.restoreActiveSession(sessionConfig) || listening.initialState(sessionConfig);
    this._hidden = false;
    this._ended = false;
    this._timer = null;
    this._guideTimer = null;
    this._audio = null;
    this._playing = false;
    this._currentSrc = '';
    this._audioError = false;
    this._persistReady = true;
    this.setupAudio();
    this.renderView();
    if (this._state.running && !this._state.finished && !this._audioError) {
      this.startTimer();
      this.syncAudio(true);
    }
    if (this._state.guideVisible && this._state.running) this.startGuideTimer();
  },

  onResize(res) {
    const size = res && res.size ? res.size : {};
    if (!(size.windowWidth > 0) || !(size.windowHeight > 0)) return;
    this.setData({ fitStyle: playerFit.computePlayerFit(size.windowWidth, size.windowHeight).style });
  },

  restoreActiveSession(config) {
    let snapshot = app.globalData.activePrototypeSession;
    if (!snapshot || !snapshot.state) snapshot = persistence.readActiveSession();
    if (!snapshot || !snapshot.state) return null;
    const saved = snapshot.state;
    if (snapshot.savedAt && Date.now() - Number(snapshot.savedAt) > 12 * 3600 * 1000) return null;
    if (Boolean(saved.connected) !== Boolean(config.connected)) return null;
    if (String(saved.durationId) !== String(config.durationId)) return null;
    if (Number(saved.durationMinutes) !== Number(config.durationMinutes)) return null;
    if (Number(saved.bathMinutes) !== Number(config.bathMinutes)) return null;
    const merged = Object.assign(listening.initialState(config), saved, {
      phaseDurations: saved.phaseDurations || listening.initialState(config).phaseDurations,
      elapsedByPhase: Object.assign({ baseline: 0, bath: 0, closing: 0 }, saved.elapsedByPhase || {}),
      totalElapsed: Number(saved.totalElapsed) || 0,
      plannedTotalSeconds: Number(saved.plannedTotalSeconds) || listening.initialState(config).plannedTotalSeconds
    });
    return merged;
  },

  onShow() {
    if (this._hidden) {
      this._hidden = false;
      if (this._state && this._state.running && !this._state.finished && !this.data.showEndConfirm && !this._audioError) {
        this.startTimer();
        this.syncAudio(false);
        if (this._state.guideVisible) this.startGuideTimer();
      }
    }
  },

  onHide() {
    this._hidden = true;
    this.stopTimer();
    this.clearGuideTimer();
    this.pauseAudio();
    this.persistActiveSession();
  },

  onUnload() {
    this.stopTimer();
    this.clearGuideTimer();
    if (this._audio) {
      try { this._audio.destroy(); } catch (error) { /* ignore */ }
      this._audio = null;
    }
    this._playing = false;
    if (!this._ended) this.persistActiveSession();
  },

  desiredSrc() {
    if (this._state && this._state.guideVisible && ['morning', 'moon', 'fire'].indexOf(this._state.guideId) >= 0) {
      return audioConfig.listeningSrc(this._state.guideId);
    }
    return audioConfig.listeningSrc((this._state && this._state.soundId) || 'bowl');
  },

  setupAudio() {
    if (typeof wx.createInnerAudioContext !== 'function') {
      this.handleAudioError('当前环境暂不支持音频播放');
      return false;
    }
    try {
      const audio = wx.createInnerAudioContext();
      audio.src = this.desiredSrc();
      this._currentSrc = audio.src;
      audio.loop = true;
      audio.volume = (Number(this._state && this._state.volume) || 0) / 100;
      if (typeof audio.onError === 'function') {
        audio.onError(() => this.handleAudioError('音频播放失败，已暂停计时，请重试'));
      }
      if (typeof audio.onPlay === 'function') {
        audio.onPlay(() => this.hideAudioLoading());
      }
      if (typeof audio.onEnded === 'function') {
        audio.onEnded(() => this.handleAudioEnded());
      }
      this._audio = audio;
      return true;
    } catch (error) {
      this._audio = null;
      this.handleAudioError('音频初始化失败，已暂停计时，请重试');
      return false;
    }
  },

  handleAudioError(message) {
    this._audioError = true;
    this._playing = false;
    this.hideAudioLoading();
    if (this._state && this._state.running && !this._state.finished) {
      this._state = { ...this._state, running: false };
    }
    this.stopTimer();
    this.clearGuideTimer();
    this.renderView();
    this.setData({ audioError: true, audioErrorMessage: message || '音频暂不可用，请重试' });
    if (typeof wx !== 'undefined' && typeof wx.showToast === 'function') {
      wx.showToast({ title: '音频暂不可用，计时已暂停', icon: 'none' });
    }
  },

  retryAudio() {
    this.setData({ audioError: false, audioErrorMessage: '' });
    this._audioError = false;
    if (this._audio) {
      try { this._audio.destroy(); } catch (error) { /* ignore */ }
      this._audio = null;
    }
    this._playing = false;
    this._currentSrc = '';
    if (!this.setupAudio()) return;
    if (this._state && !this._state.finished) {
      this._state = { ...this._state, running: true };
      this.renderView();
      this.startTimer();
      this.syncAudio(true);
      if (this._state.guideVisible) this.startGuideTimer();
    }
  },

  renderView(options) {
    const view = listening.deriveView(this._state);
    this.setData({
      view,
      volume: view.volume,
      soundMode: view.soundId
    });
    // 每秒 tick 只更新界面；持久化由 tick 按 5 秒/阶段变化/暂停隐藏节流调用。
    if (this._persistReady && !(options && options.persist === false)) this.persistActiveSession();
  },

  persistActiveSession() {
    if (!this._state || !this._persistReady || this._ended) return;
    const snapshot = {
      version: 1,
      savedAt: Date.now(),
      state: JSON.parse(JSON.stringify(this._state))
    };
    app.globalData.activePrototypeSession = snapshot;
    persistence.saveActiveSession(snapshot);
  },

  startTimer() {
    this.stopTimer();
    this._timer = setInterval(() => this.tick(), 1000);
  },

  stopTimer() {
    if (this._timer) {
      clearInterval(this._timer);
      this._timer = null;
    }
  },

  clearGuideTimer() {
    if (this._guideTimer) {
      clearTimeout(this._guideTimer);
      this._guideTimer = null;
    }
  },

  startGuideTimer() {
    this.clearGuideTimer();
    if (!this._state || !this._state.guideVisible) return;
    // 正常由 InnerAudioContext.onEnded 在引导音真正结束后切回伴奏。
    // 只有播放器不提供 onEnded 时才用 12 秒兜底，避免 10 秒素材在 8 秒被腰斩。
    if (this._audio && typeof this._audio.onEnded === 'function') return;
    this._guideTimer = setTimeout(() => {
      this._guideTimer = null;
      if (!this._state || !this._state.guideVisible || !this._state.running || this.data.showEndConfirm) return;
      this.handleAudioEnded();
    }, 12000);
  },

  handleAudioEnded() {
    if (!this._state || this._state.finished || !this._state.guideVisible) return;
    this._state = { ...this._state, guideVisible: false };
    this.clearGuideTimer();
    this.renderView();
    if (!this._hidden && this._state.running) this.syncAudio(true);
  },

  tick() {
    if (!this._state || !this._state.running || this.data.showEndConfirm) return;
    const previousPhase = this._state.phaseId;
    const wasFinished = this._state.finished;
    this._state = listening.advance(this._state, 1);
    this.renderView({ persist: false });
    if (previousPhase !== this._state.phaseId || this._state.finished || this._state.totalElapsed % 5 === 0) {
      this.persistActiveSession();
    }
    if (previousPhase !== this._state.phaseId) {
      this._playing = false;
      this.clearGuideTimer();
      this.syncAudio(true);
      if (this._state.guideVisible) this.startGuideTimer();
    } else if (this._state.finished && !wasFinished) {
      this._playing = false;
      this.clearGuideTimer();
      this.syncAudio(false);
      this.stopTimer();
      wx.showToast({ title: '本次体验已完成', icon: 'none' });
    }
  },

  pauseAudio() {
    if (this._audio) {
      try { this._audio.pause(); } catch (error) { /* ignore audio pause */ }
    }
    this._playing = false;
    this.hideAudioLoading();
  },

  // 改编自 AnimationHandbook · Button Loading States：仅在真正发起 play 后显示，收到 onPlay / onError / pause 即收起；不延迟真实状态、不阻断再次点按。
  showAudioLoading() {
    if (!this.data.audioLoading) this.setData({ audioLoading: true });
  },

  hideAudioLoading() {
    if (this.data.audioLoading) this.setData({ audioLoading: false });
  },

  syncAudio(restart) {
    if (!listening.shouldPlayAudio(this._state)) {
      this.pauseAudio();
      return;
    }
    if (!this._audio) return;
    try {
      const src = this.desiredSrc();
      let changed = false;
      if (this._currentSrc !== src) {
        this._currentSrc = src;
        this._audio.src = src;
        changed = true;
      }
      this._audio.volume = Math.max(0, Math.min(1, (Number(this._state.volume) || 0) / 100));
      this._audio.loop = !this._state.guideVisible;
      if (restart || changed) {
        try { this._audio.stop(); } catch (error) { /* optional stop */ }
        try { this._audio.seek(0); } catch (error) { /* optional seek */ }
        this.showAudioLoading();
        this._audio.play();
        this._playing = true;
      } else if (!this._playing) {
        this.showAudioLoading();
        this._audio.play();
        this._playing = true;
      }
    } catch (error) {
      this.handleAudioError('音频播放失败，已暂停计时，请重试');
    }
  },

  togglePlay() {
    if (this._state.finished) {
      wx.showToast({ title: '本次体验已完成，可点击结束体验', icon: 'none' });
      return;
    }
    if (this._audioError) {
      wx.showToast({ title: '请先重试音频', icon: 'none' });
      return;
    }
    this._state = listening.toggleRunning(this._state);
    this.renderView();
    if (this._state.running) {
      this.startTimer();
      this.syncAudio(false);
      if (this._state.guideVisible) this.startGuideTimer();
    } else {
      this.stopTimer();
      this.clearGuideTimer();
      this.pauseAudio();
    }
  },

  cycleStage() {
    if (this.data.showEndConfirm || this.data.activeSheet) return;
    if (this._state.finished) {
      wx.showToast({ title: '本次体验已完成，可点击结束体验', icon: 'none' });
      return;
    }
    if (this._audioError) {
      wx.showToast({ title: '请先重试音频', icon: 'none' });
      return;
    }
    this._state = listening.cyclePhase(this._state);
    this._playing = false;
    this.clearGuideTimer();
    this.renderView();
    this.syncAudio(true);
  },

  openSheet(kind) {
    if (this.data.showEndConfirm || this._state.finished) return;
    let selectedId = '';
    let title = '';
    let en = '';
    let note = '';
    if (kind === 'volume') {
      selectedId = closestVolumeId(this._state.volume);
      title = '音量'; en = 'VOLUME'; note = '选择适合自己的音量。';
    } else if (kind === 'guide') {
      selectedId = ['morning', 'moon', 'fire'].indexOf(this._state.guideId) >= 0 ? this._state.guideId : 'off';
      title = '开场引导'; en = 'SOUND JOURNEY'; note = '开场结束后，自动续播纯颂钵伴奏。';
    } else {
      selectedId = this._state.soundId || 'bowl';
      title = '切换声音'; en = 'SOUND JOURNEY'; note = '开场结束后，自动续播纯颂钵伴奏。';
    }
    this.setData({
      activeSheet: kind,
      showVolume: kind === 'volume',
      sheetTitle: title,
      sheetEn: en,
      sheetNote: note,
      sheetSelectedId: selectedId,
      sheetOptions: sheetOptions(kind, selectedId)
    });
  },

  closeSheet() {
    this.setData({ activeSheet: '', showVolume: false, sheetOptions: [], sheetSelectedId: '' });
  },

  selectSheetOption(e) {
    const id = e && e.currentTarget && e.currentTarget.dataset ? e.currentTarget.dataset.id : '';
    if (!id || !this.data.activeSheet) return;
    this.setData({
      sheetSelectedId: id,
      sheetOptions: sheetOptions(this.data.activeSheet, id)
    });
  },

  completeSheet() {
    const kind = this.data.activeSheet;
    const id = this.data.sheetSelectedId;
    if (!kind || !id) return;
    if (kind === 'volume') {
      const option = listening.LISTENING_COPY.volumeOptions.find(item => item.id === id);
      if (!option) return;
      this._state = listening.setVolume(this._state, option.value);
      this.closeSheet();
      this.renderView();
      if (this._audio) {
        try { this._audio.volume = Math.max(0, Math.min(1, option.value / 100)); } catch (error) { /* ignore */ }
      }
      return;
    }
    if (kind === 'guide') {
      if (id === 'off') {
        this._state = { ...this._state, guideId: 'off', guideVisible: false, guideQueued: false };
        this.clearGuideTimer();
      } else if (['morning', 'moon', 'fire'].indexOf(id) >= 0) {
        const inBaseline = this._state.phaseId === 'baseline';
        this._state = {
          ...this._state,
          guideId: id,
          guideVisible: this._state.phaseId === 'bath',
          guideQueued: inBaseline
        };
      } else return;
      this.closeSheet();
      this.renderView();
      this.syncAudio(true);
      if (this._state.guideVisible) this.startGuideTimer();
      return;
    }
    if (kind === 'sound') {
      if (!listening.LISTENING_COPY.soundOptions.some(item => item.id === id)) return;
      this._state = { ...this._state, soundId: id, guideVisible: false, guideQueued: false };
      this.clearGuideTimer();
      this.closeSheet();
      this.renderView();
      this.syncAudio(true);
    }
  },

  toggleGuide() { this.openSheet('guide'); },
  switchSound() { this.openSheet('sound'); },
  toggleVolume() {
    if (this.data.activeSheet === 'volume') this.closeSheet();
    else this.openSheet('volume');
  },

  onVolumeChange(e) {
    const value = Number(e && e.detail && e.detail.value);
    if (!Number.isFinite(value)) return;
    this._state = listening.setVolume(this._state, value);
    this.renderView();
    if (this._audio) {
      try { this._audio.volume = Math.max(0, Math.min(1, value / 100)); } catch (error) { /* ignore */ }
    }
  },

  showOutputHint() {
    wx.showToast({ title: '当前为外放输出', icon: 'none' });
  },

  openEndConfirm() {
    if (this.data.showEndConfirm) return;
    this.closeSheet();
    this.stopTimer();
    this.clearGuideTimer();
    this.pauseAudio();
    this.setData({ showEndConfirm: true });
  },

  cancelEnd() {
    this.setData({ showEndConfirm: false });
    if (this._state.running && !this._state.finished && !this._audioError) {
      this.startTimer();
      this.syncAudio(false);
      if (this._state.guideVisible) this.startGuideTimer();
    }
  },

  confirmEnd() {
    this.stopTimer();
    this.clearGuideTimer();
    this.pauseAudio();
    const summary = listening.buildEndSummary(this._state);
    app.globalData.session = { ...(app.globalData.session || {}), ...summary };
    app.globalData.lastPrototypeSession = summary;
    persistence.saveLastSession(summary);
    persistence.clearActiveSession();
    delete app.globalData.activePrototypeSession;
    this._ended = true;
    this._persistReady = false;
    this.setData({ showEndConfirm: false });
    wx.showToast({ title: '本次体验已记录', icon: 'none' });
    wx.redirectTo({ url: '/pages/review/review' });
  },

  goBack() {
    this.stopTimer();
    this.clearGuideTimer();
    this.pauseAudio();
    this.persistActiveSession();
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  },

  noop() {}
});
