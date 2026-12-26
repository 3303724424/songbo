const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ROOT = path.join(__dirname, '..');

function makeWx() {
  const storage = {};
  const calls = [];
  const toasts = [];
  const audio = {
    src: '', loop: false, volume: 1,
    onEnded() {}, onError() {},
    play() { calls.push('play'); },
    pause() { calls.push('pause'); },
    stop() { calls.push('stop'); },
    seek(v) { calls.push(`seek:${v}`); },
    destroy() { calls.push('destroy'); }
  };
  return {
    storage, calls, toasts, audio,
    getStorageSync(key) { return Object.prototype.hasOwnProperty.call(storage, key) ? storage[key] : ''; },
    setStorageSync(key, value) { storage[key] = value; },
    getWindowInfo: () => ({ statusBarHeight: 44 }),
    getSystemInfoSync: () => ({ statusBarHeight: 44 }),
    createInnerAudioContext: () => audio,
    showToast(opts) { toasts.push(opts); calls.push(`toast:${opts.title}`); },
    navigateTo(opts) { calls.push(`navigateTo:${opts.url}`); },
    navigateBack() { calls.push('navigateBack'); },
    switchTab(opts) { calls.push(`switchTab:${opts.url}`); },
    redirectTo(opts) { calls.push(`redirectTo:${opts.url}`); },
    reLaunch(opts) { calls.push(`reLaunch:${opts.url}`); },
    getTabBar() { return { setData() {} }; },
    request() { throw new Error('local prototype pages must not call wx.request'); }
  };
}

function makePage(def) {
  return {
    ...def,
    data: JSON.parse(JSON.stringify(def.data)),
    setData(patch) { this.data = { ...this.data, ...patch }; }
  };
}

function loadPage(rel, wx, app) {
  let def;
  const source = fs.readFileSync(path.join(ROOT, rel), 'utf8');
  vm.runInNewContext(source, {
    Page(page) { def = page; },
    getApp: () => app || { globalData: {} },
    getCurrentPages: () => [{ route: 'pages/home/home' }, { route: rel.replace(/\.js$/, '') }],
    wx,
    require(request) {
      if (request.startsWith('../../utils/')) return require(path.join(ROOT, 'utils', request.slice('../../utils/'.length)));
      return require(path.resolve(ROOT, 'pages', request));
    },
    console
  }, { filename: rel });
  assert.ok(def, `page definition should be registered: ${rel}`);
  return makePage(def);
}

global.getCurrentPages = () => [{ route: 'pages/home/home' }, { route: 'pages/soundbowl/soundbowl' }];

// ── 统一曲目目录：跨页别名归一、各页面投影与素材存在 ─────────────
const catalog = require('../utils/prototype-catalog');
const data = require('../utils/prototype-data');
const discovery = require('../utils/prototype-discovery');
const store = require('../utils/prototype-store');
const profile = require('../utils/prototype-profile');

assert.equal(catalog.normalizeTrackId('gui'), 'guixin');
assert.equal(catalog.normalizeTrackId('morning-bowl'), 'morning');
assert.equal(catalog.normalizeTrackId('morning-meditate'), 'morning');
assert.equal(catalog.normalizeTrackId('moon-water'), 'moonlight');
assert.equal(catalog.normalizeTrackId('focus-bowl'), 'focus-echo');
assert.equal(catalog.normalizeTrackId('  '), '');
assert.equal(catalog.normalizeTrackId('not-a-track'), '');
assert.equal(catalog.getTrack('bad'), null);
assert.equal(catalog.getTrack('gui').title, '宫音《归心》');
assert.equal(catalog.getTrack('jue-nature').title, '角音《林间轻响》');
assert.equal(catalog.DEFAULT_FAVORITE_IDS.join(','), 'guixin,morning,quiet-lamp');

assert.equal(data.featured.contentId, 'guixin');
assert.ok(data.exploreTracks.every(item => catalog.getTrack(item.contentId)), '探索曲目应指向统一目录');
assert.equal(data.exploreTracks.find(item => item.id === 'focus-echo').contentId, 'focus-echo');
assert.equal(data.stillWater.contentId, 'still-water');
for (const item of data.defaultFavorites) assert.ok(catalog.getTrack(item.id));
for (const key of discovery.collectionKeys()) {
  const view = discovery.collectionViewModel(key);
  assert.ok(view.heroTrackId && catalog.getTrack(view.heroTrackId), `${key} hero 应指向统一目录`);
  for (const track of view.tracks) {
    assert.ok(track.contentId && catalog.getTrack(track.contentId), `${key}/${track.id} 应指向统一目录`);
  }
}
for (const track of discovery.SEARCH_TRACKS) {
  assert.ok(track.contentId && catalog.getTrack(track.contentId), `${track.id} 应指向统一目录`);
}
for (const rel of [
  catalog.getTrack('guixin').cover, catalog.getTrack('guixin').thumbnail,
  catalog.getTrack('jue-nature').cover, catalog.getTrack('morning').thumbnail,
  catalog.getTrack('moonlight').thumbnail, catalog.getTrack('focus-echo').thumbnail,
  catalog.getTrack('candle-dream').thumbnail
]) assert.ok(fs.existsSync(path.join(ROOT, rel.slice(1))), `missing asset ${rel}`);

// ── 本机收藏：默认三条、跨页别名、持久化增删、清空保持空、旧 id 迁移 ──
{
  const wx = makeWx();
  global.wx = wx;
  assert.deepEqual(Array.from(store.readFavorites()), ['guixin', 'morning', 'quiet-lamp']);
  assert.equal(store.isFavorite('gui'), true, '搜索页 gui 应识别为已收藏宫音归心');
  assert.equal(store.isFavorite('morning-bowl'), true, '详情/搜索 morning-bowl 应识别为已收藏晨间清音');
  assert.equal(store.isFavorite('jue-nature'), false);
  assert.equal(store.favoriteCount(), 3);

  const added = store.toggleFavorite('jue-nature');
  assert.equal(added.favorited, true);
  assert.equal(added.changed, true);
  assert.equal(added.items[0].id, 'jue-nature');
  assert.equal(added.items[0].title, '角音《林间轻响》');
  assert.equal(added.items[0].meta, '8 分钟 · 林间轻响');
  assert.deepEqual(Array.from(wx.storage[store.FAVORITES_KEY]), ['jue-nature', 'guixin', 'morning', 'quiet-lamp']);
  assert.equal(store.favoriteCount(), 4);

  const removed = store.toggleFavorite('morning-bowl');
  assert.equal(removed.favorited, false);
  assert.equal(store.isFavorite('morning'), false);
  assert.equal(removed.items.some(item => item.id === 'morning'), false);

  // 历史页面 id 写入 storage 后，读取时归一、去重并转回 canonical 写入。
  wx.storage[store.FAVORITES_KEY] = ['gui', 'morning-bowl', 'morning', 'bad-id'];
  assert.deepEqual(Array.from(store.readFavorites()), ['guixin', 'morning']);
  assert.deepEqual(Array.from(store.writeFavorites(['gui', 'moon-water', 'moon-water'])), ['guixin', 'moonlight']);
  assert.deepEqual(Array.from(wx.storage[store.FAVORITES_KEY]), ['guixin', 'moonlight']);

  store.writeFavorites([]);
  assert.deepEqual(Array.from(store.readFavorites()), [], '用户清空收藏后不应回退默认三条');
  assert.equal(store.favoriteCount(), 0);
  assert.deepEqual(store.toggleFavorite('bad'), { favorited: false, changed: false, items: [] });
  assert.equal(store.resetFavorites().length, 3);
  assert.deepEqual(Array.from(store.readFavorites()), ['guixin', 'morning', 'quiet-lamp']);
}

// ── 本机最近聆听：统一 id、访问顺序、去重、上限与异常容错 ──────────
{
  const wx = makeWx();
  global.wx = wx;
  store.clearRecent();
  assert.deepEqual(Array.from(store.readRecentIds()), []);
  assert.equal(store.recordRecent('gui'), 'guixin');
  assert.equal(store.recordRecent('moon-water'), 'moonlight');
  assert.deepEqual(Array.from(store.readRecentIds()), ['moonlight', 'guixin']);
  assert.equal(store.recordRecent('guixin'), 'guixin');
  assert.deepEqual(Array.from(store.readRecentIds()), ['guixin', 'moonlight'], '重复试听应移到最前且不重复');
  assert.equal(store.recordRecent('unknown-id'), '');
  assert.deepEqual(Array.from(wx.storage[store.RECENT_KEY]), ['guixin', 'moonlight']);

  for (const id of ['morning', 'quiet-lamp', 'jue-nature', 'rain-bowl', 'focus-echo', 'candle-dream']) store.recordRecent(id);
  assert.equal(store.readRecentIds().length, store.RECENT_LIMIT);
  assert.equal(store.readRecentIds()[0], 'candle-dream');
  assert.equal(store.readRecentIds().includes('guixin'), false, '超过上限时移除最旧记录');
  store.clearRecent();
  assert.deepEqual(Array.from(store.readRecentIds()), []);

  // storage 抛错时不影响页面运行，回退安全默认。
  global.wx = {
    getStorageSync() { throw new Error('storage unavailable'); },
    setStorageSync() { throw new Error('storage unavailable'); }
  };
  assert.deepEqual(Array.from(store.readFavorites()), ['guixin', 'morning', 'quiet-lamp']);
  assert.deepEqual(Array.from(store.readRecentIds()), []);
  assert.equal(store.recordRecent('gui'), 'guixin');
}

// ── 搜索“最近聆听”：默认样稿回退、实际试听覆盖与统一映射 ──────────
{
  const wx = makeWx();
  global.wx = wx;
  assert.deepEqual(Array.from(discovery.searchTracks('', '').map(x => x.id)), ['gui', 'morning-bowl']);
  store.recordRecent('gui');
  store.recordRecent('moon-water');
  assert.deepEqual(Array.from(discovery.searchTracks('', '').map(x => x.id)), ['moon-water', 'gui']);
  assert.deepEqual(Array.from(discovery.searchTracks('商', '').map(x => x.id)), ['rain-bowl', 'focus-bowl'], '显式搜索仍只走本地筛选');
  assert.deepEqual(Array.from(discovery.searchTracks('', '睡前').map(x => x.id)), ['moon-water', 'candle-dream']);
  store.recordRecent('quiet-lamp');
  assert.deepEqual(Array.from(discovery.searchTracks('', '').map(x => x.id)), ['moon-water', 'gui'], '非搜索目录曲目不污染最近聆听列表');
  store.clearRecent();
}

// ── 详情页：收藏心与收藏 tab 共用存储，试听开始写入最近聆听 ──────────
{
  const wx = makeWx();
  global.wx = wx;
  store.resetFavorites();
  store.clearRecent();
  const app = { globalData: { surveyPreset: { goalKey: 'x' }, emotionPreset: null } };

  const soundbowl = makePage(discovery.createDetailPageDefinition('soundbowl', app));
  soundbowl.onLoad();
  assert.equal(soundbowl.data.hearted, false, '宫音详情爱心默认按 OpenPencil 29 为空心');
  soundbowl.toggleFavorite();
  assert.equal(soundbowl.data.hearted, true);
  assert.equal(store.isFavorite('guixin'), true);
  assert.match(wx.toasts[wx.toasts.length - 1].title, /已收藏/);
  soundbowl.toggleFavorite();
  assert.equal(soundbowl.data.hearted, false);
  assert.equal(store.isFavorite('guixin'), false);
  assert.equal(store.favoriteItems().some(item => item.id === 'guixin'), false);
  assert.equal(wx.toasts[wx.toasts.length - 1].title, '已取消收藏');
  soundbowl.toggleFavorite();
  assert.equal(soundbowl.data.hearted, true);
  assert.equal(store.isFavorite('guixin'), true);
  assert.match(wx.toasts[wx.toasts.length - 1].title, /已收藏/);
  soundbowl.toggleHero();
  assert.equal(store.readRecentIds()[0], 'guixin');
  assert.equal(soundbowl.data.heroPlaying, true);
  soundbowl.toggleHero();
  assert.equal(soundbowl.data.heroPlaying, false, '再次点按应暂停而非重复记录');
  soundbowl.toggleTrack({ currentTarget: { dataset: { id: 'focus-bowl' } } });
  assert.equal(store.readRecentIds()[0], 'focus-echo');
  soundbowl.toggleTrack({ currentTarget: { dataset: { id: 'focus-bowl' } } });
  assert.equal(store.readRecentIds()[0], 'focus-echo');
  soundbowl.onHide();
  soundbowl.onUnload();

  const nature = makePage(discovery.createDetailPageDefinition('natural', app));
  nature.onLoad();
  assert.equal(nature.data.hearted, false, '非默认收藏曲目应为空心');
  nature.toggleFavorite();
  assert.equal(nature.data.hearted, true);
  assert.equal(store.isFavorite('jue-nature'), true);
  assert.equal(store.favoriteItems()[0].title, '角音《林间轻响》');
  assert.match(wx.toasts[wx.toasts.length - 1].title, /已收藏/);
  nature.toggleTrack({ currentTarget: { dataset: { id: 'moon-water' } } });
  assert.equal(store.readRecentIds()[0], 'moonlight', 'moon-water 试听应归一记录为 moonlight');
  nature.onUnload();

  // 从收藏页移除后，再次进入详情页（onShow 刷新）应回显空心。
  store.removeFavorite('jue-nature');
  const reopened = makePage(discovery.createDetailPageDefinition('natural', app));
  reopened.onLoad();
  assert.equal(reopened.data.hearted, false);
  reopened.onShow();
  assert.equal(reopened.data.hearted, false);
  reopened.onUnload();
}

// ── 页面接线：搜索最近、搜索试听、首页推荐试听、收藏页试听/移除 ─────
{
  const wx = makeWx();
  global.wx = wx;
  store.resetFavorites();
  store.clearRecent();
  store.recordRecent('moonlight');

  const search = loadPage('pages/search/search.js', wx, { globalData: {} });
  search.onLoad();
  assert.deepEqual(Array.from(search.data.results.map(x => x.id)), ['moon-water']);
  search.onShow();
  assert.deepEqual(Array.from(search.data.results.map(x => x.id)), ['moon-water']);
  search.onSearchInput({ detail: { value: '商' } });
  assert.deepEqual(Array.from(search.data.results.map(x => x.id)), ['rain-bowl', 'focus-bowl']);
  store.recordRecent('guixin');
  search.onShow();
  assert.equal(search.data.query, '商', '筛选态 onShow 不应清空输入');
  assert.deepEqual(Array.from(search.data.results.map(x => x.id)), ['rain-bowl', 'focus-bowl']);
  search.toggleTrack({ currentTarget: { dataset: { id: 'focus-bowl' } } });
  assert.equal(store.readRecentIds()[0], 'focus-echo');
  search.toggleTrack({ currentTarget: { dataset: { id: 'focus-bowl' } } });
  search.clearSearch();
  assert.deepEqual(Array.from(search.data.results.map(x => x.id)), ['focus-bowl', 'gui', 'moon-water']);
  search.onHide();
  search.onUnload();

  store.clearRecent();
  const home = loadPage('pages/home/home.js', wx, { globalData: {} });
  home.onLoad();
  home.toggleFeatured();
  assert.equal(store.readRecentIds()[0], 'guixin');
  home.toggleFeatured();
  assert.equal(store.readRecentIds().length, 1);
  home.goFeatured();
  assert.equal(wx.calls.includes('navigateTo:/pages/soundbowl/soundbowl'), true, '今日推荐卡片应能进入五音颂钵详情');
  home.onUnload();

  store.clearRecent();
  const favorites = loadPage('pages/favorites/favorites.js', wx, { globalData: {} });
  favorites.onLoad();
  favorites.onShow();
  assert.deepEqual(Array.from(favorites.data.favorites.map(x => x.id)), ['guixin', 'morning', 'quiet-lamp']);
  favorites.toggleTrack({ currentTarget: { dataset: { id: 'morning' } } });
  assert.equal(store.readRecentIds()[0], 'morning');
  const pausesBeforeOtherRemoval = wx.calls.filter(x => x === 'pause').length;
  favorites.removeFavorite({ currentTarget: { dataset: { id: 'quiet-lamp' } } });
  assert.deepEqual(Array.from(favorites.data.favorites.map(x => x.id)), ['guixin', 'morning']);
  assert.equal(favorites.data.activeTrackId, 'morning', '移除其他收藏不应打断正在播放的曲目');
  assert.equal(wx.calls.filter(x => x === 'pause').length, pausesBeforeOtherRemoval);
  favorites.removeFavorite({ currentTarget: { dataset: { id: 'morning' } } });
  assert.deepEqual(Array.from(favorites.data.favorites.map(x => x.id)), ['guixin']);
  assert.equal(favorites.data.activeTrackId, '', '移除正在试听的曲目才停止播放');
  assert.equal(store.isFavorite('morning'), false);
  assert.equal(wx.toasts[wx.toasts.length - 1].title, '已取消收藏');
  favorites.onHide();
  favorites.onUnload();

  store.clearRecent();
  const explore = loadPage('pages/explore/explore.js', wx, { globalData: {} });
  explore.onLoad();
  explore.onShow();
  explore.toggleTrack({ currentTarget: { dataset: { id: 'morning' } } });
  assert.equal(store.readRecentIds()[0], 'morning');
  explore.toggleTrack({ currentTarget: { dataset: { id: 'morning' } } });
  explore.selectFilter({ currentTarget: { dataset: { key: 'focus' } } });
  assert.deepEqual(Array.from(explore.data.tracks.map(item => item.id)), ['focus-echo']);
  explore.toggleTrack({ currentTarget: { dataset: { id: 'focus-echo' } } });
  assert.equal(store.readRecentIds()[0], 'focus-echo');
  explore.onHide();
  explore.onUnload();

  store.clearRecent();
  const nature = loadPage('pages/nature/nature.js', wx, { globalData: {} });
  nature.onLoad();
  nature.onShow();
  nature.playItem({ currentTarget: { dataset: { id: 'stream' } } });
  assert.deepEqual(Array.from(store.readRecentIds()), [], '自然场景入口不计入曲目最近聆听');
  nature.playItem({ currentTarget: { dataset: { id: 'stream' } } });
  nature.playItem({ currentTarget: { dataset: { id: 'still-water' } } });
  assert.equal(store.readRecentIds()[0], 'still-water');
  nature.onHide();
  nature.onUnload();
}

// ── 我的页概览：最近方案优先级与分钟归一化 ─────────────────────────
{
  assert.equal(profile.normalizePlanLabel('20 分钟'), '20 分钟');
  assert.equal(profile.normalizePlanLabel('5分钟'), '5 分钟');
  assert.equal(profile.normalizePlanLabel('30'), '30 分钟');
  assert.equal(profile.normalizePlanLabel('invalid'), '');
  const overview = profile.latestPlanLabel(
    { globalData: { preferences: { duration: '45 分钟' }, plan: { durationText: '20 分钟' } } },
    [{ durationMinutes: 10 }]
  );
  assert.equal(overview, '45 分钟');
  assert.equal(profile.latestPlanLabel({ globalData: { plan: { durationText: '30 分钟' } } }, []), '30 分钟');
  assert.equal(profile.latestPlanLabel({ globalData: {} }, [{ durationMinutes: 20 }]), '20 分钟');
  assert.equal(profile.latestPlanLabel({ globalData: {} }, []), '10 分钟');
}

// ── 纯本地边界：新增/修改的脚本不得请求后端、旧 api 或硬件 ─────────
for (const file of [
  'utils/prototype-catalog.js', 'utils/prototype-profile.js', 'utils/prototype-store.js',
  'utils/prototype-data.js', 'utils/prototype-discovery.js',
  'pages/home/home.js', 'pages/explore/explore.js', 'pages/favorites/favorites.js',
  'pages/nature/nature.js', 'pages/search/search.js', 'pages/profile/profile.js'
]) {
  const source = fs.readFileSync(path.join(ROOT, file), 'utf8');
  for (const banned of ['wx.request', 'wx.uploadFile', 'wx.downloadFile', 'wx.connectSocket', 'openBluetoothAdapter', 'utils/api', 'api.js', 'backend_heart']) {
    assert.ok(!source.includes(banned), `${file} 不应包含 ${banned}`);
  }
}

delete global.wx;
delete global.getCurrentPages;
console.log('PASS: unified local catalog, persistent favorites, recent listens across pages, profile overview and backend-free boundary');
