const app = getApp();
const { profileEntries, buildProfileStats } = require('../../utils/prototype-data');
const { buildProfileOverview } = require('../../utils/prototype-profile');

Page({
  data: {
    statusBarHeight: 20,
    stats: buildProfileStats(3),
    entries: profileEntries
  },

  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      if (info && info.statusBarHeight) this.setData({ statusBarHeight: info.statusBarHeight });
    } catch (error) { /* default height */ }
  },

  onShow() {
    const tab = this.getTabBar && this.getTabBar();
    if (tab) tab.setData({ selected: 4, hidden: false });
    this.refresh();
  },

  refresh() {
    // 收藏数、体验次数增量与最近方案均来自本机状态；13 次与默认 10 分钟为原型演示基线。
    const overview = buildProfileOverview(app);
    this.setData({ stats: overview.stats, entries: profileEntries });
  },

  handleEntry(e) {
    const key = e.currentTarget.dataset.key;
    if (key === 'favorites') {
      wx.switchTab({ url: '/pages/favorites/favorites' });
      return;
    }
    if (key === 'records') {
      wx.navigateTo({ url: '/pages/records/records' });
      return;
    }
      if (key === 'devices') {
        wx.navigateTo({ url: '/pages/devices/devices' });
        return;
      }
      if (key === 'about') {
        wx.navigateTo({ url: '/pages/about/about' });
        return;
      }
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  }
});
