const app = getApp();
const { quickGoals, categories, featured, homeKnowledge } = require('../../utils/prototype-data');
const { createPreviewController } = require('../../utils/prototype-preview');
const { recordRecent } = require('../../utils/prototype-store');
const persistence = require('../../utils/prototype-persistence');

// 首页统一入口只取原稿中的单个图标，不再暴露三项快捷目标选择。
const QUICK_ENTRY = Object.freeze({
  icon: quickGoals[0].icon,
  title: '开启今日五音体验',
  description: '从此刻出发，找到适合你的声音'
});

Page({
  data: {
    statusBarHeight: 20,
    greeting: '下午好',
    quickEntry: QUICK_ENTRY,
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
    this.setData({
      greeting: hour < 11 ? '早上好' : hour < 18 ? '下午好' : '晚上好'
    });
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

  // 清理历史版本遗留在 preferences 中的一次性快捷选择字段，保留其余合法偏好。
  _clearLegacyQuickGoalKey() {
    const preferences = app.globalData && app.globalData.preferences;
    if (!preferences || typeof preferences !== 'object') return;
    if (!Object.prototype.hasOwnProperty.call(preferences, 'quickGoalKey')) return;
    const nextPreferences = { ...preferences };
    delete nextPreferences.quickGoalKey;
    app.globalData.preferences = nextPreferences;
    try {
      persistence.savePreferences(nextPreferences);
    } catch (error) {
      // 存储不可用时仅保留内存清理，不阻断跳转。
    }
  },

  goSurvey() {
    this._clearLegacyQuickGoalKey();
    app.globalData.surveyPreset = null;
    wx.navigateTo({ url: '/pages/devices/devices?flow=survey' });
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
