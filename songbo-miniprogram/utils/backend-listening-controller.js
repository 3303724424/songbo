const app = getApp();
const api = require('./api');
const { computePlayerFit } = require('./prototype-player-fit');
const { guideOptions, nextGuideId } = require('./prototype-device-plan');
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
  const guides = guideOptions(session.guideId);
  const guide = guides.find(option => option.id === session.guideId);
  const hasHeart = monitoring && Number.isFinite(heartRate) && heartRate > 0;
  const muted = !!page.data.muted;
  const output = page.data.output || '外放';
  return {
    headerTitle: '体验进行中', brand: '知心', brandEn: 'ZHIXIN',
    title: session.mode === 'generic' ? session.trackTitle : '个性化定制颂钵',
    trackLine: plan.title || plan.trackTitle || '', output, outputLabel: muted ? '已静音' : output, muted,
    guideVisible: !!page.data.guideVisible,
    guideLabel: '开场引导', guideText: guide ? `开场引导 · ${guide.label}` : '开场引导',
    guideChoices: guides, selectedGuideId: guide ? guide.id : '',
    showGuidePicker: !!page.data.showGuidePicker,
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
    showVolume: false, showGuidePicker: false, guideChoices: [], selectedGuideId: '',
    fitStyle: '', audioLoading: false, audioErrorMessage: '' },
  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      this.setData({ statusBarHeight: info.statusBarHeight || 20, fitStyle: computePlayerFit(info.windowWidth, info.windowHeight).style });
    } catch (error) { /* use default */ }
    this.refreshGuideChoices();
  },
  onResize({ size }) {
    this.setData({ fitStyle: computePlayerFit(size.windowWidth, size.windowHeight).style });
    core.onResize.call(this);
  },
  onShow() {
    core.onShow.call(this);
    this.refreshGuideChoices();
    this.renderView();
    clearInterval(this.viewTimer);
    this.viewTimer = setInterval(() => this.renderView(), 1000);
  },
  onReady() { if (this.visuals) this.visuals.show(); },
  onHide() {
    clearTimeout(this.volumeHideTimer);
    clearInterval(this.viewTimer);
    this.setData({ showVolume: false, showGuidePicker: false });
    core.onHide.call(this);
  },
  onUnload() {
    clearTimeout(this.volumeHideTimer);
    clearInterval(this.viewTimer);
    core.onUnload.call(this);
  },
  renderView() { this.setData({ view: view(this) }); },
  refreshGuideChoices() {
    const session = app.globalData.session || {};
    const choices = guideOptions(session.guideId);
    const current = choices.find(item => item.selected);
    this.setData({ guideChoices: choices, selectedGuideId: current ? current.id : '' });
    return choices;
  },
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
  toggleMute() {
    core.toggleMute.call(this);
    this.applyEffectiveVolumes();
    this.renderView();
  },
  openGuidePicker() {
    clearTimeout(this.volumeHideTimer);
    const choices = this.refreshGuideChoices();
    this.setData({
      showGuidePicker: true, showVolume: false, guideVisible: false,
      guideChoices: choices,
      selectedGuideId: (choices.find(item => item.selected) || {}).id || ''
    });
    this.renderView();
  },
  closeGuidePicker() {
    this.setData({ showGuidePicker: false });
    this.renderView();
  },
  chooseGuide(e) {
    const session = app.globalData.session || (app.globalData.session = {});
    const rawId = e && e.currentTarget && e.currentTarget.dataset ? e.currentTarget.dataset.id : '';
    const choices = guideOptions(session.guideId);
    if (!choices.some(option => option.id === rawId)) return;
    const nextId = nextGuideId(session.guideId, rawId);
    if (!nextId || nextId !== rawId) return;
    session.guideId = nextId;
    if (app.globalData.plan && typeof app.globalData.plan === 'object') {
      app.globalData.plan.guideId = nextId;
    }
    this.setData({
      showGuidePicker: false,
      guideChoices: guideOptions(nextId),
      selectedGuideId: nextId
    });
    if (this.audioKind === 'guide' && this.audio) {
      const audio = this.audio;
      const shouldPlay = (!this.data.paused || !!this.playing) && !this.experienceEnded;
      audio.loop = false;
      audio.src = api.guideUrl(nextId);
      if (this.visuals) this.visuals.watchBowl(audio, null);
      this.applyEffectiveVolumes();
      if (shouldPlay) {
        this.playing = false;
        audio.play();
        this.promptIfNotPlaying();
      }
    } else {
      wx.showToast({ title: '已更换开场引导，下次体验生效', icon: 'none' });
    }
    this.renderView();
  },
  toggleVolume() {
    const show = !this.data.showVolume;
    this.setData({
      showVolume: show,
      showGuidePicker: false,
      ...(show ? { guideVisible: false } : {})
    });
    clearTimeout(this.volumeHideTimer);
    if (show) this.volumeHideTimer = setTimeout(() => this.setData({ showVolume: false }), 5000);
  },
  onVolumeChange(e) {
    const kind = e.currentTarget.dataset.kind;
    const value = Math.max(0, Math.min(1, Number(e.detail.value) / 100));
    if (kind === 'bowl') {
      this.bowlVolume = value;
      wx.setStorageSync('songbo_bowl_volume', value);
      this.setData({ bowlVolumePercent: Math.round(value * 100) });
    } else {
      this.backgroundVolume = value;
      wx.setStorageSync('songbo_background_volume', value);
      this.setData({ backgroundVolumePercent: Math.round(value * 100) });
    }
    this.applyEffectiveVolumes();
    clearTimeout(this.volumeHideTimer);
    this.volumeHideTimer = setTimeout(() => this.setData({ showVolume: false }), 5000);
  },
  openEndConfirm() { this.setData({ showEndConfirm: true, showVolume: false, showGuidePicker: false }); },
  cancelEnd() { this.setData({ showEndConfirm: false }); },
  confirmEnd() {
    this.setData({ showEndConfirm: false });
    return core.endExperience.call(this).catch(error => wx.showToast({ title: error.message, icon: 'none' }));
  },
  goBack() { this.openEndConfirm(); },
  noop() {}
};

module.exports = controller;
