const app = getApp();
const {
  PLAN_PAGE_COPY: COPY,
  PLAN_METRICS,
  guideOptions,
  nextGuideId,
  buildLocalPlanState
} = require('../../utils/prototype-device-plan');

Page({
  data: {
    statusBarHeight: 20,
    copy: COPY,
    metrics: PLAN_METRICS,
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
    const existingPlan = app.globalData.plan || {};
    const guideId = nextGuideId('morning', existingPlan.guideId);
    const preferences = app.globalData.preferences || {};
    this.setData({
      selectedGuideId: guideId,
      guides: guideOptions(guideId),
      selectedDurationText: preferences.duration || '10 分钟'
    });
    this.refreshDevice();
  },

  onShow() {
    this.refreshDevice();
  },

  refreshDevice() {
    const devices = app.globalData.devices || {};
    this.setData({ deviceConnected: Boolean(devices.connected && devices.simulated) });
  },

  selectGuide(e) {
    const id = nextGuideId(this.data.selectedGuideId, e.currentTarget.dataset.id);
    this.setData({ selectedGuideId: id, guides: guideOptions(id) });
    app.globalData.plan = buildLocalPlanState({
      guideId: id,
      deviceConnected: this.data.deviceConnected,
      durationText: this.data.selectedDurationText
    });
  },

  openDevices() {
    app.globalData.plan = buildLocalPlanState({
      guideId: this.data.selectedGuideId,
      deviceConnected: this.data.deviceConnected,
      durationText: this.data.selectedDurationText
    });
    wx.navigateTo({ url: '/pages/devices/devices' });
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  }
});
