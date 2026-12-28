const recordsUtil = require('../../utils/prototype-records');
const archiveReport = require('../../utils/archive-report');
const reportDownload = require('../../utils/report-download');

Page({
  data: {
    statusBarHeight: 20,
    copy: recordsUtil.ARCHIVE_COPY,
    archive: { stats: [], distribution: '', primary: {}, records: [] },
    replaying: false,
    replayCursor: 0,
    replayLeft: 4,
    replayCompleted: false,
    heartLabel: '',
    archiveError: '',
    downloadingPdf: false,
    pdfError: ''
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
    const read = recordsUtil.readSavedReviewsSafe();
    const archive = recordsUtil.buildArchive(read.ok ? read.records : []);
    this.setData({
      archiveError: read.ok ? '' : '本机记录读取失败，请点“重新读取”再试。',
      pdfError: ''
    });
    this._archive = archive;
    this._activeRecordId = archive.primary ? archive.primary.id : '';
    this.stopReplay({ silent: true });
    this.applyArchiveView();
  },

  retryArchive() {
    this.refreshArchive();
    if (!this.data.archiveError) wx.showToast({ title: '已重新读取本机记录', icon: 'none' });
  },

  applyArchiveView() {
    const archive = this._archive || { stats: [], records: [] };
    const all = archive.records || [];
    const active = all.find(item => item.id === this._activeRecordId) || all[0] || archive.primary || {};
    const more = all.filter(item => item.id !== active.id);
    const view = Object.assign({}, archive, { primary: active, moreRecords: more });
    this.setData({
      archive: view,
      heartLabel: active && active.simulated ? active.heartSource : ''
    });
  },

  selectRecord(e) {
    const id = e && e.currentTarget && e.currentTarget.dataset ? e.currentTarget.dataset.id : '';
    if (!id || !this._archive) return;
    const exists = (this._archive.records || []).some(item => item.id === id);
    if (!exists || id === this._activeRecordId) return;
    if (this.data.replaying) this.stopReplay();
    this._activeRecordId = id;
    this.setData({ pdfError: '' });
    this.applyArchiveView();
  },

  // 仅导出当前选中的档案记录；本地原型没有逐点体征/完整问卷，适配层会如实留空。
  async downloadArchivePdf() {
    if (this._pdfBusy) return;
    const active = this.data.archive && this.data.archive.primary;
    if (!active || !active.id) {
      wx.showToast({ title: '暂无可导出的档案记录', icon: 'none' });
      return;
    }
    let payload;
    try {
      payload = archiveReport.buildReportPayload(active);
    } catch (error) {
      const message = (error && error.message) || '档案记录不正确';
      this.setData({ pdfError: message });
      wx.showToast({ title: message, icon: 'none' });
      return;
    }
    this._pdfBusy = true;
    this.setData({ downloadingPdf: true, pdfError: '' });
    try {
      const filePath = await reportDownload.download(payload);
      this._lastPdfPath = filePath;
      this.setData({ downloadingPdf: false });
      wx.showToast({ title: 'PDF 报告已生成', icon: 'none' });
    } catch (error) {
      const message = (error && error.message) || '报告生成失败，请稍后重试';
      this.setData({ downloadingPdf: false, pdfError: message });
      wx.showToast({ title: message, icon: 'none', duration: 2600 });
    } finally {
      this._pdfBusy = false;
    }
  },

  selectPrevious() {
    if (!this._archive || !this._archive.records || this._archive.records.length < 2) return;
    const index = this._archive.records.findIndex(item => item.id === this._activeRecordId);
    const next = this._archive.records[index + 1];
    if (!next) {
      wx.showToast({ title: '已经是最早一条记录', icon: 'none' });
      return;
    }
    if (this.data.replaying) this.stopReplay();
    this._activeRecordId = next.id;
    this.applyArchiveView();
    if (typeof wx.pageScrollTo === 'function') wx.pageScrollTo({ scrollTop: 0, duration: 180 });
  },

  openPlan() {
    wx.navigateTo({ url: '/pages/plan/plan' });
  },

  toggleReplay() {
    // 选中的历史记录才是当前展示的主卡片；回放应针对该条，而不是始终取最新一条。
    const primary = (this.data.archive && this.data.archive.primary)
      || (this._archive && this._archive.primary);
    if (!primary || !primary.simulated) {
      wx.showToast({ title: '本次未接入体征数据', icon: 'none' });
      return;
    }
    if (this.data.replaying) {
      this.stopReplay();
      return;
    }
    if (this.data.replayCompleted) this.resetReplayView();
    this.setData({ replaying: true, replayCompleted: false, replayCursor: 0, replayLeft: 4, heartLabel: recordsUtil.ARCHIVE_COPY.replayLabel });
    this._replayTimer = setInterval(() => {
      const next = this.data.replayCursor + 1;
      if (next >= 59) {
        this.clearReplayTimer();
        this.setData({
          replayCursor: 59,
          replayLeft: 96,
          replaying: false,
          replayCompleted: true,
          heartLabel: recordsUtil.ARCHIVE_COPY.replayCompleteLabel
        });
        return;
      }
      const seconds = Math.max(19, next);
      this.setData({
        replayCursor: next,
        replayLeft: 4 + next / 59 * 92,
        heartLabel: `历史回放 · 4倍速 0:${String(seconds).padStart(2, '0')}`
      });
    }, 250);
  },

  clearReplayTimer() {
    if (this._replayTimer) {
      clearInterval(this._replayTimer);
      this._replayTimer = null;
    }
  },

  resetReplayView() {
    const active = (this._archive && this._archive.records || []).find(item => item.id === this._activeRecordId)
      || (this._archive && this._archive.primary) || {};
    this.setData({
      replaying: false,
      replayCompleted: false,
      replayCursor: 0,
      replayLeft: 4,
      heartLabel: active && active.simulated ? active.heartSource : ''
    });
  },

  stopReplay(options) {
    this.clearReplayTimer();
    if (this.data.replaying || this.data.replayCompleted || (options && options.silent)) this.resetReplayView();
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/profile/profile' });
  }
});
