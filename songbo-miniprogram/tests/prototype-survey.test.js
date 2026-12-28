const test = require('node:test');
const assert = require('node:assert/strict');
const survey = require('../utils/prototype-survey');
const flow = require('../utils/experience-flow');

function draftWith(overrides = {}) {
  const draft = survey.createDraft({});
  draft.answers = {
    Q1: 'relax', Q2: 'A', Q3: 'B', Q4: 'C', Q5: 'D', Q6: 'E',
    Q7: 'none', Q8: 'warm', ...overrides
  };
  draft.selectedDurationId = '10';
  return draft;
}

test('问卷外观恢复 OpenPencil 原稿：四方向、旧版时长/完成文案、Q7 不适筛查、Q8 三种听感', () => {
  assert.deepEqual(survey.DIRECTIONS.map(item => `${item.id}:${item.label}`), [
    'relax:放松减压', 'sleep:舒缓助眠', 'focus:恢复专注', 'meditate:静心冥想'
  ]);
  assert.deepEqual(survey.DIRECTIONS.map(item => item.icon), [
    'survey-direction-relax', 'survey-direction-sleep', 'survey-direction-focus', 'survey-direction-meditate'
  ]);
  assert.equal(survey.QUESTIONS[0].title, '此刻最希望获得什么？');
  assert.deepEqual(survey.QUESTIONS[6].options.map(item => item.id), ['none', 'mild', 'unwell']);
  assert.equal(survey.QUESTIONS[6].options[2].label, '明显不适，不想继续');
  assert.deepEqual(survey.QUESTIONS[7].options.map(item => item.label), [
    '低沉浑厚，余音绵长', '温润柔和，圆润安稳', '清亮通透，轻盈明快'
  ]);
  assert.equal(survey.COPY.hero.duration.lead, '常规选项仅指声浴时长，不含 3 分钟静息基线。');
  assert.match(survey.COPY.duration.lunchNote, /午休全程含建档 5 分钟、静息基线 3 分钟/);
  assert.equal(survey.COPY.complete.cardTitle, '宫音《归心》');
  assert.equal(survey.COPY.complete.primary, '查看我的五音方案');
  assert.equal(survey.COPY.complete.secondary, '继续设置设备');
});

test('展示答案保持原型 id，提交答案单独映射后端 v3.1 字典且不把不适伪装为能量', () => {
  const draft = draftWith({ Q1: 'relax', Q7: 'none', Q8: 'warm' });
  const state = survey.toLegacyState(draft, survey.buildCompletion(draft));
  assert.equal(state.survey.answers.Q1, 'A');
  assert.equal(state.survey.answers.Q7, 'A');
  assert.equal(state.survey.answers.Q8, 'B');
  assert.deepEqual(state.survey.recommendationAnswers, {
    Q1: 'D', Q2: 'A', Q3: 'B', Q4: 'C', Q5: 'D', Q6: 'E', Q7: 'B', Q8: 'B'
  });
  assert.equal(state.preferences.duration, '10 分钟');
  const expected = { relax: 'D', sleep: 'F', focus: 'C', meditate: 'B' };
  for (const direction of survey.DIRECTIONS) {
    const mapped = survey.toRecommendationAnswers(draftWith({ Q1: direction.id }));
    assert.equal(mapped.Q1, expected[direction.id]);
    assert.equal(mapped.Q7, 'B');
  }
  for (const q8 of ['low', 'warm', 'clear']) {
    const mapped = survey.toRecommendationAnswers(draftWith({ Q8: q8 }));
    assert.ok(['A', 'B'].includes(mapped.Q8));
  }
  assert.equal(survey.toRecommendationAnswers(draftWith({ Q7: 'mild' })).Q7, 'B');
  // 明显不适不能进入推荐载荷；页面 choose 中会直接拦住，不写入草稿或请求后端。
  assert.equal(survey.toRecommendationAnswers(draftWith({ Q7: 'unwell' })).Q7, undefined);
  assert.equal(survey.isComplete(draftWith({ Q7: 'unwell' })), false);
});

test('问卷到方案接口只提交适配后的八题，完成页保留原型展示且仍调用后端', async () => {
  const api = require('../utils/api');
  const calls = [];
  const saved = api.request;
  api.request = async (path, options) => { calls.push({ path, options }); return { title: '羽音《静夜》', audioId: '03_yu' }; };
  try {
    const state = survey.toLegacyState(draftWith({ Q1: 'sleep', Q8: 'clear' }), survey.buildCompletion(draftWith({ Q1: 'sleep', Q8: 'clear' })));
    const app = { globalData: { survey: state.survey, preferences: state.preferences } };
    const plan = await flow.initialPlan(app);
    assert.equal(calls[0].path, '/api/questionnaire-plan');
    assert.deepEqual(calls[0].options.data, {
      Q1: 'F', Q2: 'A', Q3: 'B', Q4: 'C', Q5: 'D', Q6: 'E', Q7: 'B', Q8: 'B'
    });
    assert.equal(plan.title, '羽音《静夜》');
    assert.equal(app.globalData.initialRecommendation, plan);
  } finally { api.request = saved; }
});
