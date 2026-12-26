// Batch 7：全站统一的原型曲目目录（后端接入位 1：内容目录）。
// 当前曲目、时长、频率、收藏/收听统计与缩略图均为原型样稿，仅用于本地演示；
// 后续后端内容服务提供曲目目录/详情/搜索数据时，保持 getTrack 的返回字段，
// 替换 prototype-data.js 与 prototype-discovery.js 的目录投影来源即可。
// 本文件不定义任何 HTTP 路径，也不发起网络请求。

const audioConfig = require('./prototype-audio-config');

const DEFAULT_FAVORITE_IDS = ['guixin', 'morning', 'quiet-lamp'];

// 每个 canonical id 对应一个可被收藏、最近聆听与多个页面共同引用的演示曲目。
// aliases 收录历史页面上的展示 id，仅用于本机旧收藏/最近记录的兼容归一化。
const TRACKS = {
  guixin: {
    id: 'guixin',
    title: '宫音《归心》',
    tone: '宫',
    durationMinutes: 10,
    favoriteSubtitle: '10 分钟 · 放松安定',
    stats: '收藏 3842   喜欢 1.26万   收听 6.9万',
    cover: '/assets/prototype/audio-still-water.jpg',
    thumbnail: '/assets/prototype/audio-still-water.jpg',
    audio: audioConfig.trackSrc('guixin'),
    aliases: ['gui'],
    featured: {
      tag: '深度放松',
      meta: '主音 宫 · 辅音 羽 ｜ 土 · 脾 · 思',
      desc: '轻敲之间，听水声缓缓散开。',
      duration: '10:00',
      plays: '12.6k',
      minutes: '10 min',
      frequency: 'C3 130.81 Hz'
    }
  },
  morning: {
    id: 'morning',
    title: '徵音《晨间清音》',
    tone: '徵',
    durationMinutes: 5,
    favoriteSubtitle: '5 分钟 · 开启清晨',
    stats: '收藏 1326   喜欢 3582   收听 2.8万',
    cover: '/assets/prototype/audio-morning.jpg',
    thumbnail: '/assets/prototype/audio-morning.jpg',
    audio: audioConfig.trackSrc('morning'),
    aliases: ['morning-bowl', 'morning-meditate']
  },
  moonlight: {
    id: 'moonlight',
    title: '羽音《月色微光》',
    tone: '羽',
    durationMinutes: 20,
    favoriteSubtitle: '20 分钟 · 准备入睡',
    stats: '收藏 1675   喜欢 4286   收听 3.6万',
    cover: '/assets/prototype/audio-moon.jpg',
    thumbnail: '/assets/prototype/audio-moon.jpg',
    audio: audioConfig.trackSrc('moonlight'),
    aliases: ['moon-water']
  },
  'focus-echo': {
    id: 'focus-echo',
    title: '商音《专注回声》',
    tone: '商',
    durationMinutes: 15,
    favoriteSubtitle: '15 分钟 · 恢复专注',
    stats: '收藏 852   喜欢 2140   收听 1.7万',
    cover: '/assets/prototype/audio-focus.jpg',
    thumbnail: '/assets/prototype/audio-focus.jpg',
    audio: audioConfig.trackSrc('focus-echo'),
    aliases: ['focus-bowl']
  },
  'quiet-lamp': {
    id: 'quiet-lamp',
    title: '羽音《一盏安静》',
    tone: '羽',
    durationMinutes: 20,
    favoriteSubtitle: '20 分钟 · 睡前冥想',
    stats: '收藏 2268   喜欢 5612   收听 4.2万',
    cover: '/assets/prototype/audio-quiet.jpg',
    thumbnail: '/assets/prototype/audio-quiet.jpg',
    audio: audioConfig.trackSrc('quiet-lamp'),
    aliases: []
  },
  'jue-nature': {
    id: 'jue-nature',
    title: '角音《林间轻响》',
    tone: '角',
    durationMinutes: 8,
    favoriteSubtitle: '8 分钟 · 林间轻响',
    stats: '收藏 986   喜欢 2410   收听 2.1万',
    cover: '/assets/prototype/original/nature-stream.jpg',
    thumbnail: '/assets/prototype/original/nature-stream.jpg',
    audio: audioConfig.trackSrc('jue-nature'),
    aliases: []
  },
  'rain-bowl': {
    id: 'rain-bowl',
    title: '商音《雨后清音》',
    tone: '商',
    durationMinutes: 12,
    favoriteSubtitle: '12 分钟 · 雨后清音',
    stats: '收藏 736   喜欢 1952   收听 1.3万',
    cover: '/assets/prototype/original/thumb-rain.jpg',
    thumbnail: '/assets/prototype/original/thumb-rain.jpg',
    audio: audioConfig.trackSrc('rain-bowl'),
    aliases: []
  },
  'candle-dream': {
    id: 'candle-dream',
    title: '羽音《烛光入梦》',
    tone: '羽',
    durationMinutes: 15,
    favoriteSubtitle: '15 分钟 · 烛光入梦',
    stats: '收藏 1425   喜欢 3716   收听 2.5万',
    cover: '/assets/prototype/audio-morning.jpg',
    thumbnail: '/assets/prototype/audio-morning.jpg',
    audio: audioConfig.trackSrc('candle-dream'),
    aliases: []
  },
  'still-water': {
    id: 'still-water',
    title: '静水流深',
    tone: '',
    durationMinutes: 10,
    favoriteSubtitle: '10 分钟 · 林间溪流',
    stats: '收藏 1216   喜欢 3248   收听 2.2万',
    cover: '/assets/prototype/audio-still-water.jpg',
    thumbnail: '/assets/prototype/audio-still-water.jpg',
    audio: audioConfig.trackSrc('still-water'),
    aliases: []
  }
};

function cloneTrack(track) {
  if (!track) return null;
  const copy = { ...track };
  if (Array.isArray(track.aliases)) copy.aliases = track.aliases.slice();
  if (track.featured) copy.featured = { ...track.featured };
  return copy;
}

// 将页面展示 id（如 search 的 gui / morning-bowl）归一到统一曲目 id。
function normalizeTrackId(id) {
  if (typeof id !== 'string') return '';
  const clean = id.trim();
  if (!clean) return '';
  if (Object.prototype.hasOwnProperty.call(TRACKS, clean)) return clean;
  const keys = Object.keys(TRACKS);
  for (let i = 0; i < keys.length; i += 1) {
    const track = TRACKS[keys[i]];
    if (track.aliases.indexOf(clean) >= 0) return track.id;
  }
  return '';
}

function getTrack(id) {
  const canonical = normalizeTrackId(id);
  return canonical ? cloneTrack(TRACKS[canonical]) : null;
}

// 收藏卡片所需的统一投影；默认三条与原型收藏页逐字一致。
function favoriteProjection(id) {
  const track = getTrack(id);
  if (!track) return null;
  return {
    id: track.id,
    title: track.title,
    meta: track.favoriteSubtitle,
    stats: track.stats,
    cover: track.cover
  };
}

function defaultFavoriteProjections() {
  return DEFAULT_FAVORITE_IDS.map(favoriteProjection).filter(Boolean);
}

function allTrackIds() {
  return Object.keys(TRACKS);
}

module.exports = {
  DEFAULT_FAVORITE_IDS,
  normalizeTrackId,
  getTrack,
  favoriteProjection,
  defaultFavoriteProjections,
  allTrackIds
};
