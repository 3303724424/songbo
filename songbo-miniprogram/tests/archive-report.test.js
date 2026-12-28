const test = require('node:test');
const assert = require('node:assert/strict');
const records = require('../utils/prototype-records');
const adapter = require('../utils/archive-report');

test('local simulated archive exports only truthful saved fields; fixed prototype curves/scores are never fabricated as measurements', () => {
  const source = records.buildArchive([]).primary;
  const before = JSON.stringify(source);
  const payload = adapter.buildReportPayload(source);
  assert.equal(payload.id, 'demo-gui-10');
  assert.equal(payload.title, '宫音《归心》· 10 分钟');
  assert.equal(payload.displayTone, '宫音《归心》');
  assert.equal(payload.dataMode, 'simulated_device');
  assert.equal(payload.feedback, '更放松一些');
  assert.equal(payload.durationSeconds, 600);
  assert.deepEqual(payload.timeline, []);
  assert.deepEqual(payload.heartRateTimeline, []);
  assert.deepEqual(payload.questionnaire, {});
  assert.deepEqual(payload.playedAudioHistory, []);
  assert.equal(payload.backgroundKind, null);
  assert.deepEqual(payload.fiveTonePlan, { trackId: '01_gong' });
  assert.equal(payload.mock, true);
  assert.equal(typeof payload.at, 'number');
  const d = new Date(payload.at);
  assert.deepEqual([d.getFullYear(), d.getMonth() + 1, d.getDate(), d.getHours(), d.getMinutes()], [2026, 12, 17, 15, 14]);
  assert.equal(JSON.stringify(source), before, 'adapter must not mutate archive card');
  assert.equal(Object.hasOwn(payload, 'tensionBefore'), false);
  assert.equal(Object.hasOwn(payload, 'drop'), false);
});

test('offline secondary record maps to questionnaire source and canonical five-tone track without signals', () => {
  const offline = records.buildArchive([]).records.find(item => item.id === 'demo-yu-20');
  const payload = adapter.buildReportPayload(offline);
  assert.equal(payload.dataMode, 'questionnaire');
  assert.equal(payload.durationSeconds, 20 * 60);
  assert.equal(payload.fiveTonePlan.trackId, '03_yu');
  assert.equal(payload.displayTone, '羽音《月色微光》', 'prototype alias stays visible in exported report');
  assert.equal(payload.feedback, '');
  assert.deepEqual(payload.heartRateTimeline, []);
  assert.deepEqual(payload.timeline, []);
  assert.equal(payload.at !== null, true);
});

test('saved review uses actual timestamp and elapsed seconds, not planned duration', () => {
  const timestamp = 1790000000000;
  const archive = records.buildArchive([{
    id: 'review-saved', title: '宫音《归心》', createdAt: timestamp, durationMinutes: 15,
    elapsedSeconds: 22, completion: 2, simulated: true, feedback: '更放松一些', guideId: 'moon'
  }]);
  const payload = adapter.buildReportPayload(archive.primary);
  assert.equal(payload.at, timestamp);
  assert.equal(payload.durationSeconds, 22);
  assert.equal(payload.id, 'review-saved');
  assert.equal(payload.dataMode, 'simulated_device');
  assert.equal(payload.feedback, '更放松一些');
  assert.deepEqual(payload.heartRateTimeline, []);
  const offlineSaved = records.buildArchive([{
    id: 'review-offline', title: '宫音《归心》', createdAt: timestamp, durationMinutes: 10,
    elapsedSeconds: 0, simulated: false, feedback: '没有明显变化'
  }]).primary;
  const offlinePayload = adapter.buildReportPayload(offlineSaved);
  assert.equal(offlinePayload.dataMode, 'questionnaire');
  assert.equal(offlinePayload.durationSeconds, 0);
  assert.equal(offlinePayload.feedback, '没有明显变化');
});

test('real backend-shaped record passes through actual telemetry and plan fields without losing data', () => {
  const raw = {
    id: 'backend-rec-1', title: '角音《舒展》', at: 1790000001234, durationSeconds: 310.5,
    dataMode: 'real_device', timeline: [{ tension: 6 }, { tension: 4 }],
    heartRateTimeline: [{ at: 1, bpm: 78 }, { at: 2, bpm: 71 }],
    fiveTonePlan: { trackId: '02_jue', scores: { wood: 5, fire: 2 }, dominantElement: 'wood', energyState: 'balanced' },
    playedAudioHistory: [{ title: '角音《舒展》', audioId: '02_jue' }],
    questionnaire: { Q1: 'A', Q2: 'C' }, backgroundKind: 'nature', feedback: '更放松一些'
  };
  const payload = adapter.buildReportPayload(raw);
  assert.deepEqual(payload.timeline, raw.timeline);
  assert.deepEqual(payload.heartRateTimeline, raw.heartRateTimeline);
  assert.deepEqual(payload.fiveTonePlan, raw.fiveTonePlan);
  assert.deepEqual(payload.questionnaire, raw.questionnaire);
  assert.deepEqual(payload.playedAudioHistory, raw.playedAudioHistory);
  assert.equal(payload.backgroundKind, 'nature');
  assert.equal(payload.durationSeconds, 310.5);
  assert.equal(payload.dataMode, 'real_device');
  assert.equal(payload.displayTone, '角音《舒展》');
});

test('adapter validates records, supports canonical tone names and null timestamp when unidentifiable', () => {
  assert.throws(() => adapter.buildReportPayload(null), /档案记录不正确/);
  assert.throws(() => adapter.buildReportPayload([]), /档案记录不正确/);
  assert.equal(adapter.trackIdFor('徵音《和光》'), '05_zhi');
  assert.equal(adapter.trackIdFor('商音《澄怀》'), '04_shang');
  assert.equal(adapter.trackIdFor('未知标题'), '01_gong');
  assert.equal(adapter.trackIdFor('任意', { trackId: '04_shang' }), '04_shang');
  assert.equal(adapter.timestampFor({ dateLabel: 'bad', timeRange: '' }), null);
  const payload = adapter.buildReportPayload({ id: 'x', title: '角音《舒展》· 5 分钟', dateLabel: 'bad', simulated: false });
  assert.equal(payload.at, null);
  assert.equal(payload.durationSeconds, 300);
});
