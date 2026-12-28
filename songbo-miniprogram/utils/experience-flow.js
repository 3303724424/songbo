const api = require('./api');

function choices(app) {
  const survey = app.globalData.survey || {};
  const answers = survey.answers || {};
  if (['Q1','Q2','Q3','Q4','Q5','Q6','Q7','Q8'].some(key => !answers[key])) {
    throw new Error('请先完成全部问卷');
  }
  return answers;
}

function recommendationAnswers(app) {
  const survey = app.globalData.survey || {};
  return survey.recommendationAnswers || survey.answers || {};
}

async function initialPlan(app) {
  choices(app);
  const questionnaire = recommendationAnswers(app);
  const plan = await api.request('/api/questionnaire-plan', { method: 'POST', data: questionnaire });
  app.globalData.initialRecommendation = plan;
  return plan;
}

async function start(app, dataMode) {
  choices(app);
  const questionnaire = recommendationAnswers(app);
  const plan = app.globalData.initialRecommendation || await initialPlan(app);
  const preferences = app.globalData.preferences || {};
  const durationMinutes = Math.max(1, Math.min(60, parseInt(preferences.duration, 10) || 10));
  const backgroundKind = preferences.backgroundKind || 'mixed';
  const base = {
    recordId: `local-${Date.now()}`,
    output: '外放',
    durationMinutes,
    preferences: { ...preferences },
    questionnaire,
    initialRecommendation: plan,
    backgroundKind,
    backgroundVolume: 0.36,
    guideId: (app.globalData.plan || {}).guideId || 'morning',
    trackTitle: '个性化定制颂钵',
    timeline: [],
    heartRateTimeline: [],
    playedAudioHistory: [],
    elapsedSeconds: 0
  };
  if (dataMode === 'questionnaire') {
    app.globalData.session = { ...base, mode: 'questionnaire', dataMode, backendSessionId: null,
      genericAudioId: plan.audioId || plan.trackId };
    return app.globalData.session;
  }
  const result = await api.createSession({
    durationMinutes, beforeLevel: null, goal: preferences.goal, questionnaire,
    backgroundKind, backgroundVolume: base.backgroundVolume, dataMode
  });
  app.globalData.session = { ...base, mode: 'customized', dataMode,
    backendSessionId: result.id, backendStatus: result };
  return app.globalData.session;
}

module.exports = { choices, recommendationAnswers, initialPlan, start };
