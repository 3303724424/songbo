const { natureItems, stillWater } = require('../../utils/prototype-data');
const { createPreviewController } = require('../../utils/prototype-preview');
const { recordRecent } = require('../../utils/prototype-store');

Page({
  data: {
    statusBarHeight: 20,
    items: natureItems,
    stillWater,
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
    if (tab) tab.setData({ selected: 2, hidden: false });
  },

  onHide() { if (this.preview) this.preview.pause(); },
  onUnload() { if (this.preview) this.preview.destroy(); },

  playItem(e) {
    const id = e.currentTarget.dataset.id;
    if (!id || !this.preview) return;
    const started = this.preview.toggle(id);
    if (started && stillWater && stillWater.contentId && id === stillWater.id) recordRecent(stillWater.contentId);
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  }
});
