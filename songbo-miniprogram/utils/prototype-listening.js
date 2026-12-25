// Batch 4：原型播放器的纯本地状态机。所有“心率/BPM”都为模拟手环演示值，
// 不读取真实体征；不请求后端、不创建 session。音频仅使用仓库通用短示例 WAV。
const PHASE_ORDER_CONNECTED = ['baseline', 'bath', 'closing'];
const PHASE_ORDER_OFFLINE = ['bath', 'closing'];

const PHASES = {
  baseline: {
    id: 'baseline',
    order: 1,
    title: '静息基线',
    phaseText: '1 / 3   ·   静息基线',
    durationSeconds: 180
  },
  bath: {
    id: 'bath',
    order: 2,
    title: '五音声浴',
    phaseText: '2 / 3   ·   五音声浴',
    durationSeconds: 600
  },
  closing: {
    id: 'closing',
    order: 3,
    title: '静默收尾',
    phaseText: '3 / 3   ·   静默收尾',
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
  disconnectedRight: '未连接手环 · 跳过基线',
  baselineCollecting: '静息基线采集中',
  baselineReady: '静息基线 73 bpm',
  offlineSub: '仅聆听 · 不采集心率',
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
    random: '随机组合'
  }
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

function initialState({ connected, guideId, volume }) {
  const isConnected = Boolean(connected);
  const phaseId = isConnected ? 'baseline' : 'bath';
  return {
    connected: isConnected,
    phaseId,
    elapsed: 0,
    running: true,
    finished: false,
    signalReady: false,
    guideId: guideId || 'morning',
    volume: typeof volume === 'number' ? Math.max(0, Math.min(100, volume)) : 60
  };
}

function currentPhase(state) {
  return PHASES[state && state.phaseId] || PHASES.bath;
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
  const phase = currentPhase(state);
  const connected = Boolean(state.connected);
  const waiting = isWaitingSignal(state);
  const finished = Boolean(state.finished);
  const running = Boolean(state.running) && !finished;
  const progress = Math.max(0, Math.min(100, phase.durationSeconds > 0 ? state.elapsed / phase.durationSeconds * 100 : 0));
  const bpm = simulatedBpm(state);
  let status = '';
  let heartRight = LISTENING_COPY.connectedRight;
  let heartSub = LISTENING_COPY.baselineReady;
  if (!connected) {
    heartRight = LISTENING_COPY.disconnectedRight;
    heartSub = LISTENING_COPY.offlineSub;
    if (phase.id === 'closing') status = '声浴已结束，静静感受余韵';
    else if (finished) status = '本次聆听已完成（本地演示）';
    else if (!running) status = '《归心》已暂停，轻触播放键继续';
    else status = '未连接手环，已跳过静息基线，开始聆听《归心》';
  } else if (phase.id === 'baseline') {
    heartSub = waiting ? '等待心率信号' : LISTENING_COPY.baselineCollecting;
    if (finished) status = '本次体验已完成（本地演示）';
    else if (!running) status = '静息基线已暂停，轻触播放键继续';
    else if (waiting) status = '等待手环信号';
    else status = '正在采集基线，请安静休息';
  } else if (phase.id === 'bath') {
    heartSub = LISTENING_COPY.baselineReady;
    if (!running) status = '《归心》已暂停，轻触播放键继续';
    else if (state.elapsed === 0) status = state.connected ? '静息基线已建立，开始聆听《归心》' : '未连接手环，已跳过静息基线，开始聆听《归心》';
    else status = '正在聆听 · 宫音《归心》';
  } else {
    heartSub = LISTENING_COPY.baselineReady;
    if (finished) status = '本次体验已完成（本地演示）';
    else if (!running) status = '静默收尾已暂停，轻触播放键继续';
    else status = '声浴已结束，静静感受余韵';
  }
  const guideId = LISTENING_COPY.guides[state.guideId] ? state.guideId : 'morning';
  return {
    ...phase,
    phaseId: phase.id,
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
    bpmText: !connected ? '--' : (waiting ? '—' : String(bpm)),
    bpmValue: bpm,
    heartRight,
    heartSub,
    status,
    elapsed: state.elapsed,
    durationSeconds: phase.durationSeconds,
    elapsedText: formatClock(state.elapsed),
    remainingText: `剩余  ${formatClock(phase.durationSeconds - state.elapsed)}`,
    progress,
    guideId,
    guideLabel: LISTENING_COPY.guides[guideId],
    guideText: LISTENING_COPY.guideText,
    guideVisible: Boolean(state.guideVisible),
    volume: state.volume,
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
  if (nextElapsed >= phase.durationSeconds) {
    if (state.phaseId === 'closing') {
      return { ...state, elapsed: phase.durationSeconds, running: false, finished: true };
    }
    return { ...state, phaseId: nextPhaseId(state), elapsed: 0, running: true, finished: false, guideVisible: false };
  }
  return { ...state, elapsed: nextElapsed };
}

function toggleRunning(state) {
  if (!state || state.finished) return { ...(state || {}) };
  return { ...state, running: !state.running };
}

function cyclePhase(state) {
  if (!state) return state;
  return {
    ...state,
    phaseId: nextPhaseId(state),
    elapsed: 0,
    running: true,
    finished: false,
    signalReady: true,
    guideVisible: false
  };
}

function shouldPlayAudio(state) {
  return Boolean(state && state.running && !state.finished && state.phaseId !== 'closing');
}

function setVolume(state, volume) {
  const value = Math.max(0, Math.min(100, Number(volume) || 0));
  return { ...state, volume: value };
}

function buildEndSummary(state) {
  const phase = currentPhase(state);
  return {
    demo: true,
    source: 'local-prototype-player',
    mode: 'local-demo',
    output: LISTENING_COPY.output,
    trackTitle: '宫音《归心》',
    guideId: state.guideId || 'morning',
    connected: Boolean(state.connected),
    simulatedDevice: Boolean(state.connected),
    phaseId: state.phaseId,
    phaseTitle: phase.title,
    elapsedSeconds: state.elapsed,
    finished: Boolean(state.finished),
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
  initialState,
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
