// Batch 5：原型复测报告与五音档案的纯本地数据/Storage 工具。
// 所有“模拟心率估计/模拟数据”均为固定原型样稿；不读取真实体征，不请求后端、不上传。
const REVIEWS_KEY = 'songbo_prototype_reviews_v1';
const DEMO_REPORT = {
  tensionBefore: 5,
  tensionAfter: 2,
  baselineAt: '15:14',
  endAt: '15:32',
  estimated: true
};

const REVIEW_COPY = {
  headerTitle: '体验复测',
  brand: '知心',
  brandEn: 'ZHIXIN',
  kicker: 'AFTER LISTENING',
  title: '宫音《归心》',
  subtitle: '个性化定制颂钵   ·   声浴 10 分钟   ·   完成度 100%',
  meta: '主音宫   ·   辅音羽   ｜   土 · 脾 · 思   ｜   C3 130.81 Hz',
  tensionTitle: '紧张程度（0–10）',
  tensionEn: 'TENSION LEVEL',
  tensionBefore: '5',
  tensionAfter: '2',
  tensionBadge: '模拟心率估计 · 仅供参考',
  baselineLabel: '静息基线 15:14',
  endLabel: '静默结束 15:32',
  offlineTitle: '未接入体征数据',
  offlineLine1: '本次未连接手环，没有采集心率或估计紧张程度。',
  offlineLine2: '你仍可以记录听完后的感受。',
  feedbackTitle: '体验后，你感觉如何？',
  feedbackOptions: ['更放松一些', '没有明显变化', '感到不适 / 想避开'],
  consentConnected: '保存本次记录与汇总趋势，不保存原始传感器数据。',
  consentOffline: '保存本次五音方案与感受。',
  saveOff: '不保存并返回',
  saveOn: '保存并返回',
  demoNote: '本地演示：数值与曲线为原型固定样稿，不是实测报告'
};

const ARCHIVE_COPY = {
  headerTitle: '体验记录',
  brand: '知心',
  brandEn: 'ZHIXIN',
  kicker: 'YOUR QUIET MOMENTS',
  heading: '你的五音档案',
  distribution: '近 30 天五志分布   思 40%   喜 20%   怒 10%   悲 10%   恐 20%',
  demoBadge: '模拟数据',
  heartTitle: '体验心率',
  heartUnit: 'bpm',
  offlineTitle: '未接入体征数据',
  offlineBody: '本次未连接手环，没有采集心率或估计紧张程度。',
  replayLabel: '历史回放 · 4倍速 0:19',
  replayButton: '重新回放本次心率',
  footer: '本地演示：档案、统计与曲线为模拟样稿，仅保存在当前设备，不上传云端。'
};

const DEFAULT_ARCHIVE_RECORDS = [
  {
    id: 'demo-gui-10',
    title: '宫音《归心》· 10 分钟',
    dateLabel: '2026/12/17',
    timeRange: '15:14–15:32',
    subtitle: '个性化定制颂钵   ·   完成度 100%',
    meta: '主音宫   ·   辅音羽   ｜   土 · 脾 · 思   ｜   C3 130.81 Hz',
    tensionBefore: 5,
    tensionAfter: 2,
    drop: 3,
    weekAvgDrop: 2,
    simulated: true,
    heartSource: '手环采集   ·   15:14–15:32',
    feedback: '更放松一些',
    guideId: 'morning',
    durationMinutes: 10
  },
  {
    id: 'demo-yu-20',
    title: '羽音《月色微光》· 20 分钟',
    dateLabel: '2026/12/16',
    timeRange: '21:06–21:31',
    subtitle: '未接入体征数据',
    meta: '五音方案样稿',
    tensionBefore: null,
    tensionAfter: null,
    drop: null,
    weekAvgDrop: null,
    simulated: false,
    heartSource: '',
    feedback: '',
    guideId: 'moon',
    durationMinutes: 20
  }
];

function readSavedReviews() {
  try {
    const stored = wx.getStorageSync(REVIEWS_KEY);
    if (!Array.isArray(stored)) return [];
    return stored.filter(item => item && typeof item === 'object').map(item => ({ ...item }));
  } catch (error) {
    return [];
  }
}

function writeSavedReviews(records) {
  const clean = (Array.isArray(records) ? records : []).slice(0, 50).map(item => ({ ...item }));
  try { wx.setStorageSync(REVIEWS_KEY, clean); } catch (error) { /* local demo storage unavailable */ }
  return clean.map(item => ({ ...item }));
}

function saveReview(record) {
  const list = readSavedReviews();
  const next = { ...record, id: record.id || `local-review-${Date.now()}` };
  const updated = [next].concat(list).slice(0, 50);
  writeSavedReviews(updated);
  return { record: { ...next }, count: updated.length };
}

function pad2(value) { return String(value).padStart(2, '0'); }

function formatDate(timestamp) {
  const d = new Date(Number(timestamp) || Date.now());
  return `${d.getFullYear()}/${pad2(d.getMonth() + 1)}/${pad2(d.getDate())}`;
}

function formatClock(seconds) {
  const safe = Math.max(0, Math.floor(Number(seconds) || 0));
  return `${pad2(Math.floor(safe / 60))}:${pad2(safe % 60)}`;
}

function formatTime(timestamp) {
  const d = new Date(Number(timestamp) || Date.now());
  return `${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
}

function resolveReviewSession(session) {
  const source = session && typeof session === 'object' ? session : null;
  if (!source) {
    return {
      connected: true,
      simulated: true,
      mode: 'simulated',
      trackTitle: '宫音《归心》',
      durationMinutes: 10,
      elapsedSeconds: 0,
      guideId: 'morning',
      fromPlayer: false
    };
  }
  const connected = Boolean(source.connected || source.simulatedDevice) && source.mode !== 'local-offline';
  return {
    connected,
    simulated: connected,
    mode: connected ? 'simulated' : 'offline',
    trackTitle: source.trackTitle || '宫音《归心》',
    durationMinutes: 10,
    elapsedSeconds: Math.max(0, Number(source.elapsedSeconds) || 0),
    guideId: source.guideId || 'morning',
    phaseId: source.phaseId || '',
    fromPlayer: source.source === 'local-prototype-player'
  };
}

function buildReviewRecord({ session, feedback, connected, now }) {
  const timestamp = Number(now) || Date.now();
  const title = (session && session.trackTitle) || '宫音《归心》';
  return {
    id: `review-${timestamp}`,
    createdAt: timestamp,
    title,
    durationMinutes: 10,
    completion: 100,
    guideId: (session && session.guideId) || 'morning',
    elapsedSeconds: Math.max(0, Number(session && session.elapsedSeconds) || 0),
    simulated: Boolean(connected),
    tensionBefore: connected ? DEMO_REPORT.tensionBefore : null,
    tensionAfter: connected ? DEMO_REPORT.tensionAfter : null,
    feedback: feedback || '',
    note: connected ? '模拟数据' : '未接入体征数据'
  };
}

function savedToArchiveRecord(saved, index) {
  const timestamp = Number(saved.createdAt) || Date.now();
  const simulated = Boolean(saved.simulated);
  const dateLabel = formatDate(timestamp);
  const endText = formatTime(timestamp);
  const startText = formatTime(timestamp - Math.max(0, Number(saved.elapsedSeconds) || 0) * 1000);
  return {
    id: saved.id || `saved-${index}`,
    title: `${saved.title || '宫音《归心》'} · ${saved.durationMinutes || 10} 分钟`,
    dateLabel,
    timeRange: `${startText}–${endText}`,
    subtitle: simulated ? '个性化定制颂钵   ·   完成度 100%' : '未接入体征数据',
    meta: simulated ? '主音宫   ·   辅音羽   ｜   土 · 脾 · 思   ｜   C3 130.81 Hz' : '五音方案与感受已保存',
    tensionBefore: simulated ? 5 : null,
    tensionAfter: simulated ? 2 : null,
    drop: simulated ? 3 : null,
    weekAvgDrop: simulated ? 2 : null,
    simulated,
    heartSource: simulated ? `模拟记录   ·   ${startText}–${endText}` : '',
    feedback: saved.feedback || '',
    guideId: saved.guideId || 'morning',
    durationMinutes: saved.durationMinutes || 10,
    savedLocally: true
  };
}

function buildArchive(savedReviews) {
  const saved = Array.isArray(savedReviews) ? savedReviews : readSavedReviews();
  const savedRecords = saved.map(savedToArchiveRecord);
  const records = savedRecords.concat(DEFAULT_ARCHIVE_RECORDS);
  const addedMinutes = saved.reduce((sum, item) => sum + (Number(item.durationMinutes) || 10), 0);
  const totalCount = 13 + saved.length;
  const weekCount = 3 + saved.length;
  return {
    stats: [
      { id: 'total', value: `${totalCount} 次`, label: '累计体验' },
      { id: 'week', value: `${weekCount} 次`, label: '本周体验' },
      { id: 'minutes', value: `${126 + addedMinutes} 分钟`, label: '累计聆听' },
      { id: 'tone', value: '宫音', label: '最常聆听' }
    ],
    distribution: ARCHIVE_COPY.distribution,
    primary: records[0],
    records
  };
}

module.exports = {
  REVIEWS_KEY,
  REVIEW_COPY,
  ARCHIVE_COPY,
  DEFAULT_ARCHIVE_RECORDS,
  DEMO_REPORT,
  readSavedReviews,
  writeSavedReviews,
  saveReview,
  formatDate,
  formatClock,
  formatTime,
  resolveReviewSession,
  buildReviewRecord,
  savedToArchiveRecord,
  buildArchive
};
