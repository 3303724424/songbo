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

require('node:test')('每次体验独立存档和下载，个人中心与记录页取同一份统计', async () => {
  const downloads = [];
  require('../utils/report-download').download = async r => downloads.push(r);
  for (const [i, dataMode] of ['questionnaire', 'real_device'].entries()) {
    gd.session = { recordId: 'id-' + i, dataMode, elapsedSeconds: 35, completedAt: 1000 + i,
      timeline: i ? [{ at: 0, tension: 0 }, { at: 30, tension: 4 }] : [],
      heartRateTimeline: i ? [{ at: 0, bpm: 72 }, { at: 30, bpm: 75 }] : [] };
    const review = load('review');
    review.onShow();
    assert.equal(review.data.connected, !!i);
    await review.saveExperience();
    await review.saveExperience();
  }
  const archive = load('records');
  await archive.onShow();
  assert.equal(archive.data.count, 2);
  assert.equal(archive.data.records[0].hasHeart, true);
  assert.equal(archive.data.records[0].tensionBefore, 0);
  assert.equal(archive.data.records[1].hasTension, false);
  archive.replayHeart({ currentTarget: { dataset: { index: 0 } } });
  assert.ok(archive.replayTimer);
  archive.onHide();
  assert.equal(archive.replayTimer, null);
  await archive.downloadReport({ currentTarget: { dataset: { id: 'id-1' } } });
  assert.equal(downloads[0].heartRateTimeline[1].bpm, 75);
  const profile = load('profile');
  await profile.refresh();
  assert.equal(profile.data.stats[0].value, String(archive.data.count));
  assert.equal(profile.data.stats[1].value, archive.data.minutes + ' 分钟');
  const readStorage = wx.getStorageSync;
  wx.getStorageSync = () => { throw new Error('read'); };
  await archive.onShow();
  assert.ok(archive.data.archiveError);
  wx.getStorageSync = readStorage;
  await archive.retryArchive();
  assert.equal(archive.data.count, 2);
  assert.equal(archive.data.archiveError, '');
  const skip = load('review');
  skip.toggleConsent();
  await skip.downloadReport();
  await skip.pressPrimary();
  assert.equal(downloads.length, 2);
  assert.equal(storage.songbo_saved_records.length, 2);
});
