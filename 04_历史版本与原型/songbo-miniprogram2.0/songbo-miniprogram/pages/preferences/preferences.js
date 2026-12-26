const app = getApp()

Page({
  data: {
    goals: ['放松安定', '准备入睡', '恢复专注'],
    durations: ['3 分钟', '10 分钟', '20 分钟'],
    sounds: ['轻柔、留白多', '节奏更清晰', '极低音量'],
    goal: '放松安定', duration: '10 分钟', sound: '轻柔、留白多'
  },
  onLoad() {
    const p = app.globalData.preferences
    this.setData({ goal: p.goal, duration: p.duration, sound: p.sound })
  },
  selectGoal(e) { this.setData({ goal: e.currentTarget.dataset.value }) },
  selectDuration(e) { this.setData({ duration: e.currentTarget.dataset.value }) },
  selectSound(e) { this.setData({ sound: e.currentTarget.dataset.value }) },
  next() {
    app.globalData.preferences = { goal: this.data.goal, duration: this.data.duration, sound: this.data.sound }
    const mode = app.globalData.survey.discomfort === '明显不适，不想继续' ? 'alternative' : 'bowl'
    app.globalData.session = {
      ...app.globalData.session,
      beforeLevel: app.globalData.survey.level,
      afterLevel: null,
      mode,
      trackTitle: mode === 'alternative' ? '自然环境声' : '静水流深',
      durationMinutes: Number(this.data.duration.match(/\d+/)[0]),
      cover: mode === 'alternative' ? '/assets/cover-pine-wind.jpg' : '/assets/cover-still-water.jpg'
    }
    wx.navigateTo({ url: '/pages/devices/devices' })
  }
})
