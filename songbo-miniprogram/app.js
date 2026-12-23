App({
  onLaunch() { this.globalData.user = wx.getStorageSync('songbo_user') || null; },
  globalData: {
    survey: { event: '没有补充', discomfort: '没有', level: 7 },
    preferences: { goal: '尽快安静下来', duration: '10 分钟', sound: '轻柔、留白多' },
    devices: { heartRate: false },
    session: { output: '外放', beforeLevel: 7, afterLevel: 4, mode: 'bowl', backendSessionId: null, backendStatus: null }
  }
})
