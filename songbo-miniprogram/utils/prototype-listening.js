// 原型播放器的纯本地状态机。所有“心率/BPM”都为模拟手环演示值，不读取真实体征；
// 不请求后端。时长来自问卷→方案，并累计整次体验 elapsed/completion 供复测与档案使用。
const audioConfig = require('./prototype-audio-config');

const PHASE_ORDER_CONNECTED = ['baseline', 'bath', 'closing'];
const PHASE_ORDER_OFFLINE = ['bath', 'closing'];

const PHASES = {
  baseline: {
    id: 'baseline',
    order: 1,
    title: '静息基线',
    durationSeconds: 180
  },
  bath: {
    id: 'bath',
    order: 2,
    title: '五音声浴',
    durationSeconds: 600
  },
  closing: {
    id: 'closing',
    order: 3,
    title: '静默收尾',
    durationSeconds: 300
  }
};

const LISTENING_COPY = {
  headerTitle: '体验进行中',
  brand: '知心',
  brandEn: 'ZHIXIN',
  trackLine: '宫音《归心》   ·   主音 宫   ·   辅音 羽   ·   自然声',
  output: '外放',
  connectedRight: '手环已连接 · 模拟',
  waitingRight: '正在连接手环',
  disconnectedRight: '未连接手环',
  baselineCollecting: '静息基线采集中',
  baselineReady: '静息基线 73 bpm',
  offlineSub: '未接入体征数据',
  endLabel: '结束体验',
  volumeLabel: '音量',
  confirmTitle: '结束体验',
  confirmLine1: '确定结束本次体验吗？',
  confirmLine2: '结束后将记录本次感受。',
  confirmContinue: '继续体验',
  confirmEnd: '结束',
  guideText: '你好，欢迎来到这段只属于自己的安静时光。现在，请找一个舒服的姿势，轻轻闭上眼睛，把双手，自然地放着。',
  guides: {
    morning: '晨光入林',
    moon: '月色沉湖',
    fire: '炉火暖居',
    random: '随机组合',
    off: '关闭引导'
  },
  volumeOptions: [
    { id: 'mute', label: '静音', value: 0 },
    { id: 'soft', label: '轻柔', value: 30 },
    { id: 'normal', label: '适中', value: 60 },
    { id: 'full', label: '饱满', value: 85 }
  ],
  guideOptions: [
    { id: 'morning', label: '晨光入林' },
    { id: 'moon', label: '月色沉湖' },
    { id: 'fire', label: '炉火暖居' },
    { id: 'off', label: '关闭引导' }
  ],
  soundOptions: [
    { id: 'morning', label: '晨光入林', src: audioConfig.listeningSrc('morning') },
    { id: 'moon', label: '月色沉湖', src: audioConfig.listeningSrc('moon') },
    { id: 'fire', label: '炉火暖居', src: audioConfig.listeningSrc('fire') },
    { id: 'bowl', label: '纯颂钵', src: audioConfig.listeningSrc('bowl') }
  ]
};

function formatClock(totalSeconds) {
  const safe = Math.max(0, Math.floor(Number(totalSeconds) || 0));
  const minutes = Math.floor(safe / 60);
  const seconds = safe % 60;
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
}

function phaseOrder(connected) {
  return connected ? PHASE_ORDER_CONNECTED : PHASE_ORDER_OFFLINE;
}

function normalizePositiveMinutes(value, fallback) {
  const n = Number(value);
  if (!Number.isFinite(n) || n <= 0) return fallback;
  return Math.min(180, n);
}

function resolvePlan(options) {
  const source = options || {};
  const connected = Boolean(source.connected);
  const isLunch = Boolean(source.isLunch || source.durationId === '40');
  const bathMinutes = isLunch ? normalizePositiveMinutes(source.bathMinutes, 22) : normalizePositiveMinutes(source.bathMinutes, 10);
  const closingMinutes = normalizePositiveMinutes(source.closingMinutes, 5);
  const nominalBaseline = normalizePositiveMinutes(source.nominalBaselineMinutes, 3);
  const durationMinutes = normalizePositiveMinutes(source.durationMinutes, isLunch ? 40 : bathMinutes);
  const totalMinutesConnected = isLunch ? 40 : nominalBaseline + bathMinutes + closingMinutes;
  const totalMinutesOffline = isLunch ? 37 : bathMinutes + closingMinutes;
  const totalMinutes = connected ? totalMinutesConnected : totalMinutesOffline;
  return {
    isLunch,
    bathMinutes,
    nominalBaselineMinutes: nominalBaseline,
    closingMinutes,
    durationMinutes,
    durationId: source.durationId || (isLunch ? '40' : String(bathMinutes)),
    totalMinutesConnected,
    totalMinutesOffline,
    totalMinutes
  };
}

function initialState(options) {
  const source = options || {};
  const isConnected = Boolean(source.connected);
  const plan = resolvePlan(source);
  const phaseId = isConnected ? 'baseline' : 'bath';
  const phaseDurations = {
    baseline: plan.nominalBaselineMinutes * 60,
    bath: plan.bathMinutes * 60,
    closing: plan.closingMinutes * 60
  };
  const queuedGuide = Boolean(source.guideQueued);
  const order = phaseOrder(isConnected);
  const timedSeconds = order.reduce((sum, id) => sum + phaseDurations[id], 0);
  const guideAtStart = !isConnected && queuedGuide;
  return {
    connected: isConnected,
    phaseId,
    elapsed: 0,
    totalElapsed: 0,
    elapsedByPhase: { baseline: 0, bath: 0, closing: 0 },
    running: true,
    finished: false,
    signalReady: false,
    guideId: source.guideId || 'morning',
    guideVisible: Boolean(source.guideVisible) || guideAtStart,
    guideQueued: queuedGuide && !guideAtStart,
    volume: typeof source.volume === 'number' ? Math.max(0, Math.min(100, source.volume)) : 60,
    soundId: source.soundId || 'bowl',
    phaseDurations,
    isLunch: plan.isLunch,
    bathMinutes: plan.bathMinutes,
    nominalBaselineMinutes: plan.nominalBaselineMinutes,
    closingMinutes: plan.closingMinutes,
    durationMinutes: plan.durationMinutes,
    durationId: plan.durationId,
    totalMinutesConnected: plan.totalMinutesConnected,
    totalMinutesOffline: plan.totalMinutesOffline,
    // 完成度只按当前播放器真正会计时的阶段计算；午休的建档/复测 10 分钟不冒充已计时。
    plannedTotalSeconds: timedSeconds
  };
}

function durationFor(state, phaseId) {
  const id = phaseId || (state && state.phaseId) || 'bath';
  const custom = state && state.phaseDurations && Number(state.phaseDurations[id]);
  if (Number.isFinite(custom) && custom > 0) return custom;
  return (PHASES[id] || PHASES.bath).durationSeconds;
}

function phaseTextFor(state, phaseId) {
  const id = phaseId || (state && state.phaseId) || 'bath';
  const order = phaseOrder(Boolean(state && state.connected));
  const position = Math.max(0, order.indexOf(id));
  const phase = PHASES[id] || PHASES.bath;
  return `${position + 1} / ${order.length}   ·   ${phase.title}`;
}

function currentPhase(state) {
  const phase = PHASES[state && state.phaseId] || PHASES.bath;
  const durationSeconds = durationFor(state, phase.id);
  return { ...phase, durationSeconds, phaseText: phaseTextFor(state, phase.id) };
}

function isWaitingSignal(state) {
  return Boolean(state && state.connected && state.phaseId === 'baseline' && !state.signalReady && state.elapsed < 3);
}

function simulatedBpm(state) {
  if (!state || !state.connected) return null;
  if (state.phaseId === 'baseline') return isWaitingSignal(state) ? null : 73;
  if (state.phaseId === 'closing') return 67;
  // 五音声浴：72 → 71 → 69 的固定演示趋势，与真实体征无关。
  if (state.elapsed < 30) return 72;
  if (state.elapsed < 180) return 71;
  return 69;
}

function deriveView(state) {
  const safeState = state || initialState({});
  const phase = currentPhase(safeState);
  const connected = Boolean(safeState.connected);
  const waiting = isWaitingSignal(safeState);
  const finished = Boolean(safeState.finished);
  const running = Boolean(safeState.running) && !finished;
  const progress = Math.max(0, Math.min(100, phase.durationSeconds > 0 ? safeState.elapsed / phase.durationSeconds * 100 : 0));
  const bpm = simulatedBpm(safeState);
  let status = '';
  let heartRight = LISTENING_COPY.connectedRight;
  let heartSub = LISTENING_COPY.baselineReady;
  if (!connected) {
    heartRight = LISTENING_COPY.disconnectedRight;
    heartSub = LISTENING_COPY.offlineSub;
    if (finished) status = '本次聆听已完成';
    else if (!running) status = '《归心》已暂停，轻触播放键继续';
    else if (phase.id === 'closing') status = '声浴已结束，静静感受余韵';
    else status = LISTENING_COPY.offlineSub;
  } else if (phase.id === 'baseline') {
    if (waiting) {
      heartRight = LISTENING_COPY.waitingRight;
      heartSub = '等待心率信号';
    } else {
      heartRight = LISTENING_COPY.connectedRight;
      heartSub = LISTENING_COPY.baselineCollecting;
    }
    if (finished) status = '本次体验已完成';
    else if (!running) status = '静息基线已暂停，轻触播放键继续';
    else if (waiting) status = '等待手环信号';
    else status = '正在采集基线，请安静休息';
  } else if (phase.id === 'bath') {
    heartSub = LISTENING_COPY.baselineReady;
    if (!running) status = '《归心》已暂停，轻触播放键继续';
    else if (safeState.elapsed === 0) status = '静息基线已建立，开始聆听《归心》';
    else status = '正在聆听 · 宫音《归心》';
  } else {
    heartSub = LISTENING_COPY.baselineReady;
    if (finished) status = '本次体验已完成';
    else if (!running) status = '静默收尾已暂停，轻触播放键继续';
    else status = '声浴已结束，静静感受余韵';
  }
  const guideId = LISTENING_COPY.guides[safeState.guideId] ? safeState.guideId : 'morning';
  const soundId = LISTENING_COPY.soundOptions.some(item => item.id === safeState.soundId) ? safeState.soundId : 'bowl';
  return {
    ...phase,
    phaseId: phase.id,
    phaseText: phase.phaseText,
    headerTitle: LISTENING_COPY.headerTitle,
    brand: LISTENING_COPY.brand,
    brandEn: LISTENING_COPY.brandEn,
    trackLine: LISTENING_COPY.trackLine,
    output: LISTENING_COPY.output,
    connected,
    waiting,
    running,
    finished,
    paused: !running && !finished,
    bpmText: !connected ? '—' : (waiting ? '—' : String(bpm)),
    showBpmUnit: connected,
    bpmValue: bpm,
    heartRight,
    heartSub,
    status,
    elapsed: safeState.elapsed,
    totalElapsed: safeState.totalElapsed || 0,
    durationSeconds: phase.durationSeconds,
    elapsedText: formatClock(safeState.elapsed),
    remainingText: `剩余  ${formatClock(phase.durationSeconds - safeState.elapsed)}`,
    progress,
    guideId,
    guideLabel: LISTENING_COPY.guides[guideId],
    guideText: LISTENING_COPY.guideText,
    guideVisible: Boolean(safeState.guideVisible),
    soundId,
    soundLabel: (LISTENING_COPY.soundOptions.find(item => item.id === soundId) || LISTENING_COPY.soundOptions[3]).label,
    volume: safeState.volume,
    endLabel: LISTENING_COPY.endLabel,
    volumeLabel: LISTENING_COPY.volumeLabel,
    confirmTitle: LISTENING_COPY.confirmTitle,
    confirmLine1: LISTENING_COPY.confirmLine1,
    confirmLine2: LISTENING_COPY.confirmLine2,
    confirmContinue: LISTENING_COPY.confirmContinue,
    confirmEnd: LISTENING_COPY.confirmEnd
  };
}

function nextPhaseId(state) {
  const order = phaseOrder(state.connected);
  const position = order.indexOf(state.phaseId);
  if (position < 0) return order[0];
  return order[(position + 1) % order.length];
}

function advance(state, deltaSeconds) {
  if (!state || !state.running || state.finished) return { ...(state || {}) };
  const delta = Math.max(0, Number(deltaSeconds) || 0);
  const phase = currentPhase(state);
  const nextElapsed = state.elapsed + delta;
  const elapsedByPhase = Object.assign({ baseline: 0, bath: 0, closing: 0 }, state.elapsedByPhase || {});
  elapsedByPhase[phase.id] = (Number(elapsedByPhase[phase.id]) || 0) + delta;
  const totalElapsed = (Number(state.totalElapsed) || 0) + delta;
  if (nextElapsed >= phase.durationSeconds) {
    if (state.phaseId === 'closing') {
      return {
        ...state,
        elapsed: phase.durationSeconds,
        totalElapsed,
        elapsedByPhase,
        running: false,
        finished: true,
        guideVisible: false
      };
    }
    const following = nextPhaseId(state);
    const shouldStartGuide = following === 'bath' && Boolean(state.guideQueued)
      && ['morning', 'moon', 'fire'].includes(state.guideId);
    return {
      ...state,
      phaseId: following,
      elapsed: 0,
      totalElapsed,
      elapsedByPhase,
      signalReady: following === 'bath' ? true : Boolean(state.signalReady),
      running: true,
      finished: false,
      guideVisible: shouldStartGuide,
      guideQueued: shouldStartGuide ? false : Boolean(state.guideQueued)
    };
  }
  return {
    ...state,
    elapsed: nextElapsed,
    totalElapsed,
    elapsedByPhase,
    signalReady: state.phaseId === 'baseline' && nextElapsed >= 3 ? true : Boolean(state.signalReady)
  };
}

function toggleRunning(state) {
  if (!state || state.finished) return { ...(state || {}) };
  return { ...state, running: !state.running };
}

function cyclePhase(state) {
  if (!state || state.finished) return { ...(state || {}) };
  const following = nextPhaseId(state);
  return {
    ...state,
    phaseId: following,
    elapsed: 0,
    running: true,
    finished: false,
    signalReady: following === 'bath' ? true : (following === 'baseline' ? false : Boolean(state.signalReady)),
    guideVisible: false,
    guideQueued: false
  };
}

function shouldPlayAudio(state) {
  // 等待/静息基线阶段保持安静；仅五音声浴阶段播放（暂停/结束即停）。
  return Boolean(state && state.running && !state.finished && state.phaseId === 'bath');
}

function setVolume(state, volume) {
  const value = Math.max(0, Math.min(100, Number(volume) || 0));
  return { ...state, volume: value };
}

function buildEndSummary(state) {
  const safeState = state || initialState({});
  const phase = currentPhase(safeState);
  let totalElapsed = Math.max(0, Number(safeState.totalElapsed) || 0);
  if (!totalElapsed) {
    const byPhase = safeState.elapsedByPhase || {};
    totalElapsed = Math.max(0, Number(byPhase.baseline) || 0)
      + Math.max(0, Number(byPhase.bath) || 0)
      + Math.max(0, Number(byPhase.closing) || 0);
    if (!totalElapsed) totalElapsed = Math.max(0, Number(safeState.elapsed) || 0);
  }
  const plannedTotalSeconds = Math.max(1, Number(safeState.plannedTotalSeconds) || 900);
  // 不再仅凭 finished 写死 100：跳过阶段或提前结束时只能按实际已计时长计。
  const completion = Math.max(0, Math.min(100, Math.round(totalElapsed / plannedTotalSeconds * 100)));
  const elapsedByPhase = Object.assign({ baseline: 0, bath: 0, closing: 0 }, safeState.elapsedByPhase || {});
  return {
    demo: true,
    source: 'local-prototype-player',
    mode: safeState.connected ? 'simulated' : 'local-offline',
    output: LISTENING_COPY.output,
    trackTitle: '宫音《归心》',
    guideId: safeState.guideId || 'morning',
    soundId: safeState.soundId || 'bowl',
    connected: Boolean(safeState.connected),
    simulatedDevice: Boolean(safeState.connected),
    phaseId: safeState.phaseId,
    phaseTitle: phase.title,
    elapsedSeconds: totalElapsed,
    phaseElapsedSeconds: Math.max(0, Number(safeState.elapsed) || 0),
    bathElapsedSeconds: Math.max(0, Number(elapsedByPhase.bath) || 0),
    elapsedByPhase,
    finished: Boolean(safeState.finished),
    completion,
    durationMinutes: Number(safeState.durationMinutes) || 10,
    durationId: safeState.durationId || '10',
    bathMinutes: Number(safeState.bathMinutes) || 10,
    plannedTotalSeconds,
    plannedTotalMinutes: Math.round(plannedTotalSeconds / 60),
    isLunch: Boolean(safeState.isLunch),
    heartRateRecorded: false,
    beforeLevel: null,
    afterLevel: null,
    backendSessionId: null
  };
}

module.exports = {
  PHASES,
  PHASE_ORDER_CONNECTED,
  PHASE_ORDER_OFFLINE,
  LISTENING_COPY,
  formatClock,
  phaseOrder,
  resolvePlan,
  initialState,
  durationFor,
  phaseTextFor,
  currentPhase,
  isWaitingSignal,
  simulatedBpm,
  deriveView,
  advance,
  toggleRunning,
  cyclePhase,
  shouldPlayAudio,
  setVolume,
  buildEndSummary
};
