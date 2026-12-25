const app = getApp();
const api = require('../../utils/api');
function backgroundPlan(p) { return { backgroundKind: p.backgroundKind || 'mixed', backgroundVolume: p.sound === '极低音量' ? 0.12 : 0.36 }; }
function questionnaireEstimate(survey, preferences) {
  let score = preferences.goal === '准备入睡' ? 4 : preferences.goal === '恢复专注' ? 5 : 6;
  if (survey.event === '压力事务') score += 2;
  if (survey.event === '身体疲惫') score += 1;
  if (survey.discomfort === '有一点不适') score += 1;
  if (survey.discomfort === '明显不适，不想继续') score += 2;
  if (preferences.sound === '极低音量') score -= 1;
  return Math.max(0, Math.min(10, score));
}

Page({
  data: { backgroundKind: 'mixed', backgroundOptions: [{ id: 'nature', name: '自然声' }, { id: 'story', name: '故事声' }, { id: 'mixed', name: '自然声＋故事声' }, { id: 'random', name: '随机组合' }], survey: {}, preferences: {}, isAlternative: false, goalResult: '', durationResult: '', soundResult: '', starting: false },
  onShow() { wx.hideTabBar(); const survey = app.globalData.survey || {}; const p = app.globalData.preferences || {}; this.setData({ backgroundKind: p.backgroundKind || 'mixed' }); const isAlternative = app.globalData.session.mode === 'alternative'; const goalResult = isAlternative ? '避开颂钵，转为自然环境声' : p.goal === '准备入睡' ? '降低动态，减少突发敲击' : p.goal === '恢复专注' ? '保持轻度节奏锚点' : '稀疏轻敲、留白更多'; const durationResult = p.duration === '3 分钟' ? '短时、快速开始' : p.duration === '20 分钟' ? '渐入后段缓慢收束' : '渐入式，后段放缓'; const soundResult = p.sound === '极低音量' ? '极低初始音量' : p.sound === '节奏更清晰' ? '节奏略清晰，仍可暂停' : '低动态范围'; this.setData({ survey, preferences: p, isAlternative, goalResult, durationResult, soundResult }); },
  chooseBackground(e) { const backgroundKind = e.currentTarget.dataset.value; app.globalData.preferences.backgroundKind = backgroundKind; this.setData({ backgroundKind }); },
  async start() {
    if (this.data.starting) return; this.setData({ starting: true }); wx.showLoading({ title: '正在生成声音方案' });
    try {
      const p = app.globalData.preferences || {}; const survey = app.globalData.survey || {}; const bg = backgroundPlan(p);
      // 紧绷程度由后台/算法估计，不再把用户自填分数发送为 tension。
      const questionnaire = { goal: p.goal, duration: p.duration, sound: p.sound, event: survey.event, discomfort: survey.discomfort, ...(survey.answers || {}) };
      const initial = await api.request('/api/questionnaire-plan', { method: 'POST', data: questionnaire });
      const base = { output: app.globalData.session.output || '外放', ...bg, recordId: `local-${Date.now()}`, durationMinutes: parseInt(p.duration, 10) || 10, preferences: { ...p }, beforeLevel: null, questionnaire, recommendation: null, timeline: [] };
      if (!(app.globalData.devices && app.globalData.devices.heartRate)) {
        // 无手环时仍按问卷内容做算法初步分类，前端不展示或要求用户填写分数。
        app.globalData.session = { ...base, mode: 'questionnaire', dataMode: 'questionnaire', backendSessionId: null, genericAudioId: initial.audioId, trackTitle: initial.title, initialRecommendation: initial };
      } else {
        const dataMode = app.globalData.devices.dataMode === 'real_device' ? 'real_device' : 'simulated_device';
        const session = await api.createSession({ durationMinutes: parseInt(p.duration, 10) || 10, beforeLevel: null, goal: p.goal, questionnaire, backgroundKind: bg.backgroundKind, backgroundVolume: bg.backgroundVolume, dataMode });
        app.globalData.session = { ...base, initialRecommendation: initial, mode: dataMode === 'real_device' ? 'device-real' : 'device-simulation', dataMode, backendSessionId: session.id, backendStatus: session };
      }
      wx.navigateTo({ url: '/pages/player/player' });
    } catch (error) { wx.showModal({ title: '方案生成失败', content: error.message || '请检查后端服务后重试', showCancel: false }); }
    finally { wx.hideLoading(); this.setData({ starting: false }); }
  },
  skip() { wx.navigateTo({ url: '/pages/review/review' }); }
});
