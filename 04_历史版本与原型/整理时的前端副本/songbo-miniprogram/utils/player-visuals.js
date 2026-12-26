const wavEnvelope = require('./wav-envelope');
const previewEnvelope = require('./bowl-preview-envelope');

const PREVIEW = '/assets/singing-bowl-preview.wav';
const HEART_WINDOW_SECONDS = 60;
const RIPPLE_INTERVAL = .24;
const MAX_RIPPLE_LIFETIME = 1.15;
const PAUSE_FADE_MS = 350;

class PlayerVisuals {
  constructor(page) {
    this.page = page;
    this.tracks = new WeakMap();
    this.envelopes = new Map();
    this.canvasRequest = 0;
  }

  show() {
    const request = ++this.canvasRequest;
    wx.createSelectorQuery().in(this.page).select('#playerVisuals')
      .fields({ node: true, size: true }).exec(([result]) => {
        if (request !== this.canvasRequest || !result || !result.node || !result.width || !result.height) return;
        const canvas = result.node;
        const ratio = wx.getWindowInfo ? Math.min(2, wx.getWindowInfo().pixelRatio || 1) : 1;
        this.width = result.width;
        this.height = result.height;
        canvas.width = Math.round(this.width * ratio);
        canvas.height = Math.round(this.height * ratio);
        this.ctx = canvas.getContext('2d');
        this.ctx.scale(ratio, ratio);
        this.redraw();
      });
  }

  hide() {
    ++this.canvasRequest;
    clearInterval(this.timer);
    this.timer = null;
    this.ctx = null;
  }

  setHeart(samples, clock) {
    this.heartEnd = Number(clock);
    const first = this.heartEnd - HEART_WINDOW_SECONDS;
    this.heartSamples = Array.isArray(samples)
      ? samples.filter(point => point.at >= first && point.at <= this.heartEnd) : [];
    this.redraw();
  }

  watchBowl(audio, src) {
    let track = this.tracks.get(audio);
    if (!track && !src) return;
    if (!track) {
      track = { playing: false };
      this.tracks.set(audio, track);
      const start = () => { track.playing = Boolean(track.src); track.pausedAt = null; this.redraw(); };
      const stop = () => { track.playing = false; track.pausedAt = null; this.redraw(); };
      audio.onPlay(start);
      audio.onPause(() => {
        track.pausedAt = track.playing ? Date.now() : null;
        track.pausePosition = Number(audio.currentTime);
        track.playing = false;
        this.redraw();
      });
      audio.onStop(stop);
      audio.onError(stop);
      audio.onEnded(stop);
      audio.onWaiting(stop);
      audio.onTimeUpdate(() => { if (track.src && !this.page.data.paused && !track.playing) start(); });
    }
    track.src = src;
    track.playing = false;
    track.pausedAt = null;
    track.envelope = src === PREVIEW ? previewEnvelope : null;
    if (!src || track.envelope || !wx.getFileSystemManager) return;
    let pending = this.envelopes.get(src);
    if (!pending) {
      pending = new Promise(resolve => wx.getFileSystemManager().readFile({
        filePath: src,
        success: ({ data }) => {
          try { resolve(wavEnvelope(data)); } catch (error) { resolve(null); }
        },
        fail: () => resolve(null)
      }));
      this.envelopes.set(src, pending);
    }
    pending.catch(() => null).then(envelope => {
      if (track.src !== src) return;
      track.envelope = envelope;
      this.redraw();
    });
  }

  redraw() {
    if (!this.ctx) return;
    const { audio, calibrationAudio, retiringAudio } = this.page;
    const now = Date.now();
    const tracks = [audio, calibrationAudio, retiringAudio].filter(item => {
      const track = item && this.tracks.get(item);
      return track && track.envelope && (track.playing || (track.pausedAt != null && now - track.pausedAt < PAUSE_FADE_MS));
    });
    if (tracks.length && !this.timer) this.timer = setInterval(() => this.redraw(), 80);
    if (!tracks.length && this.timer) {
      clearInterval(this.timer);
      this.timer = null;
    }
    this.ctx.clearRect(0, 0, this.width, this.height);
    this.drawHeart();
    if (this.page.data.cover === '/assets/player-hero-crop.jpg') {
      tracks.forEach(item => this.drawBowl(item, this.tracks.get(item), now));
    }
  }

  drawHeart() {
    const samples = this.heartSamples || [];
    const valid = samples.filter(point => Number.isFinite(point.bpm));
    if (!valid.length) return;
    const { ctx, width, height } = this;
    const low = Math.min(...valid.map(point => point.bpm));
    const high = Math.max(...valid.map(point => point.bpm));
    const center = (high + low) / 2;
    const range = Math.max(12, high - low);
    const first = this.heartEnd - HEART_WINDOW_SECONDS;
    const gradient = ctx.createLinearGradient(0, 0, width, 0);
    gradient.addColorStop(0, 'rgba(153,211,255,.9)');
    gradient.addColorStop(.29, 'rgba(153,211,255,.8)');
    gradient.addColorStop(.41, 'rgba(153,211,255,.26)');
    gradient.addColorStop(.59, 'rgba(153,211,255,.26)');
    gradient.addColorStop(.71, 'rgba(153,211,255,.8)');
    gradient.addColorStop(1, 'rgba(153,211,255,.95)');
    ctx.save();
    ctx.beginPath();
    ctx.strokeStyle = gradient;
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    ctx.lineWidth = 2.6;
    ctx.shadowColor = 'rgba(86,169,255,.58)';
    ctx.shadowBlur = 5;
    let previous = null;
    const locate = point => ({
      x: 9 + (point.at - first) / HEART_WINDOW_SECONDS * (width - 18),
      y: height * (.39 - (point.bpm - center) / range * .24)
    });
    const isolated = [];
    for (let i = 0; i < samples.length; i++) {
      const point = samples[i];
      if (!Number.isFinite(point.bpm)) { previous = null; continue; }
      const { x, y } = locate(point);
      if (previous && point.at - previous.at <= 3) ctx.lineTo(x, y);
      else {
        ctx.moveTo(x, y);
        const next = samples[i + 1];
        if (!next || !Number.isFinite(next.bpm) || next.at - point.at > 3) isolated.push({ x, y });
      }
      previous = point;
    }
    ctx.stroke();
    ctx.fillStyle = gradient;
    for (const { x, y } of isolated) {
      ctx.beginPath();
      ctx.arc(x, y, 2, 0, 2 * Math.PI);
      ctx.fill();
    }
    const latest = samples[samples.length - 1];
    if (latest && Number.isFinite(latest.bpm) && this.heartEnd - latest.at <= 3) {
      const { x, y } = locate(latest);
      ctx.beginPath();
      ctx.arc(x, y, 3, 0, 2 * Math.PI);
      ctx.fill();
    }
    ctx.restore();
  }

  drawBowl(audio, track, now) {
    const { ctx, width, height } = this;
    const { envelope } = track;
    const pauseAge = track.playing ? 0 : now - track.pausedAt;
    const time = track.playing ? Number(audio.currentTime) : track.pausePosition;
    const volume = Number(audio.volume);
    if (!Number.isFinite(time) || !(volume > 0)) return;
    // Match the aspectFill crop of the existing 1170×900 bowl artwork.
    const scale = Math.max(width / 1170, height / 900);
    const bowlX = width / 2 + 12 * scale;
    const bowlY = height / 2 + 180 * scale;
    const last = Math.floor(time / RIPPLE_INTERVAL);
    const first = Math.max(0, Math.ceil((time - MAX_RIPPLE_LIFETIME) / RIPPLE_INTERVAL));
    for (let ring = last; ring >= first; ring--) {
      const emittedAt = ring * RIPPLE_INTERVAL;
      const index = Math.floor(emittedAt / envelope.step);
      const level = Math.max(envelope.levels[index] || 0, envelope.levels[index + 1] || 0) / 255;
      const tail = (envelope.levels[Math.floor((emittedAt + .45) / envelope.step)] || 0) / 255;
      const sustain = Math.min(1, tail / Math.max(level, .1));
      const lifetime = .58 + (MAX_RIPPLE_LIFETIME - .58) * sustain;
      const age = (time - emittedAt + pauseAge / 1000) / lifetime;
      if (age >= 1) continue;
      const alpha = Math.sqrt(level) * volume * (1 - age) * (1 - pauseAge / PAUSE_FADE_MS);
      if (alpha < .03) continue;
      const radius = (55 + age * 155 + level * 15) * scale;
      ctx.save();
      ctx.translate(bowlX, bowlY);
      ctx.scale(1, .23);
      ctx.beginPath();
      ctx.arc(0, 0, radius, 0, 2 * Math.PI);
      ctx.strokeStyle = `rgba(255,224,149,${alpha})`;
      ctx.lineWidth = 2.5;
      ctx.stroke();
      ctx.restore();
    }
  }
}

module.exports = PlayerVisuals;
