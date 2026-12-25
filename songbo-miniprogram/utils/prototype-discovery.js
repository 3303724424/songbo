// Batch 6：发现类独立子页的本地目录、搜索筛选、五志场景与关于/知识文案。
// 所有音轨均为演示目录，试听仍共用仓库既有本地短示例 WAV；不接后端，不做医疗推荐。
const { createPreviewController } = require('./prototype-preview');

const COLLECTIONS = {
  soundbowl: {
    key: 'soundbowl',
    navTitle: '五音颂钵',
    kicker: 'SOUND BOWL',
    title: '宫音《归心》',
    subtitle: '10 分钟   ·   土 · 脾 · 思   ·   C3 130.81 Hz',
    heroImage: '/assets/cover-morning-light.jpg',
    sectionTitle: '五音曲库',
    sectionEn: 'MORE TO EXPLORE',
    tracks: [
      { id: 'morning-bowl', title: '徵音《晨间清音》', subtitle: '5 分钟   ·   开启清晨', stats: '收藏 1326   喜欢 3582   收听 2.8万', image: '/assets/prototype/audio-morning.png' },
      { id: 'focus-bowl', title: '商音《专注回声》', subtitle: '15 分钟   ·   恢复专注', stats: '收藏 852   喜欢 2140   收听 1.7万', image: '/assets/prototype/audio-focus.png' }
    ]
  },
  natural: {
    key: 'natural',
    navTitle: '自然之声',
    kicker: 'NATURAL SOUND',
    title: '角音《林间轻响》',
    subtitle: '8 分钟   ·   叶间微风，溪水潺潺',
    heroImage: '/assets/cover-pine-wind.jpg',
    sectionTitle: '自然声库',
    sectionEn: 'MORE TO EXPLORE',
    tracks: [
      { id: 'rain-bowl', title: '商音《雨后清音》', subtitle: '12 分钟   ·   春日微雨', stats: '收藏 736   喜欢 1952   收听 1.3万', image: '/assets/cover-rain-eaves.jpg' },
      { id: 'moon-water', title: '羽音《月色微光》', subtitle: '20 分钟   ·   月下湖水', stats: '收藏 1675   喜欢 4286   收听 3.6万', image: '/assets/prototype/audio-moon.png' }
    ]
  },
  meditation: {
    key: 'meditation',
    navTitle: '引导冥想',
    kicker: 'MEDITATION',
    title: '羽音《一盏安静》',
    subtitle: '20 分钟   ·   沉静呼吸，慢慢入睡',
    heroImage: '/assets/cover-focus-echo.jpg',
    sectionTitle: '引导冥想',
    sectionEn: 'MORE TO EXPLORE',
    tracks: [
      { id: 'candle-dream', title: '羽音《烛光入梦》', subtitle: '15 分钟   ·   入睡准备', stats: '收藏 1425   喜欢 3716   收听 2.5万', image: '/assets/prototype/audio-still-water.png' },
      { id: 'morning-meditate', title: '徵音《晨间清音》', subtitle: '5 分钟   ·   晨间冥想', stats: '收藏 1326   喜欢 3582   收听 2.8万', image: '/assets/prototype/audio-morning.png' }
    ]
  }
};

const SEARCH_COPY = {
  headerTitle: '搜索',
  brand: '知心',
  brandEn: 'ZHIXIN',
  kicker: 'SOUND LIBRARY',
  heading: '声音库',
  desc: '按五音、场景或曲目名称搜索。',
  placeholder: '搜索宫、商、角、徵、羽或曲目',
  browseTitle: '按场景查找',
  browseEn: 'BROWSE',
  recentTitle: '最近聆听',
  recentEn: 'RECENTLY PLAYED',
  resultTitle: '搜索结果',
  empty: '没有找到相关声音，试试宫、商、角、徵、羽，或清晨 / 睡前 / 专注 / 放松。',
  demoNote: '本地演示：试听共用一段短示例音频，目录与统计为原型样稿'
};

const SEARCH_CHIPS = ['清晨', '睡前', '专注', '放松'];
const SEARCH_TRACKS = [
  { id: 'gui', title: '宫音《归心》', subtitle: '10 分钟   ·   放松安定', stats: '收藏 3842   喜欢 1.26万   收听 6.9万', image: '/assets/prototype/audio-quiet.png', tags: ['放松'] },
  { id: 'morning-bowl', title: '徵音《晨间清音》', subtitle: '5 分钟   ·   开启清晨', stats: '收藏 1326   喜欢 3582   收听 2.8万', image: '/assets/prototype/audio-morning.png', tags: ['清晨', '放松'] },
  { id: 'jue-nature', title: '角音《林间轻响》', subtitle: '8 分钟   ·   叶间微风，溪水潺潺', stats: '收藏 986   喜欢 2410   收听 2.1万', image: '/assets/cover-pine-wind.jpg', tags: ['清晨', '放松'] },
  { id: 'rain-bowl', title: '商音《雨后清音》', subtitle: '12 分钟   ·   春日微雨', stats: '收藏 736   喜欢 1952   收听 1.3万', image: '/assets/cover-rain-eaves.jpg', tags: ['清晨', '放松'] },
  { id: 'moon-water', title: '羽音《月色微光》', subtitle: '20 分钟   ·   月下湖水', stats: '收藏 1675   喜欢 4286   收听 3.6万', image: '/assets/prototype/audio-moon.png', tags: ['睡前'] },
  { id: 'focus-bowl', title: '商音《专注回声》', subtitle: '15 分钟   ·   恢复专注', stats: '收藏 852   喜欢 2140   收听 1.7万', image: '/assets/prototype/audio-focus.png', tags: ['专注'] },
  { id: 'candle-dream', title: '羽音《烛光入梦》', subtitle: '15 分钟   ·   入睡准备', stats: '收藏 1425   喜欢 3716   收听 2.5万', image: '/assets/prototype/audio-still-water.png', tags: ['睡前'] }
];
const RECENT_IDS = ['gui', 'morning-bowl'];

const EMOTION_COPY = {
  headerTitle: '此刻想要',
  brand: '知心',
  brandEn: 'ZHIXIN',
  kicker: 'FIVE EMOTIONS',
  heading: '哪句话更像此刻的你？',
  desc: '选一个场景，带着这份感受开始匹配。',
  panelTitle: '此刻的感受',
  panelEn: 'YOUR MOOD',
  note: '进入问卷后，仍可修改你的选择。',
  cta: '五音定制   ·   开始匹配',
  demoNote: '本地演示：五志场景仅作文化主题展示，不构成医疗或心理诊断'
};
const EMOTIONS = [
  { id: 'anger', line: '心里有点烦，想松一口气', tag: '怒 · 角' },
  { id: 'joy', line: '心情很雀跃，想慢慢静下来', tag: '喜 · 徵' },
  { id: 'worry', line: '有件事总在脑子里打转', tag: '思 · 宫' },
  { id: 'sad', line: '有些难过，想安静地待一会儿', tag: '悲 · 商' },
  { id: 'fear', line: '心里没底，想找一点安全感', tag: '恐 · 羽' }
];
const DEFAULT_EMOTION = 'worry';

const FIVE_TONES = [
  { id: 'gong', left: '宫   土 · 脾 · 思', right: '归心' },
  { id: 'shang', left: '商   金 · 肺 · 悲', right: '专注回声' },
  { id: 'jue', left: '角   木 · 肝 · 怒', right: '林间轻响' },
  { id: 'zhi', left: '徵   火 · 心 · 喜', right: '晨间清音' },
  { id: 'yu', left: '羽   水 · 肾 · 恐', right: '月色微光' }
];
const INFO_DISCLAIMER = '五音对应关系源自传统文化。体验内容与模拟手环数据仅用于演示，不用于医疗诊断。';
const INFO_BUTTON = '返回首页';
const INFO_PAGES = {
  about: {
    kind: 'about', navTitle: '关于钵语知心', kicker: 'ZHIXIN', heading: '让声音回归自然',
    desc: '宫、商、角、徵、羽，各有不同的音色与意境。', panelTitle: '钵语知心', panelEn: 'FIVE TONES', disclaimer: INFO_DISCLAIMER, button: INFO_BUTTON
  },
  knowledge: {
    kind: 'knowledge', navTitle: '五音小知识', kicker: 'ZHIXIN', heading: '听见五音',
    desc: '宫、商、角、徵、羽，各有不同的音色与意境。', panelTitle: '五音与五志', panelEn: 'FIVE TONES', disclaimer: INFO_DISCLAIMER, button: INFO_BUTTON
  }
};

function collectionKeys() { return Object.keys(COLLECTIONS); }

function collectionViewModel(key) {
  const source = COLLECTIONS[key];
  if (!source) return null;
  return {
    ...source,
    tracks: source.tracks.map((item, index) => ({ ...item, playing: false, trackKey: `${key}-${item.id}`, index }))
  };
}

function searchTracks(query, chip) {
  const q = String(query || '').trim().toLowerCase();
  const activeChip = SEARCH_CHIPS.includes(chip) ? chip : '';
  if (!q && !activeChip) {
    return RECENT_IDS.map(id => ({ ...SEARCH_TRACKS.find(item => item.id === id) })).filter(Boolean);
  }
  return SEARCH_TRACKS.filter(item => {
    const matchChip = !activeChip || item.tags.includes(activeChip);
    const haystack = `${item.title} ${item.subtitle} ${item.tags.join(' ')}`.toLowerCase();
    return matchChip && (!q || haystack.includes(q));
  }).map(item => ({ ...item }));
}

function emotionOptions(selectedId) {
  return EMOTIONS.map(item => ({ ...item, selected: item.id === selectedId }));
}

function normalizeEmotion(id) {
  return EMOTIONS.some(item => item.id === id) ? id : DEFAULT_EMOTION;
}

function infoViewModel(kind) {
  const page = INFO_PAGES[kind];
  if (!page) return null;
  return { ...page, tones: FIVE_TONES.map(item => ({ ...item })) };
}

function readStatusBarHeight() {
  try {
    const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
    return info && info.statusBarHeight ? info.statusBarHeight : 20;
  } catch (error) { return 20; }
}

function createDetailPageDefinition(key, app) {
  const initial = collectionViewModel(key);
  return {
    data: {
      statusBarHeight: 20,
      view: initial,
      tracks: initial ? initial.tracks : [],
      heroPlaying: false,
      activeTrackId: '',
      hearted: false
    },
    onLoad() {
      this.setData({ statusBarHeight: readStatusBarHeight() });
      this.preview = createPreviewController(
        ({ playingId }) => {
          const tracks = (initial ? initial.tracks : []).map(item => ({ ...item, playing: playingId === `${key}-${item.id}` }));
          this.setData({ activeTrackId: playingId, heroPlaying: playingId === `${key}-hero`, tracks });
        },
        () => wx.showToast({ title: '试听暂不可用，请稍后重试', icon: 'none' })
      );
    },
    onHide() { if (this.preview) this.preview.pause(); },
    onUnload() { if (this.preview) this.preview.destroy(); },
    toggleHero() { if (this.preview) this.preview.toggle(`${key}-hero`); },
    toggleTrack(e) {
      if (!this.preview) return;
      const id = e && e.currentTarget && e.currentTarget.dataset ? e.currentTarget.dataset.id : '';
      if (id) this.preview.toggle(`${key}-${id}`);
    },
    toggleFavorite() {
      const hearted = !this.data.hearted;
      this.setData({ hearted });
      wx.showToast({ title: hearted ? '已收藏（本地演示）' : '已取消收藏', icon: 'none' });
    },
    goSurvey() {
      if (app && app.globalData) app.globalData.surveyPreset = null;
      wx.navigateTo({ url: '/pages/survey/survey' });
    },
    goBack() {
      if (getCurrentPages().length > 1) wx.navigateBack();
      else wx.switchTab({ url: '/pages/home/home' });
    }
  };
}

module.exports = {
  COLLECTIONS,
  SEARCH_COPY,
  SEARCH_CHIPS,
  SEARCH_TRACKS,
  RECENT_IDS,
  EMOTION_COPY,
  EMOTIONS,
  DEFAULT_EMOTION,
  FIVE_TONES,
  INFO_PAGES,
  collectionKeys,
  collectionViewModel,
  searchTracks,
  emotionOptions,
  normalizeEmotion,
  infoViewModel,
  readStatusBarHeight,
  createDetailPageDefinition
};
