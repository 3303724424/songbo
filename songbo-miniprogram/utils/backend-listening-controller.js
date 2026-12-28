const app = getApp();
const { computePlayerFit } = require('./prototype-player-fit');
const { guideOptions } = require('./prototype-device-plan');
const core = require('./backend-player-controller');

function clock(seconds) {
  const n = Math.max(0, Math.floor(Number(seconds) || 0));
  return `${String(Math.floor(n / 60)).padStart(2, '0')}:${String(n % 60).padStart(2, '0')}`;
}

function view(page) {
  const session = app.globalData.session || {};
  const plan = session.initialRecommendation || {};
  const elapsed = session.dataMode === 'questionnaire'
    ? Math.floor(((page.questionnaireElapsedMs || 0) + (page.questionnaireStartedAt ? Date.now() - page.questionnaireStartedAt : 0)) / 1000)
    : Math.max(0, Number((session.backendStatus || {}).clock) || 0);
  const duration = Math.max(60, Number(session.durationMinutes || 10) * 60 + (session.backendSessionId ? 180 : 0));
  const shownElapsed = typeof page.data.elapsedText === 'string' && /^\d+:\d{2}$/.test(page.data.elapsedText)
    ? page.data.elapsedText : clock(elapsed);
  const shownRemaining = typeof page.data.remaining === 'string' && /^\d+:\d{2}$/.test(page.data.remaining)
    ? page.data.remaining : clock(duration - elapsed);
  const heartRate = Number(page.data.heartRate);
  const monitoring = ['real_device', 'simulated_device'].includes(session.dataMode);
  const guide = guideOptions(session.guideId).find(option => option.id === session.guideId);
  const hasHeart = monitoring && Number.isFinite(heartRate) && heartRate > 0;
  return {
    headerTitle: '体验进行中', brand: '知心', brandEn: 'ZHIXIN',
    title: session.mode === 'generic' ? session.trackTitle : '个性化定制颂钵',
    trackLine: plan.title || plan.trackTitle || '', output: page.data.output || '外放',
    guideVisible: !!page.data.guideVisible,
    guideLabel: '开场引导', guideText: guide ? `开场引导 · ${guide.label}` : '开场引导',
    showBpmUnit: hasHeart,
    bpmText: hasHeart ? String(Math.round(heartRate)) : '--',
    heartRight: monitoring ? (hasHeart ? '实时心率' : '等待心率数据') : (session.mode === 'generic' ? '声音体验' : '问卷推荐'),
    heartSub: monitoring ? (session.dataMode === 'real_device' ? '手环数据' : '模拟数据') : '未连接手环',
    status: page.data.statusText || '',
    progress: Math.min(100, Math.max(0, Number(page.data.progressPercent) || 0)),
    elapsedText: shownElapsed, remainingText: shownRemaining,
    phaseText: page.data.backendState === 'baseline_collecting' ? '开场引导与基线' : '颂钵播放中',
    running: !page.data.paused,
    endLabel: '结束体验', volumeLabel: '调节音量',
    confirmTitle: '结束体验？', confirmLine1: '结束后可查看本次记录和报告。',
    confirmLine2: '', confirmContinue: '继续体验', confirmEnd: '结束'
  };
}

const controller = {
  ...core,
  data: { ...core.data, statusBarHeight: 20, view: {}, showEndConfirm: false,
    showVolume: false, backgroundMuted: false, fitStyle: '', audioLoading: false, audioErrorMessage: '' },
  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      this.setData({ statusBarHeight: info.statusBarHeight || 20, fitStyle: computePlayerFit(info.windowWidth, info.windowHeight).style });
    } catch (error) { /* use default */ }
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
    clearTimeout(this.volumeHideTimer);
    clearInterval(this.viewTimer);
    this.setData({ showVolume: false });
    core.onHide.call(this);
  },
  onUnload() {
    clearTimeout(this.volumeHideTimer);
    clearInterval(this.viewTimer);
    core.onUnload.call(this);
  },
  renderView() { this.setData({ view: view(this) }); },
  async togglePlay() {
    if (this.data.audioLoading || this.ending) return;
    this.setData({ audioLoading: true, audioErrorMessage: '' });
    try { await core.toggle.call(this); }
    catch (error) {
      this.setData({ paused: true, audioErrorMessage: error.message || '音频加载失败' });
    } finally {
      this.setData({ audioLoading: false });
      this.renderView();
    }
  },
  retryAudio() { return this.togglePlay(); },
  toggleGuide() { this.setData({ guideVisible: !this.data.guideVisible }); this.renderView(); },
  switchSound() {
    if (this.data.backgroundMuted) {
      this.backgroundKind = (app.globalData.session || {}).backgroundKind || 'mixed';
      this.backgroundStarted = false;
      if (!this.data.paused) this.startBackground();
    } else {
      this.stopBackground();
      this.backgroundKind = '';
    }
    this.setData({ backgroundMuted: !this.data.backgroundMuted });
  },
  toggleVolume() {
    const show = !this.data.showVolume;
    this.setData({ showVolume: show });
    clearTimeout(this.volumeHideTimer);
    if (show) this.volumeHideTimer = setTimeout(() => this.setData({ showVolume: false }), 5000);
  },
  onVolumeChange(e) {
    const kind = e.currentTarget.dataset.kind;
    const value = Math.max(0, Math.min(1, Number(e.detail.value) / 100));
    if (kind === 'bowl') {
      this.bowlVolume = value;
      wx.setStorageSync('songbo_bowl_volume', value);
      if (this.audio) this.audio.volume = value;
      if (this.calibrationAudio) this.calibrationAudio.volume = value;
      this.setData({ bowlVolumePercent: Math.round(value * 100) });
    } else {
      this.backgroundVolume = value;
      wx.setStorageSync('songbo_background_volume', value);
      if (this.backgroundAudio && this.backgroundAudio.setVolume) this.backgroundAudio.setVolume(value);
      this.setData({ backgroundVolumePercent: Math.round(value * 100) });
    }
    clearTimeout(this.volumeHideTimer);
    this.volumeHideTimer = setTimeout(() => this.setData({ showVolume: false }), 5000);
  },
  showOutputHint() { wx.showToast({ title: this.data.output || '外放', icon: 'none' }); },
  openEndConfirm() { this.setData({ showEndConfirm: true, showVolume: false }); },
  cancelEnd() { this.setData({ showEndConfirm: false }); },
  confirmEnd() {
    this.setData({ showEndConfirm: false });
    return core.endExperience.call(this).catch(error => wx.showToast({ title: error.message, icon: 'none' }));
  },
  goBack() { this.openEndConfirm(); },
  noop() {}
};

module.exports = controller;
