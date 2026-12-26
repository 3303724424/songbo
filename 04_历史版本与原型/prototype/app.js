/* ============================================================
   app.js — 交互原型（Vue 3，零构建，本地 vue.global.prod.js）
   ------------------------------------------------------------
   刻意不引入：Vue Router（6 个状态是状态机不是路由）、Pinia（一个 reactive 够用）、
   任何 UI 库（要的是极简，不是组件堆叠）。
   ============================================================ */
(function () {
  'use strict';

  var createApp = Vue.createApp;
  var reactive = Vue.reactive;
  var computed = Vue.computed;
  var onMounted = Vue.onMounted;
  var onUnmounted = Vue.onUnmounted;

  /* ---------------- 工具 ---------------- */
  function mmss(sec) {
    var s = Math.max(0, Math.round(sec || 0));
    var m = Math.floor(s / 60);
    var r = s % 60;
    return (m < 10 ? '0' : '') + m + ':' + (r < 10 ? '0' : '') + r;
  }
  function pct(v) { return Math.round((v || 0) * 100); }

  var SRC_LABEL = { radar: '雷达', simulated: '模拟', derived: '推算' };

  /* ---------------- 全局状态 ---------------- */
  var params = new URLSearchParams(location.search);

  var store = reactive({
    phase: 'welcome',
    frame: null,
    trend: [],
    wave: [],
    scenario: 'calm',
    speed: 1,
    consent: false,
    audio: 'idle',
    volume: 0.6,
    prompt: false,
    promptCount: 0,
    events: [],
    showDev: false,
    mockBadge: params.get('mock') !== '0',
    review: { tension: 3, comfort: 3, willing: '', discomfort: [], notes: '' },
    submitted: false
  });

  if (params.get('dev') === '1') store.showDev = true;

  var engine = SBMock.createEngine({ scenario: 'calm', baselineSec: 90, suggestAfterSec: 40, playSec: 180, reviewSec: 90 });
  var player = SBPlayer.create();
  var prevPhase = 'welcome';
  var lastTrendT = -999;
  var prevDev = 'connected';
  var timer = null;

  function log(kind, text) {
    var d = new Date();
    var t = ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2) + ':' + ('0' + d.getSeconds()).slice(-2);
    store.events.unshift({ t: t, kind: kind, text: text });
    if (store.events.length > 40) store.events.pop();
  }

  function sideEffects(f) {
    /* 提示弹出 */
    if (f.state === 'relaxation_suggested' && f.phase === 'monitor' && !store.prompt) {
      store.prompt = true;
      store.promptCount++;
      log('suggest', '触发提示：多项趋势偏离基线 ' + f.suggestion.elapsedSec + 's');
    }

    /* 阶段迁移 */
    if (f.phase !== prevPhase) {
      if (f.phase === 'review') {
        if (store.audio === 'playing' || store.audio === 'paused') {
          player.stop();
          store.audio = 'stopped';
        }
        log('session', '进入复测，停止原因：' + (f.session.stopReason || '-'));
      }
      if (f.phase === 'monitor') log('session', '基线完成，开始监测');
      prevPhase = f.phase;
    }

    /* 设备掉线：1 秒内必须静音，不等后端确认 */
    if (f.deviceStatus !== 'connected' && prevDev === 'connected') {
      log('device', '雷达断开，立即静音并冻结数值');
      if (store.audio === 'playing' || store.audio === 'paused') {
        player.stop(0.08);
        store.audio = 'stopped';
      }
    }
    if (f.deviceStatus === 'connected' && prevDev !== 'connected') {
      log('device', '雷达恢复连接');
    }
    prevDev = f.deviceStatus;
  }

  function advance(dt) {
    var f = engine.step(dt);
    store.frame = f;
    store.phase = f.phase;
    if (f.metrics && f.metrics.hrBpm != null && (f.session.elapsedSec - lastTrendT) >= 1) {
      store.trend.push({ t: f.session.elapsedSec, hr: f.metrics.hrBpm, rr: f.metrics.rrBpm });
      lastTrendT = f.session.elapsedSec;
      if (store.trend.length > 400) store.trend.shift();
    }
    if (f.metrics && f.metrics.respPhase != null) {
      var ph = f.metrics.respPhase;
      /* 非对称形状：吸气略快、呼气略慢，避免看起来像纯正弦测试信号 */
      var v = (Math.sin(ph) + 0.18 * Math.sin(2 * ph + 0.6)) / 1.18;
      store.wave.push({ t: f.session.tExact, v: v });
      if (store.wave.length > 400) store.wave.shift();
    }
    return f;
  }

  function tick() {
    var f = advance(0.25 * store.speed);
    sideEffects(f);
  }

  /* 仅供评审直接跳转某一步：?jump=baseline|prompt|play|review|result|band */
  function fastForward(sec) {
    var t = 0;
    while (t < sec - 0.001) { advance(0.25); t += 0.25; }
  }

  function applyJump(name) {
    if (!name) return;
    if (name === 'baseline') {
      engine.command({ type: 'start' }); fastForward(24);
    } else if (name === 'monitor') {
      engine.command({ type: 'start' }); fastForward(95);
    } else if (name === 'prompt' || name === 'play' || name === 'review' || name === 'result' || name === 'result_ok') {
      engine.setScenario('stress'); store.scenario = 'stress';
      engine.command({ type: 'start' });
      fastForward(180);
      if (name === 'prompt') { /* 停在提示态 */ }
      else {
        engine.command({ type: 'accept_play' }); fastForward(40);
        if (name === 'play') { /* 停在播放中 */ }
        else if (name === 'result_ok') {
          fastForward(150); fastForward(85);                  /* 听完整 3 分钟 + 复测 */
          engine.command({ type: 'finish_review' }); fastForward(4);
        } else {
          engine.command({ type: 'stop' }); fastForward(14);
          if (name === 'review') { /* 停在复测 */ }
          else { engine.command({ type: 'finish_review' }); fastForward(4); }
        }
      }
    } else if (name === 'drifting') {
      engine.setScenario('stress'); store.scenario = 'stress';
      fastForward(150);
    } else if (name === 'band') {
      engine.setScenario('motion'); store.scenario = 'motion';
      engine.command({ type: 'start' }); fastForward(7);
    }
    sideEffects(store.frame || engine.peek());
  }

  /* ---------------- 行为 ---------------- */
  function startSession() {
    if (!store.consent) return;
    engine.command({ type: 'start' });
    log('session', '会话开始，进入基线采集');
  }
  function acceptPlay() {
    store.prompt = false;
    var ok = player.play({ fadeIn: 2.4 });
    player.setVolume(store.volume);
    store.audio = ok ? 'playing' : 'playing';
    engine.command({ type: 'accept_play' });
    log('play', '用户确认播放：「短时安定」3 分钟');
  }
  function declinePlay() {
    store.prompt = false;
    engine.command({ type: 'decline' });
    log('play', '用户选择稍后，75 秒内不再提示');
  }
  function togglePause() {
    if (store.phase === 'playing') {
      player.pause(); store.audio = 'paused'; engine.command({ type: 'pause' });
      log('play', '暂停');
    } else if (store.phase === 'paused') {
      player.resume(); store.audio = 'playing'; engine.command({ type: 'resume' });
      log('play', '继续');
    }
  }
  function stopPlay() {
    player.stop(0.12);
    store.audio = 'stopped';
    engine.command({ type: 'stop' });
    log('play', '用户主动停止，音频 120ms 内静音');
  }
  function submitReview() {
    store.submitted = true;
    engine.command({ type: 'finish_review' });
    log('review', '自评已提交');
  }
  function restart() {
    player.stop(0.05);
    engine.reset();
    store.trend = [];
    store.wave = [];
    store.events = [];
    store.prompt = false;
    store.audio = 'idle';
    store.submitted = false;
    store.review = { tension: 3, comfort: 3, willing: '', discomfort: [], notes: '' };
    prevPhase = 'welcome';
    prevDev = 'connected';
    log('session', '已重置');
  }
  function setScenario(name) {
    engine.setScenario(name);
    store.scenario = name;
    store.trend = [];
    store.wave = [];
    store.prompt = false;
    store.audio = 'idle';
    store.submitted = false;
    player.stop(0.05);
    prevPhase = 'baseline';
    log('demo', '切换场景：' + (SBMock.SCENARIOS[name] ? SBMock.SCENARIOS[name].label : name));
  }
  function setSpeed(x) { store.speed = x; }

  /* 六屏跳转：先复位再构造到目标屏，避免不同屏之间状态互相污染 */
  function goScreen(name) {
    player.stop(0.05);
    engine.reset();
    store.trend = [];
    store.wave = [];
    store.events = [];
    store.prompt = false;
    store.submitted = false;
    store.audio = 'idle';
    store.review = { tension: 3, comfort: 3, willing: '', discomfort: [], notes: '' };
    prevPhase = 'welcome';
    prevDev = 'connected';
    lastTrendT = -999;
    if (name !== 'welcome') applyJump(name);
    advance(0);
    log('demo', '跳转到：' + name);
  }

  /* ---------------- 小组件 ---------------- */
  var SourceTag = {
    props: ['source'],
    computed: {
      cls: function () { return this.source === 'simulated' ? 'sim' : (this.source === 'derived' ? 'derived' : ''); },
      text: function () { return SRC_LABEL[this.source] || ''; }
    },
    template: '<span v-if="source" class="src" :class="cls"><i></i>{{ text }}</span>'
  };

  var Ring = {
    props: ['progress', 'size'],
    computed: {
      r: function () { return this.size === 'sm' ? 30 : 52; },
      c: function () { return 2 * Math.PI * this.r; },
      off: function () { return this.c * (1 - Math.min(1, Math.max(0, this.progress || 0))); },
      box: function () { return this.size === 'sm' ? 78 : 132; },
      cx: function () { return this.box / 2; }
    },
    template:
      '<svg :width="box" :height="box" :viewBox="\'0 0 \' + box + \' \' + box">' +
      '<circle :cx="cx" :cy="cx" :r="r" fill="none" stroke="var(--line)" stroke-width="3"/>' +
      '<circle :cx="cx" :cy="cx" :r="r" fill="none" stroke="var(--sage)" stroke-width="3" stroke-linecap="round" ' +
      ':stroke-dasharray="c" :stroke-dashoffset="off" :transform="\'rotate(-90 \' + cx + \' \' + cx + \')\'" ' +
      'style="transition:stroke-dashoffset .3s linear"/>' +
      '</svg>'
  };


  /* 三次贝塞尔平滑：把折线变成连续曲线。tension 越小越贴近原始点。 */
  function smoothPath(pts, tension) {
    if (!pts.length) return '';
    if (pts.length === 1) return 'M' + pts[0].x.toFixed(1) + ',' + pts[0].y.toFixed(1);
    var t = (tension == null) ? 0.2 : tension;
    var d = 'M' + pts[0].x.toFixed(1) + ',' + pts[0].y.toFixed(1);
    for (var i = 0; i < pts.length - 1; i++) {
      var p0 = pts[i - 1] || pts[i];
      var p1 = pts[i];
      var p2 = pts[i + 1];
      var p3 = pts[i + 2] || p2;
      var c1x = p1.x + (p2.x - p0.x) * t;
      var c1y = p1.y + (p2.y - p0.y) * t;
      var c2x = p2.x - (p3.x - p1.x) * t;
      var c2y = p2.y - (p3.y - p1.y) * t;
      d += ' C' + c1x.toFixed(1) + ',' + c1y.toFixed(1) + ' ' +
        c2x.toFixed(1) + ',' + c2y.toFixed(1) + ' ' + p2.x.toFixed(1) + ',' + p2.y.toFixed(1);
    }
    return d;
  }

  /* 趋势优先的心率呈现：浅色带 = 基线 ± 容差，线离开带子本身就是信号。
     绝对数值退到次要位置，避免看成像监护仪那样的仪表读数。 */
  var TrendChart = {
    props: ['series', 'base', 'nowT', 'windowSec', 'tol', 'h', 'label', 'ticks', 'bandLabel'],
    computed: {
      win: function () { return this.windowSec || 90; },
      tolV: function () { return this.tol == null ? 5 : this.tol; },
      box: function () { return this.h || 96; },
      calc: function () {
        var s = this.series || [];
        var now = (this.nowT != null) ? this.nowT : (s.length ? s[s.length - 1].t : 0);
        var t0 = now - this.win;
        var vis = s.filter(function (p) { return p.t >= t0; });
        var base = this.base;
        var H = this.box, TOP = 8, BOT = H - 8;
        var vals = vis.map(function (p) { return p.hr; });
        var min = vals.length ? Math.min.apply(null, vals) : (base || 64) - 8;
        var max = vals.length ? Math.max.apply(null, vals) : (base || 64) + 8;
        if (base != null) { min = Math.min(min, base - this.tolV); max = Math.max(max, base + this.tolV); }
        /* 纵轴至少 16 bpm 跨度：否则测量噪声会被放大成主要视觉元素 */
        var MINSPAN = 16;
        if (max - min < MINSPAN) {
          var mid = (min + max) / 2;
          min = mid - MINSPAN / 2;
          max = mid + MINSPAN / 2;
        }
        var y = function (v) { return BOT - ((v - min) / (max - min)) * (BOT - TOP); };
        /* 五点移动平均，仅用于绘制；判定逻辑仍走原始值 */
        var sm = vis.map(function (p, i) {
          var a = vis[i - 2] || p, b = vis[i - 1] || p;
          var c = vis[i + 1] || p, d = vis[i + 2] || p;
          return { t: p.t, hr: (a.hr + b.hr + p.hr + c.hr + d.hr) / 5 };
        });
        var win = this.win;
        var pts = sm.map(function (p) {
          return { x: ((p.t - t0) / win) * 300, y: y(p.hr) };
        });

        var band = null, bandMid = null;
        if (base != null) {
          var y1 = y(base + this.tolV), y2 = y(base - this.tolV);
          band = { y: Math.min(y1, y2), h: Math.max(2, Math.abs(y2 - y1)) };
          bandMid = ((band.y + 2) / H) * 100;
        }
        var dot = null, delta = null, stale = false;
        if (sm.length) {
          var last = sm[sm.length - 1];
          dot = { x: ((last.t - t0) / win) * 100, y: (y(last.hr) / H) * 100 };
          if (base != null) delta = last.hr - base;
          stale = (now - last.t) > 3;
        }
        return {
          d: smoothPath(pts, 0.18), band: band, bandMid: bandMid,
          dot: dot, delta: delta, stale: stale, count: vis.length
        };
      },
      ticksText: function () {
        var w = this.win;
        return [w + ' 秒前', Math.round(w * 2 / 3) + ' 秒前', Math.round(w / 3) + ' 秒前', '现在'];
      },
      deltaText: function () {
        var d = this.calc.delta;
        if (d == null) return '';
        return '较基线 ' + (d >= 0 ? '+' : '−') + Math.abs(d).toFixed(1) + ' bpm';
      },
      deltaCls: function () {
        var d = this.calc.delta;
        if (d == null) return '';
        if (d > this.tolV) return 'up';
        if (d < -this.tolV) return 'down';
        return 'flat';
      }
    },
    template:
      '<div class="trend">' +
      '<div class="trend-head" v-if="label">' +
      '<span class="trend-label">{{ label }}</span>' +
      '<span class="trend-delta" :class="deltaCls">{{ deltaText }}</span>' +
      '</div>' +
      '<div class="trend-body" :style="{height: box + \'px\'}">' +
      '<svg :viewBox="\'0 0 300 \' + box" preserveAspectRatio="none">' +
      '<rect v-if="calc.band" class="trend-band" x="0" :y="calc.band.y" width="300" :height="calc.band.h"/>' +
      '<path v-if="calc.d" class="trend-line" :d="calc.d" :opacity="calc.stale ? 0.45 : 1" vector-effect="non-scaling-stroke"/>' +
      '<line v-if="calc.stale && calc.dot" class="trend-gap" :x1="calc.dot.x * 3" y1="4" :x2="calc.dot.x * 3" :y2="box - 4"/>' +
      '</svg>' +
      '<span v-if="bandLabel && calc.band" class="trend-bandlab" :style="{top: calc.bandMid + \'%\'}">基线 ±{{ tolV }} bpm</span>' +
      '<div v-if="calc.dot" class="trend-dot" :class="{stale: calc.stale}" ' +
      ':style="{left: calc.dot.x + \'%\', top: calc.dot.y + \'%\'}"></div>' +
      '<div v-if="calc.count < 2" class="trend-empty">数据不足，暂无可绘制的趋势</div>' +
      '</div>' +
      '<div class="trend-axis" v-if="ticks">' +
      '<span v-for="(t, i) in ticksText" :key="i">{{ t }}</span>' +
      '</div>' +
      '</div>'
  };

  var DeviceCard = {
    props: ['f'],
    computed: {
      dev: function () {
        var m = { connected: ['已连接', ''], reconnecting: ['重连中', 'warn'], disconnected: ['已断开', 'bad'] };
        return m[this.f.deviceStatus] || ['未知', 'bad'];
      },
      q: function () {
        var lv = this.f.qualityLevel;
        return lv === 'good' ? ['良好', ''] : (lv === 'fair' ? ['一般', 'warn'] : ['差', 'bad']);
      },
      since: function () { return (this.f.dataAgeMs / 1000).toFixed(1) + 's'; }
    },
    template:
      '<div class="card tight">' +
      '<p class="card-title">设备与信号</p>' +
      '<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px 16px">' +
      '<div><div class="small muted">雷达</div><div :class="\'chip \' + dev[1]" style="margin-top:4px"><span class="dot"></span>{{ dev[0] }}</div></div>' +
      '<div><div class="small muted">信号质量</div><div :class="\'chip \' + q[1]" style="margin-top:4px"><span class="dot"></span>{{ q[0] }} · {{ f.dataQuality }}</div></div>' +
      '<div><div class="small muted">数据延迟</div><div class="small" style="margin-top:6px">{{ since }}</div></div>' +
      '<div><div class="small muted">体动</div><div class="small" style="margin-top:6px">{{ f.metrics.motionLevel }}</div></div>' +
      '</div>' +
      '<div class="small muted" style="margin-top:14px;line-height:1.7">' +
      '体动 &gt; 0.55 或质量 &lt; 55 时进入「数据不足」，逐字段显示 —，不显示冻结值。' +
      '</div>' +
      '</div>'
  };

  /* 实时波形：滚动显示的呼吸位移曲线。
     只画我们真的有的信号——不伪造 ECG / 血氧 / 血压。 */
  var Wave = {
    props: ['series', 'nowT', 'windowSec', 'h'],
    computed: {
      box: function () { return this.h || 68; },
      calc: function () {
        var win = this.windowSec || 30;
        var H = this.box, TOP = 6, BOT = H - 6;
        var s = this.series || [];
        var now = (this.nowT != null) ? this.nowT : (s.length ? s[s.length - 1].t : 0);
        var t0 = now - win;
        var vis = s.filter(function (p) { return p.t >= t0; });
        if (vis.length < 2) return { d: '', count: vis.length };
        var pts = [];
        for (var i = 0; i < vis.length; i++) {
          pts.push({
            x: ((vis[i].t - t0) / win) * 300,
            y: BOT - ((vis[i].v + 1) / 2) * (BOT - TOP)
          });
        }
        return { d: smoothPath(pts, 0.16), count: vis.length };
      },
      gridV: function () { return [50, 100, 150, 200, 250]; },
      gridH: function () { var H = this.box; return [H * 0.25, H * 0.5, H * 0.75]; }
    },
    template:
      '<div class="wave-body" :style="{height: box + \'px\'}">' +
      '<svg :viewBox="\'0 0 300 \' + box" preserveAspectRatio="none">' +
      '<line v-for="(x, i) in gridV" :key="\'v\' + i" class="wave-grid" :x1="x" y1="0" :x2="x" :y2="box"/>' +
      '<line v-for="(y, i) in gridH" :key="\'h\' + i" class="wave-grid" x1="0" :y1="y" x2="300" :y2="y"/>' +
      '<path v-if="calc.d" class="wave-line" :d="calc.d" vector-effect="non-scaling-stroke"/>' +
      '</svg>' +
      '<div v-if="calc.count < 2" class="trend-empty">等待信号…</div>' +
      '</div>'
  };

  /* ---------------- 页面 ---------------- */
  var ScreenWelcome = {
    setup: function () { return { store: store, start: startSession }; },
    components: { Ring: Ring },
    template:
      '<section>' +
      '<h1 class="display">颂钵声景 · 放松辅助</h1>' +
      '<p class="lede">系统通过毫米波雷达观察呼吸与心率的变化趋势，在你相较自身基线出现持续不利变化时，询问是否播放一段颂钵声景。它不判断任何疾病，也不提供诊断结论。</p>' +
      '<div class="grid-2 mt-32">' +
      '<div class="card"><p class="card-title">当前数据来源</p>' +
      '<div class="row-between"><div><div style="font-size:17px;font-weight:500">雷达 + 模拟混合</div>' +
      '<div class="small muted">心率、呼吸来自雷达；心率变异由模拟补全</div></div>' +
      '<span class="chip"><span class="dot"></span>雷达就绪</span></div>' +
      '<div class="small muted" style="margin-top:16px;padding-top:14px;border-top:1px solid var(--line);line-height:1.75">' +
      '切到纯雷达模式后，心率变异会显示为 —，系统不会用模拟值顶替。每个数字旁的来源标记始终可见。</div></div>' +
      '<div class="card"><p class="card-title">本次会话</p>' +
      '<ol class="small" style="margin:0;padding-left:18px;color:var(--ink-2);line-height:2">' +
      '<li>采集基线，只与你自己比较</li>' +
      '<li>出现持续不利趋势时询问是否播放</li>' +
      '<li>播放 3 分钟声景，可随时停止</li>' +
      '<li>复测并记录主观感受</li></ol></div>' +
      '</div>' +
      '<label class="check mt-24" style="margin-top:26px">' +
      '<input type="checkbox" v-model="store.consent">' +
      '<span>我理解本系统用于放松辅助，不提供医疗诊断或疗效承诺；同意在本次会话中采集生理与操作数据。</span>' +
      '</label>' +
      '<div class="mt-24"><button class="btn primary lg" :disabled="!store.consent" @click="start">开始会话</button></div>' +
      '</section>'
  };

  var ScreenBaseline = {
    props: ['f'],
    setup: function () { return { store: store }; },
    components: { Ring: Ring, SourceTag: SourceTag, TrendChart: TrendChart, Wave: Wave, DeviceCard: DeviceCard },
    computed: {
      done: function () { return this.f.baseline.complete; },
      base: function () { return this.f.baseline.snapshot ? this.f.baseline.snapshot.hrBpm : null; },
      title: function () { return this.done ? '正在监测' : '正在建立你的基线'; },
      desc: function () {
        return this.done
          ? '基线已完成。系统只在多项趋势同时偏离你自身基线时才会打扰你。'
          : '请保持自然坐姿，正常呼吸。这段时间只用于了解你此刻的状态，不会触发任何提示。';
      }
    },
    template:
      '<section>' +
      '<div class="row-between"><div><h2 class="section-title">{{ title }}</h2>' +
      '<p class="lede">{{ desc }}</p></div>' +
      '<span class="chip"><span class="dot"></span>{{ done ? "监测中" : f.baseline.remainingSec + " 秒" }}</span></div>' +
      '<div class="grid-side mt-24">' +
      '<div class="card ring-wrap">' +
      '<ring :progress="f.baseline.progress"/>' +
      '<div class="ring-num">{{ Math.round(f.baseline.progress*100) }}<span style="font-size:15px;color:var(--ink-3)">%</span></div>' +
      '<div class="ring-label">{{ done ? "基线已建立" : "基线采集" }}</div>' +
      '</div>' +
      '<div class="stack">' +
      '<div class="card">' +
      '<div class="wave-head"><span class="trend-label">呼吸波形 · 实时</span>' +
      '<span class="wave-val"><template v-if="f.metrics.rrBpm != null">{{ f.metrics.rrBpm }}' +
      '<span class="u"> /分</span></template><span v-else class="dash">—</span>' +
      '<source-tag :source="f.sources.rrBpm"/></span></div>' +
      '<wave :series="store.wave" :now-t="f.session.tExact" :window-sec="30" :h="64"/>' +
      '<div class="rule"></div>' +
      '<trend-chart :series="store.trend" :now-t="f.session.elapsedSec" :window-sec="90" :base="base" :tol="5" ' +
      'label="心率趋势" :ticks="true" :band-label="true"/>' +
      '<div class="metric-row">' +
      '<div><div class="small muted">心率</div>' +
      '<div class="metric" v-if="f.metrics.hrBpm != null"><span class="v sm">{{ f.metrics.hrBpm }}</span><span class="u">bpm</span>' +
      '<source-tag :source="f.sources.hrBpm"/></div>' +
      '<div v-else><span class="dash">—</span></div></div>' +
      '<div><div class="small muted">心率变异</div>' +
      '<div class="metric" v-if="f.metrics.rmssdMs != null"><span class="v sm">{{ f.metrics.rmssdMs }}</span><span class="u">ms</span>' +
      '<source-tag :source="f.sources.rmssdMs"/></div>' +
      '<div v-else><span class="dash">—</span></div></div>' +
      '</div>' +
      '<div v-if="f.state === \'data_unavailable\'" class="small" style="color:var(--amber);margin-top:12px">' +
      '数据中断，曲线停在最后一个有效点，右侧不再延伸</div>' +
      '</div>' +
      '<device-card :f="f"/>' +
      '</div></div>' +
      '</section>'
  };

  var ScreenPlaying = {
    props: ['f'],
    setup: function () {
      return {
        store: store,
        mmss: mmss,
        togglePause: togglePause,
        stop: stopPlay,
        onVol: function (e) {
          store.volume = parseFloat(e.target.value);
          player.setVolume(store.volume);
        }
      };
    },
    computed: {
      remain: function () { return Math.max(0, this.f.session.playSec - this.f.session.playElapsed); },
      prog: function () { return Math.min(1, this.f.session.playElapsed / this.f.session.playSec); },
      paused: function () { return this.f.phase === 'paused'; },
      volPct: function () { return Math.round((store.volume / player.maxVolume) * 100); }
    },
    template:
      '<section>' +
      '<div class="play-stage">' +
      '<div class="breathe"><div class="breathe-inner"></div></div>' +
      '<div style="font-size:13px;color:var(--ink-3);letter-spacing:.14em;margin-bottom:14px">短时安定 · 3 分钟</div>' +
      '<div class="countdown">{{ mmss(remain) }}</div>' +
      '<div class="countdown-label">{{ paused ? "已暂停" : "剩余时间" }}</div>' +
      '<div class="progress-track"><div class="progress-fill" :style="{width: (prog*100) + \'%\'}"></div></div>' +
      '<div class="play-controls">' +
      '<button class="btn" @click="togglePause">{{ paused ? "继续" : "暂停" }}</button>' +
      '</div>' +
      '<div class="vol"><span>音量</span>' +
      '<input type="range" min="0" max="0.85" step="0.01" :value="store.volume" @input="onVol">' +
      '<span style="font-variant-numeric:tabular-nums">{{ volPct }}%</span></div>' +
      '<div class="small muted" style="margin-top:10px">音量上限 85%，淡入 2.4 秒，停止响应 &lt; 120 ms</div>' +
      '</div>' +
      '<div class="stop-dock"><button class="btn danger lg" @click="stop">停止播放</button></div>' +
      '</section>'
  };

  var ScreenReview = {
    props: ['f'],
    setup: function () {
      return {
        store: store,
        mmss: mmss,
        submit: submitReview,
        toggleDis: function (v) {
          var arr = store.review.discomfort;
          var i = arr.indexOf(v);
          if (i >= 0) arr.splice(i, 1); else arr.push(v);
        }
      };
    },
    components: { Ring: Ring, TrendChart: TrendChart },
    computed: {
      remain: function () { return Math.max(0, this.f.session.reviewSec - this.f.session.reviewElapsed); },
      prog: function () { return Math.min(1, this.f.session.reviewElapsed / this.f.session.reviewSec); },
      canSubmit: function () { return this.store.review.willing !== ''; },
      stopText: function () {
        var m = { user: '你主动停止了播放', completed: '播放已自然结束', data_lost: '数据中断，播放已自动停止' };
        return m[this.f.session.stopReason] || '播放已结束';
      }
    },
    template:
      '<section>' +
      '<div class="row-between"><div><h2 class="section-title">复测与自评</h2>' +
      '<p class="lede">{{ stopText }}。请保持同样的坐姿，我们用同样的方式再观察一段时间。</p></div>' +
      '<span class="chip"><span class="dot"></span>{{ remain }} 秒</span></div>' +
      '<div class="grid-side mt-24">' +
      '<div class="card ring-wrap">' +
      '<ring :progress="prog" size="sm"/>' +
      '<div class="small muted">复测 {{ Math.round(prog*100) }}%</div>' +
      '<div style="width:100%;margin-top:14px;padding-top:12px;border-top:1px solid var(--line)">' +
      '<trend-chart :series="store.trend" :now-t="f.session.elapsedSec" :window-sec="90" ' +
      ':base="f.baseline.snapshot ? f.baseline.snapshot.hrBpm : null" :tol="5" :h="64" label="心率趋势"/>' +
      '</div></div>' +
      '<div class="stack">' +
      '<div class="card"><p class="card-title">刚才这 3 分钟，你的感受是</p>' +
      '<div style="margin-bottom:18px"><div class="small" style="margin-bottom:8px;color:var(--ink-2)">紧张程度（1 很放松 · 5 很紧张）</div>' +
      '<div class="scale"><button v-for="n in 5" :key="n" :class="{on: store.review.tension === n}" @click="store.review.tension = n">{{ n }}</button></div></div>' +
      '<div style="margin-bottom:18px"><div class="small" style="margin-bottom:8px;color:var(--ink-2)">舒适程度（1 很不适 · 5 很舒适）</div>' +
      '<div class="scale"><button v-for="n in 5" :key="n" :class="{on: store.review.comfort === n}" @click="store.review.comfort = n">{{ n }}</button></div></div>' +
      '<div><div class="small" style="margin-bottom:8px;color:var(--ink-2)">再次使用的意愿</div>' +
      '<div class="scale"><button :class="{on: store.review.willing === \'yes\'}" @click="store.review.willing = \'yes\'">愿意</button>' +
      '<button :class="{on: store.review.willing === \'maybe\'}" @click="store.review.willing = \'maybe\'">看情况</button>' +
      '<button :class="{on: store.review.willing === \'no\'}" @click="store.review.willing = \'no\'">不愿意</button></div></div>' +
      '</div>' +
      '<div class="card"><p class="card-title">有没有不舒服</p>' +
      '<div class="scale" style="flex-wrap:wrap">' +
      '<button v-for="d in [\'无不适\',\'耳部不适\',\'头晕\',\'烦躁\',\'其他\']" :key="d" ' +
      ':class="{on: store.review.discomfort.indexOf(d) >= 0}" @click="toggleDis(d)">{{ d }}</button></div>' +
      '<textarea class="notes" style="margin-top:14px" placeholder="想补充的话（可留空）" v-model="store.review.notes"></textarea></div>' +
      '<div><button class="btn primary lg" :disabled="!canSubmit" @click="submit">提交并查看结果</button>' +
      '<span class="small muted" style="margin-left:12px">不选「再次使用意愿」无法提交，用于验证必填校验</span></div>' +
      '</div></div>' +
      '</section>'
  };

  var ScreenResult = {
    props: ['f'],
    setup: function () {
      return { store: store, restart: restart };
    },
    computed: {
      verdict: function () {
        var f = this.f;
        if (f.state === 'data_unavailable' || f.missingFields.length > 0) return '数据不足';
        var base = f.baseline.snapshot;
        if (!base) return '数据不足';
        var hrOk = f.metrics.hrBpm <= base.hrBpm - 2;
        var rmOk = f.metrics.rmssdMs >= base.rmssdMs * 1.1;
        return (hrOk && rmOk) ? '趋势更平稳' : '未观察到明显变化';
      },
      base: function () { return this.f.baseline.snapshot || {}; },
      cur: function () { return this.f.metrics || {}; }
    },
    template:
      '<section>' +
      '<div class="card" style="padding:34px 36px">' +
      '<div class="small muted" style="letter-spacing:.14em;margin-bottom:12px">本次会话结果</div>' +
      '<h1 class="verdict">{{ verdict }}</h1>' +
      '<p class="lede" style="margin-top:10px">以下是本次会话内自身前后对比，不构成任何医学结论。</p>' +
      '<div class="compare mt-24">' +
      '<div class="box"><div class="k">基线（播放前）</div>' +
      '<div class="metric"><span class="v sm">{{ base.hrBpm || "—" }}</span><span class="u">bpm</span></div>' +
      '<div class="small muted" style="margin-top:4px">呼吸 {{ base.rrBpm || "—" }} /分 · 心率变异 {{ base.rmssdMs || "—" }} ms</div></div>' +
      '<div class="box"><div class="k">复测（播放后）</div>' +
      '<div class="metric"><span class="v sm">{{ cur.hrBpm || "—" }}</span><span class="u">bpm</span></div>' +
      '<div class="small muted" style="margin-top:4px">呼吸 {{ cur.rrBpm || "—" }} /分 · 心率变异 {{ cur.rmssdMs || "—" }} ms</div></div>' +
      '</div>' +
      '<div style="margin-top:22px;padding-top:18px;border-top:1px solid var(--line)">' +
      '<div class="small muted" style="margin-bottom:10px">你的自评</div>' +
      '<div class="small" style="color:var(--ink-2);line-height:1.9">' +
      '紧张程度 {{ store.review.tension }} / 5 · 舒适程度 {{ store.review.comfort }} / 5 · 再次使用：' +
      '{{ store.review.willing === "yes" ? "愿意" : (store.review.willing === "maybe" ? "看情况" : "不愿意") }}' +
      '<span v-if="store.review.discomfort.length"> · 不适：{{ store.review.discomfort.join("、") }}</span>' +
      '</div>' +
      '<div class="small muted" style="margin-top:10px" v-if="store.review.notes">「{{ store.review.notes }}」</div>' +
      '</div>' +
      '<div class="mt-24" style="display:flex;gap:10px">' +
      '<button class="btn primary" @click="restart">再做一次</button>' +
      '<button class="btn ghost" @click="store.showDev = true">查看本次日志</button>' +
      '</div></div>' +
      '</section>'
  };

  /* ---------------- 浮层 ---------------- */
  var PromptModal = {
    props: ['f'],
    setup: function () { return { accept: acceptPlay, decline: declinePlay }; },
    template:
      '<div class="overlay">' +
      '<div class="modal">' +
      '<h2>检测到你相较自身基线可能需要短暂放松</h2>' +
      '<p>是否播放 3 分钟颂钵声景？播放过程中你可以随时停止。</p>' +
      '<p class="small muted" style="margin-top:14px">判定依据：心率、呼吸与心率变异中有两项以上相对基线持续偏离，已累计 {{ f.suggestion.elapsedSec }} 秒（触发阈值 {{ f.suggestion.thresholdSec }} 秒）。仅一项指标波动不会触发。</p>' +
      '<div class="row"><button class="btn ghost" @click="decline">暂不</button>' +
      '<button class="btn primary" @click="accept">播放 3 分钟</button></div>' +
      '</div></div>'
  };

  var DataBand = {
    props: ['f'],
    computed: {
      reason: function () {
        var f = this.f;
        if (f.deviceStatus === 'disconnected') return '雷达已断开';
        if (f.deviceStatus === 'reconnecting') return '雷达正在重连';
        if (f.metrics.motionLevel > 0.55) return '检测到体动';
        if (f.qualityLevel === 'poor') return '信号质量不足';
        return '数据暂不可用';
      },
      action: function () {
        var f = this.f;
        if (f.deviceStatus !== 'connected') return '请检查设备电源与位置，或稍候片刻。';
        if (f.metrics.motionLevel > 0.55) return '请坐正并保持静止约 10 秒。';
        return '请调整坐姿或距离，避开遮挡。';
      },
      mild: function () { return this.f.deviceStatus === 'connected'; }
    },
    template:
      '<div class="band" :class="mild ? \'warn\' : \'bad\'">' +
      '<strong>当前数据不足</strong>' +
      '<span>原因：{{ reason }}。{{ action }}</span>' +
      '<span class="act" style="margin-left:auto;white-space:nowrap">相关数值显示为 —</span>' +
      '</div>'
  };

  var MockBadge = {
    template: '<div class="mock-badge"><span class="pulse"></span>模拟数据 · 非真实测量</div>'
  };

  var DevPanel = {
    setup: function () {
      return {
        store: store,
        scenarios: SBMock.SCENARIOS,
        setScenario: setScenario,
        setSpeed: setSpeed,
        restart: restart,
        goScreen: goScreen,
        screens: [
          { k: 'welcome', t: '1 欢迎与授权' },
          { k: 'baseline', t: '2 基线与设备' },
          { k: 'prompt', t: '3 状态提示' },
          { k: 'play', t: '4 播放' },
          { k: 'review', t: '5 复测与自评' },
          { k: 'result_ok', t: '6 结果' }
        ],
        toggle: function () { store.showDev = !store.showDev; }
      };
    },
    computed: {
      f: function () { return store.frame; },
      seq: function () { return this.f ? this.f.seq : 0; },
      state: function () { return this.f ? this.f.state : '-'; }
    },
    template:
      '<div class="dev">' +
      '<div class="dev-panel" v-if="store.showDev">' +
      '<div class="group"><h4>六屏跳转</h4><div class="dev-grid">' +
      '<button v-for="s in screens" :key="s.k" @click="goScreen(s.k)">{{ s.t }}</button>' +
      '</div></div>' +
      '<div class="group"><h4>演示场景</h4><div class="dev-row">' +
      '<button v-for="(s, k) in scenarios" :key="k" :class="{on: store.scenario === k}" @click="setScenario(k)">{{ s.label }}</button>' +
      '</div></div>' +
      '<div class="group"><h4>时间倍速</h4><div class="dev-row">' +
      '<button v-for="x in [1, 4, 16]" :key="x" :class="{on: store.speed === x}" @click="setSpeed(x)">{{ x }}x</button>' +
      '<button @click="restart">重置</button>' +
      '</div></div>' +
      '<div class="group"><h4>当前帧</h4>' +
      '<div class="dev-stat">state <b>{{ state }}</b><br>seq <b>{{ seq }}</b> · speed <b>{{ store.speed }}x</b><br>' +
      'device <b>{{ f ? f.deviceStatus : "-" }}</b> · q <b>{{ f ? f.dataQuality : "-" }}</b></div></div>' +
      '<div class="group"><h4>事件流</h4>' +
      '<div class="dev-stat" style="max-height:110px;overflow:auto">' +
      '<div v-for="(e, i) in store.events.slice(0, 7)" :key="i">{{ e.t }} · {{ e.text }}</div>' +
      '<div v-if="!store.events.length" style="opacity:.5">暂无</div>' +
      '</div></div></div>' +
      '<button class="dev-toggle" @click="toggle">{{ store.showDev ? "收起演示控制" : "演示控制" }}</button>' +
      '</div>'
  };

  /* ---------------- 根组件 ---------------- */
  var App = {
    setup: function () {
      onMounted(function () {
        applyJump(params.get('jump'));
        tick();
        timer = setInterval(tick, 250);
      });
      onUnmounted(function () { if (timer) clearInterval(timer); });

      var modeText = computed(function () {
        var f = store.frame;
        if (!f) return '雷达 + 模拟';
        if (f.deviceStatus !== 'connected') return '数据不可用';
        if (f.qualityLevel === 'poor') return '雷达 · 信号不足';
        return f.qualityLevel === 'good' ? '雷达 + 模拟混合' : '雷达 · 信号一般';
      });
      var modeCls = computed(function () {
        var f = store.frame;
        if (!f) return '';
        if (f.deviceStatus !== 'connected') return 'bad';
        if (f.qualityLevel === 'poor') return 'bad';
        return f.qualityLevel === 'good' ? '' : 'warn';
      });

      return {
        store: store,
        modeText: modeText,
        modeCls: modeCls,
        hasBand: computed(function () {
          var f = store.frame;
          return !!(f && f.state === 'data_unavailable');
        })
      };
    },
    components: {
      ScreenWelcome: ScreenWelcome, ScreenBaseline: ScreenBaseline,
      ScreenPlaying: ScreenPlaying, ScreenReview: ScreenReview, ScreenResult: ScreenResult,
      PromptModal: PromptModal, DataBand: DataBand, MockBadge: MockBadge, DevPanel: DevPanel
    },
    template:
      '<div class="shell">' +
      '<header class="topbar">' +
      '<div class="brand"><span class="mark"></span>颂钵声景 · 放松辅助</div>' +
      '<div class="topbar-right">' +
      '<span class="chip" :class="modeCls"><span class="dot"></span>{{ modeText }}</span>' +
      '<span class="chip">会话 {{ store.frame ? store.frame.sessionId : "—" }}</span>' +
      '</div></header>' +
      '<transition name="fade"><data-band v-if="hasBand" :f="store.frame"/></transition>' +
      '<main style="padding:32px 0 28px;flex:1">' +
      '<transition name="fade" mode="out-in">' +
      '<screen-welcome v-if="store.phase === \'welcome\'" key="w"/>' +
      '<screen-baseline v-else-if="store.phase === \'baseline\' || store.phase === \'monitor\'" :f="store.frame" key="b"/>' +
      '<screen-playing v-else-if="store.phase === \'playing\' || store.phase === \'paused\'" :f="store.frame" key="p"/>' +
      '<screen-review v-else-if="store.phase === \'review\'" :f="store.frame" key="r"/>' +
      '<screen-result v-else-if="store.phase === \'result\'" :f="store.frame" key="d"/>' +
      '</transition></main>' +
      '<footer class="foot"><span>本系统用于放松辅助，不提供医疗诊断或疗效承诺。</span>' +
      '<span>原型 v0 · 数据全部由本地模拟器生成</span></footer>' +
      '<prompt-modal v-if="store.prompt" :f="store.frame"/>' +
      '<dev-panel/>' +
      '<mock-badge v-if="store.mockBadge"/>' +
      '</div>'
  };

  createApp(App).mount('#app');
})();
