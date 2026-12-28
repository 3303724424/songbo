const app = getApp();
const api = require('../../utils/api');
const records = require('../../utils/prototype-records');
const persistence = require('../../utils/prototype-persistence');

Page({
  data: {
    statusBarHeight: 20,
    copy: records.REVIEW_COPY,
    connected: true,
    feedbackOptions: records.REVIEW_COPY.feedbackOptions,
    feedback: '',
    checked: false,
    primaryLabel: records.REVIEW_COPY.saveOff,
    saved: false,
    saveError: ''
  },

  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      if (info && info.statusBarHeight) this.setData({ statusBarHeight: info.statusBarHeight });
    } catch (error) { /* default height */ }
    persistence.hydrateApp(app);
    const raw = app.globalData.lastPrototypeSession || app.globalData.session || null;
    const hasRealSession = Boolean(raw && (raw.backendSessionId || raw.dataMode
      || raw.mode === 'questionnaire' || raw.completion !== undefined || Number(raw.elapsedSeconds) > 0));
    // 后端联调会话沿用原型复测画面：连接模拟/真实手环时展示原型体征样稿，
    // 问诊跳过或纯离线时展示“未接入体征数据”。数据展示不改变当前会话与保存结果。
    const source = hasRealSession && raw
      ? { ...raw }
      : { connected: false, mode: 'local-offline', trackTitle: '宫音《归心》',
        durationMinutes: 10, bathMinutes: 10, elapsedSeconds: 0, completion: 100, guideId: 'morning' };
    if (source) {
      const dataMode = source.dataMode || '';
      const connected = ['simulated_device', 'real_device'].includes(dataMode)
        || Boolean(source.connected || source.simulatedDevice);
      const plannedSeconds = Math.max(1, (Number(source.durationMinutes) || 10) * 60
        + (source.backendSessionId && connected ? 180 : 0));
      source.connected = connected;
      source.simulatedDevice = connected;
      source.mode = connected ? 'simulated' : 'local-offline';
      source.trackTitle = '宫音《归心》';
      if (source.completion === undefined || source.completion === null) {
        source.completion = Math.max(0, Math.min(100, Math.round((Number(source.elapsedSeconds) || 0) / plannedSeconds * 100)));
      }
    }
    const session = records.resolveReviewSession(source);
    this._session = session;
    this._connected = Boolean(session.simulated);
    const connected = this._connected;
    this.setData({
      connected,
      checked: !connected,
      primaryLabel: connected ? records.REVIEW_COPY.saveOff : records.REVIEW_COPY.saveOn,
      copy: Object.assign({}, records.REVIEW_COPY, { subtitle: records.buildReviewSubtitle(session) })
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

  async pressPrimary() {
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
    if (!result || !result.ok) {
      this.setData({ saved: false, saveError: '保存失败，请检查本机存储后重试。' });
      wx.showToast({ title: '保存失败，请重试', icon: 'none' });
      return;
    }
    this.savedRecord = result.record;
    app.globalData.lastReviewRecord = result.record;
    // 保留现行后端的自评与关闭会话调用；报告/档案仍可沿用原型本机记录。
    const raw = app.globalData.session || {};
    const backendId = raw.backendSessionId;
    if (backendId) {
      try {
        await api.selfReport(backendId, {
          comfort: this.data.feedback === '更放松一些' ? 8 : 5,
          discomfort: this.data.feedback || undefined
        });
      } catch (error) { console.warn('复测自评同步失败，本机记录已保存', error.message); }
      try { await api.closeSession(backendId); } catch (error) { console.warn('后端会话关闭失败', error.message); }
    }
    this.setData({ saved: true, saveError: '' });
    wx.showToast({ title: '已保存到本机', icon: 'none' });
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
