// 原型「钵语知心 · 五音交互版」的本地演示数据投影。
// Batch 7 起统一从 prototype-catalog 读取曲目标题/时长/统计/封面与默认收藏，
// 各页面保留原有展示 id 与文案；所有统计、音名、频率均为设计样稿，不代表真实采集。

const catalog = require('./prototype-catalog');

const previewAudio = '/assets/singing-bowl-preview.wav';

const quickGoals = [
  { key: 'relax', label: '放松减压', en: 'RELAX', goal: '放松安定', icon: '/assets/prototype/icons/quick-relax.svg' },
  { key: 'focus', label: '恢复专注', en: 'FOCUS', goal: '恢复专注', icon: '/assets/prototype/icons/quick-focus.svg' },
  { key: 'sleep', label: '舒缓助眠', en: 'SLEEP', goal: '准备入睡', icon: '/assets/prototype/icons/quick-sleep.svg' }
];

const categories = [
  { key: 'soundbowl', title: '五音颂钵', en: 'SOUND BOWL', cover: '/assets/cover-still-water.jpg', route: '/pages/soundbowl/soundbowl' },
  { key: 'natural', title: '自然之声', en: 'NATURAL SOUND', cover: '/assets/cover-pine-wind.jpg', route: '/pages/natural-sounds/natural-sounds' },
  { key: 'meditation', title: '引导冥想', en: 'MEDITATION', cover: '/assets/cover-morning-light.jpg', route: '/pages/meditation/meditation' }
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

const EXPLORE_VIEWS = [
  { contentId: 'morning', id: 'morning', scene: '开启清晨', tags: ['relax'] },
  { contentId: 'moonlight', id: 'moonlight', scene: '准备入睡', tags: ['sleep', 'meditate'] },
  { contentId: 'focus-echo', id: 'focus-echo', scene: '恢复专注', tags: ['focus'] }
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
  { id: 'stream', title: '林间溪流', cover: '/assets/cover-pine-wind.jpg' },
  { id: 'wind', title: '风过树梢', cover: '/assets/cover-morning-light.jpg' },
  { id: 'rain', title: '细雨落花', cover: '/assets/cover-rain-eaves.jpg' }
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
  { key: 'records', title: '你的五音档案', glyph: '▥', url: '/pages/records/records' },
  { key: 'favorites', title: '我的收藏', glyph: '♡' },
  { key: 'devices', title: '设备与数据', glyph: '◉', url: '/pages/devices/devices' },
  { key: 'about', title: '关于钵语知心', glyph: '❧' }
];

function filterExploreTracks(filterKey) {
  const copy = item => ({ ...item, tags: item.tags.slice() });
  if (!filterKey || filterKey === 'all') return exploreTracks.map(copy);
  return exploreTracks.filter(item => item.tags.indexOf(filterKey) >= 0).map(copy);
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
  findTrack,
  buildProfileStats
};
