const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ROOT = path.join(__dirname, '..');
const audioConfig = require('../utils/prototype-audio-config');
const persistence = require('../utils/prototype-persistence');
const records = require('../utils/prototype-records');
const playerFit = require('../utils/prototype-player-fit');
const { createPreviewController } = require('../utils/prototype-preview');

function clone(value) {
  return value === undefined ? undefined : JSON.parse(JSON.stringify(value));
}

(async () => {
// ── 可替换音频清单：单一路径映射、文件齐全、无网络依赖 ────────────
assert.equal(Object.keys(audioConfig.AUDIO_MANIFEST).length, 14);
for (const [slot, src] of Object.entries(audioConfig.AUDIO_MANIFEST)) {
  assert.equal(src.startsWith('/assets/audio/'), true, `${slot} 应为本地占位音频`);
  assert.equal(src.startsWith('http'), false, `${slot} 不应依赖外部 URL`);
  assert.ok(fs.existsSync(path.join(ROOT, src.slice(1))), `占位音频缺失：${src}`);
  assert.equal(audioConfig.srcFor(slot), src);
}
assert.equal(audioConfig.previewSrc(), audioConfig.AUDIO_MANIFEST.gong);
assert.equal(audioConfig.trackSrc('guixin'), audioConfig.AUDIO_MANIFEST.gong);
assert.equal(audioConfig.trackSrc('morning'), audioConfig.AUDIO_MANIFEST.zhi);
assert.equal(audioConfig.listeningSrc('bowl'), audioConfig.AUDIO_MANIFEST.gong);
assert.equal(audioConfig.listeningSrc('unknown'), audioConfig.AUDIO_MANIFEST.gong, '未知声音应回退默认颂钵');
assert.equal(audioConfig.srcFor('unknown'), audioConfig.AUDIO_MANIFEST.gong, '未知槽位应回退默认试听');
assert.equal(audioConfig.srcFor('gong', { gong: '/assets/audio/custom-final.mp3' }), '/assets/audio/custom-final.mp3', '配置接口应允许替换音源');

// ── 试听控制器异常注入：初始化、src 赋值、play 抛错、异步 onError ─────
{
  let errors = 0;
  global.wx = { createInnerAudioContext() { throw new Error('INJECTED_INIT'); } };
  const controller = createPreviewController(() => {}, () => { errors += 1; });
  assert.doesNotThrow(() => controller.toggle('gui'));
  assert.equal(errors, 1, '初始化异常应回调一次 onError');
  assert.equal(controller.getSrc(), '');
  controller.destroy();
}
{
  const events = [];
  let errors = 0;
  const audio = {
    src: '', loop: false, volume: 1,
    onEnded() {}, onError(fn) { this._error = fn; },
    stop() { events.push('stop'); },
    seek(v) { events.push(`seek:${v}`); },
    play() { events.push('play'); throw new Error('INJECTED_PLAY'); },
    pause() { events.push('pause'); }, destroy() { events.push('destroy'); }
  };
  global.wx = { createInnerAudioContext: () => audio };
  const controller = createPreviewController(() => {}, () => { errors += 1; });
  assert.equal(controller.toggle('gui'), false, 'play 抛错应返回未播放');
  assert.equal(errors, 1);
  assert.equal(controller.getSrc(), '/assets/audio/bowl-gong.mp3');
  await new Promise(resolve => setTimeout(resolve, 5));
  audio.play = () => { events.push('play-ok'); };
  assert.equal(controller.toggle('gui'), true, '异常恢复后同一控制器可重试');
  assert.equal(errors, 1);
  audio._error(new Error('INJECTED_ONERROR'));
  assert.equal(errors, 2, '异步播放错误应回调 onError，不向调用方抛出');
  controller.pause();
  controller.destroy();
}
{
  let errors = 0;
  const audio = {
    onEnded() {}, onError() {}, play() {}, pause() {}, stop() {}, seek() {}, destroy() {},
    set src(value) { if (value) throw new Error('INJECTED_SRC'); }
  };
  global.wx = { createInnerAudioContext: () => audio };
  const controller = createPreviewController(() => {}, () => { errors += 1; });
  assert.doesNotThrow(() => controller.toggle('gui'));
  assert.equal(errors, 1, 'src 设置失败应转为可感知的错误回调');
  controller.destroy();
}
delete global.wx;

// ── 播放器页面故障注入运行时 ─────────────────────────────────────
function makeListeningRuntime(app, options) {
  const opts = options || {};
  const storage = opts.storage || {};
  const controls = {
    audioMode: opts.audioMode || 'ok',
    failReadKeys: new Set(opts.failReadKeys || []),
    failWriteKeys: new Set(opts.failWriteKeys || [])
  };
  const calls = [];
  const toasts = [];
  const intervals = new Map();
  const timeouts = new Map();
  const audios = [];
  let seq = 0;
  let definition;
  const wx = {
    getStorageSync(key) {
      if (controls.failReadKeys.has(key)) throw new Error('INJECTED_STORAGE_READ');
      return Object.prototype.hasOwnProperty.call(storage, key) ? clone(storage[key]) : '';
    },
    setStorageSync(key, value) {
      if (controls.failWriteKeys.has(key)) throw new Error('INJECTED_STORAGE_WRITE');
      storage[key] = clone(value);
    },
    removeStorageSync(key) {
      if (controls.failWriteKeys.has(key)) throw new Error('INJECTED_STORAGE_REMOVE');
      delete storage[key];
    },
    getSystemInfoSync: () => ({ statusBarHeight: 44 }),
    createInnerAudioContext() {
      if (controls.audioMode === 'init-fail') throw new Error('INJECTED_AUDIO_INIT');
      const audio = {
        src: '', loop: false, volume: 0.6, _onError: null, destroyed: false,
        onError(fn) { this._onError = fn; },
        play() {
          if (controls.audioMode === 'play-fail') throw new Error('INJECTED_AUDIO_PLAY');
          calls.push(`play:${this.src}`);
        },
        pause() { calls.push('pause'); },
        stop() { calls.push('stop'); },
        seek(value) { calls.push(`seek:${value}`); },
        destroy() { this.destroyed = true; calls.push('destroy'); }
      };
      audios.push(audio);
      return audio;
    },
    showToast(payload) { toasts.push(payload); calls.push(`toast:${payload.title}`); },
    navigateBack() { calls.push('navigateBack'); },
    redirectTo(payload) { calls.push(`redirectTo:${payload.url}`); },
    navigateTo(payload) { calls.push(`navigateTo:${payload.url}`); },
    switchTab(payload) { calls.push(`switchTab:${payload.url}`); },
    reLaunch(payload) { calls.push(`reLaunch:${payload.url}`); }
  };
  global.wx = wx;
  const runtime = {
    wx, app, calls, toasts, intervals, timeouts, storage,
    Page: value => { definition = value; },
    getApp: () => app,
    getCurrentPages: () => [{ route: 'pages/listening/listening' }],
    setInterval(fn, ms) { const id = ++seq; intervals.set(id, { fn, ms, cleared: false }); return id; },
    clearInterval(id) { const item = intervals.get(id); if (item) item.cleared = true; },
    setTimeout(fn, ms) { const id = ++seq; timeouts.set(id, { fn, ms, cleared: false }); return id; },
    clearTimeout(id) { const item = timeouts.get(id); if (item) item.cleared = true; },
    require: request => {
      if (request === '../../utils/prototype-listening') return require('../utils/prototype-listening');
  if (request === '../../utils/prototype-persistence') return persistence;
  if (request === '../../utils/prototype-audio-config') return audioConfig;
  if (request === '../../utils/prototype-player-fit') return playerFit;
      throw new Error(`unexpected require ${request}`);
    }
  };
  vm.runInNewContext(fs.readFileSync(path.join(ROOT, 'pages/listening/listening.js'), 'utf8'), runtime, { filename: 'listening.js' });
  const page = {
    ...definition,
    data: clone(definition.data),
    setData(patch) { this.data = { ...this.data, ...patch }; }
  };
  const liveTimers = () => Array.from(intervals.values()).filter(item => !item.cleared);
  return { page, controls, calls, toasts, storage, intervals, timeouts, audios, liveTimers };
}

const OFFLINE_APP = () => ({
  globalData: {
    devices: { connected: false, simulated: false, synced: false, skipped: true },
    plan: { guideId: 'off', bathMinutes: 10, nominalBaselineMinutes: 3, closingMinutes: 5, durationMinutes: 10, durationId: '10', isLunch: false },
    session: {}
  }
});

// 注入 1：初始化抛错 → 不冒泡、暂停计时、显示错误；恢复后重试成功。
{
  const h = makeListeningRuntime(OFFLINE_APP(), { audioMode: 'init-fail' });
  assert.doesNotThrow(() => h.page.onLoad());
  assert.equal(h.page.data.audioError, true);
  assert.match(h.page.data.audioErrorMessage, /初始化失败/);
  assert.equal(h.page.data.view.running, false);
  assert.equal(h.page._playing, false);
  assert.equal(h.liveTimers().length, 0);
  assert.match(h.toasts[h.toasts.length - 1].title, /音频暂不可用/);
  assert.equal(h.calls.some(x => x.startsWith('play:')), false);
  h.controls.audioMode = 'ok';
  h.page.retryAudio();
  assert.equal(h.page.data.audioError, false);
  assert.equal(h.page.data.view.running, true);
  assert.equal(h.page._playing, true);
  assert.equal(h.liveTimers().length, 1);
  assert.equal(h.audios.length, 1, '初始化失败未创建上下文；重试恢复后应成功创建并播放');
  assert.ok(h.calls.includes('play:/assets/audio/bowl-gong.mp3'));
  h.page.onUnload();
  delete global.wx;
}

// 注入 2：play 抛错 → 暂停计时并提示；重试恢复后可继续，随后 onError 回调同样可恢复。
{
  const h = makeListeningRuntime(OFFLINE_APP(), { audioMode: 'play-fail' });
  assert.doesNotThrow(() => h.page.onLoad());
  assert.equal(h.page.data.audioError, true);
  assert.match(h.page.data.audioErrorMessage, /播放失败/);
  assert.equal(h.page._playing, false);
  assert.equal(h.liveTimers().length, 0);
  assert.equal(h.page.data.view.running, false);
  h.controls.audioMode = 'ok';
  h.page.retryAudio();
  assert.equal(h.page.data.audioError, false);
  assert.equal(h.page._playing, true);
  assert.equal(h.liveTimers().length, 1);
  const activeAudio = h.audios[h.audios.length - 1];
  assert.equal(typeof activeAudio._onError, 'function');
  activeAudio._onError({ errMsg: 'INJECTED_ASYNC_AUDIO_ERROR' });
  assert.equal(h.page.data.audioError, true);
  assert.doesNotThrow(() => h.page.togglePlay(), '错误态点播放只提示，不继续计时');
  assert.match(h.toasts[h.toasts.length - 1].title, /请先重试音频/);
  assert.equal(h.liveTimers().length, 0);
  h.page.retryAudio();
  assert.equal(h.page.data.audioError, false);
  assert.equal(h.page._playing, true);
  assert.equal(h.liveTimers().length, 1);
  h.page.onUnload();
  delete global.wx;
}

// 注入 3：进行中会话自动保存写入失败 → 播放/计时不崩溃；存储恢复后继续可写。
{
  const h = makeListeningRuntime(OFFLINE_APP(), { failWriteKeys: [persistence.KEYS.activeSession] });
  assert.doesNotThrow(() => h.page.onLoad());
  assert.equal(h.page.data.audioError, false);
  assert.equal(h.page._playing, true);
  assert.equal(h.liveTimers().length, 1);
  assert.equal(h.storage[persistence.KEYS.activeSession], undefined);
  h.controls.failWriteKeys.clear();
  h.page.renderView();
  assert.ok(h.storage[persistence.KEYS.activeSession]);
  h.page.onUnload();
  delete global.wx;
}

// ── 复测保存故障注入运行时（读取失败 / 写入失败 / 恢复后重试） ─────────
function makeReviewRuntime(app, storage, controls) {
  const calls = [];
  const toasts = [];
  let definition;
  const wx = {
    getStorageSync(key) {
      if (controls.failReadKeys.has(key)) throw new Error('INJECTED_REVIEW_READ');
      return Object.prototype.hasOwnProperty.call(storage, key) ? clone(storage[key]) : '';
    },
    setStorageSync(key, value) {
      if (controls.failWriteKeys.has(key)) throw new Error('INJECTED_REVIEW_WRITE');
      storage[key] = clone(value);
    },
    removeStorageSync(key) { delete storage[key]; },
    getSystemInfoSync: () => ({ statusBarHeight: 44 }),
    showToast(payload) { toasts.push(payload); calls.push(`toast:${payload.title}`); },
    reLaunch(payload) { calls.push(`reLaunch:${payload.url}`); },
    navigateBack() { calls.push('navigateBack'); }
  };
  global.wx = wx;
  vm.runInNewContext(fs.readFileSync(path.join(ROOT, 'pages/review/review.js'), 'utf8'), {
    wx, app, calls, toasts,
    Page: value => { definition = value; },
    getApp: () => app,
    getCurrentPages: () => [{ route: 'pages/review/review' }],
    require: request => {
      if (request === '../../utils/prototype-records') return records;
      if (request === '../../utils/prototype-persistence') return persistence;
      throw new Error(`unexpected require ${request}`);
    }
  }, { filename: 'review.js' });
  return { page: { ...definition, data: clone(definition.data), setData(patch) { this.data = { ...this.data, ...patch }; } }, calls, toasts };
}

{
  const storage = {};
  const controls = { failReadKeys: new Set(), failWriteKeys: new Set() };
  const app = {
    globalData: {
      lastPrototypeSession: {
        source: 'local-prototype-player', connected: false, mode: 'local-offline',
        elapsedSeconds: 600, completion: 100, durationMinutes: 10,
        bathMinutes: 10, plannedTotalMinutes: 15, finished: true, guideId: 'morning'
      }
    }
  };
  const h = makeReviewRuntime(app, storage, controls);
  h.page.onLoad();
  assert.equal(h.page.data.checked, true, '离线记录默认勾选');
  assert.equal(h.page.data.primaryLabel, '保存并返回');
  h.page.selectFeedback({ currentTarget: { dataset: { value: '更放松一些' } } });
  assert.equal(h.page.data.feedback, '更放松一些');

  // 3a. getStorageSync 抛错：保存失败留页提示，不跳转、不写 globalData。
  controls.failReadKeys.add(records.REVIEWS_KEY);
  assert.doesNotThrow(() => h.page.pressPrimary());
  assert.equal(h.page.data.saved, false);
  assert.match(h.page.data.saveError, /保存失败/);
  assert.equal(app.globalData.lastReviewRecord, undefined);
  assert.equal(h.calls.includes('reLaunch:/pages/home/home'), false);
  assert.match(h.toasts[h.toasts.length - 1].title, /保存失败/);
  controls.failReadKeys.clear();

  // 3b. setStorageSync 抛错：同样留页提示，不把失败当成功。
  controls.failWriteKeys.add(records.REVIEWS_KEY);
  assert.doesNotThrow(() => h.page.pressPrimary());
  assert.equal(h.page.data.saved, false);
  assert.match(h.page.data.saveError, /保存失败/);
  assert.equal(storage[records.REVIEWS_KEY], undefined);
  assert.equal(app.globalData.lastReviewRecord, undefined);
  assert.equal(h.calls.includes('reLaunch:/pages/home/home'), false);
  controls.failWriteKeys.clear();

  // 3c. 存储恢复后重试：成功保存一次，清空错误并返回首页。
  assert.doesNotThrow(() => h.page.pressPrimary());
  assert.equal(h.page.data.saved, true);
  assert.equal(h.page.data.saveError, '');
  assert.equal(storage[records.REVIEWS_KEY].length, 1);
  assert.equal(app.globalData.lastReviewRecord.feedback, '更放松一些');
  assert.equal(h.calls.filter(x => x === 'reLaunch:/pages/home/home').length, 1);
  assert.match(h.toasts[h.toasts.length - 1].title, /已保存/);
  delete global.wx;
}

// 注入 4：持久化层所有读写抛错 → 写返回 false、冷启动忽略损坏字段不崩溃。
{
  const storage = {};
  const controls = { failReadKeys: new Set(), failWriteKeys: new Set() };
  const wx = {
    getStorageSync(key) {
      if (controls.failReadKeys.has(key)) throw new Error('INJECTED_HYDRATE_READ');
      return Object.prototype.hasOwnProperty.call(storage, key) ? clone(storage[key]) : '';
    },
    setStorageSync(key, value) {
      if (controls.failWriteKeys.has(key)) throw new Error('INJECTED_PERSIST_WRITE');
      storage[key] = clone(value);
    },
    removeStorageSync(key) {
      if (controls.failWriteKeys.has(key)) throw new Error('INJECTED_PERSIST_REMOVE');
      delete storage[key];
    }
  };
  global.wx = wx;
  for (const key of Object.values(persistence.KEYS)) controls.failReadKeys.add(key);
  assert.deepEqual(clone(persistence.hydrateApp({ globalData: {} })), { restored: [] });
  controls.failReadKeys.clear();

  for (const key of Object.values(persistence.KEYS)) controls.failWriteKeys.add(key);
  assert.equal(persistence.saveDevices({ connected: true }), false);
  assert.equal(persistence.savePlan({ durationId: '10' }), false);
  assert.equal(persistence.savePreferences({ duration: '10 分钟' }), false);
  assert.equal(persistence.saveActiveSession({ state: {} }), false);
  assert.equal(persistence.saveLastSession({ durationMinutes: 10 }), false);
  assert.equal(persistence.clearActiveSession(), false);
  assert.doesNotThrow(() => persistence.hydrateApp({ globalData: {} }));
  controls.failWriteKeys.clear();

  // 写入恢复正常后应重新成功，且数据可被冷启动恢复。
  assert.equal(persistence.saveDevices({ connected: true, simulated: true, consent: true, synced: true }), true);
  assert.equal(persistence.savePlan({ durationId: 'custom-15', bathMinutes: 15 }), true);
  const restored = persistence.hydrateApp({ globalData: {} });
  assert.ok(restored.restored.includes('devices'));
  assert.ok(restored.restored.includes('plan'));
  // 损坏数据（非对象/错误类型）被忽略。
  storage[persistence.KEYS.preferences] = 'not-an-object';
  storage[persistence.KEYS.activeSession] = 42;
  const corrupted = persistence.hydrateApp({ globalData: {} });
  assert.equal(corrupted.restored.includes('preferences'), false);
  assert.equal(corrupted.restored.includes('activeSession'), false);
  delete global.wx;
}

// ── 字体内嵌边界：全部为本地 WOFF2 data URI，无外部/系统字体栈 ──────
{
  const embedded = fs.readFileSync(path.join(ROOT, 'styles/embedded-fonts.wxss'), 'utf8');
  const faces = embedded.match(/@font-face\s*\{/g) || [];
  assert.equal(faces.length, 6, '应内嵌 4 个设计字体 + 2 个符号回退字体');
  assert.equal(/https?:\/\//.test(embedded), false, '内嵌字体不得含远程 URL');
  assert.equal(/url\((?!"data:font\/woff2;base64,)/.test(embedded), false, '所有 src 必须是内嵌 WOFF2');
  for (const family of ['Noto Serif SC', 'Noto Sans SC', 'Tinos', 'Arimo', 'Noto Sans Symbols', 'Noto Sans Symbols 2']) {
    assert.ok(embedded.includes(`font-family: "${family}"`), `缺少内嵌字体 ${family}`);
  }
  for (const match of embedded.matchAll(/data:font\/woff2;base64,([A-Za-z0-9+/=]+)/g)) {
    const raw = Buffer.from(match[1], 'base64');
    assert.equal(raw.subarray(0, 4).toString('ascii'), 'wOF2', '内嵌数据应为有效 WOFF2 文件头');
  }
  const appWxss = fs.readFileSync(path.join(ROOT, 'app.wxss'), 'utf8');
  assert.ok(appWxss.includes('@import "./styles/embedded-fonts.wxss";'));
  assert.equal(/https?:\/\//.test(appWxss), false);
  assert.ok(fs.existsSync(path.join(ROOT, 'assets/fonts/LICENSES.txt')));
  const appConfig = JSON.parse(fs.readFileSync(path.join(ROOT, 'app.json'), 'utf8'));
  const styleFiles = ['app.wxss', ...appConfig.pages.map(p => `${p}.wxss`), 'styles/prototype.wxss', 'styles/discovery.wxss', 'styles/info.wxss', 'custom-tab-bar/index.wxss'];
  const allowed = ['"Noto Serif SC"', '"Noto Sans SC"', 'Tinos', 'Arimo', '"Noto Sans Symbols"', '"Noto Sans Symbols 2"', 'serif', 'sans-serif'];
  for (const rel of styleFiles) {
    const text = fs.readFileSync(path.join(ROOT, rel), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
    for (const match of text.matchAll(/font-family\s*:\s*([^;}]+)/g)) {
      const families = match[1].split(',').map(x => x.trim());
      for (const family of families) assert.ok(allowed.includes(family), `${rel} 存在未内嵌字体族：${family}`);
    }
  }
  const projectConfig = JSON.parse(fs.readFileSync(path.join(ROOT, 'project.config.json'), 'utf8'));
  const ignored = projectConfig.packOptions.ignore.map(x => x.value);
  const rawFonts = fs.readdirSync(path.join(ROOT, 'assets/fonts')).filter(x => x.endsWith('.woff2'));
  assert.equal(rawFonts.length, 6);
  for (const file of rawFonts) assert.ok(ignored.includes(`assets/fonts/${file}`), `原始字体源 ${file} 应排除出包，避免与内嵌副本重复`);
}

// ── 播放器全屏构图适配：常规竖屏不缩放，平板/折叠非标准比例等比缩小居中 ──
{
  for (const [w, h] of [[375, 812], [390, 844], [428, 926], [430, 932], [393, 852], [402, 874], [412, 923], [410, 914], [414, 896], [366, 809], [376, 809], [365, 814], [361, 804], [363, 817], [364, 861], [346, 781]]) {
    const fit = playerFit.computePlayerFit(w, h);
    assert.equal(fit.scale, 1, `${w}×${h} 常规竖屏保持原型比例`);
    assert.equal(fit.left, 0);
    assert.equal(fit.compact, false);
    assert.equal(fit.style, '', '常规竖屏不注入内联 transform');
  }
  for (const [w, h] of [[375, 667], [375, 736], [440, 707], [327, 327], [744, 1133], [820, 1180], [834, 1210], [1032, 1376], [940, 665], [460, 672], [717, 781]]) {
    const fit = playerFit.computePlayerFit(w, h);
    assert.equal(fit.compact, true, `${w}×${h} 应启用紧凑适配`);
    assert.ok(fit.scale > 0 && fit.scale < 1);
    assert.ok(fit.left > 0);
    assert.ok(w * playerFit.DESIGN_HEIGHT_FACTOR * fit.scale <= h + 0.01, `${w}×${h} 缩放后构图不超过视口高度`);
    assert.ok(Math.abs(fit.left * 2 + w * fit.scale - w) < 0.02, '缩放后水平居中');
    assert.ok(fit.style.includes(`scale(${fit.scale})`));
    assert.ok(fit.style.includes('transform-origin: top left'));
  }
  assert.deepEqual(playerFit.computePlayerFit(0, 0), { scale: 1, left: 0, compact: false, style: '' });
  assert.deepEqual(playerFit.computePlayerFit(undefined, null), { scale: 1, left: 0, compact: false, style: '' });
}

console.log('PASS: prototype audio/storage fault injection, embedded-font boundary and player-fit');
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
