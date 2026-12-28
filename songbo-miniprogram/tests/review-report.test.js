const test = require('node:test');
const assert = require('node:assert/strict');
const fixture = require('./page-fixture');

test('原型复测保存独立记录，同时保留现行后端的自评与关闭会话调用', async () => {
  const gd = { session: { backendSessionId: 'session-1', dataMode: 'simulated_device', durationMinutes: 10,
    elapsedSeconds: 120, guideId: 'morning', trackTitle: '羽音《静夜》' } };
  const { load, storage, routes } = fixture(gd);
  const calls = [];
  wx.request = opts => { calls.push({ url: opts.url, method: opts.method, data: opts.data }); opts.success({ statusCode: 200, data: {} }); };
  const page = load('review');
  assert.equal(page.data.connected, true);
  assert.equal(page.data.copy.title, '宫音《归心》');
  page.data.feedback = '更放松一些';
  page.toggleConsent();
  await page.pressPrimary();
  assert.equal(storage.songbo_prototype_reviews_v1.length, 1);
  const saved = storage.songbo_prototype_reviews_v1[0];
  assert.equal(saved.simulated, true);
  assert.equal(saved.tensionBefore, 5);
  assert.equal(saved.tensionAfter, 2);
  assert.equal(saved.feedback, '更放松一些');
  assert.deepEqual(saved.elapsedSeconds, 120);
  assert.deepEqual(calls.map(call => call.url.replace('http://127.0.0.1:8005', '')),
    ['/api/sessions/session-1/self-report', '/api/sessions/session-1/close']);
  assert.equal(calls[0].data.comfort, 8);
  assert.deepEqual(routes, ['/pages/home/home']);
});

test('无手环记录不伪造紧绷程度，也不发送后端体征自评', async () => {
  const gd = { session: { backendSessionId: null, dataMode: 'questionnaire', durationMinutes: 10,
    elapsedSeconds: 0, guideId: 'morning', trackTitle: '宫音《归心》' } };
  const { load, storage, routes } = fixture(gd);
  let requests = 0;
  wx.request = () => { requests += 1; };
  const page = load('review');
  assert.equal(page.data.connected, false);
  assert.equal(page.data.checked, true);
  await page.pressPrimary();
  const saved = storage.songbo_prototype_reviews_v1[0];
  assert.equal(saved.simulated, false);
  assert.equal(saved.tensionBefore, null);
  assert.equal(saved.tensionAfter, null);
  assert.equal(requests, 0);
  assert.deepEqual(routes, ['/pages/home/home']);
});

test('复测模板遵循原型：没有额外 PDF/同步状态行，主要动作为保存或不保存返回', () => {
  const fs = require('node:fs');
  const path = require('node:path');
  const text = fs.readFileSync(path.join(__dirname, '../pages/review/review.wxml'), 'utf8');
  assert.match(text, /copy\.tensionTitle/);
  assert.match(text, /copy\.tensionBadge/);
  assert.match(text, /copy\.consentConnected/);
  assert.match(text, /copy\.offlineTitle/);
  assert.match(text, /review-feedback-row/);
  assert.match(text, /review-primary/);
  assert.doesNotMatch(text, /下载本次体验报告 PDF|review-status|downloadReport/);
});
