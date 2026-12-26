const defaultPreferences = { goal: '放松安定', duration: '10 分钟', sound: '轻柔、留白多' }

App({
  globalData: {
    survey: { event: '没有补充', discomfort: '没有', level: null },
    preferences: { ...defaultPreferences },
    devices: { heartRate: false, consent: false },
    session: { output: '外放', beforeLevel: null, afterLevel: null, mode: 'bowl', trackTitle: '', durationMinutes: 10, cover: '/assets/cover-still-water.jpg' },
    user: wx.getStorageSync('songbo_user') || null,
    records: wx.getStorageSync('songbo_records') || []
  },

  saveRecord(record) {
    const records = [record, ...this.globalData.records].slice(0, 100)
    this.globalData.records = records
    wx.setStorageSync('songbo_records', records)
  },

  getStats() {
    const records = this.globalData.records
    const now = new Date()
    const weekStart = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 6).getTime()
    const valid = records.filter(item => Number.isFinite(item.before) && Number.isFinite(item.after))
    const average = valid.length
      ? (valid.reduce((sum, item) => sum + item.before - item.after, 0) / valid.length).toFixed(1)
      : '—'
    return {
      total: records.length,
      week: records.filter(item => item.createdAt >= weekStart).length,
      minutes: records.reduce((sum, item) => sum + (Number(item.durationMinutes) || 0), 0),
      average,
      latest: records[0] || null
    }
  }
})
