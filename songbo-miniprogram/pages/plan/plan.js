const app = getApp();
const {
  PLAN_PAGE_COPY: COPY,
  guideOptions,
  nextGuideId
} = require('../../utils/prototype-device-plan');
const experienceFlow = require('../../utils/experience-flow');
const persistence = require('../../utils/prototype-persistence');

Page({
  data: {
    statusBarHeight: 20,
    copy: COPY,
    metrics: [],
    selectedGuideId: 'morning',
    guides: guideOptions('morning'),
    deviceConnected: false,
    selectedDurationText: '10 分钟',
    backgroundOptions: [
      { id: 'mixed', label: '自然声 + 故事声' },
      { id: 'nature', label: '自然声' },
      { id: 'story', label: '故事声' }
    ],
    backgroundKind: 'mixed'
  },

  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      if (info && info.statusBarHeight) this.setData({ statusBarHeight: info.statusBarHeight });
    } catch (error) { /* default height */ }
    const existingPlan = app.globalData.plan || {};
    const guideId = nextGuideId('morning', existingPlan.guideId);
    const preferences = app.globalData.preferences || {};
    this.setData({
      selectedGuideId: guideId,
      guides: guideOptions(guideId),
      selectedDurationText: preferences.duration || '10 分钟',
      backgroundKind: preferences.backgroundKind || 'mixed'
    });
    this.refreshDevice();
  },

  onShow() {
    this.refreshDevice();
    this.rebuildPlan();
  },

  refreshDevice() {
    const devices = app.globalData.devices || {};
    this.setData({ deviceConnected: Boolean(devices.heartRate) });
  },

  rebuildPlan() {
    const globalData = app.globalData || {};
    const preferences = globalData.preferences || {};
    const existingPlan = globalData.plan || {};
    const recommendation = globalData.initialRecommendation || {};
    const minutes = Math.max(1, Math.min(60, parseInt(preferences.duration, 10) || 10));
    const guideId = nextGuideId('morning', this.data.selectedGuideId || existingPlan.guideId);
    const plan = { ...existingPlan, guideId, durationMinutes: minutes,
      durationText: preferences.duration || `${minutes} 分钟`,
      backgroundKind: this.data.backgroundKind || preferences.backgroundKind || 'mixed',
      trackTitle: recommendation.title || recommendation.trackTitle || '个性化定制颂钵' };
    globalData.plan = plan;
    persistence.savePlan(plan);
    this.setData({
      selectedGuideId: plan.guideId,
      guides: guideOptions(plan.guideId),
      selectedDurationText: plan.durationText,
      metrics: [
        { id: 'baseline', icon: 'leaf', label: '开场引导与基线' },
        { id: 'bath', icon: 'pause', label: `颂钵播放 ${minutes} 分` },
        { id: 'closing', icon: 'wave', label: '结束后查看报告' }
      ],
      copy: { ...COPY, trackTitle: plan.trackTitle,
        meta: `根据问卷推荐 · ${minutes} 分钟`,
        reasoning: recommendation.reason || '已根据你的问卷结果推荐颂钵。连接手环后将结合生理数据调整。',
        deviceNote: '连接手环时会在开场引导期间采集基线；不连接则仅按问卷推荐。',
        demoNote: '' }
    });
    return plan;
  },

  selectGuide(e) {
    const id = nextGuideId(this.data.selectedGuideId, e.currentTarget.dataset.id);
    this.setData({ selectedGuideId: id, guides: guideOptions(id) });
    this.rebuildPlan();
  },

  selectBackground(e) {
    const id = e.currentTarget.dataset.id;
    if (!this.data.backgroundOptions.some(item => item.id === id)) return;
    this.setData({ backgroundKind: id });
    app.globalData.preferences.backgroundKind = id;
    persistence.savePreferences(app.globalData.preferences);
    this.rebuildPlan();
  },

  async openDevices() {
    if (this._starting) return;
    this.rebuildPlan();
    app.globalData.preferences.backgroundKind = this.data.backgroundKind;
    persistence.savePreferences(app.globalData.preferences);
    const devices = app.globalData.devices || {};
    const dataMode = devices.dataMode;
    const validMode = ['simulated_device', 'real_device', 'questionnaire'].includes(dataMode);
    const deviceReady = dataMode === 'questionnaire'
      || (dataMode === 'simulated_device' && devices.connected)
      || (dataMode === 'real_device' && devices.connected && devices.heartRate && devices.consent && devices.synced);
    if (!validMode || !deviceReady) {
      wx.showToast({ title: '请先完成手环选择', icon: 'none' });
      wx.navigateTo({ url: '/pages/devices/devices' });
      return;
    }
    this._starting = true;
    wx.showLoading({ title: '正在准备体验', mask: true });
    try {
      // 新顺序：设备选择 → 问卷 → 五音方案 → 直接创建体验会话并进入聆听。
      await experienceFlow.start(app, dataMode);
      wx.hideLoading();
      wx.navigateTo({ url: '/pages/listening/listening' });
    } catch (error) {
      wx.hideLoading();
      wx.showModal({ title: '暂时无法开始', content: error.message, showCancel: false });
    } finally {
      this._starting = false;
    }
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  }
});
