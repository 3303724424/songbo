const app = getApp();
const store = require('../../utils/records-store');
const report = require('../../utils/report-download');

function niceDate(at) {
  const d = new Date(Number(at) || Date.now());
  return `${d.getFullYear()}/${d.getMonth() + 1}/${d.getDate()} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

function displayRecord(record, index) {
  const device = ['simulated_device', 'real_device'].includes(record.dataMode);
  const tension = (record.timeline || []).filter(p => p.tension != null && Number.isFinite(Number(p.tension)));
  const heart = (record.heartRateTimeline || []).filter(p => p.bpm != null && Number.isFinite(Number(p.bpm)) && Number(p.bpm) > 0);
  return { id: record.id, feedback: record.feedback || '', index, dateLabel: niceDate(record.at),
    title: record.dataMode === 'preview' ? record.title : '个性化定制颂钵',
    sourceLabel: record.dataMode === 'real_device' ? '手环数据' : record.dataMode === 'simulated_device' ? '模拟手环' : '未使用手环',
    minutes: Math.max(0, Math.round((Number(record.durationSeconds) || 0) / 60)),
    hasTension: device && tension.length > 0,
    hasHeart: device && heart.length > 0,
    tensionBefore: tension.length ? Math.round(tension[0].tension) : '—',
    tensionAfter: tension.length ? Math.round(tension[tension.length - 1].tension) : '—',
    tensionCanvasId: `tension-${index}`, heartCanvasId: `heart-${index}` };
}

Page({
  data: { statusBarHeight: 20, records: [], count: 0, minutes: 0, loggedIn: false, archiveError: '' },
  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      if (info && info.statusBarHeight) this.setData({ statusBarHeight: info.statusBarHeight });
    } catch (error) { /* use default */ }
  },
  async onShow() {
    this.visible = true;
    try {
      const saved = await store.list();
      if (!this.visible) return;
      this.history = saved.slice().reverse();
      const records = this.history.map(displayRecord);
      const seconds = saved.reduce((sum, r) => sum + Math.max(0, Number(r.durationSeconds) || 0), 0);
      this.setData({ records, count: records.length, minutes: Math.floor(seconds / 60),
        archiveError: '', loggedIn: !!app.globalData.user }, () => this.drawAll());
    } catch (error) {
      this.history = [];
      this.setData({ records: [], count: 0, minutes: 0, archiveError: '暂时无法读取记录' });
    }
  },
  retryArchive() {
    return this.onShow();
  },
  onReady() { this.drawAll(); },
  onHide() { this.visible = false; this.stopReplay(); },
  onUnload() { this.visible = false; this.stopReplay(); },
  drawAll() {
    (this.data.records || []).forEach(r => {
      if (r.hasTension) this.drawLine(r.tensionCanvasId, this.history[r.index].timeline, 'tension', 0, 10);
      if (r.hasHeart) this.drawHeart(r);
    });
  },
  drawLine(id, samples, field, low, high, limit) {
    wx.createSelectorQuery().in(this).select(`#${id}`).boundingClientRect(rect => {
      if (!rect || !rect.width || !this.visible) return;
      const list = (samples || []).filter(p => p[field] != null && (field !== 'bpm' || p.bpm > 0) && Number.isFinite(Number(p[field])) &&
        (limit == null || Number(p.at) <= limit));
      const ctx = wx.createCanvasContext(id, this), w = rect.width, h = rect.height, pad = 14;
      ctx.clearRect(0, 0, w, h); ctx.setLineWidth(1); ctx.setStrokeStyle('#d9e5dc');
      [0, .5, 1].forEach(f => { const y = pad + f * (h - 2 * pad);
        ctx.beginPath(); ctx.moveTo(pad, y); ctx.lineTo(w - pad, y); ctx.stroke(); });
      const minAt = Number((samples || [])[0] && samples[0].at) || 0;
      const maxAt = Number((samples || [])[samples.length - 1] && samples[samples.length - 1].at) || minAt + 1;
      ctx.setStrokeStyle('#397f69'); ctx.setLineWidth(2.5); ctx.beginPath();
      list.forEach((p, i) => {
        const x = pad + (Number(p.at) - minAt) / Math.max(1, maxAt - minAt) * (w - 2 * pad);
        const y = h - pad - (Math.max(low, Math.min(high, Number(p[field]))) - low) /
          Math.max(1, high - low) * (h - 2 * pad);
        if (list.length === 1) ctx.arc(x, y, 2, 0, Math.PI * 2);
        else if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y);
      });
      if (list.length) ctx.stroke();
      ctx.draw();
    }).exec();
  },
  drawHeart(record, limit) {
    const heart = this.history[record.index].heartRateTimeline || [];
    const values = heart.map(p => Number(p.bpm)).filter(n => Number.isFinite(n) && n > 0);
    if (!values.length) return;
    const low = Math.floor(Math.min(...values) / 10) * 10 - 10;
    const high = Math.ceil(Math.max(...values) / 10) * 10 + 10;
    this.drawLine(record.heartCanvasId, heart, 'bpm', low, high, limit);
  },
  replayHeart(e) {
    const record = this.data.records.find(r => r.index === Number(e.currentTarget.dataset.index));
    if (!record || !record.hasHeart) return;
    this.stopReplay();
    const heart = this.history[record.index].heartRateTimeline || [];
    if (!heart.length) return;
    const lastAt = Number(heart[heart.length - 1].at) || 0;
    const firstAt = Number(heart[0].at) || 0;
    const started = Date.now();
    this.replayTimer = setInterval(() => {
      const limit = firstAt + (Date.now() - started) / 1000 * 4;
      this.drawHeart(record, limit);
      if (limit >= lastAt) this.stopReplay();
    }, 150);
  },
  stopReplay() { if (this.replayTimer) clearInterval(this.replayTimer); this.replayTimer = null; },
  async downloadReport(e) {
    if (this.downloadingReport) return;
    const record = this.history.find(r => r.id === e.currentTarget.dataset.id);
    if (!record) return;
    this.downloadingReport = true;
    try { await report.download(record); }
    catch (error) { wx.showToast({ title: error.message, icon: 'none' }); }
    finally { this.downloadingReport = false; }
  },
  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/profile/profile' });
  }
});
