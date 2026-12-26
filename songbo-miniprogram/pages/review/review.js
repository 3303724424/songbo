const app = getApp();
const records = require('../../utils/prototype-records');

Page({
  data: {
    statusBarHeight: 20,
    copy: records.REVIEW_COPY,
    connected: true,
    feedbackOptions: records.REVIEW_COPY.feedbackOptions,
    feedback: '',
    checked: false,
    primaryLabel: records.REVIEW_COPY.saveOff,
    saved: false
  },

  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      if (info && info.statusBarHeight) this.setData({ statusBarHeight: info.statusBarHeight });
    } catch (error) { /* default height */ }
    const raw = app.globalData.lastPrototypeSession || app.globalData.session || null;
    const session = records.resolveReviewSession(raw);
    this._session = session;
    this._connected = Boolean(session.simulated);
    const connected = this._connected;
    this.setData({
      connected,
      checked: !connected,
      primaryLabel: connected ? records.REVIEW_COPY.saveOff : records.REVIEW_COPY.saveOn
    });
  },

  selectFeedback(e) {
    if (this.data.saved) {
      wx.showToast({ title: '本次记录已保存', icon: 'none' });
      return;
    }
    const value = e && e.currentTarget && e.currentTarget.dataset ? e.currentTarget.dataset.value : '';
    if (this.data.feedbackOptions.includes(value)) this.setData({ feedback: value });
  },

  toggleConsent() {
    if (this.data.saved) {
      wx.showToast({ title: '本次记录已保存', icon: 'none' });
      return;
    }
    const checked = !this.data.checked;
    this.setData({
      checked,
      primaryLabel: checked ? records.REVIEW_COPY.saveOn : records.REVIEW_COPY.saveOff
    });
  },

  pressPrimary() {
    if (this.data.saved) {
      this.goHome();
      return;
    }
    if (!this.data.checked) {
      this.goHome();
      return;
    }
    const record = records.buildReviewRecord({
      session: this._session,
      feedback: this.data.feedback,
      connected: this._connected,
      now: Date.now()
    });
    const result = records.saveReview(record);
    this.savedRecord = result.record;
    app.globalData.lastReviewRecord = result.record;
    this.setData({ saved: true });
    wx.showToast({ title: '已保存到本机（本地演示）', icon: 'none' });
    this.goHome();
  },

  goHome() {
    wx.reLaunch({ url: '/pages/home/home' });
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.reLaunch({ url: '/pages/home/home' });
  }
});
