const app = getApp()

Page({
  data: {
    showLogin: false,
    showInfo: false,
    infoTitle: '',
    infoContent: '',
    loggedIn: false,
    userName: '钵语用户',
    deviceSummary: '尚未连接智能手环',
    stats: { total: 0, week: 0, minutes: 0, average: '—', latest: null },
    experienceItems: [],
    services: [
      { key: 'devices', icon: '⌁', label: '我的手环' },
      { key: 'records', icon: '▤', label: '体验档案' },
      { key: 'preference', icon: '⚙', label: '体验偏好' },
      { key: 'privacy', icon: '♢', label: '隐私与数据' },
      { key: 'sound', icon: '♬', label: '全部声音' },
      { key: 'help', icon: '?', label: '使用帮助' },
      { key: 'feedback', icon: '✎', label: '意见反馈' },
      { key: 'about', icon: 'i', label: '关于钵语' }
    ]
  },
  onShow() {
    const tab = this.getTabBar && this.getTabBar()
    if (tab) tab.setData({ selected: 3, hidden: false })
    this.refresh()
  },
  refresh() {
    const user = app.globalData.user
    const devices = app.globalData.devices || {}
    const stats = app.getStats()
    const latest = stats.latest
    this.setData({
      loggedIn: !!user,
      userName: user && user.name || '钵语用户',
      deviceSummary: devices.heartRate ? '已连接：演示手环' : '尚未连接智能手环',
      stats,
      experienceItems: [
        { icon: '◷', value: stats.week, label: '本周体验' },
        { icon: '⌁', value: stats.minutes, label: '累计聆听 / 分钟' },
        { icon: '⌑', value: latest ? latest.after : '—', label: '最近紧绷 / 10' },
        { icon: '▣', value: stats.total, label: '我的记录' }
      ]
    })
  },
  setTabVisible(visible) {
    const tab = this.getTabBar && this.getTabBar()
    if (tab) tab.setData({ hidden: !visible })
  },
  identityTap() { this.data.loggedIn ? this.goRecords() : this.openLogin() },
  archiveTap() { this.data.loggedIn ? this.goRecords() : this.openLogin() },
  openLogin() { this.setTabVisible(false); this.setData({ showLogin: true }) },
  closeLogin() { this.setData({ showLogin: false }); this.setTabVisible(true) },
  allowLogin() {
    const finish = name => {
      const user = { name: name || '钵语用户' }
      app.globalData.user = user
      wx.setStorageSync('songbo_user', user)
      this.setData({ showLogin: false })
      this.setTabVisible(true)
      this.refresh()
      wx.showToast({ title: '本机档案已开启', icon: 'success' })
    }
    if (wx.getUserProfile) {
      wx.getUserProfile({
        desc: '用于展示你的个人资料',
        success: result => finish(result.userInfo && result.userInfo.nickName),
        fail: () => finish()
      })
    } else finish()
  },
  goRecords() { wx.switchTab({ url: '/pages/records/records' }) },
  handleService(e) {
    const key = e.currentTarget.dataset.key
    if (key === 'devices') return wx.navigateTo({ url: '/pages/devices/devices?mode=manage' })
    if (key === 'records') return this.goRecords()
    if (key === 'preference') return wx.navigateTo({ url: '/pages/preferences/preferences' })
    if (key === 'sound') return wx.switchTab({ url: '/pages/experience/experience' })
    const info = {
      privacy: ['隐私与数据', '体验记录与个人资料仅保存在当前设备。原始心率、人脸等传感器数据不会保存。你可以在体验后选择不保存记录，也可以随时退出本机档案。'],
      help: ['使用帮助', '首页可按目标定制声音，也可直接选择场景体验。聆听中可暂停、切换播放方式或立即停止声音。体验结束后可填写自评并选择是否保存。'],
      feedback: ['意见反馈', '当前为交互演示版本，暂未接入在线反馈服务。你可以先记录想反馈的内容，接入服务后再提交。'],
      about: ['关于钵语知心', '钵语知心是一个颂钵与自然声体验小程序。当前版本提供本地交互演示，不构成医疗建议，也不替代专业诊断或治疗。']
    }[key]
    if (info) this.setData({ showInfo: true, infoTitle: info[0], infoContent: info[1] })
  },
  closeInfo() { this.setData({ showInfo: false }) },
  logout() {
    wx.showModal({
      title: '退出本机档案？',
      content: '已保存的体验记录会继续保留在本机。',
      confirmText: '退出',
      cancelText: '取消',
      success: result => {
        if (!result.confirm) return
        app.globalData.user = null
        wx.removeStorageSync('songbo_user')
        this.refresh()
        wx.showToast({ title: '已退出本机档案', icon: 'none' })
      }
    })
  },
  noop() {}
})
