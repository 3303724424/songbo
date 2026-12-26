const app = getApp()

Page({
  data: {
    goals: ['放松安定', '准备入睡', '恢复专注'],
    durations: ['3 分钟', '10 分钟', '20 分钟'],
    sounds: ['轻柔、留白多', '节奏更清晰', '极低音量'],
    events: ['压力事务', '睡前思绪', '身体疲惫', '没有明确原因'],
    discomforts: ['没有', '有一点不适', '明显不适，不想继续'],
    goal: '放松安定',
    duration: '10 分钟',
    sound: '轻柔、留白多',
    event: '没有补充',
    discomfort: '没有',
    level: 5,
    showDetails: false,
    showDurationPicker: false,
    customMinutes: 15,
    isCustomDuration: false,
    showNotice: true
  },
  onShow() {
    wx.hideTabBar()
  },
  onLoad() {
    const p = app.globalData.preferences
    const matched = /^(\d+) 分钟$/.exec(p.duration)
    const level = app.globalData.survey.level
    this.setData({
      goal: p.goal,
      duration: p.duration,
      sound: p.sound,
      level: Number.isFinite(level) ? level : 5,
      customMinutes: matched ? Number(matched[1]) : 15,
      isCustomDuration: !this.data.durations.includes(p.duration)
    })
  },
  startSurvey() {
    this.setData({ showNotice: false })
  },
  stopTap() {},
  selectGoal(e) { this.setData({ goal: e.currentTarget.dataset.value }) },
  selectDuration(e) { this.setData({ duration: e.currentTarget.dataset.value, isCustomDuration: false }) },
  openDurationPicker() { this.setData({ showDurationPicker: true }) },
  closeDurationPicker() { this.setData({ showDurationPicker: false }) },
  customMinuteChange(e) { this.setData({ customMinutes: Number(e.detail.value) }) },
  chooseQuickMinute(e) { this.setData({ customMinutes: Number(e.currentTarget.dataset.value) }) },
  confirmCustomDuration() {
    this.setData({ duration: `${this.data.customMinutes} 分钟`, isCustomDuration: true, showDurationPicker: false })
  },
  selectSound(e) { this.setData({ sound: e.currentTarget.dataset.value }) },
  selectEvent(e) { this.setData({ event: e.currentTarget.dataset.value }) },
  selectDiscomfort(e) { this.setData({ discomfort: e.currentTarget.dataset.value }) },
  levelChange(e) { this.setData({ level: Number(e.detail.value) }) },
  toggleDetails() { this.setData({ showDetails: !this.data.showDetails }) },
  next() {
    const lowStimulation = this.data.level >= 7 || this.data.discomfort === '有一点不适' || this.data.sound === '极低音量'
    const alternative = this.data.discomfort === '明显不适，不想继续'
    app.globalData.survey = { event: this.data.event, discomfort: this.data.discomfort, level: this.data.level }
    app.globalData.preferences = {
      goal: this.data.goal,
      duration: this.data.duration,
      sound: lowStimulation ? '轻柔、留白多' : this.data.sound
    }
    app.globalData.session = {
      ...app.globalData.session,
      beforeLevel: this.data.level,
      afterLevel: null,
      mode: alternative ? 'alternative' : 'bowl',
      trackTitle: alternative ? '自然环境声' : '静水流深',
      durationMinutes: Number(this.data.duration.match(/\d+/)[0]),
      cover: alternative ? '/assets/cover-pine-wind.jpg' : '/assets/cover-still-water.jpg'
    }
    wx.navigateTo({ url: '/pages/devices/devices' })
  }
})
