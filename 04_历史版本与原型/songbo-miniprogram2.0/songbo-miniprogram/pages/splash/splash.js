Page({
  onLoad() {
    this.timer = setTimeout(() => wx.reLaunch({ url: '/pages/home/home' }), 2300)
  },
  onUnload() {
    if (this.timer) clearTimeout(this.timer)
  }
})
