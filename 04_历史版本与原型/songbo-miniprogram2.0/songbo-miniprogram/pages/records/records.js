const app = getApp()

function formatDate(timestamp) {
  const date = new Date(timestamp)
  return `${date.getMonth() + 1} 月 ${date.getDate()} 日`
}

Page({
  data: {
    hasDevice: false,
    stats: { total: 0, week: 0, minutes: 0, average: '—' },
    records: [],
    latest: null,
    trendCaption: '',
    trendHigh: '10',
    trendLow: '0',
    trendValues: [],
    loggedIn: false
  },
  onShow() {
    const tab = this.getTabBar && this.getTabBar()
    if (tab) tab.setData({ selected: 2 })
    const stats = app.getStats()
    const latest = stats.latest
    this.setData({
      hasDevice: !!(app.globalData.devices && app.globalData.devices.heartRate),
      stats,
      latest,
      records: app.globalData.records.slice(0, 10).map(item => ({ ...item, dateLabel: formatDate(item.createdAt) })),
      loggedIn: !!app.globalData.user,
      trendValues: latest && Number.isFinite(latest.before) && Number.isFinite(latest.after) ? [latest.before, latest.after] : []
    }, () => {
      if (this.canvasReady && this.data.trendValues.length) this.drawTrend()
    })
  },
  onReady() {
    this.canvasReady = true
    if (this.data.trendValues.length) this.drawTrend()
  },
  drawTrend() {
    const values = this.data.trendValues
    const ctx = wx.createCanvasContext('trendCanvas', this)
    const width = 640
    const height = 210
    const padX = 40
    const padY = 25
    ctx.setFillStyle('#FFFFFF')
    ctx.fillRect(0, 0, width, height)
    ctx.setStrokeStyle('#E8EEF8')
    ctx.setLineWidth(1)
    ;[44, 105, 166].forEach(y => {
      ctx.beginPath()
      ctx.moveTo(padX, y)
      ctx.lineTo(width - padX, y)
      ctx.stroke()
    })
    const points = values.map((value, index) => ({
      x: padX + index * (width - padX * 2) / (values.length - 1),
      y: height - padY - value / 10 * (height - padY * 2)
    }))
    ctx.beginPath()
    points.forEach((point, index) => index === 0 ? ctx.moveTo(point.x, point.y) : ctx.lineTo(point.x, point.y))
    ctx.setStrokeStyle('#2864C7')
    ctx.setLineWidth(5)
    ctx.setLineCap('round')
    ctx.stroke()
    points.forEach(point => {
      ctx.beginPath()
      ctx.arc(point.x, point.y, 7, 0, Math.PI * 2)
      ctx.setFillStyle('#2864C7')
      ctx.fill()
    })
    ctx.draw()
  },
  goDevices() { wx.navigateTo({ url: '/pages/devices/devices?mode=manage' }) },
  login() { wx.switchTab({ url: '/pages/profile/profile' }) },
  start() { wx.switchTab({ url: '/pages/experience/experience' }) }
})
