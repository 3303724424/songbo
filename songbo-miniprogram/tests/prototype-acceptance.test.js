const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.join(__dirname, '..');
const catalog = require('../utils/prototype-catalog');
const data = require('../utils/prototype-data');
const discovery = require('../utils/prototype-discovery');
const survey = require('../utils/prototype-survey');
const persistence = require('../utils/prototype-persistence');
const { createPreviewController } = require('../utils/prototype-preview');

// ── 路由与全局样式：仅 18 个原型路由，旧样式不再污染 ──────────────
const appConfig = JSON.parse(fs.readFileSync(path.join(ROOT, 'app.json'), 'utf8'));
const expectedRoutes = [
  'pages/home/home', 'pages/explore/explore', 'pages/nature/nature', 'pages/favorites/favorites', 'pages/profile/profile',
  'pages/records/records', 'pages/survey/survey', 'pages/devices/devices', 'pages/plan/plan', 'pages/listening/listening',
  'pages/soundbowl/soundbowl', 'pages/natural-sounds/natural-sounds', 'pages/meditation/meditation', 'pages/search/search',
  'pages/emotion/emotion', 'pages/about/about', 'pages/knowledge/knowledge', 'pages/review/review'
];
assert.deepEqual(Array.from(appConfig.pages).sort(), expectedRoutes.slice().sort());
for (const legacy of ['preferences', 'player', 'article', 'experience', 'splash']) {
  assert.equal(appConfig.pages.includes(`pages/${legacy}/${legacy}`), false, `旧页 ${legacy} 不应继续注册`);
}
const appWxss = fs.readFileSync(path.join(ROOT, 'app.wxss'), 'utf8');
for (const polluted of ['.player-page', '.device-icon', '.player-page .eyebrow', '.card-title']) {
  assert.equal(appWxss.includes(polluted), false, `app.wxss 不应包含旧样式 ${polluted}`);
}
assert.ok(fs.existsSync(path.join(ROOT, 'utils/prototype-persistence.js')));

// ── 目录/缩略图/探索冥想与原稿一致 ──────────────────────────────
assert.equal(catalog.getTrack('guixin').thumbnail, '/assets/prototype/audio-still-water.jpg');
assert.equal(catalog.getTrack('guixin').cover, '/assets/prototype/audio-still-water.jpg');
assert.equal(catalog.getTrack('quiet-lamp').thumbnail, '/assets/prototype/audio-quiet.jpg');
assert.equal(catalog.getTrack('candle-dream').thumbnail, '/assets/prototype/audio-morning.jpg');
assert.equal(catalog.getTrack('morning').thumbnail, '/assets/prototype/audio-morning.jpg');
for (const id of catalog.allTrackIds()) {
  const track = catalog.getTrack(id);
  assert.ok(fs.existsSync(path.join(ROOT, track.thumbnail.slice(1))), `missing thumbnail ${track.thumbnail}`);
  assert.ok(fs.existsSync(path.join(ROOT, track.cover.slice(1))), `missing cover ${track.cover}`);
  assert.ok(fs.existsSync(path.join(ROOT, track.audio.slice(1))), `missing audio ${track.audio}`);
}
for (const key of discovery.collectionKeys()) {
  const view = discovery.collectionViewModel(key);
  assert.ok(fs.existsSync(path.join(ROOT, view.heroImage.slice(1))), `missing hero ${view.heroImage}`);
  assert.ok(!view.heroImage.includes('/assets/cover-'), '详情页不应再引用旧替换图');
  for (const track of view.tracks) assert.ok(fs.existsSync(path.join(ROOT, track.image.slice(1))));
}
assert.equal(discovery.COLLECTIONS.meditation.tracks[0].image, '/assets/prototype/audio-morning.jpg');
assert.equal(discovery.COLLECTIONS.soundbowl.heroImage, '/assets/prototype/original/hero-soundbowl.jpg');
for (const item of discovery.SEARCH_TRACKS) {
  assert.ok(fs.existsSync(path.join(ROOT, item.image.slice(1))), `missing search image ${item.image}`);
  assert.ok(!item.image.includes('/assets/cover-'), '搜索不应引用旧替换图');
}
assert.deepEqual(Array.from(data.filterExploreTracks('meditate').map(x => x.title)), ['羽音《一盏安静》', '羽音《烛光入梦》', '羽音《月色微光》']);
assert.deepEqual(Array.from(data.filterExploreTracks('all').map(x => x.title)), ['徵音《晨间清音》', '羽音《月色微光》', '商音《专注回声》']);
assert.deepEqual(Array.from(data.natureItems.map(x => x.title)), ['林间溪流', '风过树梢', '细雨落花']);
for (const item of data.profileEntries) {
  assert.ok(item.icon && fs.existsSync(path.join(ROOT, item.icon.slice(1))), `missing profile icon ${item.icon}`);
}
for (const item of data.quickGoals) assert.ok(fs.existsSync(path.join(ROOT, item.icon.slice(1))));
for (const item of data.categories) assert.ok(fs.existsSync(path.join(ROOT, item.cover.slice(1))));
for (const name of ['home-forest.jpg', 'home-title-art.png', 'home-title-en.png', 'home-subtitle.png', 'home-logo.png', 'home-match.jpg', 'home-featured.jpg', 'hero-water.jpg', 'hero-review.jpg', 'hero-archive.jpg', 'hero-explore.jpg', 'hero-flowers.jpg']) {
  assert.ok(fs.existsSync(path.join(ROOT, 'assets/prototype/original', name)), `missing original asset ${name}`);
}

// ── 试听音源按曲目区分；初始化/播放异常不向页面冒泡 ───────────────
const audioIds = ['q8-low', 'q8-warm', 'q8-clear', 'gui', 'morning', 'quiet-lamp', 'candle-dream', 'still-water', 'june-invalid'];
const resolved = audioIds.map(id => data.audioForPreviewId(id));
assert.equal(new Set(resolved.slice(0, 8)).size >= 5, true, '试听映射应产生多种音源而非全部同一轨');
assert.equal(data.audioForPreviewId('q8-low'), '/assets/audio/q8-low.mp3');
assert.equal(data.audioForPreviewId('q8-warm'), '/assets/audio/q8-warm.mp3');
assert.equal(data.audioForPreviewId('q8-clear'), '/assets/audio/q8-clear.mp3');
assert.equal(data.audioForPreviewId('quiet-lamp'), '/assets/audio/bowl-yu.mp3');
assert.equal(data.audioForPreviewId('candle-dream'), '/assets/audio/bowl-yu.mp3');
assert.equal(data.audioForPreviewId('still-water'), '/assets/audio/bowl-gong.mp3');
assert.equal(data.audioForPreviewId('stream'), '/assets/audio/nature-stream.mp3');
assert.equal(data.audioForPreviewId('wind'), '/assets/audio/nature-wind.mp3');
assert.equal(data.audioForPreviewId('rain'), '/assets/audio/nature-rain.mp3');
for (const id of ['bowl-gong', 'bowl-jue', 'bowl-yu', 'bowl-shang', 'bowl-zhi', 'q8-low', 'q8-warm', 'q8-clear', 'guide-morning', 'guide-moon', 'guide-fire', 'nature-stream', 'nature-wind', 'nature-rain']) {
  assert.ok(fs.existsSync(path.join(ROOT, 'assets/audio', `${id}.mp3`)), `missing audio clip ${id}`);
}
const mp3Hashes = fs.readdirSync(path.join(ROOT, 'assets/audio')).map(name => fs.readFileSync(path.join(ROOT, 'assets/audio', name)));
assert.equal(new Set(mp3Hashes.map(buf => buf.toString('base64'))).size, mp3Hashes.length, '每个音频片段应内容不同');

{
  let errorCount = 0;
  const wxError = { createInnerAudioContext() { throw new Error('AUDIO_INIT_FAIL'); } };
  global.wx = wxError;
  const failing = createPreviewController(() => {}, () => { errorCount += 1; });
  assert.doesNotThrow(() => failing.toggle('gui'));
  assert.equal(errorCount, 1);
  failing.destroy();
}
{
  const played = [];
  const audio = {
    src: '', loop: false, volume: 1, _ended: null, _error: null,
    onEnded(fn) { this._ended = fn; }, onError(fn) { this._error = fn; },
    play() { played.push(this.src); }, pause() {}, stop() {}, seek() {}, destroy() {}
  };
  global.wx = { createInnerAudioContext: () => audio };
  const controller = createPreviewController(() => {}, () => { throw new Error('unexpected error'); });
  assert.equal(controller.toggle('gui'), true);
  assert.equal(controller.getSrc(), '/assets/audio/bowl-gong.mp3');
  assert.equal(controller.toggle('morning-bowl'), true);
  assert.equal(controller.getSrc(), '/assets/audio/bowl-zhi.mp3');
  assert.deepEqual(Array.from(played), ['/assets/audio/bowl-gong.mp3', '/assets/audio/bowl-zhi.mp3']);
  assert.equal(controller.toggle('morning-bowl'), false);
  controller.destroy();
}

// ── 五志预选进入 Q1，可修改，草稿保留情绪 ────────────────────────
for (const emotion of ['anger', 'joy', 'worry', 'sad', 'fear']) {
  const preset = survey.EMOTION_PRESETS[emotion];
  assert.ok(preset && survey.DIRECTION_BY_ID[preset.directionId]);
  assert.equal(survey.directionForEmotion(emotion), preset.directionId);
  const draft = survey.createDraft({ emotionId: emotion });
  assert.equal(draft.answers.Q1, preset.directionId);
  assert.equal(draft.emotionId, emotion);
  assert.equal(draft.entryPreset, true);
  assert.equal(survey.directionForPreset({ emotionId: emotion }), preset.directionId);
  const restored = survey.restoreDraft(JSON.parse(JSON.stringify({ ...draft, step: 1 })));
  assert.equal(restored.emotionId, emotion);
}
const emotionDraft = survey.createDraft({ emotionId: 'anger' });
emotionDraft.answers.Q1 = 'focus';
assert.equal(emotionDraft.answers.Q1, 'focus', '带入 Q1 后仍可修改方向');
assert.equal(survey.directionForEmotion('bad'), '');

// ── 本地状态持久化：设备/方案/问卷选择/会话恢复；写失败返回 false ──
{
  const storage = {};
  global.wx = {
    getStorageSync(key) { return Object.prototype.hasOwnProperty.call(storage, key) ? JSON.parse(JSON.stringify(storage[key])) : ''; },
    setStorageSync(key, value) { storage[key] = JSON.parse(JSON.stringify(value)); },
    removeStorageSync(key) { delete storage[key]; }
  };
  assert.equal(persistence.saveDevices({ connected: true, simulated: true, consent: true, synced: true, battery: 86 }), true);
  assert.equal(persistence.savePlan({ guideId: 'moon', bathMinutes: 15, durationId: 'custom-15' }), true);
  assert.equal(persistence.savePreferences({ duration: '15 分钟', durationId: 'custom-15', durationMinutes: 15, emotionId: 'anger' }), true);
  assert.equal(persistence.saveActiveSession({ savedAt: Date.now(), state: { phaseId: 'bath', elapsed: 30, totalElapsed: 210 } }), true);
  assert.equal(persistence.saveLastSession({ durationMinutes: 15, completion: 2 }), true);
  const app = { globalData: {} };
  const restored = persistence.hydrateApp(app);
  assert.equal(restored.restored.includes('devices'), true);
  assert.equal(app.globalData.devices.connected, true);
  assert.equal(app.globalData.devices.heartRate, false);
  assert.equal(app.globalData.plan.durationId, 'custom-15');
  assert.equal(app.globalData.preferences.emotionId, 'anger');
  assert.equal(app.globalData.activePrototypeSession.state.elapsed, 30);
  assert.equal(app.globalData.lastPrototypeSession.completion, 2);
  persistence.clearActiveSession();
  const app2 = { globalData: {} };
  persistence.hydrateApp(app2);
  assert.equal(app2.globalData.activePrototypeSession, undefined);
  // 写入抛错不造成页面崩溃，但调用方可感知 false。
  global.wx.setStorageSync = () => { throw new Error('QUOTA_EXCEEDED'); };
  assert.equal(persistence.saveDevices({ connected: true }), false);
  assert.equal(persistence.savePlan({ guideId: 'moon' }), false);
  assert.equal(persistence.saveActiveSession({ state: {} }), false);
  assert.doesNotThrow(() => persistence.hydrateApp({ globalData: {} }));
}
delete global.wx;

// ── 所有原型页面静态结构：WXML 标签闭合、WXSS 花括号配对、旧页引用清理 ──
for (const route of expectedRoutes) {
  const [dir, name] = route.split('/').slice(-2);
  const base = path.join(ROOT, 'pages', dir, name);
  const wxml = fs.readFileSync(`${base}.wxml`, 'utf8');
  const stack = [];
  const tagRe = /<\/?([a-zA-Z][\w-]*)([^>]*?)(\/?)>/g;
  let match;
  while ((match = tagRe.exec(wxml))) {
    const closing = match[0].startsWith('</');
    const nameTag = match[1];
    if (closing) assert.equal(stack.pop(), nameTag, `${route}.wxml 标签闭合错误`);
    else if (!(match[3] === '/' || nameTag === 'image' || nameTag === 'input')) stack.push(nameTag);
  }
  assert.deepEqual(stack, [], `${route}.wxml 存在未闭合标签`);
  const wxss = fs.readFileSync(`${base}.wxss`, 'utf8');
  assert.equal(/(?:^|[^\w.-])\d+(?:\.\d+)?px\b/.test(wxss.replace(/\/\*[\s\S]*?\*\//g, '')), false, `${route}.wxss 不应使用固定 px 尺寸，需保持 rpx 等比适配`);
  let depth = 0;
  for (const ch of wxss) { if (ch === '{') depth += 1; if (ch === '}') depth -= 1; assert.ok(depth >= 0, `${route}.wxss 花括号错误`); }
  assert.equal(depth, 0, `${route}.wxss 花括号未配对`);
}
for (const shared of ['styles/prototype.wxss', 'styles/discovery.wxss', 'styles/info.wxss', 'custom-tab-bar/index.wxss']) {
  const styleText = fs.readFileSync(path.join(ROOT, shared), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
  assert.equal(/(?:^|[^\w.-])\d+(?:\.\d+)?px\b/.test(styleText), false, `${shared} 不应使用固定 px 尺寸`);
}

console.log('PASS: prototype acceptance guards (routes, assets, audio, emotion prefill, persistence, static structure)');
