const app = getApp();
const {
  PLAN_PAGE_COPY: COPY,
  guideOptions,
  nextGuideId,
  buildLocalPlanState,
  buildPlanMetrics,
  buildPlanNote
} = require('../../utils/prototype-device-plan');
const persistence = require('../../utils/prototype-persistence');

Page({
  data: {
    statusBarHeight: 20,
    copy: COPY,
    metrics: buildPlanMetrics({ nominalBaselineMinutes: 3, bathMinutes: 10, closingMinutes: 5 }),
    selectedGuideId: 'morning',
    guides: guideOptions('morning'),
    deviceConnected: false,
    selectedDurationText: '10 分钟'
  },

  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      if (info && info.statusBarHeight) this.setData({ statusBarHeight: info.statusBarHeight });
    } catch (error) { /* default height */ }
    persistence.hydrateApp(app, { sessions: false });
    const existingPlan = app.globalData.plan || {};
    const guideId = nextGuideId('morning', existingPlan.guideId);
    this.setData({ selectedGuideId: guideId, guides: guideOptions(guideId) });
    this.refreshDevice();
  },

  onShow() {
    this.refreshDevice();
    this.rebuildPlan();
  },

  refreshDevice() {
    const devices = app.globalData.devices || {};
    this.setData({ deviceConnected: Boolean(devices.connected && devices.simulated) });
  },

  rebuildPlan() {
    const globalData = app.globalData || {};
    const preferences = globalData.preferences || {};
    const existingPlan = globalData.plan || {};
    const plan = buildLocalPlanState({
      guideId: this.data.selectedGuideId || existingPlan.guideId,
      deviceConnected: this.data.deviceConnected,
      durationText: preferences.duration || existingPlan.durationText || '10 分钟',
      durationId: preferences.durationId || existingPlan.durationId || '',
      emotionId: preferences.emotionId || existingPlan.emotionId || ''
    });
    globalData.plan = plan;
    persistence.savePlan(plan);
    this.setData({
      selectedGuideId: plan.guideId,
      guides: guideOptions(plan.guideId),
      selectedDurationText: plan.durationText,
      metrics: buildPlanMetrics(plan),
      copy: Object.assign({}, COPY, { deviceNote: buildPlanNote(plan) })
    });
    return plan;
  },

  selectGuide(e) {
    const id = nextGuideId(this.data.selectedGuideId, e.currentTarget.dataset.id);
    this.setData({ selectedGuideId: id, guides: guideOptions(id) });
    this.rebuildPlan();
  },

  openDevices() {
    this.rebuildPlan();
    wx.navigateTo({ url: '/pages/devices/devices' });
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  }
});
