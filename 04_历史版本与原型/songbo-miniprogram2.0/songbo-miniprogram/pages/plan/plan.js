const app = getApp()

Page({
  data: { survey: {}, preferences: {}, output: '外放', isAlternative: false, goalResult: '', durationResult: '', soundResult: '', cover: '/assets/cover-still-water.jpg' },
  onShow() {
    wx.hideTabBar()
    const survey = app.globalData.survey
    const p = app.globalData.preferences
    const session = app.globalData.session
    const isAlternative = session.mode === 'alternative'
    const goalResult = isAlternative ? '避开颂钵，转为自然环境声' : p.goal === '准备入睡' ? '降低动态，减少突发敲击' : p.goal === '恢复专注' ? '保持轻度节奏，帮助收束注意力' : '稀疏轻敲，留白更多'
    const minutes = Number((p.duration || '').match(/\d+/)?.[0] || 10)
    const durationResult = minutes <= 3 ? '短时体验，随时可以结束' : minutes >= 20 ? '渐入后段，缓慢收束' : '平稳过渡，后段放缓'
    const soundResult = isAlternative ? '自然声为主，可随时停止' : p.sound === '极低音量' ? '从极低音量开始' : p.sound === '节奏更清晰' ? '节奏略清晰，仍可暂停' : '低动态范围，减少刺激'
    this.setData({
      survey,
      preferences: p,
      output: session.output || '外放',
      isAlternative,
      goalResult,
      durationResult,
      soundResult,
      cover: isAlternative ? '/assets/cover-pine-wind.jpg' : '/assets/cover-still-water.jpg'
    })
  },
  chooseOutput(e) {
    app.globalData.session.output = e.currentTarget.dataset.value
    this.setData({ output: e.currentTarget.dataset.value })
  },
  start() { wx.navigateTo({ url: '/pages/player/player' }) },
  skip() { wx.navigateBack({ delta: 1, fail: () => wx.reLaunch({ url: '/pages/home/home' }) }) }
})
