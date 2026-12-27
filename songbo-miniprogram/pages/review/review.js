const app = getApp();
const api = require('../../utils/api');
const recordsStore = require('../../utils/records-store');
const report = require('../../utils/report-download');
const { REVIEW_COPY } = require('../../utils/prototype-records');

function tensionValues(session) {
  return (session.timeline || []).filter(item => item && item.tension != null)
    .map(item => Number(item.tension)).filter(Number.isFinite);
}

Page({
  data: {
    statusBarHeight: 20, copy: REVIEW_COPY, connected: false,
    feedbackOptions: REVIEW_COPY.feedbackOptions, feedback: '', checked: true,
    primaryLabel: '保存本次体验', saved: false, saveStatus: ''
  },
  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      if (info && info.statusBarHeight) this.setData({ statusBarHeight: info.statusBarHeight });
    } catch (error) { /* use default */ }
  },
  onShow() {
    const session = app.globalData.session || {};
    const connected = ['simulated_device', 'real_device'].includes(session.dataMode);
    const values = tensionValues(session);
    this.setData({ connected, copy: { ...REVIEW_COPY,
      title: session.mode === 'generic' ? (session.trackTitle || '声音体验') : '本次体验',
      subtitle: `${session.mode === 'generic' ? '声音体验' : '个性化定制颂钵'} · ${Math.max(0, Math.floor((session.elapsedSeconds || 0) / 60))} 分钟`,
      meta: (session.initialRecommendation || {}).title || (session.mode === 'generic' ? '声音库音频' : '根据问卷生成的颂钵方案'),
      tensionBefore: values.length ? String(Math.round(values[0])) : '—',
      tensionAfter: values.length ? String(Math.round(values[values.length - 1])) : '—',
      tensionBadge: session.dataMode === 'real_device' ? '手环数据估计' : '模拟数据估计',
      baselineLabel: '开始采集', endLabel: '结束采集',
      demoNote: connected ? '曲线根据本次体验采集的数据生成，仅供参考' : '未连接手环，本次不生成生理曲线' }
    }, () => this.drawTrend(values));
  },
  onReady() { this.drawTrend(tensionValues(app.globalData.session || {})); },
  drawTrend(values) {
    if (!this.data.connected) return;
    wx.createSelectorQuery().in(this).select('#reviewTrend').boundingClientRect(rect => {
      if (!rect || !rect.width) return;
      const ctx = wx.createCanvasContext('reviewTrend', this);
      const w = rect.width, h = rect.height, pad = 14;
      ctx.clearRect(0, 0, w, h);
      ctx.setStrokeStyle('#d6e1d9'); ctx.setLineWidth(1);
      [0, 5, 10].forEach(n => { const y = h - pad - n / 10 * (h - 2 * pad);
        ctx.beginPath(); ctx.moveTo(pad, y); ctx.lineTo(w - pad, y); ctx.stroke(); });
      if (!values.length) {
        ctx.setFillStyle('#526d5d'); ctx.setFontSize(12);
        ctx.fillText('有效数据不足，暂无曲线', pad, h / 2);
      } else {
        ctx.setStrokeStyle('#377e68'); ctx.setLineWidth(3); ctx.beginPath();
        values.forEach((value, i) => {
          const x = pad + i / Math.max(1, values.length - 1) * (w - 2 * pad);
          const y = h - pad - Math.max(0, Math.min(10, value)) / 10 * (h - 2 * pad);
          if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y);
        });
        ctx.stroke();
      }
      ctx.draw();
    }).exec();
  },
  selectFeedback(e) {
    if (!this.data.saved) this.setData({ feedback: e.currentTarget.dataset.value });
  },
  toggleConsent() {
    if (!this.data.saved) this.setData({ checked: !this.data.checked });
  },
  record() {
    const session = app.globalData.session || {};
    session.recordId = session.recordId || session.backendSessionId || `local-${Date.now()}`;
    session.completedAt = session.completedAt || Date.now();
    return { id: session.recordId, sessionId: session.backendSessionId || null,
      at: session.completedAt, durationSeconds: Math.max(0, Number(session.elapsedSeconds) || 0),
      timeline: session.timeline || [], heartRateTimeline: session.heartRateTimeline || [],
      dataMode: session.mode === 'generic' ? 'preview' : (session.dataMode || 'questionnaire'),
      title: session.mode === 'generic' ? (session.trackTitle || '声音体验') : '个性化定制颂钵',
      fiveTonePlan: session.initialRecommendation || null,
      playedAudioHistory: session.playedAudioHistory || [],
      questionnaire: session.questionnaire || {}, backgroundKind: session.backgroundKind || null,
      feedback: this.data.feedback || '' };
  },
  async saveExperience() {
    if (this.savedRecord) return this.savedRecord;
    if (!this.data.checked) { wx.showToast({ title: '请先勾选保存说明', icon: 'none' }); return null; }
    if (this.saving) return null;
    this.saving = true;
    try {
      const sessionId = (app.globalData.session || {}).backendSessionId;
      if (sessionId) {
        try { await api.selfReport(sessionId, { comfort: this.data.feedback === '更放松一些' ? 8 : 5,
          discomfort: this.data.feedback || undefined }); } catch (error) { console.warn(error); }
        try { await api.closeSession(sessionId); } catch (error) { console.warn(error); }
      }
      const record = this.record();
      const result = await recordsStore.save(record);
      this.savedRecord = record;
      app.globalData.lastReviewRecord = record;
      wx.setStorageSync('songbo_has_used', true);
      this.setData({ saved: true, saveStatus: result.storage === 'synced' ? '已同步到账号' : '已保存在本机',
        primaryLabel: '返回首页' });
      return record;
    } catch (error) {
      wx.showToast({ title: error.message || '保存失败', icon: 'none' });
      return null;
    } finally { this.saving = false; }
  },
  async downloadReport() {
    const record = await this.saveExperience();
    if (!record) return;
    try { await report.download(record); }
    catch (error) { wx.showToast({ title: error.message, icon: 'none' }); }
  },
  async pressPrimary() {
    if (this.data.saved || await this.saveExperience()) wx.reLaunch({ url: '/pages/home/home' });
  },
  async goHome() {
    if (this.savedRecord || await this.saveExperience()) wx.reLaunch({ url: '/pages/home/home' });
  },
  goBack() { this.goHome(); }
});
