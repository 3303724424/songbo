const { favoriteItems, removeFavorite, recordRecent } = require('../../utils/prototype-store');
const { createPreviewController } = require('../../utils/prototype-preview');

Page({
  data: {
    statusBarHeight: 20,
    favorites: [],
    activeTrackId: ''
  },

  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      if (info && info.statusBarHeight) this.setData({ statusBarHeight: info.statusBarHeight });
    } catch (error) { /* default height */ }
    this.preview = createPreviewController(
      ({ playingId }) => this.setData({ activeTrackId: playingId }),
      () => wx.showToast({ title: '试听暂不可用，请稍后重试', icon: 'none' })
    );
  },

  onShow() {
    const tab = this.getTabBar && this.getTabBar();
    if (tab) tab.setData({ selected: 3, hidden: false });
    this.setData({ favorites: favoriteItems() });
  },

  onHide() { if (this.preview) this.preview.pause(); },
  onUnload() { if (this.preview) this.preview.destroy(); },

  toggleTrack(e) {
    const id = e.currentTarget.dataset.id;
    if (!id || !this.preview) return;
    const started = this.preview.toggle(id);
    if (started) recordRecent(id);
  },

  removeFavorite(e) {
    const id = e.currentTarget.dataset.id;
    if (!id) return;
    // 只有移除正在试听的曲目才停止播放，移除其他收藏不打断当前声音。
    if (this.preview && this.data.activeTrackId === id) this.preview.pause();
    const favorites = removeFavorite(id);
    this.setData({ favorites });
    wx.showToast({ title: '已取消收藏', icon: 'none' });
  },

  goExplore() {
    wx.switchTab({ url: '/pages/explore/explore' });
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  }
});
