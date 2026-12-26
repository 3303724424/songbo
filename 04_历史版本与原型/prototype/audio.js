/* ============================================================
   audio.js — Player 接口 + WebAudio 合成颂钵声
   ------------------------------------------------------------
   为什么不用 <audio src="xxx.mp3">：
     1) 不想把二进制音频塞进原型，改一个参数就要重新导出
     2) 验收要求「停止后 1 秒内静音」，WebAudio 的 gain 斜坡是采样级精确
     3) 淡入淡出、音量上限都能用 GainNode 精确控制
   换成真实的 D 组声景文件时，只要实现同一个 Player 接口即可，UI 一行不改。
   ============================================================ */
(function (global) {
  'use strict';

  var IFACE = ['play', 'pause', 'resume', 'stop', 'setVolume', 'isPlaying'];

  function createBowlPlayer() {
    var ctx = null, master = null, oscs = [], playing = false, paused = false;
    var volume = 0.6, MAX = 0.85;

    function ensureCtx() {
      var AC = global.AudioContext || global.webkitAudioContext;
      if (!AC) return false;
      if (!ctx) ctx = new AC();
      if (ctx.state === 'suspended') ctx.resume();
      return true;
    }

    function ramp(target, sec) {
      if (!ctx || !master) return;
      var now = ctx.currentTime;
      try {
        master.gain.cancelScheduledValues(now);
        master.gain.setValueAtTime(Math.max(master.gain.value, 0.0001), now);
        master.gain.exponentialRampToValueAtTime(Math.max(target, 0.0001), now + sec);
      } catch (e) { /* ignore */ }
    }

    function killOscs(delayMs) {
      var list = oscs.slice();
      oscs = [];
      global.setTimeout(function () {
        for (var i = 0; i < list.length; i++) {
          try { list[i].stop(); } catch (e) { /* already stopped */ }
        }
      }, delayMs || 0);
    }

    function play(opt) {
      if (!ensureCtx()) return false;
      var fadeIn = (opt && opt.fadeIn !== undefined) ? opt.fadeIn : 2.2;

      if (playing) stop(0.08);

      master = ctx.createGain();
      master.gain.value = 0.0001;
      master.connect(ctx.destination);

      /* 中性基频与不谐和分音：钵体的典型特征，不对应任何「疗效频率」 */
      var base = 207;
      var ratios = [1, 2.71, 5.18, 8.42];
      var gains = [0.46, 0.24, 0.13, 0.06];

      for (var i = 0; i < ratios.length; i++) {
        var o = ctx.createOscillator();
        o.type = 'sine';
        var detune = (i % 2 === 0) ? 1.0012 : 0.9988;
        o.frequency.value = base * ratios[i] * detune;
        var g = ctx.createGain();
        g.gain.value = gains[i];
        o.connect(g);
        g.connect(master);
        try { o.start(); } catch (e) { /* ignore */ }
        oscs.push(o);
      }

      /* 极慢的呼吸式起伏，让声音不呆板 */
      var lfo = ctx.createOscillator();
      var lfoGain = ctx.createGain();
      lfo.frequency.value = 0.085;
      lfoGain.gain.value = 0.055;
      lfo.connect(lfoGain);
      lfoGain.connect(master.gain);
      try { lfo.start(); } catch (e) { /* ignore */ }
      oscs.push(lfo);

      ramp(volume, fadeIn);
      playing = true;
      paused = false;
      return true;
    }

    function pause() {
      if (!playing || paused) return;
      ramp(0.0001, 0.35);
      paused = true;
    }

    function resume() {
      if (!playing || !paused) return;
      ramp(volume, 0.5);
      paused = false;
    }

    /* fade 默认 0.12s —— 远低于「1 秒内静音」的验收线 */
    function stop(fade) {
      if (!ctx) return;
      var f = (fade === undefined) ? 0.12 : fade;
      ramp(0.0001, f);
      killOscs(f * 1000 + 60);
      playing = false;
      paused = false;
    }

    function setVolume(v) {
      volume = Math.max(0, Math.min(MAX, v));
      if (playing && !paused) ramp(volume, 0.12);
    }

    function isPlaying() { return playing && !paused; }

    return {
      play: play, pause: pause, resume: resume, stop: stop,
      setVolume: setVolume, isPlaying: isPlaying,
      getVolume: function () { return volume; },
      maxVolume: MAX,
      name: 'WebAudioBowl'
    };
  }

  /* 没有 AudioContext 时的兜底：接口一致，只是不出声，UI 不会因此崩 */
  function createSilentPlayer() {
    var playing = false, paused = false, volume = 0.6;
    return {
      play: function () { playing = true; paused = false; return false; },
      pause: function () { paused = true; },
      resume: function () { paused = false; },
      stop: function () { playing = false; paused = false; },
      setVolume: function (v) { volume = v; },
      isPlaying: function () { return playing && !paused; },
      getVolume: function () { return volume; },
      maxVolume: 0.85,
      name: 'Silent'
    };
  }

  global.SBPlayer = {
    create: function () {
      var AC = global.AudioContext || global.webkitAudioContext;
      return AC ? createBowlPlayer() : createSilentPlayer();
    },
    iface: IFACE
  };
})(window);
