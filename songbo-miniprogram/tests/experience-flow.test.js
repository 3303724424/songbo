const test = require('node:test');
const assert = require('node:assert/strict');
const survey = require('../utils/prototype-survey');
const api = require('../utils/api');
const flow = require('../utils/experience-flow');

function completedSurvey() {
  const draft = survey.createDraft({});
  draft.answers = {
    Q1: 'sleep', Q2: 'B', Q3: 'C', Q4: 'D', Q5: 'E', Q6: 'A',
    Q7: 'none', Q8: 'clear'
  };
  draft.selectedDurationId = '20';
  return survey.toLegacyState(draft, survey.buildCompletion(draft));
}

test('原型四方向问卷保留展示答案，并单独映射为后端推荐字母', () => {
  const state = completedSurvey();
  assert.deepEqual(state.survey.answers, {
    Q1: 'F', Q2: 'B', Q3: 'C', Q4: 'D', Q5: 'E', Q6: 'A', Q7: 'A', Q8: 'C'
  });
  assert.deepEqual(state.survey.recommendationAnswers, {
    Q1: 'F', Q2: 'B', Q3: 'C', Q4: 'D', Q5: 'E', Q6: 'A', Q7: 'B', Q8: 'B'
  });
  assert.equal(state.preferences.duration, '20 分钟');
  assert.equal(survey.DIRECTIONS.length, 4);
  assert.deepEqual(survey.QUESTIONS[6].options.map(option => option.code), ['A', 'B', 'C']);
});

test('不连接手环时使用问卷推荐，不创建模拟设备会话', async () => {
  const savedRequest = api.request, savedCreate = api.createSession;
  const called = [];
  api.request = async (path, options) => {
    called.push({ path, options });
    return { audioId: '01_gong', title: '宫音《归心》' };
  };
  api.createSession = async () => { throw new Error('不应创建模拟会话'); };
  try {
    const legacy = completedSurvey();
    const app = { globalData: { survey: legacy.survey,
      preferences: { ...legacy.preferences, backgroundKind: 'mixed' } } };
    await flow.initialPlan(app);
    const session = await flow.start(app, 'questionnaire');
    assert.equal(called.length, 1);
    assert.equal(called[0].path, '/api/questionnaire-plan');
    assert.deepEqual(called[0].options.data, { Q1: 'F', Q2: 'B', Q3: 'C', Q4: 'D', Q5: 'E', Q6: 'A', Q7: 'B', Q8: 'B' });
    assert.equal(session.genericAudioId, '01_gong');
    assert.equal(session.durationMinutes, 20);
    assert.equal(session.backgroundKind, 'mixed');
    assert.equal(session.backendSessionId, null);
  } finally { api.request = savedRequest; api.createSession = savedCreate; }
});

test('选择手环时创建后端会话并保留本次问卷和背景声', async () => {
  const savedCreate = api.createSession;
  let request;
  api.createSession = async data => { request = data; return { id: 'session-17', clock: 0 }; };
  try {
    const legacy = completedSurvey();
    const app = { globalData: { survey: legacy.survey,
      preferences: { ...legacy.preferences, backgroundKind: 'story' },
      initialRecommendation: { audioId: '03_yu', title: '羽音《静夜》' } } };
    const session = await flow.start(app, 'real_device');
    assert.equal(request.dataMode, 'real_device');
    assert.equal(request.questionnaire.Q1, 'F');
    assert.equal(request.backgroundKind, 'story');
    assert.equal(session.backendSessionId, 'session-17');
    assert.equal(session.initialRecommendation.audioId, '03_yu');
  } finally { api.createSession = savedCreate; }
});
