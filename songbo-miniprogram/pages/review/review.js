const app = getApp();
const api = require('../../utils/api');
const recordsStore = require('../../utils/records-store');

Page({
  data: { hasDevice: false, currentTension: '--', feedbacks: ['更放松一些', '没有明显变化', '感到不适 / 想避开'], feedback: '', saveStatus: '', syncing: false },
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
  selectFeedback(e) {
    if (this.savedRecord) { wx.showToast({ title: '本次记录已保存', icon: 'none' }); return; }
    this.setData({ feedback: e.currentTarget.dataset.value });
  },
  reportRecord() {
    const session = app.globalData.session || {};
    if (!session.recordId) session.recordId = session.backendSessionId || `local-${Date.now()}`;
    if (!session.completedAt) session.completedAt = Date.now();
    if (!session.originalSessionId) session.originalSessionId = session.backendSessionId || null;
    return { id: session.recordId, sessionId: session.originalSessionId,
      at: session.completedAt, durationSeconds: Math.max(0, Number(session.elapsedSeconds) || 0),
      timeline: session.timeline || [], heartRateTimeline: session.heartRateTimeline || [],
      dataMode: session.mode === 'generic' ? 'preview' : session.dataMode,
      title: session.mode === 'generic' ? (session.trackTitle || '声音体验') : '个性化定制颂钵',
      fiveTonePlan: session.initialRecommendation || null, playedAudioHistory: session.playedAudioHistory || [], questionnaire: session.questionnaire || {},
      backgroundKind: session.backgroundKind || null, feedback: this.data.feedback || '' };
  },
  async saveExperience() {
    if (this.savedRecord) return this.savedRecord;
    if (this.data.syncing) return null;
    this.setData({ syncing: true });
    try {
      const session = app.globalData.session;
      const sessionId = session.backendSessionId;
      if (sessionId) {
        try { await api.selfReport(sessionId, { comfort: this.data.feedback === '更放松一些' ? 8 : this.data.feedback === '感到不适 / 想避开' ? 2 : 5, discomfort: this.data.feedback || undefined }); }
        catch (error) { console.warn('体验反馈同步失败：', error.message); }
        try { await api.closeSession(sessionId); } catch (error) { console.warn('会话关闭失败：', error.message); }
      }
      const record = this.reportRecord();
      const result = await recordsStore.save(record);
      this.savedRecord = record;
      wx.setStorageSync('songbo_has_used', true);
      this.setData({ saveStatus: result.storage === 'synced' ? '已保存并同步到账号' : '已保存在本机，登录或联网后可同步' });
      return record;
    } catch (error) {
      this.setData({ saveStatus: '保存失败，请重试' });
      wx.showToast({ title: '保存失败，请重试', icon: 'none' });
      return null;
    } finally { this.setData({ syncing: false }); }
  },
  async downloadReport() {
    const record = await this.saveExperience();
    if (!record) return;
    wx.showLoading({ title: '正在生成报告' });
    wx.request({ url: `${api.baseUrl()}/api/reports/pdf`, method: 'POST', data: record,
      responseType: 'arraybuffer', header: { 'content-type': 'application/json' }, timeout: 30000,
      success: response => {
        if (response.statusCode !== 200) { wx.hideLoading(); wx.showToast({ title: '报告生成失败', icon: 'none' }); return; }
        const filePath = `${wx.env.USER_DATA_PATH}/songbo-report-${Date.now()}.pdf`;
        wx.getFileSystemManager().writeFile({ filePath, data: response.data,
          success: () => { wx.hideLoading(); wx.openDocument({ filePath, fileType: 'pdf', showMenu: true,
            fail: () => wx.showToast({ title: '报告已生成，打开失败', icon: 'none' }) }); },
          fail: () => { wx.hideLoading(); wx.showToast({ title: '报告保存失败', icon: 'none' }); } });
      }, fail: () => { wx.hideLoading(); wx.showToast({ title: '无法连接报告服务', icon: 'none' }); } });
  },
  async done() {
    if (this.savedRecord) { wx.reLaunch({ url: '/pages/home/home' }); return; }
    wx.showModal({ title: '离开本次体验', content: '本次记录尚未保存。是否保存后返回首页？',
      confirmText: '保存并返回', cancelText: '不保存',
      success: async result => {
        if (result.confirm) {
          if (await this.saveExperience()) wx.reLaunch({ url: '/pages/home/home' });
        } else if (result.cancel) {
          const sessionId = app.globalData.session.backendSessionId;
          if (sessionId) { try { await api.closeSession(sessionId); } catch (error) { console.warn('关闭会话失败：', error.message); } }
          wx.reLaunch({ url: '/pages/home/home' });
        }
      }
    });
  }
});
