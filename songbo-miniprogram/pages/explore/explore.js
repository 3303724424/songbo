const { exploreFilters, filterExploreTracks } = require('../../utils/prototype-data');
const { createPreviewController } = require('../../utils/prototype-preview');
const { recordRecent } = require('../../utils/prototype-store');

Page({
  data: {
    statusBarHeight: 20,
    filters: exploreFilters,
    activeFilter: 'all',
    tracks: filterExploreTracks('all'),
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
    if (tab) tab.setData({ selected: 1, hidden: false });
  },

  onHide() { if (this.preview) this.preview.pause(); },
  onUnload() { if (this.preview) this.preview.destroy(); },

  selectFilter(e) {
    const key = e.currentTarget.dataset.key;
    if (!key || key === this.data.activeFilter) return;
    if (this.preview) this.preview.pause();
    this.setData({ activeFilter: key, tracks: filterExploreTracks(key) });
  },

  toggleTrack(e) {
    const id = e.currentTarget.dataset.id;
    if (!id || !this.preview) return;
    const track = this.data.tracks.find(item => item.id === id);
    const started = this.preview.toggle(id);
    if (started && track && track.contentId) recordRecent(track.contentId);
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  }
});
