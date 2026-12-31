const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function fixture(dataMode, timeline) {
  const session = { recordId: 'record-1', backendSessionId: dataMode === 'questionnaire' ? null : 'session-1',
    elapsedSeconds: 210, dataMode, timeline, heartRateTimeline: [{ at: 1, bpm: 72 }],
    initialRecommendation: { audioId: '02_jue', title: '角音《舒展》' },
    questionnaire: { Q1: 'D' }, backgroundKind: 'mixed' };
  const app = { globalData: { session } };
  const calls = [];
  let definition;
  const mock = {
    '../../utils/api': { selfReport: async () => calls.push('selfReport'),
      closeSession: async () => calls.push('closeSession') },
    '../../utils/records-store': { save: async record => { calls.push(record); return { storage: 'local' }; } },
    '../../utils/report-download': { download: async record => calls.push(`pdf:${record.id}`) },
    '../../utils/prototype-records': { REVIEW_COPY: { feedbackOptions: ['更放松一些'] } }
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../pages/review/review.js'), 'utf8'), {
    Page: page => { definition = page; }, getApp: () => app,
    require: name => mock[name],
    wx: { setStorageSync() {}, showToast() {}, reLaunch() {} },
    console, Date
  });
  const page = { ...definition, data: { ...definition.data },
    setData(value, callback) { Object.assign(this.data, value); if (callback) callback(); } };
  return { page, calls };
}

test('结束页保存本次采集曲线与问卷，下载同一条记录的报告', async () => {
  const { page, calls } = fixture('simulated_device', [{ at: 0, tension: 6 }, { at: 180, tension: 4 }]);
  page.data.feedback = '更放松一些';
  await page.downloadReport();
  const record = calls.find(item => item && typeof item === 'object');
  assert.equal(record.id, 'record-1');
  assert.equal(record.timeline[1].tension, 4);
  assert.equal(record.heartRateTimeline[0].bpm, 72);
  assert.equal(record.fiveTonePlan.audioId, '02_jue');
  assert.deepEqual(calls.filter(item => typeof item === 'string'),
    ['selfReport', 'closeSession', 'pdf:record-1']);
});

test('无手环记录不伪造紧绷程度', () => {
  const { page } = fixture('questionnaire', []);
  const record = page.record();
  assert.equal(record.dataMode, 'questionnaire');
  assert.equal(record.timeline.length, 0);
});

test('保存档案失败时仍能生成当前体验的报告', async () => {
  const { page, calls } = fixture('simulated_device', []);
  page.data.checked = true;
  page.saveExperience = async () => null;
  await page.downloadReport();
  assert.deepEqual(calls, ['pdf:record-1']);
});
