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
    primaryLabel: '保存本次体验', saved: false, saveStatus: '', saveError: ''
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
      sourceNote: connected ? '曲线根据本次体验采集的数据生成，仅供参考' : '未连接手环，本次不生成生理曲线' }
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
          if (values.length === 1) ctx.arc(x, y, 2, 0, Math.PI * 2);
          else if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y);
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
    if (!this.data.saved && !this.saving) this.setData({ checked: !this.data.checked,
      primaryLabel: this.data.checked ? '不保存，返回首页' : '保存本次体验', saveError: '' });
  },
  record() {
    const session = app.globalData.session || {};
    session.recordId = session.recordId || session.backendSessionId || `local-${Date.now()}`;
    session.completedAt = session.completedAt || Date.now();
    const name = (app.globalData.user || {}).name || '';
    return { id: session.recordId, sessionId: session.backendSessionId || null,
      name,
      at: session.completedAt, durationSeconds: Math.max(0, Number(session.elapsedSeconds) || 0),
      timeline: session.timeline || [], heartRateTimeline: session.heartRateTimeline || [],
      dataMode: session.mode === 'generic' ? 'preview' : (session.dataMode || 'questionnaire'),
      title: session.mode === 'generic' ? (session.trackTitle || '声音体验') : '个性化定制颂钵',
      fiveTonePlan: (session.backendStatus || {}).fiveTonePlan || session.initialRecommendation || null,
      playedAudioHistory: session.playedAudioHistory || [],
      questionnaire: session.questionnaire || {}, backgroundKind: session.backgroundKind || null,
      feedback: this.data.feedback || '' };
  },
  async saveExperience() {
    if (this.savedRecord) return this.savedRecord;
    if (!this.data.checked) { wx.showToast({ title: '请先勾选保存说明', icon: 'none' }); return null; }
    if (this.saving) return null;
    this.saving = true;
    this.setData({ saveError: '' });
    try {
      const sessionId = (app.globalData.session || {}).backendSessionId;
      if (sessionId && !this.closed) {
        try { await api.selfReport(sessionId, { comfort: this.data.feedback === '更放松一些' ? 8 : 5,
          discomfort: this.data.feedback || undefined }); } catch (error) { console.warn(error); }
        try { await api.closeSession(sessionId); this.closed = true; } catch (error) { console.warn(error); }
      }
      const record = this.record();
      const result = await recordsStore.save(record);
      this.savedRecord = record;
      app.globalData.lastReviewRecord = record;
      try { wx.setStorageSync('songbo_has_used', true); } catch (error) { console.warn(error); }
      this.setData({ saved: true, saveStatus: result.storage === 'synced' ? '已同步到账号' : '已保存在本机',
        primaryLabel: '返回首页' });
      return record;
    } catch (error) {
      this.setData({ saveError: '保存失败，请重试' });
      return null;
    } finally { this.saving = false; }
  },
  async downloadReport() {
    if (this.downloadingReport) return;
    this.downloadingReport = true;
    try {
      const saved = this.data.checked ? await this.saveExperience() : null;
      await report.download(saved || this.record());
    } catch (error) {
      wx.showToast({ title: error.message, icon: 'none' });
    } finally {
      this.downloadingReport = false;
    }
  },
  async pressPrimary() {
    if (this.saving) return;
    if (!this.data.checked) {
      const id = (app.globalData.session || {}).backendSessionId;
      if (id && !this.closed) {
        try { await api.closeSession(id); this.closed = true; }
        catch (error) { console.warn(error); }
      }
    } else if (!this.data.saved && !await this.saveExperience()) return;
    wx.reLaunch({ url: '/pages/home/home' });
  },
  goBack() { return this.pressPrimary(); }
});
