const app = getApp()

Page({
  data: { heartRate: false, consent: false, isManage: false },
  onLoad(options) {
    this.setData({ isManage: options.mode === 'manage' })
  },
  onShow() {
    wx.hideTabBar()
    const devices = app.globalData.devices || {}
    this.setData({ heartRate: !!devices.heartRate, consent: !!devices.consent })
  },
  toggleConsent() { this.setData({ consent: !this.data.consent }) },
  toggleConnection() { this.data.heartRate ? this.disconnect() : this.connect() },
  connect() {
    this.setData({ heartRate: true })
    wx.showToast({ title: '已连接演示手环', icon: 'success' })
  },
  disconnect() {
    app.globalData.devices = { heartRate: false, consent: false }
    this.setData({ heartRate: false, consent: false })
    if (this.data.isManage) wx.navigateBack()
  },
  saveSettings() {
    app.globalData.devices = { heartRate: this.data.heartRate, consent: this.data.consent }
    wx.showToast({ title: '设备设置已更新', icon: 'success' })
    setTimeout(() => wx.navigateBack(), 500)
  },
  continueExperience() {
    if (this.data.isManage) return this.saveSettings()
    if (this.data.heartRate && !this.data.consent) {
      wx.showToast({ title: '请先确认数据用途', icon: 'none' })
      return
    }
    app.globalData.devices = { heartRate: this.data.heartRate, consent: this.data.consent }
    wx.navigateTo({ url: '/pages/plan/plan' })
  },
  manual() {
    app.globalData.devices = { heartRate: false, consent: false }
    wx.navigateTo({ url: '/pages/plan/plan' })
  }
})
