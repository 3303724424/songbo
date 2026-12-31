// 问卷题目、选项和本地草稿状态。推荐由页面提交到后端生成。
const VERSION = 1;
const TOTAL_QUESTIONS = 8;
const ADVANCE_DELAY_MS = 180;
const DEFAULT_DIRECTION = 'relax';
const DEFAULT_DURATION = '10';
const CUSTOM_PRESETS = [5, 15, 30, 45];
const DURATION_LIMITS = { min: 1, max: 60 };
// 仅针对截图结果态这一句的定向展示扩写，不是通用推荐理由改写器。
const MATCH_RESULT_BASE = '你偏爱温润、安稳的听感，适合从宫音开始。';
const MATCH_RESULT_LONG = '你偏爱温润、安稳的听感，适合从宫音开始。温润的宫音像一圈轻柔的声波，缓慢铺开，陪你放下纷扰，在一呼一吸间找回安定与松弛。';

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
      heading: '选择你喜欢的声音。',
      lead: '共 8 题，约 35–45 秒，选好后自动跳转。'
    },
    duration: {
      kicker: 'LISTENING TIME',
      heading: '这次有多长时间？',
      lead: '选择本次聆听时长；连接手环后会在开场引导期间同步采集基线。'
    },
    complete: {
      kicker: 'YOUR MATCH',
      heading: '你的五音方案已生成',
      lead: '根据本次 8 道题的回答，为你生成了颂钵方案。'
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
    lunchNote: '午休小憩时长为 40 分钟；连接手环后会在开场引导期间采集基线。',
    customTitle: '自定义时长',
    customEntry: '1–60 分钟  ›',
    summaryLast: '上次选择  ·  10 分钟快速放松',
    summaryLunch: '本次选择  ·  午休小憩，聆听 40 分钟',
    summaryRegular: '本次选择  ·  {label}',
    summaryCustom: '本次选择  ·  自定义 {minutes} 分钟',
    confirm: '确认时长'
  },
  custom: {
    title: '自定义时长',
    en: 'DURATION',
    note: '设置本次聆听时长。',
    done: '完成',
    unit: ' 分钟'
  },
  complete: {
    title: '本次匹配',
    count: '8 / 8',
    cardTitle: '个性化定制颂钵',
    cardSuffix: ' · 根据问卷推荐',
    cardEn: 'SOUND BOWL',
    feedback: MATCH_RESULT_LONG,
    deviceNote: '连接手环可查看心率变化，不连接也可以聆听。',
    primary: '查看我的五音方案',
    secondary: '继续设置声音'
  },
  a11y: {
    back: '返回',
    preview: '试听本地示例音频',
    matchPreview: '播放或暂停本次推荐音频'
  },
  // Batch 3 已接入本地原型方案/设备页，仅保留未选择方向时的校验提示。
  toast: {
    chooseDirection: '请先选择一个方向'
  }
};

const DIRECTIONS = [
  { id: 'explore', code: 'A', label: '心情不错，随便听听今天的专属声音', icon: 'survey-direction-relax', iconActive: 'survey-direction-relax-active', goal: '随意聆听' },
  { id: 'meditate', code: 'B', label: '给大脑留点白，静心放空一会儿', icon: 'survey-direction-meditate', iconActive: 'survey-direction-meditate-active', goal: '冥想' },
  { id: 'focus', code: 'C', label: '沉淀一下思绪，更专注地做手头的事', icon: 'survey-direction-focus', iconActive: 'survey-direction-focus-active', goal: '恢复专注' },
  { id: 'relax', code: 'D', label: '卸下忙碌的节奏，让身心慢慢舒缓', icon: 'survey-direction-relax', iconActive: 'survey-direction-relax-active', goal: '放松安定' },
  { id: 'recharge', code: 'E', label: '轻轻蓄个电，找回松弛轻盈的状态', icon: 'survey-direction-focus', iconActive: 'survey-direction-focus-active', goal: '轻盈修复' },
  { id: 'sleep', code: 'F', label: '告别白天喧嚣，安稳迎接好眠', icon: 'survey-direction-sleep', iconActive: 'survey-direction-sleep-active', goal: '准备入睡' }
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
    statement: '喜欢利落推进、舒展开阔的感觉；久坐后爱伸个大懒腰、吹吹风，有想法就想马上动起来。',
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
    id: 'Q7', kind: 'discomfort', title: '如果用画面形容您此刻的内在能量，更接近哪一种？（单选）',
    hint: '',
    options: [
      { id: 'excess', code: 'A', label: '正盛·偏外放：脑子转得快、能量挺足，想把节奏慢慢收稳下来' },
      { id: 'balanced', code: 'B', label: '平缓·刚刚好：不紧不慢、挺自在，想顺着当下状态或时令听听' },
      { id: 'low', code: 'C', label: '微蓄·偏内收：忙了一阵略感倦意，想被温和地托住、轻轻充电' }
    ]
  },
  {
    id: 'Q8', kind: 'sound', title: '您今天更想听见哪种颂钵声音质地？（单选）',
    hint: '根据你偏好的听感选择一项。',
    options: [
      { id: 'low', code: 'A', label: '低沉浑厚：慢慢漾开的深层共振，适合放空与安眠' },
      { id: 'clear', code: 'B', label: '清脆空灵：透亮绵长的泛音，适合净心与轻盈提神' },
      { id: 'nature', code: 'C', label: '自然融音：颂钵搭配轻柔的雨声、溪流或微风声' }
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
  return Boolean(draft) && QUESTIONS.every(question => isValidAnswer(question, draft.answers && draft.answers[question.id]));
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

// 白名单定向替换：只服务截图页 kind==='complete' 的 .survey-match-feedback 这一句。
// 仅当后端理由就是目标原句（含无末尾标点/多余首尾空白/已扩写长句）时展示完整长句；
// 空值回退完整长句；其它任何非空推荐理由原样返回，绝不追加、扩写或改写。
function completionFeedback(reason) {
  const normalized = typeof reason === 'string' ? reason.replace(/\s+/g, ' ').trim() : '';
  if (!normalized) return MATCH_RESULT_LONG;
  const stripTail = text => text.replace(/[。．.!！?？，,、；;：:]+$/g, '');
  const baseCore = stripTail(MATCH_RESULT_BASE);
  const longCore = stripTail(MATCH_RESULT_LONG);
  // 幂等仅限目标句族：精确长句，或以原句核心开头且已扩写到目标长句本体。
  // 其它理由即使含“一呼一吸”也不改写，返回原始 reason。
  if (normalized === MATCH_RESULT_LONG) return normalized;
  if (
    normalized.startsWith(baseCore) &&
    normalized.includes('一呼一吸') &&
    stripTail(normalized).startsWith(longCore)
  ) {
    return normalized;
  }
  if (stripTail(normalized) === baseCore) return MATCH_RESULT_LONG;
  return reason;
}

// 页面在收到后端推荐后，用真实曲目覆盖这里的默认完成态。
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

// 将界面选项映射为后端问卷评分接口所需的 Q1–Q8 字母。
function toLegacyState(draft, completion) {
  const answers = {};
  QUESTIONS.forEach(question => {
    const value = draft.answers[question.id];
    const option = question.options.find(item => item.id === value);
    if (option) answers[question.id] = option.code;
  });
  const direction = DIRECTION_BY_ID[draft.answers.Q1] || DIRECTIONS[0];
  const sound = QUESTION_BY_ID.Q8.options.find(item => item.id === draft.answers.Q8);
  return {
    emotionId: draft.emotionId || '',
    survey: {
      answers,
      event: '没有补充',
      discomfort: '没有'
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
  MATCH_RESULT_BASE,
  MATCH_RESULT_LONG,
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
  completionFeedback,
  buildCompletion,
  toLegacyState,
  viewportFit
};
