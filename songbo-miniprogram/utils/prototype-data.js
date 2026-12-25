// 原型「钵语知心 · 五音交互版」Batch 1 的本地演示数据。
// 所有统计、音名、频率均来自设计样稿，仅用于本地演示，不代表真实采集或推荐结果。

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

const featured = {
  id: 'guixin',
  title: '宫音《归心》',
  tag: '深度放松',
  meta: '主音 宫 · 辅音 羽 ｜ 土 · 脾 · 思',
  desc: '轻敲之间，听水声缓缓散开。',
  duration: '10:00',
  plays: '12.6k',
  minutes: '10 min',
  frequency: 'C3 130.81 Hz',
  cover: '/assets/cover-still-water.jpg'
};

const exploreFilters = [
  { key: 'all', label: '全部' },
  { key: 'relax', label: '放松' },
  { key: 'sleep', label: '入睡' },
  { key: 'focus', label: '专注' },
  { key: 'meditate', label: '冥想' }
];

const exploreTracks = [
  {
    id: 'morning',
    title: '徵音《晨间清音》',
    meta: '5 分钟 · 开启清晨',
    stats: '收藏 1326   喜欢 3582   收听 2.8万',
    tags: ['relax'],
    cover: '/assets/cover-morning-light.jpg'
  },
  {
    id: 'moonlight',
    title: '羽音《月色微光》',
    meta: '20 分钟 · 准备入睡',
    stats: '收藏 1675   喜欢 4286   收听 3.6万',
    tags: ['sleep', 'meditate'],
    cover: '/assets/cover-moonlight.jpg'
  },
  {
    id: 'focus-echo',
    title: '商音《专注回声》',
    meta: '15 分钟 · 恢复专注',
    stats: '收藏 852   喜欢 2140   收听 1.7万',
    tags: ['focus'],
    cover: '/assets/cover-focus-echo.jpg'
  }
];

const natureItems = [
  { id: 'stream', title: '林间溪流', cover: '/assets/cover-pine-wind.jpg' },
  { id: 'wind', title: '风过树梢', cover: '/assets/cover-morning-light.jpg' },
  { id: 'rain', title: '细雨落花', cover: '/assets/cover-rain-eaves.jpg' }
];

const stillWater = {
  id: 'still-water',
  title: '静水流深',
  meta: '10 分钟 · 林间溪流',
  stats: '收藏 1216   喜欢 3248   收听 2.2万',
  cover: '/assets/cover-still-water.jpg'
};

const defaultFavorites = [
  {
    id: 'guixin',
    title: '宫音《归心》',
    meta: '10 分钟 · 放松安定',
    stats: '收藏 3842   喜欢 1.26万   收听 6.9万',
    cover: '/assets/cover-still-water.jpg'
  },
  {
    id: 'morning',
    title: '徵音《晨间清音》',
    meta: '5 分钟 · 开启清晨',
    stats: '收藏 1326   喜欢 3582   收听 2.8万',
    cover: '/assets/cover-morning-light.jpg'
  },
  {
    id: 'quiet-lamp',
    title: '羽音《一盏安静》',
    meta: '20 分钟 · 睡前冥想',
    stats: '收藏 2268   喜欢 5612   收听 4.2万',
    cover: '/assets/cover-moonlight.jpg'
  }
];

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
  if (!filterKey || filterKey === 'all') return exploreTracks.map(item => ({ ...item }));
  return exploreTracks.filter(item => item.tags.indexOf(filterKey) >= 0).map(item => ({ ...item }));
}

function findTrack(id) {
  const all = [featured, ...exploreTracks, stillWater, ...defaultFavorites];
  return all.find(item => item.id === id) || null;
}

function buildProfileStats(favoriteCount) {
  const count = Number.isFinite(Number(favoriteCount)) ? Math.max(0, Number(favoriteCount)) : 0;
  return [
    { value: '13 次', label: '已保存体验', demo: true },
    { value: `${count} 段`, label: '收藏声音', demo: false },
    { value: '10 分钟', label: '最近方案', demo: true }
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
