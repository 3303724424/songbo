// Batch 6/7：发现类独立子页的本地目录、搜索筛选、五志场景与关于/知识文案。
// Batch 7 起曲目标题/统计/缩略图统一来自 prototype-catalog；详情页收藏与最近聆听
// 接入 prototype-store 的本机状态。所有音轨仍为演示目录，试听共用本地短示例 WAV；
// 后端接入位 1（内容目录/搜索）与接入位 2（收藏/最近聆听）均不请求真实接口。
const catalog = require('./prototype-catalog');
const store = require('./prototype-store');
const { createPreviewController } = require('./prototype-preview');

const COLLECTION_VIEWS = {
  soundbowl: {
    key: 'soundbowl',
    navTitle: '五音颂钵',
    kicker: 'SOUND BOWL',
    heroTrackId: 'guixin',
    heroSubtitle: '10 分钟   ·   土 · 脾 · 思   ·   C3 130.81 Hz',
    heroImage: '/assets/prototype/original/hero-soundbowl.jpg',
    sectionTitle: '五音曲库',
    sectionEn: 'MORE TO EXPLORE',
    tracks: [
      { id: 'morning-bowl', contentId: 'morning', subtitle: '5 分钟   ·   开启清晨', image: '/assets/prototype/audio-morning.jpg' },
      { id: 'focus-bowl', contentId: 'focus-echo', subtitle: '15 分钟   ·   恢复专注', image: '/assets/prototype/audio-focus.jpg' }
    ]
  },
  natural: {
    key: 'natural',
    navTitle: '自然之声',
    kicker: 'NATURAL SOUND',
    heroTrackId: 'jue-nature',
    heroSubtitle: '8 分钟   ·   叶间微风，溪水潺潺',
    heroImage: '/assets/prototype/original/hero-natural-sounds.jpg',
    sectionTitle: '自然声库',
    sectionEn: 'MORE TO EXPLORE',
    tracks: [
      { id: 'rain-bowl', contentId: 'rain-bowl', subtitle: '12 分钟   ·   春日微雨', image: '/assets/prototype/original/thumb-rain.jpg' },
      { id: 'moon-water', contentId: 'moonlight', subtitle: '20 分钟   ·   月下湖水', image: '/assets/prototype/audio-moon.jpg' }
    ]
  },
  meditation: {
    key: 'meditation',
    navTitle: '引导冥想',
    kicker: 'MEDITATION',
    heroTrackId: 'quiet-lamp',
    heroSubtitle: '20 分钟   ·   沉静呼吸，慢慢入睡',
    heroImage: '/assets/prototype/original/hero-meditation.jpg',
    sectionTitle: '引导冥想',
    sectionEn: 'MORE TO EXPLORE',
    tracks: [
      { id: 'candle-dream', contentId: 'candle-dream', subtitle: '15 分钟   ·   入睡准备', image: '/assets/prototype/audio-morning.jpg' },
      { id: 'morning-meditate', contentId: 'morning', subtitle: '5 分钟   ·   晨间冥想', image: '/assets/prototype/audio-morning.jpg' }
    ]
  }
};

function buildCollection(view) {
  const hero = catalog.getTrack(view.heroTrackId);
  return {
    key: view.key,
    navTitle: view.navTitle,
    kicker: view.kicker,
    heroTrackId: hero.id,
    title: hero.title,
    subtitle: view.heroSubtitle,
    heroImage: view.heroImage,
    sectionTitle: view.sectionTitle,
    sectionEn: view.sectionEn,
    tracks: view.tracks.map(item => {
      const track = catalog.getTrack(item.contentId);
      return {
        id: item.id,
        contentId: track.id,
        title: track.title,
        subtitle: item.subtitle,
        stats: track.stats,
        audio: track.audio,
        image: item.image
      };
    })
  };
}

const COLLECTIONS = Object.keys(COLLECTION_VIEWS).reduce((result, key) => {
  result[key] = buildCollection(COLLECTION_VIEWS[key]);
  return result;
}, {});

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
  sampleTitle: '示例推荐',
  sampleEn: 'SAMPLES',
  empty: '没有找到相关声音，试试宫、商、角、徵、羽，或清晨 / 睡前 / 专注 / 放松。',
  demoNote: '本地演示：试听使用各曲目占位音频，最近聆听与收藏仅存本机，目录与统计为原型样稿'
};

const SEARCH_CHIPS = ['清晨', '睡前', '专注', '放松'];
const SEARCH_ITEMS = [
  { id: 'gui', contentId: 'guixin', subtitle: '10 分钟   ·   放松安定', image: '/assets/prototype/audio-still-water.jpg', tags: ['放松'] },
  { id: 'morning-bowl', contentId: 'morning', subtitle: '5 分钟   ·   开启清晨', image: '/assets/prototype/audio-morning.jpg', tags: ['清晨', '放松'] },
  { id: 'jue-nature', contentId: 'jue-nature', subtitle: '8 分钟   ·   叶间微风，溪水潺潺', image: '/assets/prototype/original/nature-stream.jpg', tags: ['清晨', '放松'] },
  { id: 'rain-bowl', contentId: 'rain-bowl', subtitle: '12 分钟   ·   春日微雨', image: '/assets/prototype/original/thumb-rain.jpg', tags: ['清晨', '放松'] },
  { id: 'moon-water', contentId: 'moonlight', subtitle: '20 分钟   ·   月下湖水', image: '/assets/prototype/audio-moon.jpg', tags: ['睡前'] },
  { id: 'focus-bowl', contentId: 'focus-echo', subtitle: '15 分钟   ·   恢复专注', image: '/assets/prototype/audio-focus.jpg', tags: ['专注'] },
  { id: 'candle-dream', contentId: 'candle-dream', subtitle: '15 分钟   ·   入睡准备', image: '/assets/prototype/audio-morning.jpg', tags: ['睡前'] }
];
const SEARCH_TRACKS = SEARCH_ITEMS.map(item => {
  const track = catalog.getTrack(item.contentId);
  return {
    id: item.id,
    contentId: track.id,
    title: track.title,
    subtitle: item.subtitle,
    stats: track.stats,
    image: item.image,
    tags: item.tags.slice()
  };
});
const SEARCH_ID_BY_CONTENT_ID = SEARCH_TRACKS.reduce((result, item) => {
  result[item.contentId] = item.id;
  return result;
}, {});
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

function searchResultCopy(item) {
  return { ...item, tags: item.tags.slice() };
}

function searchTracks(query, chip) {
  const q = String(query || '').trim().toLowerCase();
  const activeChip = SEARCH_CHIPS.includes(chip) ? chip : '';
  if (!q && !activeChip) {
    // “最近聆听”读取本机实际试听过的统一曲目；无记录时保留原型默认两条。
    const recentSearchIds = store.readRecentIds()
      .map(contentId => SEARCH_ID_BY_CONTENT_ID[contentId])
      .filter(Boolean);
    const ids = recentSearchIds.length ? recentSearchIds : RECENT_IDS;
    return ids
      .map(id => SEARCH_TRACKS.find(item => item.id === id))
      .filter(Boolean)
      .map(searchResultCopy);
  }
  return SEARCH_TRACKS.filter(item => {
    const matchChip = !activeChip || item.tags.includes(activeChip);
    const haystack = `${item.title} ${item.subtitle} ${item.tags.join(' ')}`.toLowerCase();
    return matchChip && (!q || haystack.includes(q));
  }).map(searchResultCopy);
}

function recentIsSample() {
  return !store.readRecentIds().some(contentId => Boolean(SEARCH_ID_BY_CONTENT_ID[contentId]));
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
  const heroTrackId = initial ? initial.heroTrackId : '';
  function favoriteState() {
    return heroTrackId ? store.isFavorite(heroTrackId) : false;
  }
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
      this._hearted = favoriteState();
      this.setData({ hearted: this._hearted });
      this.preview = createPreviewController(
        ({ playingId }) => {
          const tracks = (initial ? initial.tracks : []).map(item => ({ ...item, playing: playingId === `${key}-${item.id}` }));
          this.setData({ activeTrackId: playingId, heroPlaying: playingId === `${key}-hero`, tracks });
        },
        () => wx.showToast({ title: '试听暂不可用，请稍后重试', icon: 'none' })
      );
    },
    onShow() {
      this._hearted = favoriteState();
      this.setData({ hearted: this._hearted });
    },
    onHide() { if (this.preview) this.preview.pause(); },
    onUnload() { if (this.preview) this.preview.destroy(); },
    refreshFavorite() {
      this._hearted = favoriteState();
      this.setData({ hearted: this._hearted });
      return this._hearted;
    },
    toggleHero() {
      if (!this.preview) return;
      const started = this.preview.toggle(`${key}-hero`);
      if (started && heroTrackId) store.recordRecent(heroTrackId);
    },
    toggleTrack(e) {
      if (!this.preview) return;
      const id = e && e.currentTarget && e.currentTarget.dataset ? e.currentTarget.dataset.id : '';
      if (!id) return;
      const item = initial ? initial.tracks.find(track => track.id === id) : null;
      const started = this.preview.toggle(`${key}-${id}`, item && item.audio ? { src: item.audio } : undefined);
      if (started && item && item.contentId) store.recordRecent(item.contentId);
    },
    toggleFavorite() {
      if (!heroTrackId) return;
      const current = favoriteState();
      const next = !current;
      if (next) {
        store.toggleFavorite(heroTrackId);
      } else {
        store.removeFavorite(heroTrackId);
      }
      this._hearted = favoriteState();
      this.setData({ hearted: this._hearted });
      wx.showToast({ title: this._hearted ? '已收藏' : '已取消收藏', icon: 'none' });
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
  recentIsSample,
  emotionOptions,
  normalizeEmotion,
  infoViewModel,
  readStatusBarHeight,
  createDetailPageDefinition
};
