// 原型「钵语知心 · 五音交互版」的本地演示数据投影。
// Batch 7 起统一从 prototype-catalog 读取曲目标题/时长/统计/封面与默认收藏，
// 各页面保留原有展示 id 与文案；所有统计、音名、频率均为设计样稿，不代表真实采集。

const catalog = require('./prototype-catalog');

// 本地演示音源：由项目已有五音/引导音频截取的短片段；后端音频就绪后可整体替换此映射。
const previewAudio = '/assets/audio/bowl-gong.mp3';
const AUDIO = {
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
};

const quickGoals = [
  { key: 'relax', label: '放松减压', en: 'RELAX', goal: '放松安定', icon: '/assets/prototype/original/quick-play.png' },
  { key: 'focus', label: '恢复专注', en: 'FOCUS', goal: '恢复专注', icon: '/assets/prototype/original/quick-leaf.png' },
  { key: 'sleep', label: '舒缓助眠', en: 'SLEEP', goal: '准备入睡', icon: '/assets/prototype/original/quick-lotus.png' }
];

const categories = [
  { key: 'soundbowl', title: '五音颂钵', en: 'SOUND BOWL', cover: '/assets/prototype/original/category-soundbowl.jpg', route: '/pages/soundbowl/soundbowl' },
  { key: 'natural', title: '自然之声', en: 'NATURAL SOUND', cover: '/assets/prototype/original/category-nature.jpg', route: '/pages/natural-sounds/natural-sounds' },
  { key: 'meditation', title: '引导冥想', en: 'MEDITATION', cover: '/assets/prototype/original/category-meditation.jpg', route: '/pages/meditation/meditation' }
];

function buildFeatured() {
  const track = catalog.getTrack('guixin');
  return {
    id: track.id,
    contentId: track.id,
    title: track.title,
    tag: track.featured.tag,
    meta: track.featured.meta,
    desc: track.featured.desc,
    duration: track.featured.duration,
    plays: track.featured.plays,
    minutes: track.featured.minutes,
    frequency: track.featured.frequency,
    cover: track.cover
  };
}

const featured = buildFeatured();

const exploreFilters = [
  { key: 'all', label: '全部' },
  { key: 'relax', label: '放松' },
  { key: 'sleep', label: '入睡' },
  { key: 'focus', label: '专注' },
  { key: 'meditate', label: '冥想' }
];

const EXPLORE_ALL_IDS = ['morning', 'moonlight', 'focus-echo'];
const EXPLORE_VIEWS = [
  { contentId: 'morning', id: 'morning', scene: '开启清晨', tags: ['relax'] },
  { contentId: 'moonlight', id: 'moonlight', scene: '准备入睡', tags: ['sleep', 'meditate'] },
  { contentId: 'focus-echo', id: 'focus-echo', scene: '恢复专注', tags: ['focus'] },
  { contentId: 'quiet-lamp', id: 'quiet-lamp', scene: '睡前冥想', tags: ['meditate', 'sleep', 'relax'] },
  { contentId: 'candle-dream', id: 'candle-dream', scene: '入睡准备', tags: ['meditate', 'sleep'] }
];

function buildExploreTracks() {
  return EXPLORE_VIEWS.map(view => {
    const track = catalog.getTrack(view.contentId);
    return {
      id: view.id,
      contentId: track.id,
      title: track.title,
      meta: `${track.durationMinutes} 分钟 · ${view.scene}`,
      stats: track.stats,
      tags: view.tags.slice(),
      cover: track.cover
    };
  });
}

const exploreTracks = buildExploreTracks();

const natureItems = [
  { id: 'stream', title: '林间溪流', cover: '/assets/prototype/original/nature-stream.jpg' },
  { id: 'wind', title: '风过树梢', cover: '/assets/prototype/original/nature-wind.jpg' },
  { id: 'rain', title: '细雨落花', cover: '/assets/prototype/original/nature-rain.jpg' }
];

function buildStillWater() {
  const track = catalog.getTrack('still-water');
  return {
    id: track.id,
    contentId: track.id,
    title: track.title,
    meta: track.favoriteSubtitle,
    stats: track.stats,
    cover: track.cover
  };
}

const stillWater = buildStillWater();
const defaultFavorites = catalog.defaultFavoriteProjections();

const homeKnowledge = {
  title: '五音小知识',
  subtitle: '宫音对应土、脾与思',
  en: 'FIVE TONES'
};

const profileEntries = [
  { key: 'records', title: '你的五音档案', icon: '/assets/prototype/icons/profile-wave.svg', url: '/pages/records/records' },
  { key: 'favorites', title: '我的收藏', icon: '/assets/prototype/icons/profile-heart.svg' },
  { key: 'devices', title: '设备与数据', icon: '/assets/prototype/icons/profile-watch.svg', url: '/pages/devices/devices' },
  { key: 'about', title: '关于钵语知心', icon: '/assets/prototype/icons/profile-leaf.svg' }
];

function filterExploreTracks(filterKey) {
  const copy = item => ({ ...item, tags: item.tags.slice() });
  if (!filterKey || filterKey === 'all') {
    return exploreTracks.filter(item => EXPLORE_ALL_IDS.indexOf(item.id) >= 0).map(copy);
  }
  if (filterKey === 'meditate') {
    return ['quiet-lamp', 'candle-dream', 'moonlight']
      .map(id => exploreTracks.find(item => item.id === id))
      .filter(Boolean)
      .map(copy);
  }
  return exploreTracks.filter(item => item.tags.indexOf(filterKey) >= 0).map(copy);
}

function audioForPreviewId(rawId) {
  const id = String(rawId || '');
  if (!id) return previewAudio;
  if (id.indexOf('q8-') === 0) {
    const tone = id.slice(3);
    if (AUDIO[tone]) return AUDIO[tone];
  }
  if (id === 'match') return AUDIO.gong;
  if (id.indexOf('soundbowl-hero') === 0) return AUDIO.gong;
  if (id.indexOf('natural-hero') === 0) return AUDIO.jue;
  if (id.indexOf('meditation-hero') === 0) return AUDIO.yu;
  const natural = { stream: AUDIO.stream, wind: AUDIO.wind, rain: AUDIO.rain };
  if (natural[id]) return natural[id];
  const canonical = catalog.normalizeTrackId(id);
  if (canonical) {
    const track = catalog.getTrack(canonical);
    if (track && track.audio) return track.audio;
  }
  const suffix = id.indexOf('-hero') >= 0 ? id.replace('-hero', '') : (id.indexOf('-bowl') >= 0 ? id.replace('-bowl', '') : id);
  const fromSuffix = catalog.normalizeTrackId(suffix);
  if (fromSuffix) {
    const track = catalog.getTrack(fromSuffix);
    if (track && track.audio) return track.audio;
  }
  return previewAudio;
}

function findTrack(id) {
  const canonical = catalog.normalizeTrackId(id);
  if (!canonical) return null;
  const all = [featured, ...exploreTracks, stillWater, ...defaultFavorites];
  const surface = all.find(item => item.contentId === canonical || item.id === canonical);
  if (surface) return { ...surface };
  const track = catalog.getTrack(canonical);
  if (!track) return null;
  return {
    id: track.id,
    contentId: track.id,
    title: track.title,
    meta: track.favoriteSubtitle,
    stats: track.stats,
    cover: track.cover
  };
}

// 兼容旧调用：无 overview 时仍为原型 13 次 / 10 分钟基线；Batch 7 的页面通过
// prototype-profile 传入本地保存增量与最近方案分钟数。
function buildProfileStats(favoriteCount, overview) {
  const count = Number.isFinite(Number(favoriteCount)) ? Math.max(0, Number(favoriteCount)) : 0;
  const saved = overview && Number.isFinite(Number(overview.savedCount)) ? Math.max(0, Number(overview.savedCount)) : 0;
  const latestPlan = overview && typeof overview.latestPlanLabel === 'string' && overview.latestPlanLabel
    ? overview.latestPlanLabel
    : '10 分钟';
  return [
    { value: `${13 + saved} 次`, label: '已保存体验', demo: true },
    { value: `${count} 段`, label: '收藏声音', demo: false },
    { value: latestPlan, label: '最近方案', demo: true }
  ];
}

module.exports = {
  previewAudio,
  AUDIO,
  quickGoals,
  categories,
  featured,
  exploreFilters,
  exploreTracks,
  natureItems,
  stillWater,
  defaultFavorites,
  homeKnowledge,
  profileEntries,
  filterExploreTracks,
  audioForPreviewId,
  findTrack,
  buildProfileStats
};
