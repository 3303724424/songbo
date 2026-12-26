const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const util = require('../utils/prototype-records');

function installStorage(initial) {
  const storage = { ...(initial || {}) };
  const toasts = [];
  const calls = [];
  let pageDef;
  let nextTimer = 1;
  const timers = new Map();
  const app = { globalData: { lastPrototypeSession: null, session: {}, lastReviewRecord: null } };
  const runtime = {
    app, storage, toasts, calls, timers,
    Page(p) { pageDef = p; },
    getApp: () => app,
    getCurrentPages: () => [{ route: 'pages/home/home' }, { route: 'pages/review/review' }],
    setInterval(fn, ms) { const id = nextTimer++; timers.set(id, { fn, ms, cleared: false }); return id; },
    clearInterval(id) { const t = timers.get(id); if (t) t.cleared = true; },
    require: request => {
      if (request === '../../utils/prototype-records') return util;
      if (request === '../../utils/prototype-persistence') return require('../utils/prototype-persistence');
      throw new Error(`unexpected require ${request}`);
    },
    wx: {
      getStorageSync(key) { return Object.prototype.hasOwnProperty.call(storage, key) ? JSON.parse(JSON.stringify(storage[key])) : ''; },
      setStorageSync(key, value) { storage[key] = JSON.parse(JSON.stringify(value)); },
      getSystemInfoSync: () => ({ statusBarHeight: 44 }),
      showToast(opts) { toasts.push(opts); calls.push(`toast:${opts.title}`); },
      reLaunch(opts) { calls.push(`reLaunch:${opts.url}`); },
      navigateTo(opts) { calls.push(`navigateTo:${opts.url}`); },
      navigateBack() { calls.push('navigateBack'); },
      switchTab(opts) { calls.push(`switchTab:${opts.url}`); },
      request() { throw new Error('prototype review/records must not call wx.request'); }
    }
  };
  function load(file) {
    pageDef = null;
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../pages', file), 'utf8'), runtime, { filename: file });
    const page = { ...pageDef, data: JSON.parse(JSON.stringify(pageDef.data)), setData(v) { this.data = { ...this.data, ...v }; } };
    return page;
  }
  function liveTimers() { return Array.from(timers.values()).filter(t => !t.cleared); }
  // util/prototype-records.js 是被多个沙箱共享的 Node 模块，Storage 桥接到当前运行时。
  global.wx = runtime.wx;
  return { runtime, storage, toasts, calls, timers, liveTimers, app, load };
}

// ── 配置与纯工具 ───────────────────────────────────────────────
assert.equal(util.REVIEWS_KEY, 'songbo_prototype_reviews_v1');
assert.equal(util.REVIEW_COPY.headerTitle, '体验复测');
assert.equal(util.REVIEW_COPY.title, '宫音《归心》');
assert.equal(util.REVIEW_COPY.tensionTitle, '紧张程度（0–10）');
assert.equal(util.REVIEW_COPY.tensionBadge, '模拟心率估计 · 仅供参考');
assert.deepEqual(Array.from(util.REVIEW_COPY.feedbackOptions), ['更放松一些', '没有明显变化', '感到不适 / 想避开']);
assert.equal(util.REVIEW_COPY.consentConnected, '保存本次记录与汇总趋势，不保存原始传感器数据。');
assert.equal(util.REVIEW_COPY.consentOffline, '保存本次五音方案与感受。');
assert.equal(util.REVIEW_COPY.offlineTitle, '未接入体征数据');
assert.equal(util.ARCHIVE_COPY.headerTitle, '体验记录');
assert.equal(util.ARCHIVE_COPY.heading, '你的五音档案');
assert.equal(util.ARCHIVE_COPY.demoBadge, '模拟数据');
assert.equal(util.ARCHIVE_COPY.replayLabel, '历史回放 · 4倍速 0:19');
assert.equal(util.formatClock(72), '01:12');
assert.equal(util.formatClock(-1), '00:00');
assert.match(util.formatDate(1790000000000), /^\d{4}\/\d{2}\/\d{2}$/);
assert.match(util.formatTime(1790000000000), /^\d{2}:\d{2}$/);

const bare = installStorage();
assert.deepEqual(util.readSavedReviews(), []);
const savedResult = util.saveReview({ id: 'pure-test', title: '宫音《归心》', createdAt: 1790000000000, durationMinutes: 10, elapsedSeconds: 120, simulated: true, tensionBefore: 5, tensionAfter: 2, feedback: '更放松一些', guideId: 'moon' });
assert.equal(savedResult.count, 1);
assert.equal(util.readSavedReviews()[0].id, 'pure-test');
assert.equal(util.readSavedReviews()[0].tensionBefore, 5);
const archiveOne = util.buildArchive(util.readSavedReviews());
assert.equal(archiveOne.stats[0].value, '14 次');
assert.equal(archiveOne.stats[1].value, '4 次');
assert.equal(archiveOne.stats[2].value, '136 分钟');
assert.equal(archiveOne.stats[3].value, '宫音');
assert.equal(archiveOne.primary.savedLocally, true);
assert.equal(archiveOne.primary.title, '宫音《归心》 · 10 分钟');
assert.equal(archiveOne.primary.simulated, true);
assert.equal(archiveOne.primary.tensionAfter, 2);
assert.equal(archiveOne.records.length, 3);
assert.equal(archiveOne.records[1].title, '宫音《归心》· 10 分钟');
assert.equal(archiveOne.records[1].dateLabel, '2026/12/17');

const freshArchive = util.buildArchive([]);
assert.equal(freshArchive.stats[0].value, '13 次');
assert.equal(freshArchive.stats[1].value, '3 次');
assert.equal(freshArchive.stats[2].value, '126 分钟');
assert.equal(freshArchive.primary.simulated, true);
assert.equal(freshArchive.primary.drop, 3);
assert.equal(freshArchive.primary.weekAvgDrop, 2);
assert.equal(freshArchive.records[1].simulated, false);
assert.equal(freshArchive.records[1].title, '羽音《月色微光》· 20 分钟');
delete global.wx;

const defaultReview = util.resolveReviewSession(null);
assert.equal(defaultReview.simulated, true);
assert.equal(defaultReview.fromPlayer, false);
const offlineResolved = util.resolveReviewSession({ source: 'local-prototype-player', connected: false, simulatedDevice: false, elapsedSeconds: 42, guideId: 'fire', trackTitle: '宫音《归心》' });
assert.equal(offlineResolved.simulated, false);
assert.equal(offlineResolved.fromPlayer, true);
const connectedResolved = util.resolveReviewSession({ source: 'local-prototype-player', connected: true, simulatedDevice: true, elapsedSeconds: 300, guideId: 'moon', trackTitle: '宫音《归心》' });
assert.equal(connectedResolved.simulated, true);
const connectedRecord = util.buildReviewRecord({ session: connectedResolved, feedback: '更放松一些', connected: true, now: 1790000000000 });
assert.equal(connectedRecord.simulated, true);
assert.equal(connectedRecord.tensionBefore, 5);
assert.equal(connectedRecord.tensionAfter, 2);
assert.equal(connectedRecord.feedback, '更放松一些');
assert.equal(connectedRecord.id, 'review-1790000000000');
const offlineRecord = util.buildReviewRecord({ session: offlineResolved, feedback: '', connected: false, now: 1790000000000 });
assert.equal(offlineRecord.simulated, false);
assert.equal(offlineRecord.tensionBefore, null);
assert.equal(offlineRecord.tensionAfter, null);
assert.equal(offlineRecord.note, '未接入体征数据');

// 所选时长/实际完成度贯通到复测文案与保存记录，不再固定 10 分钟/100%。
{
  const customSession = util.resolveReviewSession({
    source: 'local-prototype-player', connected: true, simulatedDevice: true,
    durationMinutes: 15, elapsedSeconds: 22, completion: 2, finished: false,
    guideId: 'moon', trackTitle: '宫音《归心》', plannedTotalMinutes: 23, bathMinutes: 15
  });
  assert.equal(util.buildReviewSubtitle(customSession), '个性化定制颂钵   ·   声浴 15 分钟   ·   完成度 2%');
  const customRecord = util.buildReviewRecord({ session: customSession, feedback: '更放松一些', connected: true, now: 1790000000000 });
  assert.equal(customRecord.durationMinutes, 15);
  assert.equal(customRecord.completion, 2);
  assert.equal(customRecord.elapsedSeconds, 22);
  assert.equal(customRecord.bathMinutes, 15);
}

// ── 复测页：已连接模拟报告 ─────────────────────────────────────
{
  const env = installStorage();
  env.app.globalData.lastPrototypeSession = { source: 'local-prototype-player', demo: true, connected: true, simulatedDevice: true, elapsedSeconds: 300, guideId: 'moon', trackTitle: '宫音《归心》' };
  const page = env.load('review/review.js');
  page.onLoad();
  assert.equal(page.data.statusBarHeight, 44);
  assert.equal(page.data.connected, true);
  assert.equal(page.data.checked, false);
  assert.equal(page.data.primaryLabel, '不保存并返回');
  assert.equal(page.data.feedback, '');
  page.selectFeedback({ currentTarget: { dataset: { value: '更放松一些' } } });
  assert.equal(page.data.feedback, '更放松一些');
  assert.equal(page.data.feedbackAdvice, '');
  page.selectFeedback({ currentTarget: { dataset: { value: '感到不适 / 想避开' } } });
  assert.match(page.data.feedbackAdvice, /停止聆听/);
  assert.match(page.data.feedbackAdvice, /专业医疗帮助/);
  page.selectFeedback({ currentTarget: { dataset: { value: '更放松一些' } } });
  assert.equal(page.data.feedbackAdvice, '', '改为其他感受后收起不适提示');
  page.selectFeedback({ currentTarget: { dataset: { value: '不存在的选项' } } });
  assert.equal(page.data.feedback, '更放松一些');
  page.toggleConsent();
  assert.equal(page.data.checked, true);
  assert.equal(page.data.primaryLabel, '保存并返回');
  page.pressPrimary();
  assert.equal(page.data.saved, true);
  assert.equal(env.app.globalData.lastReviewRecord.feedback, '更放松一些');
  assert.equal(env.app.globalData.lastReviewRecord.simulated, true);
  assert.equal(env.app.globalData.lastReviewRecord.guideId, 'moon');
  assert.equal(env.runtime.storage.songbo_prototype_reviews_v1.length, 1);
  assert.equal(env.runtime.storage.songbo_prototype_reviews_v1[0].tensionAfter, 2);
  assert.equal(env.calls.includes('reLaunch:/pages/home/home'), true);
  assert.match(env.toasts[env.toasts.length - 1].title, /已保存到本机/);
  page.pressPrimary();
  assert.equal(env.runtime.storage.songbo_prototype_reviews_v1.length, 1, '已保存后重复点击不重复写入');
}

// 未勾选“保存/不保存”直接返回，不写本地。
{
  const env = installStorage();
  env.app.globalData.lastPrototypeSession = { source: 'local-prototype-player', connected: true, simulatedDevice: true };
  const page = env.load('review/review.js');
  page.onLoad();
  page.pressPrimary();
  assert.equal(env.runtime.storage.songbo_prototype_reviews_v1, undefined);
  assert.equal(env.calls.includes('reLaunch:/pages/home/home'), true);
}

// 未接入体征：默认已勾选、按钮保存并返回；保存 offline 记录。
{
  const env = installStorage();
  env.app.globalData.lastPrototypeSession = { source: 'local-prototype-player', connected: false, simulatedDevice: false, elapsedSeconds: 42, guideId: 'fire', trackTitle: '宫音《归心》' };
  const page = env.load('review/review.js');
  page.onLoad();
  assert.equal(page.data.connected, false);
  assert.equal(page.data.checked, true);
  assert.equal(page.data.primaryLabel, '保存并返回');
  page.pressPrimary();
  assert.equal(env.runtime.storage.songbo_prototype_reviews_v1[0].simulated, false);
  assert.equal(env.runtime.storage.songbo_prototype_reviews_v1[0].tensionBefore, null);
  assert.equal(env.runtime.storage.songbo_prototype_reviews_v1[0].feedback, '');
}

// 保存失败：不得吞异常报成功，应留在复测页提示并可重试。
{
  const env = installStorage();
  env.app.globalData.lastPrototypeSession = { source: 'local-prototype-player', connected: true, simulatedDevice: true, durationMinutes: 15, elapsedSeconds: 22, completion: 2, guideId: 'moon', trackTitle: '宫音《归心》' };
  const page = env.load('review/review.js');
  page.onLoad();
  page.selectFeedback({ currentTarget: { dataset: { value: '更放松一些' } } });
  page.toggleConsent();
  const originalSet = env.runtime.wx.setStorageSync;
  env.runtime.wx.setStorageSync = (key, value) => {
    if (key === util.REVIEWS_KEY) throw new Error('QUOTA_EXCEEDED');
    originalSet(key, value);
  };
  const callCount = env.calls.length;
  page.pressPrimary();
  assert.equal(page.data.saved, false);
  assert.match(page.data.saveError, /保存失败/);
  assert.equal(env.app.globalData.lastReviewRecord, null);
  assert.equal(env.runtime.storage[util.REVIEWS_KEY], undefined);
  assert.equal(env.calls.slice(callCount).some(x => x.startsWith('reLaunch:')), false, '保存失败不得返回首页');
  assert.match(env.toasts[env.toasts.length - 1].title, /保存失败/);
  env.runtime.wx.setStorageSync = originalSet;
  page.pressPrimary();
  assert.equal(page.data.saved, true);
  assert.equal(env.runtime.storage[util.REVIEWS_KEY].length, 1);
  assert.equal(env.runtime.storage[util.REVIEWS_KEY][0].durationMinutes, 15);
  assert.equal(env.runtime.storage[util.REVIEWS_KEY][0].completion, 2);
  assert.equal(env.calls.includes('reLaunch:/pages/home/home'), true);
}

// ── 五音档案：默认样稿 + 已保存记录 + 回放计时器 ──────────────────
{
  const env = installStorage();
  const page = env.load('records/records.js');
  page.onLoad();
  assert.equal(page.data.statusBarHeight, 44);
  assert.equal(page.data.archive.primary.title, '宫音《归心》· 10 分钟');
  assert.equal(page.data.archive.stats[0].value, '13 次');
  assert.equal(page.data.archive.records.length, 2);
  assert.equal(page.data.archive.primary.simulated, true);
  assert.equal(page.data.heartLabel, '手环采集   ·   15:14–15:32');
  assert.equal(page.data.copy.footer, '登录后可跨设备同步，本机记录仅保存在当前设备。');
  assert.equal(page.data.copy.baselineBadge, undefined, '页面不再叠加原型之外的“含演示基线”小字');
  assert.equal(page.data.replaying, false);

  page.toggleReplay();
  assert.equal(page.data.replaying, true);
  assert.equal(page.data.heartLabel, '历史回放 · 4倍速 0:19');
  assert.equal(env.liveTimers().length, 1);
  assert.equal(env.liveTimers()[0].ms, 250);
  env.liveTimers()[0].fn();
  assert.equal(page.data.replayCursor, 1);
  assert.equal(page.data.replayLeft, 4 + 1 / 59 * 92);
  page.toggleReplay();
  assert.equal(page.data.replaying, false);
  assert.equal(page.data.replayCursor, 0);
  assert.equal(page.data.heartLabel, '手环采集   ·   15:14–15:32');
  assert.equal(env.liveTimers().length, 0);

  page.toggleReplay();
  const timer = env.liveTimers()[0];
  for (let i = 0; i < 59; i++) timer.fn();
  assert.equal(page.data.replaying, false);
  assert.equal(page.data.replayCompleted, true);
  assert.equal(page.data.replayCursor, 59);
  assert.equal(page.data.replayLeft, 96);
  assert.equal(page.data.heartLabel, '历史回放 · 4倍速 0:59');
  assert.equal(env.liveTimers().length, 0);
  page.onHide();
  page.onShow();
  assert.equal(page.data.heartLabel, '手环采集   ·   15:14–15:32');
  assert.equal(page.data.replayCompleted, false);

  // 本地保存一条已连接记录后，onShow 档案统计与主记录更新。
  util.writeSavedReviews([{ id: 'new-one', createdAt: 1790000000000, title: '宫音《归心》', durationMinutes: 10, elapsedSeconds: 300, simulated: true, feedback: '更放松一些', guideId: 'moon' }]);
  page.onShow();
  assert.equal(page.data.archive.primary.savedLocally, true);
  assert.equal(page.data.archive.primary.id, 'new-one');
  assert.equal(page.data.archive.stats[0].value, '14 次');
  assert.equal(page.data.archive.stats[2].value, '136 分钟');
  assert.equal(page.data.archive.records.length, 3);
  const currentId = page.data.archive.primary.id;
  page.selectPrevious();
  assert.notEqual(page.data.archive.primary.id, currentId, '上一条应切换到下一条记录');
  assert.equal(page.data.archive.moreRecords.some(item => item.id === currentId), true);
  page.selectPrevious();
  const oldestId = page.data.archive.primary.id;
  assert.notEqual(oldestId, currentId, '连续查看“上一条”应走到更早一条');
  page.selectPrevious();
  assert.equal(page.data.archive.primary.id, oldestId, '已是最早一条时不再循环回最新记录');
  assert.equal(env.toasts[env.toasts.length - 1].title, '已经是最早一条记录');
  page.selectRecord({ currentTarget: { dataset: { id: currentId } } });
  assert.equal(page.data.archive.primary.id, currentId);
  page.openPlan();
  assert.equal(env.calls.includes('navigateTo:/pages/plan/plan'), true);
}

// 未接入记录成为主记录时不提供回放。
{
  const env = installStorage();
  util.writeSavedReviews([{ id: 'offline-one', createdAt: 1790000000000, title: '宫音《归心》', durationMinutes: 10, elapsedSeconds: 42, simulated: false, feedback: '', guideId: 'fire' }]);
  const page = env.load('records/records.js');
  page.onLoad();
  assert.equal(page.data.archive.primary.simulated, false);
  assert.equal(page.data.heartLabel, '');
  page.toggleReplay();
  assert.equal(page.data.replaying, false);
  assert.equal(env.toasts[env.toasts.length - 1].title, '本次未接入体征数据');
}

// 读取本机档案失败：不得静默伪装成正常档案，应给出错误提示并可重试恢复。
{
  const env = installStorage();
  const originalGet = env.runtime.wx.getStorageSync;
  env.runtime.wx.getStorageSync = key => {
    if (key === util.REVIEWS_KEY) throw new Error('INJECTED_READ_FAIL');
    return originalGet(key);
  };
  const page = env.load('records/records.js');
  page.onLoad();
  assert.match(page.data.archiveError, /读取失败/);
  assert.equal(page.data.copy.footer, '登录后可跨设备同步，本机记录仅保存在当前设备。');
  env.runtime.wx.getStorageSync = originalGet;
  page.retryArchive();
  assert.equal(page.data.archiveError, '');
  assert.equal(page.data.archive.stats[0].value, '13 次');
}

// 边界：两页与工具不依赖旧后端/Canvas/账号上传；样式与模板关键结构存在。
for (const rel of ['../pages/review/review.js', '../pages/records/records.js', '../utils/prototype-records.js']) {
  const source = fs.readFileSync(path.join(__dirname, rel), 'utf8');
  for (const banned of ['wx.request', 'utils/api', '/api/reports', '/api/review', '/api/records', 'records-store', 'wx.env']) {
    assert.ok(!source.includes(banned), `${rel} 不应包含 ${banned}`);
  }
}
for (const asset of ['review-tension.svg', 'archive-heart.svg']) {
  assert.ok(fs.existsSync(path.join(__dirname, '../assets/prototype', asset)), `缺少素材 ${asset}`);
}
const reviewWxml = fs.readFileSync(path.join(__dirname, '../pages/review/review.wxml'), 'utf8');
for (const token of ['copy.tensionBadge', 'copy.offlineTitle', 'feedbackOptions', 'bindtap="selectFeedback"', 'bindtap="toggleConsent"', 'bindtap="pressPrimary"', 'primaryLabel']) {
  assert.ok(reviewWxml.includes(token), `复测模板应包含：${token}`);
}
const recordsWxml = fs.readFileSync(path.join(__dirname, '../pages/records/records.wxml'), 'utf8');
for (const token of ['copy.demoBadge', 'archive.primary.simulated', 'bindtap="toggleReplay"', 'replaying', 'heartLabel', 'copy.replayButton', 'archive.moreRecords', 'selectPrevious']) {
  assert.ok(recordsWxml.includes(token), `档案模板应包含：${token}`);
}
const appJson = JSON.parse(fs.readFileSync(path.join(__dirname, '../app.json'), 'utf8'));
assert.ok(appJson.pages.includes('pages/review/review'));
assert.ok(appJson.pages.includes('pages/records/records'));

console.log('PASS: prototype review local report/offline variant, feedback/consent/save, archive stats/list/replay timer and no-backend boundary');
