// 「当下感受」原型的纯本地配置与状态工具。
// 题目、文案、时长与结果都取自最新设计稿；这里不计算五音归属，也不请求后端。
const VERSION = 1;
const TOTAL_QUESTIONS = 8;
const ADVANCE_DELAY_MS = 180;
const DEFAULT_DIRECTION = 'relax';
const DEFAULT_DURATION = '10';
const CUSTOM_PRESETS = [5, 15, 30, 45];
const DURATION_LIMITS = { min: 1, max: 60 };

const COPY = {
  brand: { name: '知心', en: 'ZHIXIN' },
  header: {
    survey: '当下感受',
    duration: '体验时长',
    complete: '问卷完成'
  },
  hero: {
    kicker: 'QUICK START',
    direction: {
      heading: '先为此刻，选一个方向。',
      lead: '共 8 题，约 35–45 秒，选好后自动跳转。',
      presetLead: '已带入首页选择，可修改后继续。'
    },
    feeling: {
      heading: '感受此刻的自己。',
      lead: '共 8 题，约 35–45 秒，选好后自动跳转。'
    },
    sound: {
      heading: '听听你喜欢的声音。',
      lead: '共 8 题，约 35–45 秒，选好后自动跳转。'
    },
    duration: {
      kicker: 'LISTENING TIME',
      heading: '这次有多长时间？',
      lead: '常规选项仅指声浴时长，不含 3 分钟静息基线。'
    },
    complete: {
      kicker: 'YOUR MATCH',
      heading: '你的五音方案已生成',
      lead: '根据本次 8 道题的回答，为你匹配了宫音。'
    }
  },
  direction: {
    title: '此刻最希望获得什么？',
    hintTitle: '接下来，请按最近的真实感受选择。',
    hintSub: '没有标准答案，选最接近你的那一项即可。',
    welcomeEn: 'ZHIXIN',
    welcome: '在声音中，遇见更好的自己',
    next: '下一题',
    backHome: '返回首页'
  },
  scale: {
    title: '近期常态与此刻感受'
  },
  actions: { previous: '返回上一题' },
  sounds: { preview: '试听' },
  duration: {
    title: '选择时长',
    en: 'DURATION',
    lunchNote: '午休全程含建档 5 分钟、静息基线 3 分钟、五音声浴\n22 分钟、静默收尾 5 分钟和复测报告 5 分钟。',
    customTitle: '自定义时长',
    customEntry: '1–60 分钟  ›',
    summaryLast: '上次选择  ·  10 分钟快速放松',
    summaryLunch: '本次选择  ·  午休小憩，全程 40 分钟',
    summaryRegular: '本次选择  ·  {label}',
    summaryCustom: '本次选择  ·  自定义 {minutes} 分钟',
    confirm: '确认时长'
  },
  custom: {
    title: '自定义时长',
    en: 'DURATION',
    note: '仅设置声浴时长，静息基线和静默另计。',
    done: '完成',
    unit: ' 分钟'
  },
  complete: {
    title: '本次匹配',
    count: '8 / 8',
    cardTitle: '宫音《归心》',
    cardSuffix: '   ·   主音 宫   ·   辅音 羽',
    cardEn: 'SOUND BOWL',
    feedback: '你偏爱温润、安稳的听感，适合从宫音开始。',
    deviceNote: '连接手环可查看心率变化，不连接也可以聆听。',
    primary: '查看我的五音方案',
    secondary: '继续设置设备'
  },
  a11y: {
    back: '返回',
    preview: '试听本地示例音频',
    matchPreview: '播放或暂停匹配样稿的本地示例音频'
  },
  // Batch 3 已接入本地原型方案/设备页，仅保留未选择方向时的校验提示。
  toast: {
    chooseDirection: '请先选择一个方向'
  }
};

// code 沿用旧问卷字母字典的“形状”：Q2–Q6 为 A–E；Q1 四个方向中与旧目标语义
// 相同的使用 A/B/C/F，避免把旧的放松/专注/助眠目标写错。编码是否成为正式契约待产品确认。
const DIRECTIONS = [
  // 图标由 OpenPencil 原稿 27:424/428/432/436 矢量直接导出；选中态沿用原稿描边 #efdabf。
  { id: 'relax', code: 'A', label: '放松减压', icon: 'survey-direction-relax', iconActive: 'survey-direction-relax-active', goal: '放松安定' },
  { id: 'sleep', code: 'F', label: '舒缓助眠', icon: 'survey-direction-sleep', iconActive: 'survey-direction-sleep-active', goal: '准备入睡' },
  { id: 'focus', code: 'C', label: '恢复专注', icon: 'survey-direction-focus', iconActive: 'survey-direction-focus-active', goal: '恢复专注' },
  { id: 'meditate', code: 'B', label: '静心冥想', icon: 'survey-direction-meditate', iconActive: 'survey-direction-meditate-active', goal: '冥想' }
];

// 五志场景到 Q1 方向的本地预选映射（仅用于带入问卷，不声称是正式五音算法）。
// 情绪原值会随草稿/完成状态保留，用户仍可在 Q1 修改方向。
const EMOTION_PRESETS = {
  anger: { id: 'anger', tag: '怒 · 角', directionId: 'relax' },
  joy: { id: 'joy', tag: '喜 · 徵', directionId: 'focus' },
  worry: { id: 'worry', tag: '思 · 宫', directionId: 'meditate' },
  sad: { id: 'sad', tag: '悲 · 商', directionId: 'relax' },
  fear: { id: 'fear', tag: '恐 · 羽', directionId: 'sleep' }
};

const SCALE_OPTIONS = ['完全不符合', '不太符合', '一般', '比较符合', '非常符合']
  .map((label, index) => ({ id: 'ABCDE'[index], code: 'ABCDE'[index], label }));

const QUESTIONS = [
  { id: 'Q1', kind: 'direction', title: COPY.direction.title, options: DIRECTIONS },
  {
    id: 'Q2', kind: 'scale', title: COPY.scale.title,
    statement: '喜欢利落推进、舒展开阔的感觉，久坐后爱伸个大懒腰、吹吹风，有想法就想马上动起来。',
    options: SCALE_OPTIONS
  },
  {
    id: 'Q3', kind: 'scale', title: COPY.scale.title,
    statement: '反应敏锐、热情明亮，容易被新鲜有趣的事点亮；哪怕安静坐着，脑海里也常有跳跃的灵感。',
    options: SCALE_OPTIONS
  },
  {
    id: 'Q4', kind: 'scale', title: COPY.scale.title,
    statement: '做事周全踏实，习惯把前因后果理顺；喜欢温暖安稳的节奏，吃饱饭后总想慢下来小憩一会儿。',
    options: SCALE_OPTIONS
  },
  {
    id: 'Q5', kind: 'scale', title: COPY.scale.title,
    statement: '很在意环境的整洁和分寸感，喜欢把空间与思绪归置利落；容易被细腻、清透、有留白感的事物触动。',
    options: SCALE_OPTIONS
  },
  {
    id: 'Q6', kind: 'scale', title: COPY.scale.title,
    statement: '享受独处和留余地，习惯先安静观察、蓄好力再出发；偏爱深邃沉静、有包裹感的安全氛围。',
    options: SCALE_OPTIONS
  },
  {
    id: 'Q7', kind: 'discomfort', title: '听类似声音时，曾感到不适吗？',
    hint: '这有助于避开让你不舒服的声音。',
    options: [
      { id: 'none', code: 'A', label: '没有' },
      { id: 'mild', code: 'B', label: '有一点不适' },
      { id: 'unwell', code: 'C', label: '明显不适，不想继续' }
    ]
  },
  {
    id: 'Q8', kind: 'sound', title: '你更偏爱哪种颂钵的听感？',
    hint: '每段可试听 4 秒，也可以直接选择。',
    options: [
      { id: 'low', code: 'A', label: '低沉浑厚，余音绵长' },
      { id: 'warm', code: 'B', label: '温润柔和，圆润安稳' },
      { id: 'clear', code: 'C', label: '清亮通透，轻盈明快' }
    ]
  }
];

const QUESTION_BY_ID = {};
QUESTIONS.forEach(question => { QUESTION_BY_ID[question.id] = question; });

const DURATIONS = [
  { id: '3', minutes: 3, period: '片刻呼吸', label: '3 分钟 · 片刻呼吸', kind: 'regular' },
  { id: '10', minutes: 10, period: '快速放松', label: '10 分钟 · 快速放松', kind: 'regular' },
  { id: '20', minutes: 20, period: '短时疗愈', label: '20 分钟 · 短时疗愈', kind: 'regular' },
  { id: '60', minutes: 60, period: '深度放松', label: '60 分钟 · 深度放松', kind: 'regular' },
  { id: '40', minutes: 40, period: '午休小憩', label: '40 分钟 · 午休小憩（推荐）', kind: 'lunch' }
];

const DIRECTION_BY_ID = {};
const DIRECTION_BY_GOAL = {};
const DIRECTION_BY_LABEL = {};
DIRECTIONS.forEach(direction => {
  DIRECTION_BY_ID[direction.id] = direction;
  DIRECTION_BY_GOAL[direction.goal] = direction.id;
  DIRECTION_BY_LABEL[direction.label] = direction.id;
});
const GOAL_BY_DIRECTION = {};
DIRECTIONS.forEach(direction => { GOAL_BY_DIRECTION[direction.id] = direction.goal; });

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

// 首页只预选方向，不跳过 Q1，也不提交任何选择。
function directionForPreset(raw) {
  if (raw && typeof raw === 'object') {
    const emotion = EMOTION_PRESETS[raw.emotionId];
    const fromObject = directionForPreset(raw.directionId) || (emotion && emotion.directionId)
      || directionForPreset(raw.goalKey) || directionForPreset(raw.goal) || directionForPreset(raw.label);
    return fromObject;
  }
  if (!raw || typeof raw !== 'string') return '';
  if (DIRECTION_BY_ID[raw]) return raw;
  if (DIRECTION_BY_GOAL[raw]) return DIRECTION_BY_GOAL[raw];
  if (DIRECTION_BY_LABEL[raw]) return DIRECTION_BY_LABEL[raw];
  return '';
}

function emotionIdForPreset(raw) {
  if (raw && typeof raw === 'object') {
    return EMOTION_PRESETS[raw.emotionId] ? raw.emotionId : '';
  }
  return '';
}

function directionForEmotion(emotionId) {
  const preset = EMOTION_PRESETS[emotionId];
  return preset ? preset.directionId : '';
}

function createDraft(options) {
  const emotionId = options && EMOTION_PRESETS[options.emotionId] ? options.emotionId : '';
  const directionId = directionForPreset(options && options.directionId)
    || (emotionId ? directionForEmotion(emotionId) : '');
  return {
    version: VERSION,
    status: 'in_progress',
    step: 0,
    answers: directionId ? { Q1: directionId } : {},
    entryPreset: Boolean(directionId),
    emotionId,
    selectedDurationId: DEFAULT_DURATION,
    customMinutes: CUSTOM_PRESETS[0]
  };
}

function isValidAnswer(question, value) {
  return typeof value === 'string' && question.options.some(option => option.id === value);
}

// 只接受与当前配置匹配的本地草稿；损坏、旧版本或已完成的草稿不会覆盖一次新进入。
function restoreDraft(input) {
  if (!input || typeof input !== 'object' || input.version !== VERSION || input.status !== 'in_progress') return null;
  const step = Number(input.step);
  if (!Number.isInteger(step) || step < 0 || step > TOTAL_QUESTIONS) return null;
  if (!input.answers || typeof input.answers !== 'object' || Array.isArray(input.answers)) return null;
  const answers = {};
  for (let index = 0; index < QUESTIONS.length; index += 1) {
    const question = QUESTIONS[index];
    const value = input.answers[question.id];
    if (value === undefined) {
      if (index < step) return null;
      continue;
    }
    if (!isValidAnswer(question, value)) return null;
    answers[question.id] = value;
  }
  let selectedDurationId = typeof input.selectedDurationId === 'string' ? input.selectedDurationId : DEFAULT_DURATION;
  if (!isPresetDuration(selectedDurationId) && !isCustomDurationId(selectedDurationId)) selectedDurationId = DEFAULT_DURATION;
  const custom = Number(input.customMinutes);
  return {
    version: VERSION,
    status: 'in_progress',
    step,
    answers,
    entryPreset: Boolean(input.entryPreset),
    emotionId: EMOTION_PRESETS[input.emotionId] ? input.emotionId : '',
    selectedDurationId,
    customMinutes: CUSTOM_PRESETS.includes(custom) ? custom : CUSTOM_PRESETS[0]
  };
}

function isPresetDuration(id) {
  return DURATIONS.some(option => option.id === id);
}

function isCustomDurationId(id) {
  if (typeof id !== 'string' || !id.startsWith('custom-')) return false;
  return CUSTOM_PRESETS.includes(Number(id.slice(7)));
}

function isComplete(draft) {
  // “明显不适，不想继续”是终止筛查，不是可用于生成方案的完整答卷。
  return Boolean(draft) && draft.answers && draft.answers.Q7 !== 'unwell'
    && QUESTIONS.every(question => isValidAnswer(question, draft.answers && draft.answers[question.id]));
}

function questionAt(step) {
  return step >= 0 && step < QUESTIONS.length ? QUESTIONS[step] : null;
}

// 40 分钟午休被选中时移到首行并占满整行；常规选中项保持原位。
function durationOptionsFor(selectedDurationId) {
  const options = DURATIONS.slice();
  if (selectedDurationId === '40') {
    return [options.find(option => option.id === '40')].concat(options.filter(option => option.id !== '40'));
  }
  return options;
}

function durationSummary(selectedDurationId, customMinutes) {
  if (selectedDurationId === '40') return COPY.duration.summaryLunch;
  if (selectedDurationId === '10') return COPY.duration.summaryLast;
  if (isCustomDurationId(selectedDurationId)) {
    return COPY.duration.summaryCustom.replace('{minutes}', String(Number(selectedDurationId.slice(7))));
  }
  const option = DURATIONS.find(item => item.id === selectedDurationId) || DURATIONS[1];
  return COPY.duration.summaryRegular.replace('{label}', option.label);
}

function sheetInitialMinutes(draft) {
  const minutes = Number(draft && draft.customMinutes);
  return CUSTOM_PRESETS.includes(minutes) ? minutes : CUSTOM_PRESETS[0];
}

function selectedMinutes(draft) {
  const id = draft && draft.selectedDurationId;
  if (isCustomDurationId(id)) return Number(id.slice(7));
  const option = DURATIONS.find(item => item.id === id) || DURATIONS[1];
  return option.minutes;
}

function customOptions() {
  return CUSTOM_PRESETS.map(minutes => ({ minutes, label: `${minutes}${COPY.custom.unit}` }));
}

// 结果展示是固定样稿：不声称由八题计算。仅把“10 分钟”这个时长位改为本次本地选择，
// 使默认 10 分钟时与原型逐字一致，也不会在用户选择 20/40 分钟后仍展示 10 分钟。
function buildCompletion(draft) {
  const minutes = selectedMinutes(draft);
  return {
    title: COPY.complete.title,
    count: COPY.complete.count,
    cardTitle: COPY.complete.cardTitle,
    meta: `${minutes} 分钟${COPY.complete.cardSuffix}`,
    cardEn: COPY.complete.cardEn,
    feedback: COPY.complete.feedback,
    deviceNote: COPY.complete.deviceNote,
    primary: COPY.complete.primary,
    secondary: COPY.complete.secondary,
    minutes
  };
}

// 以旧字典的字母形状写入 globalData，供后续仍读取这些字段的本地页面过渡。
// 本模块不调用任何接口；新旧题目的计分映射未确认，不把此字典当作正式后端契约。
function toLegacyState(draft, completion) {
  const answers = {};
  QUESTIONS.forEach(question => {
    const value = draft.answers[question.id];
    const option = question.options.find(item => item.id === value);
    if (option) answers[question.id] = option.code;
  });
  const direction = DIRECTION_BY_ID[draft.answers.Q1] || DIRECTIONS[0];
  const discomfortQuestion = QUESTION_BY_ID.Q7;
  const discomfort = discomfortQuestion.options.find(item => item.id === draft.answers.Q7);
  const sound = QUESTION_BY_ID.Q8.options.find(item => item.id === draft.answers.Q8);
  return {
    emotionId: draft.emotionId || '',
    survey: {
      answers,
      recommendationAnswers: toRecommendationAnswers(draft),
      event: '没有补充',
      discomfort: discomfort ? discomfort.label : '没有'
    },
    preferences: {
      goal: direction.goal,
      duration: `${completion.minutes} 分钟`,
      sound: sound ? sound.label : ''
    },
    session: { beforeLevel: null, mode: 'bowl' },
    completion
  };
}

// 原型界面（Q1 四方向、Q7 不适三档、Q8 三种听感）先于后端 v3.1 评分字典存在。
// 为同时保持原型 UI 与现行推荐接口可用，这里只在提交时把原型选项映射到接口需要的三组字母；
// 页面展示、草稿和本机记录仍使用原型 id，不改变用户看到的题目与选项。
const RECOMMENDATION_CHOICES = {
  Q1: { relax: 'D', sleep: 'F', focus: 'C', meditate: 'B' },
  // 旧原型 Q7 是“听感不适筛查”，并非后端的“内在能量”三档。
  // 不能把不适程度伪装成能量强弱：未触发停止的答案只提交中性档，选中“明显不适”则不进入推荐。
  Q7: { none: 'B', mild: 'B' },
  Q8: { low: 'A', warm: 'B', clear: 'B' }
};

function toRecommendationAnswers(draft) {
  const answers = {};
  QUESTIONS.forEach(question => {
    if (RECOMMENDATION_CHOICES[question.id]) {
      const choice = RECOMMENDATION_CHOICES[question.id][draft.answers[question.id]];
      if (choice) answers[question.id] = choice;
      return;
    }
    const option = question.options.find(item => item.id === draft.answers[question.id]);
    if (option) answers[question.id] = option.code;
  });
  return answers;
}

// 问卷是绝对值排版，不能只按 750rpx 宽度缩放：以实际「可用高度 / 原型面板基准高度」计算纵向舒展系数。
// 以 390×844 的常见高屏为例，面板约 1170rpx 高于 1040rpx 基准，纵向间距与完成页字号分别舒展 12.5% / 6.25%。
// 矮屏保持基准不小于 1，由页面最小高度与滚动兜底；上限 1.18 防止折叠屏/超长屏把内容拉散。
function viewportFit(info) {
  const width = info && Number(info.windowWidth);
  const height = info && Number(info.windowHeight);
  if (!width || !height || width <= 0 || height <= 0) return { fitScale: 1, typeScale: 1, panelRpx: 1040, viewportRpx: 1493 };
  const viewportRpx = (height * 750) / width;
  const panelRpx = Math.max(1040, viewportRpx - 453);
  const raw = Math.max(1, Math.min(1.18, panelRpx / 1040));
  const fitScale = Math.round(raw * 1000) / 1000;
  const typeScale = Math.round((1 + (fitScale - 1) * 0.5) * 10000) / 10000;
  return { fitScale, typeScale, panelRpx: Math.round(panelRpx * 100) / 100, viewportRpx: Math.round(viewportRpx * 100) / 100 };
}

module.exports = {
  VERSION,
  TOTAL_QUESTIONS,
  ADVANCE_DELAY_MS,
  DEFAULT_DIRECTION,
  DEFAULT_DURATION,
  CUSTOM_PRESETS,
  DURATION_LIMITS,
  COPY,
  DIRECTIONS,
  EMOTION_PRESETS,
  SCALE_OPTIONS,
  QUESTIONS,
  DURATIONS,
  DIRECTION_BY_ID,
  DIRECTION_BY_GOAL,
  DIRECTION_BY_LABEL,
  GOAL_BY_DIRECTION,
  clone,
  directionForPreset,
  emotionIdForPreset,
  directionForEmotion,
  createDraft,
  restoreDraft,
  isValidAnswer,
  isPresetDuration,
  isCustomDurationId,
  isComplete,
  questionAt,
  durationOptionsFor,
  durationSummary,
  sheetInitialMinutes,
  selectedMinutes,
  customOptions,
  buildCompletion,
  toLegacyState,
  toRecommendationAnswers,
  viewportFit
};
