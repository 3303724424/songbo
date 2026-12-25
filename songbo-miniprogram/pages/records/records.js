const app = getApp();
const recordsStore = require('../../utils/records-store');
Page({
  data: { loggedIn: false, records: [], recordCount: 0 },
  async onShow() {
    this.replayVisible = true;
    this.stopReplay();
    const tab = this.getTabBar && this.getTabBar();
    if (tab) tab.setData({selected: 2});
    const saved = await recordsStore.list();
    if (!this.replayVisible) return;
    const records = saved.slice().reverse().map((r, index) => {
      const device = ['simulated_device', 'real_device'].includes(r.dataMode);
      const points = (r.timeline || []).filter(p => p.tension != null && Number.isFinite(Number(p.tension)));
      const heartPoints = (r.heartRateTimeline || []).filter(p => p.bpm != null && Number.isFinite(Number(p.bpm)));
      const fromDevice = heartPoints.some(p => p.bpmSource === 'device');
      const fromEstimate = heartPoints.some(p => p.bpmSource === 'ppg_estimate');
      let heartSource = '';
      if (r.dataMode === 'real_device' && heartPoints.length) {
        if (fromDevice && fromEstimate) heartSource = '设备上报与 PPG 估算';
        else if (fromDevice) heartSource = '设备上报心率';
        else if (fromEstimate) heartSource = '基于 PPG 估算';
        else heartSource = '历史记录 · 心率来源未细分';
      }
      return {...r, canvasId: 'recordTrend' + index, date: new Date(r.at).toLocaleString(),
        title: r.fiveTonePlan && r.fiveTonePlan.trackTitle ? `${r.fiveTonePlan.trackTitle} · 个性化定制颂钵` : (device || r.dataMode === 'questionnaire' ? '个性化定制颂钵' : (r.title || '体验记录')), points, heartCanvasId: 'heartTrend' + index,
        hasHeart: device && heartPoints.length > 0, heartSource,
        source: r.dataMode === 'simulated_device' ? '模拟手环' : r.dataMode === 'real_device' ? '手环数据' : r.dataMode ? '未使用手环' : '历史记录（来源未标注）',
        showChart: device && points.length > 0,
        emptyText: !r.dataMode ? '旧记录未保存设备来源，暂不展示生理曲线' : device ? '有效数据不足，暂无曲线' : '连接手环后可识别'};
    });
    this.setData({loggedIn: !!app.globalData.user, records, recordCount: records.length}, () => this.drawCharts());
  },
  onReady() { this.drawCharts(); },
  onHide() { this.replayVisible = false; this.stopReplay(); },
  onUnload() { this.replayVisible = false; this.stopReplay(); },
  stopReplay() { if (this.replayTimer) clearInterval(this.replayTimer); this.replayTimer = null; this.replayId = null; },
  replayHeart(e) {
    const r = this.data.records.find(r => r.heartCanvasId === e.currentTarget.dataset.id);
    if (r) { this.stopReplay(); this.drawHeart(r, true); }
  },
  drawCharts() {
    this.data.records.forEach(r => {
      if (r.hasHeart) this.drawHeart(r);
      if (!r.showChart) return;
      wx.createSelectorQuery().in(this).select('#' + r.canvasId).boundingClientRect(rect => {
        if (!rect || !rect.width) return;
        const ctx = wx.createCanvasContext(r.canvasId, this);
        const w = rect.width, h = rect.height, pad = 20;
        ctx.clearRect(0, 0, w, h);
        ctx.setStrokeStyle('#E8EEF8'); ctx.setLineWidth(1);
        [0, 5, 10].forEach(v => { const y = h-pad-v/10*(h-2*pad); ctx.beginPath(); ctx.moveTo(pad,y); ctx.lineTo(w-pad,y); ctx.stroke(); });
        const first = Number(r.points[0].at) || 0;
        const span = Math.max(1, (Number(r.points[r.points.length-1].at)||0)-first);
        const points = r.points.map(p => ({x: pad+((Number(p.at)||0)-first)/span*(w-2*pad), y: h-pad-Math.max(0,Math.min(10,Number(p.tension)))/10*(h-2*pad)}));
        ctx.setStrokeStyle('#2864C7'); ctx.setLineWidth(2); ctx.beginPath();
        points.forEach((p,i) => i ? ctx.lineTo(p.x,p.y) : ctx.moveTo(p.x,p.y)); ctx.stroke();
        if(points.length === 1) { ctx.beginPath(); ctx.arc(points[0].x,points[0].y,3,0,Math.PI*2); ctx.setFillStyle('#2864C7'); ctx.fill(); }
        ctx.draw();
      }).exec();
    });
  },
  login() { wx.switchTab({url:'/pages/profile/profile'}); },
  downloadReport(e) {
    const record = this.data.records.find(r => r.id === e.currentTarget.dataset.id);
    if (!record) return;
    const api = require('../../utils/api');
    wx.showLoading({ title: '正在生成报告' });
    wx.request({ url: `${api.baseUrl()}/api/reports/pdf`, method: 'POST', data: record,
      responseType: 'arraybuffer', header: { 'content-type': 'application/json' }, timeout: 30000,
      success: response => {
        if (response.statusCode !== 200) { wx.hideLoading(); wx.showToast({ title: '报告生成失败', icon: 'none' }); return; }
        const filePath = `${wx.env.USER_DATA_PATH}/songbo-report-${Date.now()}.pdf`;
        wx.getFileSystemManager().writeFile({ filePath, data: response.data,
          success: () => { wx.hideLoading(); wx.openDocument({ filePath, fileType: 'pdf', showMenu: true,
            fail: () => wx.showToast({ title: '打开报告失败', icon: 'none' }) }); },
          fail: () => { wx.hideLoading(); wx.showToast({ title: '报告保存失败', icon: 'none' }); } });
      }, fail: () => { wx.hideLoading(); wx.showToast({ title: '无法连接报告服务', icon: 'none' }); } });
  },
  drawHeart(r, requested = false) {
    const animate = requested || (!this.replayId && r === this.data.records.find(item => item.hasHeart));
    if (animate) this.replayId = r.heartCanvasId;
    wx.createSelectorQuery().in(this).select('#' + r.heartCanvasId).boundingClientRect(rect => {
      if (!rect || !rect.width || !this.replayVisible) return;
      const samples = r.heartRateTimeline;
      const valid = samples.filter(p => p.bpm != null && Number.isFinite(Number(p.bpm)));
      if (!valid.length) return;
      const low = Math.floor(Math.min(...valid.map(p => Number(p.bpm))) / 10) * 10 - 10;
      const high = Math.ceil(Math.max(...valid.map(p => Number(p.bpm))) / 10) * 10 + 10;
      const first = Number(samples[0].at), span = Math.max(1, Number(samples[samples.length-1].at)-first);
      const ctx = wx.createCanvasContext(r.heartCanvasId, this), w = rect.width, h = rect.height;
      const started = Date.now();
      const render = () => {
      const end = animate ? first + ((Date.now()-started)/1000 * 4) % (span+1) : first+span;
      const windowSeconds = animate ? 30 : span;
      const start = animate ? end-windowSeconds : first;
      ctx.clearRect(0,0,w,h); ctx.setFontSize(10); ctx.setFillStyle('#71809A');
      const seconds = Math.max(0, Math.floor(end-first));
      ctx.fillText((animate ? '历史回放 · 4倍速 ' : '完整记录 ') + Math.floor(seconds/60) + ':' + String(seconds%60).padStart(2,'0'), 34, 12);
      [low, (low+high)/2, high].forEach(v => { const y = h-20-(v-low)/(high-low)*(h-40); ctx.fillText(String(v),0,y); });
      ctx.setStrokeStyle('#2864C7'); ctx.setFillStyle('#2864C7'); ctx.setLineWidth(2);
      let previous = null;
      samples.forEach(p => {
        if (Number(p.at) < start || Number(p.at) > end) { previous = null; return; }
        if (p.bpm == null || !Number.isFinite(Number(p.bpm))) { previous = null; return; }
        const x = 30+(Number(p.at)-start)/windowSeconds*(w-45), y = h-20-(Number(p.bpm)-low)/(high-low)*(h-40);
        if (previous && Number(p.at)-previous.at <= 3) { ctx.beginPath(); ctx.moveTo(previous.x,previous.y); ctx.lineTo(x,y); ctx.stroke(); }
        else { ctx.beginPath(); ctx.arc(x,y,2,0,Math.PI*2); ctx.fill(); }
        previous = {x,y,at:Number(p.at)};
      });
      ctx.draw();
      };
      render();
      if (animate && this.replayId === r.heartCanvasId) {
        if (this.replayTimer) clearInterval(this.replayTimer);
        this.replayTimer = setInterval(render, 100);
      }
    }).exec();
  },
  start() { wx.switchTab({url:'/pages/experience/experience'}); }
});
