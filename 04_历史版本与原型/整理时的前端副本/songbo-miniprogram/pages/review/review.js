const app = getApp();
const api = require('../../utils/api');

Page({
  data: { hasDevice: false, currentTension: '--', feedbacks: ['更放松一些', '没有明显变化', '感到不适 / 想避开'], feedback: '', save: false, actionLabel: '不保存并返回', syncing: false },
  onShow() {
    wx.hideTabBar();
    const hasDevice = ['simulated_device', 'real_device'].includes(app.globalData.session.dataMode) && app.globalData.session.mode !== 'generic';
    const timeline = app.globalData.session.timeline || wx.getStorageSync('songbo_latest_timeline') || [];
    const values = timeline.filter(item => item.tension != null).map(item => Number(item.tension)).filter(Number.isFinite);
    this.setData({ hasDevice, currentTension: hasDevice && values.length ? Math.round(values[values.length - 1]) : '--' }, () => { if (hasDevice) this.drawTrend(values); });
  },
  onReady() {
    if (this.data.hasDevice) this.drawTrend((app.globalData.session.timeline || []).filter(p => p.tension != null).map(p => Number(p.tension)).filter(Number.isFinite));
  },
  drawTrend(values) {
    wx.createSelectorQuery().in(this).select('.trend-canvas').boundingClientRect(rect => {
    if (!rect || !rect.width || !rect.height) return;
    const list = values;
    const ctx = wx.createCanvasContext('reviewTrend', this); const width = rect.width; const height = rect.height; const pad = 16;
    ctx.clearRect(0, 0, width, height);
    ctx.setStrokeStyle('#E8EEF8'); ctx.setLineWidth(1); [0, 5, 10].forEach(v => { const y = height-pad-v/10*(height-pad*2); ctx.beginPath(); ctx.moveTo(pad, y); ctx.lineTo(width-pad, y); ctx.stroke(); });
    if (!list.length) { ctx.setFillStyle('#71809A'); ctx.setFontSize(12); ctx.fillText('有效数据不足，暂未生成曲线', pad, height / 2); ctx.draw(); return; }
    const points = list.map((v, i) => ({ x: pad + i * (width - pad * 2) / Math.max(1, list.length - 1), y: height - pad - (Math.max(0, Math.min(10, v)) / 10) * (height - pad * 2) }));
    ctx.beginPath(); points.forEach((p, i) => i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)); ctx.setStrokeStyle('#2864C7'); ctx.setLineWidth(4); ctx.setLineCap('round'); ctx.stroke(); ctx.draw();
    if (points.length === 1) { ctx.beginPath(); ctx.arc(points[0].x, points[0].y, 3, 0, Math.PI*2); ctx.setFillStyle('#2864C7'); ctx.fill(); ctx.draw(true); }
    }).exec();
  },
  selectFeedback(e) { this.setData({ feedback: e.currentTarget.dataset.value }); },
  toggleSave() { const save = !this.data.save; this.setData({ save, actionLabel: save ? '保存并返回' : '不保存并返回' }); },
  async done() {
    if (this.data.syncing) return; this.setData({ syncing: true });
    const sessionId = app.globalData.session.backendSessionId;
    const timeline = app.globalData.session.timeline || [];
    app.globalData.session.timeline = timeline;
    wx.setStorageSync('songbo_latest_timeline', timeline);
    if (sessionId) {
      try {
        await api.selfReport(sessionId, { comfort: this.data.feedback === '更放松一些' ? 8 : this.data.feedback === '感到不适 / 想避开' ? 2 : 5, discomfort: this.data.feedback || undefined });
      } catch (error) { console.warn('体验反馈同步失败：', error.message); }
      try { await api.closeSession(sessionId); } catch (error) { console.warn('会话关闭失败：', error.message); }
      app.globalData.session.backendSessionId = null;
    }
    if (this.data.save) {
      wx.setStorageSync('songbo_has_used', true);
      const saved = wx.getStorageSync('songbo_saved_records') || [];
      const savedAt=Date.now();const durationSeconds=Math.max(0,Number(app.globalData.session.elapsedSeconds)||(Number(app.globalData.session.durationMinutes)||0)*60);
      saved.push({ id:app.globalData.session.backendSessionId||`local-${savedAt}`,at:savedAt,durationSeconds,timeline,heartRateTimeline:app.globalData.session.heartRateTimeline||[],dataMode:app.globalData.session.mode==='generic'?'preview':app.globalData.session.dataMode,title:app.globalData.session.mode==='generic'?(app.globalData.session.trackTitle||'声音体验'):'个性化定制颂钵',feedback:this.data.feedback||'' });
      wx.setStorageSync('songbo_saved_records', saved.slice(-50));
    }
    wx.showToast({ title: this.data.save ? '记录已保存' : '已结束体验', icon: 'success' });
    setTimeout(() => wx.reLaunch({ url: '/pages/home/home' }), 700);
  }
});
