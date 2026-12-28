const app = getApp();
const { quickGoals, categories, featured, homeKnowledge } = require('../../utils/prototype-data');
const { createPreviewController } = require('../../utils/prototype-preview');
const { recordRecent } = require('../../utils/prototype-store');

Page({
  data: {
    statusBarHeight: 20,
    greeting: '下午好',
    quickGoals,
    categories,
    featured,
    homeKnowledge,
    previewing: false,
    activeTrackId: ''
  },

  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      if (info && info.statusBarHeight) this.setData({ statusBarHeight: info.statusBarHeight });
    } catch (error) {
      // 纯展示兜底：取不到系统信息时使用默认状态栏高度。
    }
    this.preview = createPreviewController(
      ({ playingId }) => this.setData({ previewing: playingId === featured.id, activeTrackId: playingId }),
      () => wx.showToast({ title: '试听暂不可用，请稍后重试', icon: 'none' })
    );
  },

  onShow() {
    const tab = this.getTabBar && this.getTabBar();
    if (tab) tab.setData({ selected: 0, hidden: false });
    const hour = new Date().getHours();
    this.setData({ greeting: hour < 11 ? '早上好' : hour < 18 ? '下午好' : '晚上好' });
  },

  onHide() {
    if (this.preview) this.preview.pause();
  },

  onUnload() {
    if (this.preview) this.preview.destroy();
  },

  toggleFeatured() {
    if (!this.preview) return;
    const started = this.preview.toggle(featured.id);
    if (started) recordRecent(featured.contentId || featured.id);
  },

  goFeatured() {
    if (this.preview) this.preview.pause();
    wx.navigateTo({ url: '/pages/soundbowl/soundbowl' });
  },

  goGoal(e) {
    const { key, goal } = e.currentTarget.dataset;
    if (!key) return;
    app.globalData.preferences = { ...(app.globalData.preferences || {}), goal };
    // 供 Batch 2 新问卷读取的一次性预选；旧问卷忽略该字段，仍可正常作答。
    app.globalData.surveyPreset = { goalKey: key, goal };
    // 连接/跳过手表先于问卷；选择结果保存在 globalData.devices，方案页继续时再创建体验。
    wx.navigateTo({ url: '/pages/devices/devices' });
  },

  goSurvey() {
    app.globalData.surveyPreset = null;
    wx.navigateTo({ url: '/pages/devices/devices' });
  },

  tapSearch() {
    wx.navigateTo({ url: '/pages/search/search' });
  },

  goCategory(e) {
    const { key } = e.currentTarget.dataset;
    if (key === 'natural') {
      wx.navigateTo({ url: '/pages/natural-sounds/natural-sounds' });
      return;
    }
    if (key === 'soundbowl') {
      wx.navigateTo({ url: '/pages/soundbowl/soundbowl' });
      return;
    }
    wx.navigateTo({ url: '/pages/meditation/meditation' });
  },

  goKnowledge() {
    wx.navigateTo({ url: '/pages/knowledge/knowledge' });
  },

  goEmotion() {
    wx.navigateTo({ url: '/pages/emotion/emotion' });
  }
});
