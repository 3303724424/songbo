// 可在开发者工具 Console 覆盖：
// wx.setStorageSync('songbo_api_base_url', 'http://192.168.x.x:8005')
const DEFAULT_BASE_URL = 'http://127.0.0.1:8005'

function baseUrl() {
  return (wx.getStorageSync('songbo_api_base_url') || DEFAULT_BASE_URL).replace(/\/$/, '')
}

// FastAPI 的 detail 可能是字符串，也可能是校验错误数组。
function errorMessage(response) {
  const data = response.data || {}
  if (typeof data.detail === 'string') return data.detail
  if (Array.isArray(data.detail) && data.detail.length) {
    const first = data.detail[0] || {}
    return first.msg || first.message || '请求参数不正确'
  }
  return `服务请求失败（${response.statusCode}）`
}

function request(path, options = {}) {
  return new Promise((resolve, reject) => {
    wx.request({
      url: `${baseUrl()}${path}`,
      method: options.method || 'GET',
      data: options.data,
      header: { 'content-type': 'application/json', ...(options.header || {}) },
      timeout: options.timeout || 10000,
      success(response) {
        if (response.statusCode >= 200 && response.statusCode < 300) return resolve(response.data)
        const error = new Error(errorMessage(response))
        error.statusCode = response.statusCode
        reject(error)
      },
      fail(error) {
        reject(new Error(error.networkError || error.errMsg || '无法连接后端服务'))
      }
    })
  })
}

async function createSession({ durationMinutes, beforeLevel, goal, questionnaire, backgroundKind, backgroundVolume, dataMode = 'simulated_device' }) {
  const session = await request('/api/sessions', {
    method: 'POST',
    data: {
      sourceMode: dataMode === 'real_device' ? 'ppg' : 'simulation',
      // 持续异常场景会在周期复测后按心率重新给出拍频推荐，不会固定时长自动结束。
      // 模拟场景由后端生成生理数据；不再使用用户自填紧绷度。
      scenario: Number(beforeLevel) <= 3 && goal === '准备入睡' ? 'heart_rate_low' : 'heart_rate_high',
      // 初始基线在前端人声引导期间采集，正式播放后每 180 秒后台复测。
      demoMode: false,
      // 选择的是正式聆听时长；前 180 秒基线也占用会话时间。
      totalSeconds: 180 + Math.max(60, Math.min(3600, Number(durationMinutes || 10) * 60)),
      dataMode,
      questionnaire: questionnaire || {},
      backgroundKind: backgroundKind || 'nature',
      backgroundVolume: backgroundVolume == null ? 0.22 : backgroundVolume,
      // 写入后端会话日志，便于追溯“本次推荐的问卷目标”。
      soundscapeId: goal || '放松安定'
    }
  })
  await request(`/api/sessions/${session.id}/start`, { method: 'POST' })
  return request(`/api/sessions/${session.id}`)
}

module.exports = {
  baseUrl,
  request,
  createSession,
  health: () => request('/api/health'),
  login: (code, nickname, deviceId) => request('/api/auth/wechat', {
    method: 'POST',
    data: { code, nickname, deviceId }
  }),
  listRecords: () => request('/api/records', { header: { Authorization: `Bearer ${wx.getStorageSync('songbo_auth_token') || ''}` } }),
  saveRecord: record => request('/api/records', { method: 'POST', data: record, header: { Authorization: `Bearer ${wx.getStorageSync('songbo_auth_token') || ''}` } }),
  getSession: id => request(`/api/sessions/${id}`),
  intervention: (id, data) => request(`/api/sessions/${id}/intervention`, { method: 'POST', data }),
  selfReport: (id, data) => request(`/api/sessions/${id}/self-report`, { method: 'POST', data }),
  closeSession: id => request(`/api/sessions/${id}/close`, { method: 'POST' }),
  audioUrl: id => /^(01_gong|02_jue|03_yu|04_shang|05_zhi)$/.test(id) ? `${baseUrl()}/api/five-tone/${id}/file` : `${baseUrl()}/api/audio/${encodeURIComponent(id)}/mobile`,
  guideUrl: guideId => guideId ? `${baseUrl()}/api/audio/guide/${encodeURIComponent(guideId)}` : `${baseUrl()}/api/audio/guide`,
  audioCatalog: emotion => request(`/api/audio/catalog?emotion=${encodeURIComponent(emotion)}`),
  companionCatalog: kind => request(`/api/companion/${encodeURIComponent(kind)}`),
  companionUrl: (kind, index) => `${baseUrl()}/api/companion/${encodeURIComponent(kind)}/${index}/file`
}
