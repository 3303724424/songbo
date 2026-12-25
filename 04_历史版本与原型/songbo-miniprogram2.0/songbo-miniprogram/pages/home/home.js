const app = getApp()
const { tracks, articles } = require('../../utils/catalog')

Page({
  data: {
    greeting: '你好',
    previewing: false,
    featured: tracks[0],
    scenes: [tracks[5], tracks[2], tracks[4]],
    articles
  },
  onShow() {
    const tab = this.getTabBar && this.getTabBar()
    if (tab) tab.setData({ selected: 0 })
    const hour = new Date().getHours()
    this.setData({ greeting: hour < 11 ? '早上好' : hour < 18 ? '下午好' : '晚上好' })
  },
  onUnload() {
    if (this.audio) {
      this.audio.destroy()
      this.audio = null
    }
  },
  onHide() {
    if (this.audio && this.data.previewing) {
      this.audio.pause()
      this.setData({ previewing: false })
    }
  },
  togglePreview() {
    if (!this.audio) {
      this.audio = wx.createInnerAudioContext()
      this.audio.src = '/assets/singing-bowl-preview.wav'
      this.audio.onEnded(() => this.setData({ previewing: false }))
      this.audio.onError(() => {
        this.setData({ previewing: false })
        wx.showToast({ title: '试听暂不可用，请稍后重试', icon: 'none' })
      })
    }
    if (this.data.previewing) {
      this.audio.pause()
      this.setData({ previewing: false })
      return
    }
    this.audio.play()
    this.setData({ previewing: true })
  },
  goNeed(e) {
    app.globalData.preferences.goal = e.currentTarget.dataset.goal
    wx.navigateTo({ url: '/pages/survey/survey' })
  },
  startTrack(track) {
    app.globalData.session = {
      output: '外放',
      beforeLevel: null,
      afterLevel: null,
      mode: 'generic',
      trackTitle: track.title,
      durationMinutes: track.minutes,
      cover: track.cover
    }
    wx.navigateTo({ url: '/pages/player/player' })
  },
  goFeatured() {
    this.startTrack(this.data.featured)
  },
  goScene(e) {
    const track = tracks.find(item => item.title === e.currentTarget.dataset.title)
    if (track) this.startTrack(track)
  },
  readArticle(e) {
    wx.navigateTo({ url: `/pages/article/article?id=${e.currentTarget.dataset.id}` })
  },
  goSurvey() {
    wx.navigateTo({ url: '/pages/survey/survey' })
  },
  goLibrary() {
    wx.switchTab({ url: '/pages/experience/experience' })
  }
})
