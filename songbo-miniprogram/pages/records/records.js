const recordsUtil = require('../../utils/prototype-records');

Page({
  data: {
    statusBarHeight: 20,
    copy: recordsUtil.ARCHIVE_COPY,
    archive: { stats: [], distribution: '', primary: {}, records: [] },
    replaying: false,
    replayCursor: 0,
    heartLabel: ''
  },

  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      if (info && info.statusBarHeight) this.setData({ statusBarHeight: info.statusBarHeight });
    } catch (error) { /* default height */ }
    this.refreshArchive();
  },

  onShow() {
    this.refreshArchive();
  },

  onHide() {
    this.stopReplay();
  },

  onUnload() {
    this.stopReplay();
  },

  refreshArchive() {
    const archive = recordsUtil.buildArchive(recordsUtil.readSavedReviews());
    this._archive = archive;
    if (this.data.replaying) this.stopReplay();
    this.setData({
      archive,
      heartLabel: archive.primary && archive.primary.simulated ? archive.primary.heartSource : ''
    });
  },

  toggleReplay() {
    const primary = this._archive && this._archive.primary;
    if (!primary || !primary.simulated) {
      wx.showToast({ title: '本次未接入体征数据', icon: 'none' });
      return;
    }
    if (this.data.replaying) {
      this.stopReplay();
      return;
    }
    this.setData({ replaying: true, replayCursor: 0, heartLabel: recordsUtil.ARCHIVE_COPY.replayLabel });
    this._replayTimer = setInterval(() => {
      const next = this.data.replayCursor + 1;
      if (next >= 19) {
        this.setData({ replayCursor: 19 });
        this.stopReplay();
        return;
      }
      this.setData({ replayCursor: next });
    }, 300);
  },

  stopReplay() {
    if (this._replayTimer) {
      clearInterval(this._replayTimer);
      this._replayTimer = null;
    }
    if (this.data.replaying) {
      const primary = this._archive && this._archive.primary;
      this.setData({
        replaying: false,
        replayCursor: 0,
        heartLabel: primary && primary.simulated ? primary.heartSource : ''
      });
    }
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/profile/profile' });
  }
});
