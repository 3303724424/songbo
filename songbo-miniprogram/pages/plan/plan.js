const app = getApp();
const {
  PLAN_PAGE_COPY: COPY,
  guideOptions,
  nextGuideId
} = require('../../utils/prototype-device-plan');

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
    const plan = app.globalData.initialRecommendation || {};
    const minutes = parseInt(preferences.duration, 10) || 10;
    this.setData({
      copy: { ...COPY,
        trackTitle: plan.title || plan.trackTitle || '个性化定制颂钵',
        meta: `根据问卷推荐 · ${minutes} 分钟`,
        reasoning: plan.reason || '已根据你的问卷结果推荐颂钵。连接手环后将结合生理数据调整。',
        deviceNote: '选择手环后会在开场引导期间采集基线；不连接则仅按问卷推荐。',
        demoNote: '' },
      metrics: [
        { id: 'baseline', icon: 'leaf', label: '开场引导与基线' },
        { id: 'bath', icon: 'pause', label: `颂钵播放 ${minutes} 分` },
        { id: 'closing', icon: 'wave', label: '结束后查看报告' }
      ],
      selectedGuideId: guideId,
      guides: guideOptions(guideId),
      selectedDurationText: preferences.duration || '10 分钟',
      backgroundKind: preferences.backgroundKind || 'mixed'
    });
    this.refreshDevice();
  },

  onShow() {
    this.refreshDevice();
  },

  refreshDevice() {
    const devices = app.globalData.devices || {};
    this.setData({ deviceConnected: Boolean(devices.heartRate) });
  },

  selectGuide(e) {
    const id = nextGuideId(this.data.selectedGuideId, e.currentTarget.dataset.id);
    this.setData({ selectedGuideId: id, guides: guideOptions(id) });
    app.globalData.plan = { guideId: id };
  },

  selectBackground(e) {
    const id = e.currentTarget.dataset.id;
    if (!this.data.backgroundOptions.some(item => item.id === id)) return;
    this.setData({ backgroundKind: id });
    app.globalData.preferences.backgroundKind = id;
  },

  openDevices() {
    app.globalData.plan = { guideId: this.data.selectedGuideId };
    app.globalData.preferences.backgroundKind = this.data.backgroundKind;
    wx.navigateTo({ url: '/pages/devices/devices' });
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  }
});
