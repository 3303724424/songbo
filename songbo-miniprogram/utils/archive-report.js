// 档案页 → 后端 PDF 报告的纯数据适配层。
//
// 原型档案只保存界面展示字段（标题、时长、反馈、原型模拟标识等），没有保存
// 逐点心率、紧绷曲线、完整问卷或五音评分。这里只发送真实已有的数据，缺失的
// 数组保持为空，由后端报告如实显示“暂无有效曲线 / 未记录”，绝不把界面样稿
// 的固定曲线或示例分数伪装成实测后写入 PDF。
const TRACK_IDS = {
  宫音: '01_gong',
  角音: '02_jue',
  徵音: '05_zhi',
  羽音: '03_yu',
  商音: '04_shang'
};

function isPlainObject(value) {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value);
}

function trackIdFor(title, existingPlan) {
  if (isPlainObject(existingPlan) && typeof existingPlan.trackId === 'string' && existingPlan.trackId) {
    return existingPlan.trackId;
  }
  const text = String(title || '');
  const tone = Object.keys(TRACK_IDS).find(key => text.includes(key));
  return TRACK_IDS[tone] || TRACK_IDS.宫音;
}

function displayToneFor(title) {
  const matched = String(title || '').match(/[角徵宫商羽]音《[^》]{1,16}》/);
  return matched ? matched[0] : '';
}

function durationSecondsFor(record) {
  if (record.durationSeconds !== null && record.durationSeconds !== undefined
    && Number.isFinite(Number(record.durationSeconds))) {
    return Math.max(0, Math.round(Number(record.durationSeconds) * 10) / 10);
  }
  if (record.elapsedSeconds !== null && record.elapsedSeconds !== undefined
    && Number.isFinite(Number(record.elapsedSeconds))) {
    return Math.max(0, Math.round(Number(record.elapsedSeconds) * 10) / 10);
  }
  const minutes = Number(record.durationMinutes);
  if (Number.isFinite(minutes) && minutes > 0) return Math.round(minutes * 60);
  const matched = String(record.title || '').match(/[·]\s*(\d+(?:\.\d+)?)\s*分钟/);
  return matched ? Math.round(Number(matched[1]) * 60) : 0;
}

function timestampFor(record) {
  const direct = Number(record.at);
  if (Number.isFinite(direct) && direct > 0) return Math.round(direct);
  const created = Number(record.createdAt);
  if (Number.isFinite(created) && created > 0) return Math.round(created);
  // 初始原型演示条目只有日期/时段标签；仅用于报告日期与时段展示，不伪造测量。
  const date = String(record.dateLabel || '').match(/^(\d{4})\/(\d{1,2})\/(\d{1,2})$/);
  if (!date) return null;
  const clock = String(record.timeRange || '').match(/^(\d{1,2}):(\d{2})/);
  const hour = clock ? Number(clock[1]) : 9;
  const minute = clock ? Number(clock[2]) : 0;
  if (hour > 23 || minute > 59) return null;
  const value = new Date(Number(date[1]), Number(date[2]) - 1, Number(date[3]), hour, minute).getTime();
  return Number.isFinite(value) && value > 0 ? value : null;
}

function buildReportPayload(record) {
  if (!isPlainObject(record)) throw new Error('档案记录不正确');
  const title = String(record.title || '宫音《归心》');
  const existingPlan = isPlainObject(record.fiveTonePlan) ? record.fiveTonePlan : null;
  const dataMode = ['real_device', 'simulated_device', 'questionnaire', 'preview'].includes(record.dataMode)
    ? record.dataMode
    : (record.simulated ? 'simulated_device' : 'questionnaire');
  const at = timestampFor(record);
  return {
    id: String(record.id || `archive-${Date.now()}`),
    title,
    // 原型展示别名（如“羽音《月色微光》”）原样保留；后端仍按 trackId 选模板与配色。
    displayTone: displayToneFor(title),
    at,
    durationSeconds: durationSecondsFor(record),
    // 只有原始记录确实持有的序列才透传；原型固定样稿的展示字段不进入数组。
    timeline: Array.isArray(record.timeline) ? record.timeline : [],
    heartRateTimeline: Array.isArray(record.heartRateTimeline) ? record.heartRateTimeline : [],
    dataMode,
    fiveTonePlan: existingPlan || { trackId: trackIdFor(title) },
    playedAudioHistory: Array.isArray(record.playedAudioHistory) ? record.playedAudioHistory : [],
    questionnaire: isPlainObject(record.questionnaire) ? record.questionnaire : {},
    backgroundKind: record.backgroundKind || null,
    feedback: String(record.feedback || ''),
    // 本地原型档案均明确标为 MOCK 演示，不冒充真实设备/医疗数据。
    mock: true
  };
}

module.exports = { buildReportPayload, trackIdFor, timestampFor };
