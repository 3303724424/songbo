const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const util = require('../utils/prototype-discovery');
const app = { globalData: { surveyPreset: { goalKey: 'x' }, emotionPreset: null } };

function makeWx() {
  const calls = [];
  const toasts = [];
  const audio = {
    src: '', loop: false, volume: 1,
    onEnded() {}, onError() {}, play() { calls.push('play'); }, pause() { calls.push('pause'); },
    stop() { calls.push('stop'); }, seek(v) { calls.push(`seek:${v}`); }, destroy() { calls.push('destroy'); }
  };
  return {
    calls, toasts, audio,
    getSystemInfoSync: () => ({ statusBarHeight: 44 }),
    createInnerAudioContext: () => audio,
    showToast(opts) { toasts.push(opts); calls.push(`toast:${opts.title}`); },
    navigateTo(opts) { calls.push(`navigateTo:${opts.url}`); },
    navigateBack() { calls.push('navigateBack'); },
    switchTab(opts) { calls.push(`switchTab:${opts.url}`); },
    reLaunch(opts) { calls.push(`reLaunch:${opts.url}`); },
    request() { throw new Error('discovery pages must not call wx.request'); }
  };
}

function loadPage(file, wx) {
  let def;
  const runtime = {
    Page(p) { def = p; }, getApp: () => app, getCurrentPages: () => [{ route: 'pages/home/home' }, { route: file }],
    wx, require: request => {
      if (request.startsWith('../../utils/')) return require(path.join(__dirname, '..', 'utils', request.slice('../../utils/'.length)));
      return require(path.resolve(__dirname, '../pages', request));
    },
    console
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../pages', file), 'utf8'), runtime, { filename: file });
  return { ...def, data: JSON.parse(JSON.stringify(def.data)), setData(v) { this.data = { ...this.data, ...v }; } };
}

// ── 目录、素材与搜索纯函数 ─────────────────────────────────────
assert.deepEqual(Array.from(util.collectionKeys()), ['soundbowl', 'natural', 'meditation']);
for (const key of util.collectionKeys()) {
  const view = util.collectionViewModel(key);
  assert.ok(view.navTitle && view.title && view.subtitle && view.sectionTitle);
  assert.equal(view.tracks.length, 2);
  assert.ok(fs.existsSync(path.join(__dirname, '..', view.heroImage.slice(1))), `missing hero ${view.heroImage}`);
  for (const track of view.tracks) {
    assert.equal(track.playing, false);
    assert.ok(fs.existsSync(path.join(__dirname, '..', track.image.slice(1))), `missing thumb ${track.image}`);
  }
}
assert.equal(util.collectionViewModel('missing'), null);
assert.equal(util.collectionViewModel('soundbowl').title, '宫音《归心》');
assert.equal(util.collectionViewModel('natural').tracks[0].title, '商音《雨后清音》');
assert.equal(util.collectionViewModel('meditation').tracks[0].title, '羽音《烛光入梦》');
assert.ok(fs.existsSync(path.join(__dirname, '../assets/prototype/icons/search-line.svg')));
for (const track of util.SEARCH_TRACKS) {
  assert.ok(fs.existsSync(path.join(__dirname, '..', track.image.slice(1))), `missing search thumb ${track.image}`);
}

assert.deepEqual(Array.from(util.searchTracks('', '').map(x => x.id)), ['gui', 'morning-bowl']);
assert.deepEqual(Array.from(util.searchTracks('宫', '').map(x => x.id)), ['gui']);
assert.deepEqual(Array.from(util.searchTracks('商', '').map(x => x.id)), ['rain-bowl', 'focus-bowl']);
assert.deepEqual(Array.from(util.searchTracks('羽', '').map(x => x.id)), ['moon-water', 'candle-dream']);
assert.deepEqual(Array.from(util.searchTracks('', '清晨').map(x => x.id)), ['morning-bowl', 'jue-nature', 'rain-bowl']);
assert.deepEqual(Array.from(util.searchTracks('', '睡前').map(x => x.id)), ['moon-water', 'candle-dream']);
assert.deepEqual(Array.from(util.searchTracks('', '专注').map(x => x.id)), ['focus-bowl']);
assert.deepEqual(Array.from(util.searchTracks('', '放松').map(x => x.id)), ['gui', 'morning-bowl', 'jue-nature', 'rain-bowl']);
assert.deepEqual(Array.from(util.searchTracks('羽', '睡前').map(x => x.id)), ['moon-water', 'candle-dream']);
assert.deepEqual(Array.from(util.searchTracks('羽', '专注')), []);
assert.deepEqual(Array.from(util.searchTracks('完全不存在', '')), []);
assert.deepEqual(Array.from(util.searchTracks('  宫  ', '')).map(x => x.id), ['gui']);
assert.deepEqual(Array.from(util.searchTracks('', '不存在的场景').map(x => x.id)), ['gui', 'morning-bowl'], '非法 chip 按无筛选处理');

assert.equal(util.EMOTIONS.length, 5);
assert.equal(util.EMOTION_COPY.cta, '五音定制   ·   开始匹配');
assert.equal(util.EMOTION_COPY.note, '进入问卷后，仍可修改你的选择。');
assert.deepEqual(Array.from(util.emotionOptions('worry').map(x => x.selected)), [false, false, true, false, false]);
assert.equal(util.normalizeEmotion('anger'), 'anger');
assert.equal(util.normalizeEmotion('bad'), 'worry');
assert.equal(util.DEFAULT_EMOTION, 'worry');
assert.equal(util.FIVE_TONES.length, 5);
assert.deepEqual(Array.from(util.FIVE_TONES.map(x => x.right)), ['归心', '专注回声', '林间轻响', '晨间清音', '月色微光']);
assert.equal(util.infoViewModel('about').heading, '让声音回归自然');
assert.equal(util.infoViewModel('about').navTitle, '关于钵语知心');
assert.equal(util.infoViewModel('knowledge').heading, '听见五音');
assert.equal(util.infoViewModel('knowledge').panelTitle, '五音与五志');
assert.match(util.infoViewModel('about').disclaimer, /不用于医疗诊断/);
assert.equal(util.infoViewModel('bad'), null);

// ── 详情页工厂：试听、收藏、问卷入口 ────────────────────────────
global.getCurrentPages = () => [{ route: 'pages/home/home' }, { route: 'pages/soundbowl/soundbowl' }];
{
  const wx = makeWx(); global.wx = wx;
  const def = util.createDetailPageDefinition('soundbowl', app);
  const page = { ...def, data: JSON.parse(JSON.stringify(def.data)), setData(v) { this.data = { ...this.data, ...v }; } };
  page.onLoad();
  assert.equal(page.data.statusBarHeight, 44);
  assert.equal(page.data.view.title, '宫音《归心》');
  assert.equal(page.data.view.heroTrackId, 'guixin');
  assert.equal(page.data.tracks.length, 2);
  assert.equal(page.data.tracks[0].contentId, 'morning');
  assert.equal(page.data.heroPlaying, false);
  assert.equal(page.data.hearted, false, '详情页爱心默认按原型为空心，不因收藏页样稿列表而预选');
  page.toggleHero();
  assert.equal(page.data.heroPlaying, true);
  assert.equal(wx.calls.includes('play'), true);
  assert.equal(wx.audio.src, '/assets/audio/bowl-gong.mp3', '宫音 hero 应播放宫音示例');
  page.toggleHero();
  assert.equal(page.data.heroPlaying, false);
  page.toggleTrack({ currentTarget: { dataset: { id: 'morning-bowl' } } });
  assert.equal(page.data.tracks[0].playing, true);
  assert.equal(page.data.tracks[1].playing, false);
  assert.equal(page.data.activeTrackId, 'soundbowl-morning-bowl');
  assert.equal(wx.audio.src, '/assets/audio/bowl-zhi.mp3', '列表第一首应播放徵音槽位，而非回退宫音');
  page.toggleTrack({ currentTarget: { dataset: { id: 'focus-bowl' } } });
  assert.equal(page.data.tracks[0].playing, false);
  assert.equal(page.data.tracks[1].playing, true);
  assert.equal(wx.audio.src, '/assets/audio/bowl-shang.mp3', '列表第二首应播放商音槽位');
  page.toggleFavorite();
  assert.equal(page.data.hearted, true);
  assert.equal(wx.toasts[wx.toasts.length - 1].title, '已收藏');
  page.toggleFavorite();
  assert.equal(page.data.hearted, false);
  assert.equal(wx.toasts[wx.toasts.length - 1].title, '已取消收藏');
  page.toggleFavorite();
  assert.equal(page.data.hearted, true);
  assert.match(wx.toasts[wx.toasts.length - 1].title, /已收藏/);
  page.onShow();
  assert.equal(page.data.hearted, true);
  page.goSurvey();
  assert.equal(app.globalData.surveyPreset, null);
  assert.equal(wx.calls.includes('navigateTo:/pages/devices/devices?flow=survey'), true);
  page.onHide();
  assert.equal(wx.calls[wx.calls.length - 1], 'pause');
  page.onUnload();
  assert.equal(wx.calls[wx.calls.length - 1], 'destroy');
}

// ── 搜索页：默认最近、输入/场景组合筛选、清空、空结果、试听 ──────
{
  const wx = makeWx(); global.wx = wx;
  require('../utils/prototype-store').clearRecent();
  const page = loadPage('search/search.js', wx);
  page.onLoad();
  assert.equal(page.data.statusBarHeight, 44);
  assert.equal(page.data.results.length, 2);
  assert.equal(page.data.listTitle, '最近聆听');
  assert.equal(page.data.empty, false);
  page.onSearchInput({ detail: { value: '商' } });
  assert.deepEqual(Array.from(page.data.results.map(x => x.id)), ['rain-bowl', 'focus-bowl']);
  assert.equal(page.data.listTitle, '搜索结果');
  page.tapChip({ currentTarget: { dataset: { label: '清晨' } } });
  assert.deepEqual(Array.from(page.data.results.map(x => x.id)), ['rain-bowl']);
  assert.equal(page.data.chips.find(c => c.label === '清晨').active, true);
  page.onSearchInput({ detail: { value: '完全不存在' } });
  assert.equal(page.data.results.length, 0);
  assert.equal(page.data.empty, true);
  page.clearSearch();
  assert.equal(page.data.query, '');
  assert.equal(page.data.activeChip, '');
  assert.equal(page.data.results.length, 2);
  assert.equal(page.data.listTitle, '最近聆听');
  page.tapChip({ currentTarget: { dataset: { label: '睡前' } } });
  assert.deepEqual(Array.from(page.data.results.map(x => x.id)), ['moon-water', 'candle-dream']);
  page.tapChip({ currentTarget: { dataset: { label: '睡前' } } });
  assert.equal(page.data.activeChip, '');
  assert.equal(page.data.results.length, 2);
  page.toggleTrack({ currentTarget: { dataset: { id: 'gui' } } });
  assert.equal(page.data.results.find(x => x.id === 'gui').playing, true);
  // 搜索结果把正在试听的曲目筛掉时，必须同时停止音频并清空播放高亮，避免“隐身播放”。
  const pausesBefore = wx.calls.filter(x => x === 'pause').length;
  page.onSearchInput({ detail: { value: '商' } });
  assert.deepEqual(Array.from(page.data.results.map(x => x.id)), ['rain-bowl', 'focus-bowl']);
  assert.equal(page.data.activeTrackId, '');
  assert.equal(page.data.results.some(x => x.playing), false);
  assert.equal(wx.calls.filter(x => x === 'pause').length, pausesBefore + 1);
  page.clearSearch();
  page.toggleTrack({ currentTarget: { dataset: { id: 'gui' } } });
  assert.equal(page.data.results.find(x => x.id === 'gui').playing, true);
  page.toggleTrack({ currentTarget: { dataset: { id: 'gui' } } });
  assert.equal(page.data.results.find(x => x.id === 'gui').playing, false);
  page.onHide();
  page.onUnload();
}

// ── 此刻想要：默认思·宫，可换选，进入问卷不伪造预选映射 ─────────
{
  const wx = makeWx();
  const page = loadPage('emotion/emotion.js', wx);
  app.globalData.emotionPreset = null;
  app.globalData.surveyPreset = { old: true };
  page.onLoad();
  assert.equal(page.data.selectedId, 'worry');
  assert.equal(page.data.options.find(x => x.selected).tag, '思 · 宫');
  page.chooseEmotion({ currentTarget: { dataset: { id: 'anger' } } });
  assert.equal(page.data.selectedId, 'anger');
  assert.equal(page.data.options.find(x => x.selected).line, '心里有点烦，想松一口气');
  page.chooseEmotion({ currentTarget: { dataset: { id: 'bad' } } });
  assert.equal(page.data.selectedId, 'worry');
  page.chooseEmotion({ currentTarget: { dataset: { id: 'sad' } } });
  page.startMatching();
  assert.equal(app.globalData.emotionPreset, 'sad');
  assert.equal(app.globalData.surveyPreset.emotionId, 'sad');
  assert.equal(app.globalData.surveyPreset.directionId, 'relax');
  assert.equal(wx.calls.includes('navigateTo:/pages/devices/devices?flow=survey'), true);
  page.goBack();
  assert.equal(wx.calls.includes('navigateBack'), true);
}

// ── 关于 / 五音小知识 ─────────────────────────────────────────
for (const [file, heading, title] of [['about/about.js', '让声音回归自然', '关于钵语知心'], ['knowledge/knowledge.js', '听见五音', '五音小知识']]) {
  const wx = makeWx();
  const page = loadPage(file, wx);
  page.onLoad();
  assert.equal(page.data.statusBarHeight, 44);
  assert.equal(page.data.view.heading, heading);
  assert.equal(page.data.view.navTitle, title);
  assert.equal(page.data.view.tones.length, 5);
  page.goHome();
  assert.equal(wx.calls.includes('switchTab:/pages/home/home'), true);
  page.goBack();
  assert.equal(wx.calls.includes('navigateBack'), true);
}

// ── 路由与入口接线、无旧占位 toast、无网络/后端依赖 ────────────
const appJson = JSON.parse(fs.readFileSync(path.join(__dirname, '../app.json'), 'utf8'));
for (const route of ['pages/soundbowl/soundbowl', 'pages/natural-sounds/natural-sounds', 'pages/meditation/meditation', 'pages/search/search', 'pages/emotion/emotion', 'pages/about/about', 'pages/knowledge/knowledge']) {
  assert.ok(appJson.pages.includes(route), `app.json missing ${route}`);
  const dir = route.split('/')[1];
  for (const ext of ['.js', '.json', '.wxml', '.wxss']) assert.ok(fs.existsSync(path.join(__dirname, '../pages', dir, dir + ext)), `missing ${route}${ext}`);
}
const homeJs = fs.readFileSync(path.join(__dirname, '../pages/home/home.js'), 'utf8');
for (const route of ['/pages/search/search', '/pages/natural-sounds/natural-sounds', '/pages/soundbowl/soundbowl', '/pages/meditation/meditation', '/pages/knowledge/knowledge', '/pages/emotion/emotion']) {
  assert.ok(homeJs.includes(route), `home should navigate to ${route}`);
}
assert.ok(!homeJs.includes('后续批次'), '旧发现类占位提示应已替换');
assert.ok(fs.readFileSync(path.join(__dirname, '../pages/home/home.wxml'), 'utf8').includes('bindtap="goEmotion"'));
const profileJs = fs.readFileSync(path.join(__dirname, '../pages/profile/profile.js'), 'utf8');
assert.ok(profileJs.includes("wx.navigateTo({ url: '/pages/about/about' })"));
assert.ok(!profileJs.includes('关于页将在后续批次开放'));
for (const rel of ['../utils/prototype-discovery.js', '../pages/search/search.js', '../pages/emotion/emotion.js', '../pages/about/about.js', '../pages/knowledge/knowledge.js']) {
  const source = fs.readFileSync(path.join(__dirname, rel), 'utf8');
  for (const banned of ['wx.request', 'utils/api', 'openBluetoothAdapter', '/api/devices']) assert.ok(!source.includes(banned), `${rel} 不应包含 ${banned}`);
}
console.log('PASS: prototype discovery collections, local preview/favorite, search filters, five-emotion scene, about/knowledge pages and route wiring');
