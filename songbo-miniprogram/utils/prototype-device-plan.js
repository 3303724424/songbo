// Batch 3：设备与五音方案的本地演示状态。只改变界面与 globalData 的本地状态，
// 不扫描蓝牙、不请求后端、不读取或采集真实健康数据。

const DEVICE_PAGE_COPY = {
  title: '设备与数据',
  brand: '知心',
  brandEn: 'ZHIXIN',
  kicker: 'DEVICE  &  DATA',
  idleHeading: '连接智能手环',
  connectedHeading: '已连接，继续使用',
  lead: '五音方案已按你的感受生成。不连接也不影响匹配。',
  idleName: '智能手环',
  connectedName: '模拟手环 · 01',
  idleMeta: '绑定后下次可自动连接',
  connectedMeta: '电量 86%   ·   下次自动连接',
  idleStatus: '未连接',
  connectedStatus: '已连接',
  idleAction: '连接手环',
  connectedAction: '切换连接方式',
  privacyTitle: '数据用途说明',
  privacyEn: 'PRIVACY',
  privacyText: '手环用于建立 3 分钟静息基线、记录体验中心率趋势，并对比体验前后的变化。数据不用于医疗诊断。',
  consentText: '我已阅读并同意数据用途说明',
  syncLabel: '同步手环，开始采集基线',
  skipLabel: '暂不连接，继续（仍生成五音方案）',
  sheetDevice: '智能手环 · 01    电量 86%',
  sheetOther: '连接其他手环',
  sheetCancel: '取消',
  demoNote: '本地演示：连接、电量和同步状态均为模拟，不读取真实手环或健康数据'
};

const PLAN_PAGE_COPY = {
  title: '你的五音方案',
  brand: '知心',
  brandEn: 'ZHIXIN',
  kicker: 'YOUR SOUND JOURNEY',
  trackTitle: '宫音《归心》',
  meta: '主音 宫   ·   辅音 羽   ·   C3 130.81 Hz',
  guideTitle: '选择开场引导',
  guideEn: 'GUIDED INTRO',
  reasoning: '你想放松下来，也偏爱温润的声音，为你匹配了宫音。',
  deviceNote: '连接手环全程 18 分钟，不连接则跳过基线，共 15 分钟。',
  devicesLabel: '继续设置设备',
  demoNote: '本地演示：五音方案、匹配理由与时长说明为原型固定样稿，不构成算法、诊断或疗效承诺'
};

const GUIDE_OPTIONS = [
  { id: 'morning', label: '晨光入林' },
  { id: 'moon', label: '月色沉湖' },
  { id: 'fire', label: '炉火暖居' },
  { id: 'random', label: '随机组合' }
];

const PLAN_METRICS = [
  { id: 'baseline', icon: 'leaf', label: '静息基线 3 分' },
  { id: 'bath', icon: 'pause', label: '五音声浴 10 分' },
  { id: 'closing', icon: 'wave', label: '静默收尾 5 分' }
];

function createInitialDeviceState() {
  return { connected: false, consent: false, showSheet: false };
}

function connectDemo(state) {
  return {
    connected: true,
    consent: false,
    showSheet: false,
    name: DEVICE_PAGE_COPY.connectedName,
    battery: 86,
    simulated: true
  };
}

function toggleConsent(state) {
  return { ...state, consent: !state.consent };
}

function syncEnabled(state) {
  return Boolean(state && state.connected && state.consent);
}

function guideOptions(selectedId) {
  return GUIDE_OPTIONS.map(item => ({ ...item, selected: item.id === selectedId }));
}

function nextGuideId(currentId, requestedId) {
  const target = GUIDE_OPTIONS.find(item => item.id === requestedId);
  return target ? target.id : (GUIDE_OPTIONS.some(item => item.id === currentId) ? currentId : GUIDE_OPTIONS[0].id);
}

function parseDurationSelection(durationText, durationId) {
  const rawId = typeof durationId === 'string' ? durationId.trim() : '';
  let minutes = 0;
  const customMatch = rawId.match(/^custom-(\d{1,2})$/);
  if (customMatch) minutes = Number(customMatch[1]);
  else if (/^\d{1,2}$/.test(rawId)) minutes = Number(rawId);
  if (!minutes) {
    const textMatch = String(durationText || '').match(/(\d{1,2})/);
    if (textMatch) minutes = Number(textMatch[1]);
  }
  if (!minutes || minutes < 1 || minutes > 60) minutes = 10;
  const isLunch = rawId === '40' || (rawId === '' && minutes === 40) || (rawId === '' && /午休/.test(String(durationText || '')));
  if (isLunch) {
    return { durationId: '40', durationMinutes: 40, bathMinutes: 22, isLunch: true };
  }
  return {
    durationId: customMatch ? `custom-${minutes}` : String(minutes),
    durationMinutes: minutes,
    bathMinutes: minutes,
    isLunch: false
  };
}

// 供 Batch 4 播放器接续的本地演示会话参数。未接硬件，不写入任何真实体征数据。
// 常规/自定义分钟数 = 五音声浴时长；午休 40 分钟按问卷说明为全程（含建档与复测），
// 播放状态机只运行可听的三段（基线 + 声浴 22 分 + 收尾），完整完成后完成度记为 100%。
function buildLocalPlanState({ guideId, deviceConnected, durationText, durationId, emotionId }) {
  const normalizedGuide = nextGuideId('morning', guideId);
  const connected = Boolean(deviceConnected);
  const selection = parseDurationSelection(durationText, durationId);
  const nominalBaselineMinutes = 3;
  const closingMinutes = 5;
  const bathMinutes = selection.bathMinutes;
  const totalMinutesConnected = selection.isLunch ? 40 : nominalBaselineMinutes + bathMinutes + closingMinutes;
  const totalMinutesOffline = selection.isLunch ? 37 : bathMinutes + closingMinutes;
  return {
    demo: true,
    guideId: normalizedGuide,
    trackTitle: '宫音《归心》',
    bathMinutes,
    baselineMinutes: connected ? nominalBaselineMinutes : 0,
    nominalBaselineMinutes,
    closingMinutes,
    totalMinutes: connected ? totalMinutesConnected : totalMinutesOffline,
    totalMinutesConnected,
    totalMinutesOffline,
    timedMinutesConnected: selection.isLunch ? nominalBaselineMinutes + bathMinutes + closingMinutes : totalMinutesConnected,
    timedMinutesOffline: selection.isLunch ? bathMinutes + closingMinutes : totalMinutesOffline,
    durationMinutes: selection.durationMinutes,
    durationText: `${selection.durationMinutes} 分钟`,
    durationId: selection.durationId,
    isLunch: selection.isLunch,
    emotionId: emotionId || '',
    deviceConnected: connected,
    realHardware: false,
    realHealthData: false
  };
}

function buildPlanMetrics(plan) {
  const source = plan || {};
  const baseline = Number.isFinite(Number(source.nominalBaselineMinutes)) ? Number(source.nominalBaselineMinutes) : 3;
  const bath = Number.isFinite(Number(source.bathMinutes)) ? Number(source.bathMinutes) : 10;
  const closing = Number.isFinite(Number(source.closingMinutes)) ? Number(source.closingMinutes) : 5;
  return [
    { id: 'baseline', icon: 'leaf', label: `静息基线 ${baseline} 分` },
    { id: 'bath', icon: 'pause', label: `五音声浴 ${bath} 分` },
    { id: 'closing', icon: 'wave', label: `静默收尾 ${closing} 分` }
  ];
}

function buildPlanNote(plan) {
  const source = plan || {};
  const connected = Number(source.totalMinutesConnected) || 18;
  const offline = Number(source.totalMinutesOffline) || 15;
  if (source.isLunch) {
    return `午休小憩全程 ${connected} 分钟（含建档与复测 10 分钟）；不连接则跳过基线，共 ${offline} 分钟。`;
  }
  return `连接手环全程 ${connected} 分钟，不连接则跳过基线，共 ${offline} 分钟。`;
}

module.exports = {
  DEVICE_PAGE_COPY,
  PLAN_PAGE_COPY,
  GUIDE_OPTIONS,
  PLAN_METRICS,
  createInitialDeviceState,
  connectDemo,
  toggleConsent,
  syncEnabled,
  guideOptions,
  nextGuideId,
  parseDurationSelection,
  buildLocalPlanState,
  buildPlanMetrics,
  buildPlanNote
};
