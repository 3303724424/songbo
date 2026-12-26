const persistence = require('./utils/prototype-persistence');

App({
  onLaunch() {
    try {
      this.globalData.user = wx.getStorageSync('songbo_user') || null;
    } catch (error) {
      this.globalData.user = null;
    }
    // 本机恢复设备授权、方案、问卷选择与进行中会话；不存在时保持原型默认值。
    persistence.hydrateApp(this);
  },
  globalData: {
    survey: { event: '没有补充', discomfort: '没有', level: 7 },
    preferences: {
      goal: '尽快安静下来',
      duration: '10 分钟',
      durationId: '10',
      durationMinutes: 10,
      sound: '轻柔、留白多',
      emotionId: ''
    },
    devices: { heartRate: false, connected: false, simulated: false, consent: false, synced: false, skipped: false },
    session: { output: '外放', beforeLevel: 7, afterLevel: 4, mode: 'bowl', backendSessionId: null, backendStatus: null }
  }
});
