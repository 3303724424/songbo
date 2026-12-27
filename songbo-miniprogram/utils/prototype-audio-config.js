// 可替换的本地占位音频清单（单一事实来源）。
//
// 当前所有音源都是演示占位：
//   - bowl-* / q8-* / guide-*：项目内既有演示素材的短片段；
//   - nature-*：合成环境声占位。
// 它们都不是最终生产音源；播放器/试听逻辑只认这里的逻辑槽位与路径，不依赖具体文件名。
//
// 换正式样稿时二选一：
//   1) 保持文件名不变，直接替换 assets/audio/ 下的同名 mp3；
//   2) 文件名或目录变化时，只改下面 AUDIO_MANIFEST 中对应槽位的本地路径。
// 若后续接入后端/CDN音源，也只需让 srcFor 返回新的受支持 URL，页面与状态机无需改动。
const AUDIO_MANIFEST = Object.freeze({
  gong: '/assets/audio/bowl-gong.mp3',
  jue: '/assets/audio/bowl-jue.mp3',
  yu: '/assets/audio/bowl-yu.mp3',
  shang: '/assets/audio/bowl-shang.mp3',
  zhi: '/assets/audio/bowl-zhi.mp3',
  low: '/assets/audio/q8-low.mp3',
  warm: '/assets/audio/q8-warm.mp3',
  clear: '/assets/audio/q8-clear.mp3',
  morning: '/assets/audio/guide-morning.mp3',
  moon: '/assets/audio/guide-moon.mp3',
  fire: '/assets/audio/guide-fire.mp3',
  stream: '/assets/audio/nature-stream.mp3',
  wind: '/assets/audio/nature-wind.mp3',
  rain: '/assets/audio/nature-rain.mp3'
});

const DEFAULT_PREVIEW_SLOT = 'gong';

// 曲目 → 五音/演示槽位。五音归属仍为原型固定样稿，替换样稿不改变展示规则。
const TRACK_AUDIO_SLOTS = Object.freeze({
  guixin: 'gong',
  morning: 'zhi',
  moonlight: 'yu',
  'focus-echo': 'shang',
  'quiet-lamp': 'yu',
  'jue-nature': 'jue',
  'rain-bowl': 'shang',
  'candle-dream': 'yu',
  'still-water': 'gong'
});

// 播放器声音抽屉：纯颂钵复用 gong，其余三路是开场引导/自然组合占位。
const LISTENING_SLOTS = Object.freeze({
  morning: 'morning',
  moon: 'moon',
  fire: 'fire',
  bowl: 'gong'
});

function srcFor(slot, manifest) {
  const table = manifest || AUDIO_MANIFEST;
  return table[slot] || table[DEFAULT_PREVIEW_SLOT] || AUDIO_MANIFEST[DEFAULT_PREVIEW_SLOT];
}

function previewSrc() {
  return srcFor(DEFAULT_PREVIEW_SLOT);
}

function trackSrc(trackId) {
  return srcFor(TRACK_AUDIO_SLOTS[trackId] || DEFAULT_PREVIEW_SLOT);
}

function listeningSrc(soundId) {
  return srcFor(LISTENING_SLOTS[soundId] || LISTENING_SLOTS.bowl);
}

module.exports = {
  AUDIO_MANIFEST,
  DEFAULT_PREVIEW_SLOT,
  TRACK_AUDIO_SLOTS,
  LISTENING_SLOTS,
  srcFor,
  previewSrc,
  trackSrc,
  listeningSrc
};
