/* ============================================================
   mock.js — 生理信号合成器 + 会话状态机
   ------------------------------------------------------------
   这不是「复刻雷达算法」，而是直接生成有生理结构的心率/呼吸时序：
     · 基线 + 呼吸性窦性心律不齐（RSA）周期项
     · 紧张时交感激活，HR 以 ~55s 时间常数上爬，RR 下降，RMSSD 下降
     · 体动 / 断连 / 低质量 三种失效模式
   输出的 frame 即「C 组希望 B 组下发的契约 v0」，字段名可被后端直接替换。
   ============================================================ */
(function (global) {
  'use strict';

  var SCENARIOS = {
    calm: { key: 'calm', label: '平稳', stress: 0.0, motion: [], drop: null, poor: false },
    stress: { key: 'stress', label: '持续紧张', stress: 1.0, motion: [], drop: null, poor: false },
    motion: { key: 'motion', label: '体动干扰', stress: 0.18, motion: [[6, 11], [22, 27]], drop: null, poor: false },
    disconnect: { key: 'disconnect', label: '设备断连', stress: 0.12, motion: [], drop: [[10, 22]], poor: false },
    poor: { key: 'poor', label: '信号低质', stress: 0.2, motion: [], drop: null, poor: true }
  };

  var BASE_TS = 1793678400000;

  function mulberry32(a) {
    return function () {
      a |= 0; a = a + 0x6D2B79F5 | 0;
      var t = Math.imul(a ^ a >>> 15, 1 | a);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  }

  function r1(v) { return Math.round(v * 10) / 10; }
  function r2(v) { return Math.round(v * 100) / 100; }

  function createEngine(options) {
    var cfg = {
      scenario: 'calm',
      seed: 20261103,
      sessionId: 'sb-demo-001',
      baselineSec: 60,      // 真实系统应为 180-300s
      suggestAfterSec: 40,  // 真实系统应为 120-180s
      playSec: 180,
      reviewSec: 90
    };
    if (options) for (var k in options) cfg[k] = options[k];

    var rand = mulberry32(cfg.seed);
    var scenario = cfg.scenario;

    var S = {
      vt: 0,
      seq: 0,
      phase: 'welcome',
      stress: 0,
      hr: 66, rr: 14.5, rmssd: 42,
      motion: 0.04, quality: 92, distance: 0.82,
      respPhase: 0,
      baselineElapsed: 0,
      baseSnap: null,
      adverseSec: 0,
      snoozeUntil: -1,
      playElapsed: 0,
      reviewElapsed: 0,
      stopReason: null,
      lastGoodAt: 0,
      deviceStatus: 'connected',
      playCount: 0
    };

    function current() { return SCENARIOS[scenario] || SCENARIOS.calm; }

    function setScenario(name) {
      if (!SCENARIOS[name]) return;
      scenario = name;
      S.vt = 0; S.seq = 0;
      S.stress = 0; S.hr = 66; S.rr = 14.5; S.rmssd = 42;
      S.motion = 0.04; S.quality = 92; S.respPhase = 0;
      S.baselineElapsed = 0; S.baseSnap = null;
      S.adverseSec = 0; S.snoozeUntil = -1;
      S.playElapsed = 0; S.reviewElapsed = 0;
      S.stopReason = null; S.lastGoodAt = 0;
      S.deviceStatus = 'connected';
      S.phase = 'baseline';
      rand = mulberry32(cfg.seed);
    }

    function reset() {
      S.vt = 0; S.seq = 0; S.stress = 0;
      S.hr = 66; S.rr = 14.5; S.rmssd = 42;
      S.motion = 0.04; S.quality = 92; S.respPhase = 0;
      S.baselineElapsed = 0; S.baseSnap = null;
      S.adverseSec = 0; S.snoozeUntil = -1;
      S.playElapsed = 0; S.reviewElapsed = 0;
      S.stopReason = null; S.lastGoodAt = 0;
      S.deviceStatus = 'connected'; S.playCount = 0;
      S.phase = 'welcome';
      rand = mulberry32(cfg.seed);
    }

    function command(cmd) {
      if (!cmd || !cmd.type) return;
      switch (cmd.type) {
        case 'start':
          if (S.phase === 'welcome') { S.phase = 'baseline'; S.baselineElapsed = 0; }
          break;
        case 'accept_play':
          S.phase = 'playing'; S.playElapsed = 0; S.stopReason = null; S.playCount++;
          break;
        case 'decline':
          S.snoozeUntil = S.vt + 75;
          S.adverseSec = 0;
          if (S.phase === 'monitor') { /* stay */ }
          break;
        case 'pause': if (S.phase === 'playing') S.phase = 'paused'; break;
        case 'resume': if (S.phase === 'paused') S.phase = 'playing'; break;
        case 'stop':
          if (S.phase === 'playing' || S.phase === 'paused') {
            S.phase = 'review'; S.stopReason = 'user'; S.reviewElapsed = 0;
          }
          break;
        case 'finish_review':
          if (S.phase === 'review') S.phase = 'result';
          break;
        case 'restart':
          reset();
          break;
        default: break;
      }
    }

    function step(dt) {
      if (dt <= 0) return build();
      var sc = current();
      S.vt += dt;
      S.seq++;

      /* ---- 设备状态 ---- */
      var dev = 'connected';
      if (sc.drop) {
        for (var i = 0; i < sc.drop.length; i++) {
          var w = sc.drop[i];
          if (S.vt >= w[0] && S.vt < w[1]) dev = 'disconnected';
        }
      }
      /* 断连结束后 1.5s 处于重连中 */
      if (sc.drop && dev === 'connected') {
        for (var j = 0; j < sc.drop.length; j++) {
          if (S.vt >= sc.drop[j][1] && S.vt < sc.drop[j][1] + 1.5) dev = 'reconnecting';
        }
      }
      S.deviceStatus = dev;

      /* ---- 体动 ---- */
      var motionTarget = 0.04;
      if (sc.motion) {
        for (var m = 0; m < sc.motion.length; m++) {
          var mw = sc.motion[m];
          if (S.vt >= mw[0] && S.vt < mw[1]) motionTarget = 0.78 + rand() * 0.18;
        }
      }
      S.motion += (motionTarget - S.motion) * Math.min(1, dt / 0.55);

      /* ---- 信号质量 ---- */
      var qTarget = sc.poor ? 44 : 92;
      if (S.motion > 0.28) qTarget = Math.min(qTarget, 34);
      if (dev !== 'connected') qTarget = 0;
      S.quality += (qTarget - S.quality) * Math.min(1, dt / 1.1);
      if (dev === 'connected' && S.quality >= 55 && S.motion < 0.55) S.lastGoodAt = S.vt;

      var available = dev === 'connected' && S.quality >= 55 && S.motion < 0.55;

      /* ---- 生理量：压力 → HR 上爬、RR 下降、RMSSD 下降 ---- */
      var target = sc.stress;
      /* 基线期本身是平静的，压力在基线结束后才开始累积（贴近真实使用场景） */
      if (S.phase === 'welcome' || S.phase === 'baseline') target = 0;
      if (S.phase === 'review' || S.phase === 'result') {
        if (S.stopReason === 'completed') target = -0.5;       /* 完整听完：低于基线 */
        else if (S.stopReason === 'user') target = -0.04;      /* 中途停止：几乎回到基线 */
        else target = sc.stress * 0.3;                          /* 数据中断：部分恢复 */
      }
      var tau = target > S.stress ? 55 : 24;
      S.stress += (target - S.stress) * Math.min(1, dt / tau);

      var hrBase = 66 + 12.5 * S.stress;
      var rrBase = 14.5 - 3.4 * S.stress;
      S.respPhase += (rrBase / 60) * dt * Math.PI * 2;

      if (available) {
        /* 缓慢漂移 + 幅度起伏：让曲线像人，不像正弦测试信号 */
        var drift = 1.3 * Math.sin(S.vt / 41) + 0.9 * Math.sin(S.vt / 73 + 1.7);
        var rsaAmp = 3.2 * (0.85 + 0.3 * Math.sin(S.vt / 29));
        var rsa = rsaAmp * Math.sin(S.respPhase);
        var hrT = hrBase + rsa + drift + (rand() - 0.5) * 0.5;
        S.hr += (hrT - S.hr) * Math.min(1, dt / 1.4);

        var rrT = rrBase + (rand() - 0.5) * 0.3;
        S.rr += (rrT - S.rr) * Math.min(1, dt / 2.6);

        var rmT = 42 - 23 * S.stress + (rand() - 0.5) * 3;
        S.rmssd += (rmT - S.rmssd) * Math.min(1, dt / 7);
      }
      /* 数据不可用时数值冻结 —— 前端不得把冻结值当作实时值展示 */

      /* ---- 基线 ---- */
      if (S.phase === 'baseline') {
        S.baselineElapsed = Math.min(cfg.baselineSec, S.baselineElapsed + dt);
        if (S.baselineElapsed >= cfg.baselineSec) {
          S.phase = 'monitor';
          S.baseSnap = { hrBpm: r1(S.hr), rrBpm: r1(S.rr), rmssdMs: Math.round(S.rmssd) };
        }
      }

      /* ---- 不利趋势累计（需多项同时偏离，且数据可用） ---- */
      var base = S.baseSnap || { hrBpm: 66, rrBpm: 14.5, rmssdMs: 42 };
      var adverse = 0;
      if (S.hr > base.hrBpm + 5) adverse++;
      if (S.rr > base.rrBpm + 1.8) adverse++;
      if (S.rmssd < base.rmssdMs * 0.74) adverse++;

      if (available && adverse >= 2 && (S.phase === 'monitor' || S.phase === 'baseline')) {
        S.adverseSec += dt;
      } else {
        S.adverseSec = Math.max(0, S.adverseSec - dt * 1.6);
      }

      /* ---- 播放推进 ---- */
      if (S.phase === 'playing') {
        S.playElapsed += dt;
        if (!available) {
          S.phase = 'review'; S.stopReason = 'data_lost'; S.reviewElapsed = 0;
        } else if (S.playElapsed >= cfg.playSec) {
          S.playElapsed = cfg.playSec;
          S.phase = 'review'; S.stopReason = 'completed'; S.reviewElapsed = 0;
        }
      } else if (S.phase === 'paused') {
        if (!available) {
          S.phase = 'review'; S.stopReason = 'data_lost'; S.reviewElapsed = 0;
        }
      } else if (S.phase === 'review') {
        S.reviewElapsed += dt;
      }

      return build(available, adverse);
    }

    function build(available, adverse) {
      if (available === undefined) {
        var dev0 = S.deviceStatus;
        available = dev0 === 'connected' && S.quality >= 55 && S.motion < 0.55;
      }

      var quality = Math.round(S.quality);
      var level = quality >= 75 ? 'good' : (quality >= 55 ? 'fair' : 'poor');

      var missing = [];
      if (!available) { missing.push('hrBpm'); missing.push('rrBpm'); missing.push('rmssdMs'); }

      var sources = {
        hrBpm: available ? 'radar' : null,
        rrBpm: available ? 'radar' : null,
        rmssdMs: 'simulated',          /* 毫米波拿不到逐拍精度，恒为模拟 */
        motionLevel: 'radar',
        signalQuality: 'derived'
      };

      var state = 'steady';
      if (!available) state = 'data_unavailable';
      else if (S.phase === 'playing' || S.phase === 'paused') state = 'intervention_running';
      else if (S.phase === 'review' || S.phase === 'result') state = 'post_session';
      else if (S.adverseSec >= cfg.suggestAfterSec && S.vt > S.snoozeUntil) state = 'relaxation_suggested';

      if (S.phase === 'welcome') state = 'idle';

      var metrics = {
        motionLevel: r2(S.motion),
        distanceM: r2(S.distance)
      };
      if (available) {
        metrics.hrBpm = r1(S.hr);
        metrics.rrBpm = r1(S.rr);
        metrics.rmssdMs = Math.round(S.rmssd);
        /* 呼吸相位：前端用它绘制实时波形。真实系统里这里应是雷达解算出的
           呼吸位移序列（radar → 相位解缠 → 带通），不是单个相位值。 */
        metrics.respPhase = S.respPhase % (Math.PI * 2);
      }

      var dataAge = dev_connected() ? Math.round(160 + rand() * 90)
        : Math.max(0, Math.round((S.vt - S.lastGoodAt) * 1000));

      function dev_connected() { return S.deviceStatus === 'connected'; }

      return {
        schemaVersion: '0.1.0',
        sessionId: cfg.sessionId,
        seq: S.seq,
        timestamp: BASE_TS + Math.round(S.vt * 1000),
        state: state,
        phase: S.phase,
        deviceStatus: S.deviceStatus,
        dataQuality: quality,
        qualityLevel: level,
        dataAgeMs: dataAge,
        missingFields: missing,
        sources: sources,
        metrics: metrics,
        baseline: {
          progress: Math.min(1, S.baselineElapsed / cfg.baselineSec),
          complete: S.baselineElapsed >= cfg.baselineSec,
          remainingSec: Math.max(0, Math.round(cfg.baselineSec - S.baselineElapsed)),
          snapshot: S.baseSnap
        },
        suggestion: {
          elapsedSec: Math.round(S.adverseSec),
          thresholdSec: cfg.suggestAfterSec,
          adverseCount: adverse || 0
        },
        session: {
          phase: S.phase,
          elapsedSec: Math.round(S.vt),
          tExact: Math.round(S.vt * 100) / 100,
          playElapsed: Math.round(S.playElapsed),
          playSec: cfg.playSec,
          reviewSec: cfg.reviewSec,
          reviewElapsed: Math.round(S.reviewElapsed),
          stopReason: S.stopReason,
          playCount: S.playCount
        }
      };
    }

    return {
      step: step,
      command: command,
      reset: reset,
      setScenario: setScenario,
      getScenario: function () { return scenario; },
      peek: function () { return build(); }
    };
  }

  global.SBMock = { createEngine: createEngine, SCENARIOS: SCENARIOS };
})(window);
