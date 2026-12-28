const assert = require('node:assert/strict');
const util = require('../utils/prototype-records');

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

const gd = { session: {} };
const { load, storage } = require('./page-fixture')(gd);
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

require('node:test')('复测沿用原型样稿并独立存档，档案与我的读取同一份本机统计', async () => {
  // 后端会话存在时仍保留原型复测界面与固定样稿；自评/关闭接口失败不丢本机记录。
  gd.session = { backendSessionId: 's-mock', dataMode: 'simulated_device', durationMinutes: 10,
    elapsedSeconds: 120, guideId: 'morning', trackTitle: '羽音《静夜》' };
  const connected = load('review');
  assert.equal(connected.data.connected, true);
  assert.equal(connected.data.copy.title, '宫音《归心》');
  assert.equal(connected.data.checked, false);
  connected.toggleConsent();
  assert.equal(connected.data.primaryLabel, '保存并返回');
  await connected.pressPrimary();
  assert.equal(connected.data.saved, true);
  await new Promise(resolve => setTimeout(resolve, 5));
  // 第二份：未连接手环，检验离线文案与独立记录。
  gd.session = { backendSessionId: null, dataMode: 'questionnaire', durationMinutes: 15,
    elapsedSeconds: 0, guideId: 'moon', trackTitle: '宫音《归心》' };
  const offline = load('review');
  assert.equal(offline.data.connected, false);
  assert.equal(offline.data.checked, true);
  await offline.pressPrimary();
  assert.equal(offline.data.saved, true);
  assert.equal(storage.songbo_prototype_reviews_v1.length, 3, '原型固定一条测试记录 + 两次独立体验');

  const archive = load('records');
  archive.onShow();
  assert.equal(archive.data.archive.stats[0].value, '16 次');
  assert.equal(archive.data.archive.records.length, 5);
  assert.equal(archive.data.archive.primary.id, util.readSavedReviews()[0].id);
  const recorded = archive.data.archive.records.find(item => item.savedLocally && item.simulated);
  assert.ok(recorded);
  archive.selectRecord({ currentTarget: { dataset: { id: recorded.id } } });
  archive.toggleReplay();
  assert.ok(archive._replayTimer);
  archive.onHide();
  assert.equal(archive._replayTimer, null);

  const profile = load('profile');
  profile.onShow();
  assert.equal(profile.data.stats.length, 3);
  assert.equal(profile.data.entries.length, 4);
});
