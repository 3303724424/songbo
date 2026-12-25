const app = getApp()

function formatTime(seconds) {
  const safe = Math.max(0, seconds)
  return `${String(Math.floor(safe / 60)).padStart(2, '0')}:${String(safe % 60).padStart(2, '0')}`
}

Page({
  data: {
    output: '外放',
    paused: false,
    elapsed: 0,
    elapsedText: '00:00',
    remaining: '10:00',
    progress: 0,
    durationMinutes: 10,
    connected: false,
    isAlternative: false,
    trackTitle: '静水流深',
    cover: '/assets/cover-still-water.jpg'
  },
  onLoad() {
    const session = app.globalData.session
    const total = (Number(session.durationMinutes) || 10) * 60
    this.totalSeconds = total
    this.audio = wx.createInnerAudioContext()
    this.audio.src = '/assets/singing-bowl-preview.wav'
    this.audio.loop = true
    this.audio.onError(() => {
      this.setData({ paused: true })
      wx.showToast({ title: '声音加载失败，请返回后重试', icon: 'none' })
    })
    this.setData({
      output: session.output || '外放',
      durationMinutes: session.durationMinutes || 10,
      connected: !!(app.globalData.devices && app.globalData.devices.heartRate),
      isAlternative: session.mode === 'alternative',
      trackTitle: session.trackTitle || (session.mode === 'alternative' ? '自然环境声' : '静水流深'),
      cover: session.cover || (session.mode === 'alternative' ? '/assets/cover-pine-wind.jpg' : '/assets/cover-still-water.jpg'),
      remaining: formatTime(total)
    })
    this.timer = setInterval(() => this.tick(), 1000)
    this.audio.play()
  },
  onShow() {
    wx.hideTabBar()
  },
  onUnload() {
    this.stopAudio()
  },
  onHide() {
    if (this.audio) this.audio.pause()
    this.setData({ paused: true })
  },
  stopAudio() {
    if (this.timer) clearInterval(this.timer)
    if (this.audio) {
      this.audio.stop()
      this.audio.destroy()
      this.audio = null
    }
  },
  tick() {
    if (this.data.paused) return
    const elapsed = this.data.elapsed + 1
    if (elapsed >= this.totalSeconds) {
      app.globalData.session.afterLevel = null
      wx.redirectTo({ url: '/pages/review/review' })
      return
    }
    this.setData({
      elapsed,
      elapsedText: formatTime(elapsed),
      remaining: formatTime(this.totalSeconds - elapsed),
      progress: Math.min(100, elapsed / this.totalSeconds * 100)
    })
  },
  chooseOutput(e) {
    const output = e.currentTarget.dataset.value
    app.globalData.session.output = output
    this.setData({ output })
  },
  toggle() {
    const paused = !this.data.paused
    this.setData({ paused })
    if (!this.audio) return
    if (paused) this.audio.pause()
    else this.audio.play()
  },
  finish() {
    wx.showModal({
      title: '结束本次体验？',
      content: '结束后可记录此刻的感受。你也可以继续聆听。',
      confirmText: '结束',
      confirmColor: '#2864C7',
      cancelText: '继续体验',
      success: result => {
        if (result.confirm) {
          this.stopAudio()
          wx.redirectTo({ url: '/pages/review/review' })
        }
      }
    })
  },
  emergency() {
    this.stopAudio()
    wx.showToast({ title: '已停止声音', icon: 'none' })
    setTimeout(() => wx.reLaunch({ url: '/pages/home/home' }), 500)
  }
})
