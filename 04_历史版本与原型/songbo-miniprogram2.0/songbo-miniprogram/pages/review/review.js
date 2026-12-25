const app = getApp()

Page({
  data: {
    beforeLevel: null,
    afterLevel: null,
    feedbacks: ['更放松一些', '没有明显变化', '感到不适，想避开'],
    feedback: '',
    save: true,
    trackTitle: '声音体验'
  },
  onShow() {
    wx.hideTabBar()
    const session = app.globalData.session
    this.setData({
      beforeLevel: Number.isFinite(session.beforeLevel) ? session.beforeLevel : null,
      afterLevel: null,
      feedback: '',
      trackTitle: session.trackTitle || '声音体验'
    })
  },
  selectFeedback(e) { this.setData({ feedback: e.currentTarget.dataset.value }) },
  afterChange(e) { this.setData({ afterLevel: Number(e.detail.value) }) },
  toggleSave() { this.setData({ save: !this.data.save }) },
  done() {
    if (!Number.isFinite(this.data.afterLevel) || !this.data.feedback) {
      wx.showToast({ title: '请完成感受评分与反馈', icon: 'none' })
      return
    }
    const session = app.globalData.session
    if (this.data.save) {
      app.saveRecord({
        id: `${Date.now()}`,
        createdAt: Date.now(),
        trackTitle: session.trackTitle || '声音体验',
        goal: app.globalData.preferences.goal,
        durationMinutes: Number(session.durationMinutes) || 0,
        before: this.data.beforeLevel,
        after: this.data.afterLevel,
        feedback: this.data.feedback,
        output: session.output || '外放',
        mode: session.mode || 'generic'
      })
    }
    wx.showToast({ title: this.data.save ? '体验记录已保存' : '本次未保存记录', icon: 'none' })
    setTimeout(() => wx.reLaunch({ url: '/pages/home/home' }), 600)
  }
})
