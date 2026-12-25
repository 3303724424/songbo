const app = getApp();
const listening = require('../../utils/prototype-listening');

Page({
  data: {
    statusBarHeight: 20,
    view: {},
    volume: 60,
    showEndConfirm: false,
    showVolume: false,
    soundMode: 'bowl'
  },

  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      if (info && info.statusBarHeight) this.setData({ statusBarHeight: info.statusBarHeight });
    } catch (error) { /* default height */ }
    const devices = app.globalData.devices || {};
    const plan = app.globalData.plan || {};
    const connected = Boolean(devices.connected && devices.simulated && devices.synced);
    this._state = listening.initialState({ connected, guideId: plan.guideId, volume: 60 });
    this._hidden = false;
    this._timer = null;
    this._audio = null;
    this._playing = false;
    this.renderView();
    this.setupAudio();
    this.startTimer();
    this.syncAudio();
  },

  onShow() {
    if (this._hidden) {
      this._hidden = false;
      if (this._state && this._state.running && !this.data.showEndConfirm) {
        this.startTimer();
        this.syncAudio();
      }
    }
  },

  onHide() {
    this._hidden = true;
    this.stopTimer();
    if (this._audio) {
      try { this._audio.pause(); } catch (error) { /* ignore audio pause */ }
    }
    this._playing = false;
  },

  onUnload() {
    this.stopTimer();
    if (this._audio) {
      try { this._audio.destroy(); } catch (error) { /* ignore audio destroy */ }
      this._audio = null;
    }
    this._playing = false;
  },

  setupAudio() {
    if (typeof wx.createInnerAudioContext !== 'function') return;
    try {
      const audio = wx.createInnerAudioContext();
      audio.src = '/assets/singing-bowl-preview.wav';
      audio.loop = true;
      audio.volume = this._state.volume / 100;
      if (typeof audio.onError === 'function') {
        audio.onError(() => {
          this._playing = false;
          wx.showToast({ title: '音频示例暂不可用，界面仍为本地演示', icon: 'none' });
        });
      }
      this._audio = audio;
    } catch (error) {
      this._audio = null;
    }
  },

  renderView() {
    this.setData({ view: listening.deriveView(this._state), volume: this._state.volume });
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

  tick() {
    if (!this._state || !this._state.running || this.data.showEndConfirm) return;
    const previousPhase = this._state.phaseId;
    const wasFinished = this._state.finished;
    this._state = listening.advance(this._state, 1);
    this.renderView();
    if (previousPhase !== this._state.phaseId) {
      this._playing = false;
      this.syncAudio();
    } else if (this._state.finished && !wasFinished) {
      this.syncAudio();
      wx.showToast({ title: '本次体验已完成（本地演示）', icon: 'none' });
    }
  },

  syncAudio() {
    if (!listening.shouldPlayAudio(this._state)) {
      if (this._audio) {
        try { this._audio.pause(); } catch (error) { /* ignore audio pause */ }
      }
      this._playing = false;
      return;
    }
    if (!this._audio) return;
    try {
      this._audio.volume = this._state.volume / 100;
      if (!this._playing) {
        try { this._audio.seek(0); } catch (error) { /* optional seek */ }
        this._audio.play();
        this._playing = true;
      } else if (typeof this._audio.play === 'function') {
        this._audio.play();
      }
    } catch (error) {
      this._playing = false;
    }
  },

  togglePlay() {
    if (this._state.finished) {
      wx.showToast({ title: '本次体验已完成，可在下方结束体验', icon: 'none' });
      return;
    }
    this._state = listening.toggleRunning(this._state);
    this.renderView();
    this.syncAudio();
  },

  // 原型标注“点击 · 切换阶段”：本地演示可直接切换 1/3 → 2/3 → 3/3。
  cycleStage() {
    if (this.data.showEndConfirm) return;
    this._state = listening.cyclePhase(this._state);
    this._playing = false;
    this.renderView();
    this.syncAudio();
  },

  toggleGuide() {
    if (this.data.showEndConfirm) return;
    this._state = { ...this._state, guideVisible: !this._state.guideVisible };
    this.renderView();
  },

  switchSound() {
    const next = this.data.soundMode === 'bowl' ? 'nature' : 'bowl';
    this.setData({ soundMode: next });
    wx.showToast({
      title: next === 'nature' ? '已切换自然声（本地同轨演示）' : '已切回颂钵（本地示例音频）',
      icon: 'none'
    });
  },

  toggleVolume() {
    this.setData({ showVolume: !this.data.showVolume });
  },

  onVolumeChange(e) {
    const value = Number(e && e.detail && e.detail.value);
    if (!Number.isFinite(value)) return;
    this._state = listening.setVolume(this._state, value);
    this.setData({ volume: this._state.volume });
    if (this._audio) {
      try { this._audio.volume = this._state.volume / 100; } catch (error) { /* ignore audio volume */ }
    }
  },

  showOutputHint() {
    wx.showToast({ title: '本地演示：外放输出', icon: 'none' });
  },

  openEndConfirm() {
    if (this.data.showEndConfirm) return;
    this.stopTimer();
    if (this._audio) {
      try { this._audio.pause(); } catch (error) { /* ignore audio pause */ }
    }
    this._playing = false;
    this.setData({ showEndConfirm: true, showVolume: false });
  },

  cancelEnd() {
    this.setData({ showEndConfirm: false });
    if (this._state.running && !this._state.finished) {
      this.startTimer();
      this.syncAudio();
    }
  },

  confirmEnd() {
    this.stopTimer();
    this._playing = false;
    if (this._audio) {
      try { this._audio.pause(); } catch (error) { /* ignore audio pause */ }
    }
    const summary = listening.buildEndSummary(this._state);
    app.globalData.session = { ...(app.globalData.session || {}), ...summary };
    app.globalData.lastPrototypeSession = summary;
    this.setData({ showEndConfirm: false });
    wx.showToast({ title: '本次体验已记录（本地演示）', icon: 'none' });
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.reLaunch({ url: '/pages/home/home' });
  },

  goBack() {
    this.stopTimer();
    if (this._audio) {
      try { this._audio.pause(); } catch (error) { /* ignore audio pause */ }
    }
    this._playing = false;
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  },

  noop() {}
});
