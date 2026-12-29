// Run: node songbo-miniprogram/tests/hardware-routing.test.js
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function page(file, app, api, wx = {}) {
  let definition;
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../pages', file), 'utf8'), {
    Page: p => { definition = p; }, getApp: () => app, require: () => api,
    wx: { hideTabBar() {}, showToast() {}, showModal() {}, navigateTo() {},
      showLoading() {}, hideLoading() {}, ...wx }
  });
  return { ...definition, data: { ...definition.data }, setData(v) { Object.assign(this.data, v); } };
}

(async () => {
  const app = { globalData: { devices: {}, session: {}, preferences: { duration: '10 分钟' } } };
  let connected = false;
  const device = page('devices/devices.js', app, { request: async () => ({ connected, message: '未连接' }) });
  await device.connectReal();
  assert.equal(device.data.heartRate, false, '不可把点击连接当作真实连接成功');
  connected = true;
  await device.connectReal();
  device.next();
  assert.equal(app.globalData.devices.dataMode, 'real_device');
  let requested;
  const plan = page('plan/plan.js', app, {
    request: async () => ({ audioId: 'bowl-1', title: '原音频' }),
    createSession: async options => { requested = options; return { id: 'real-session' }; }
  });
  await plan.start();
  assert.equal(requested.dataMode, 'real_device');
  assert.equal(app.globalData.session.dataMode, 'real_device');
  assert.equal(app.globalData.session.backendSessionId, 'real-session');
  app.globalData.devices = { heartRate: false };
  requested = null;
  await plan.start();
  assert.equal(requested, null, '无手环仍只走问卷推荐，不创建生理数据会话');
  assert.equal(app.globalData.session.dataMode, 'questionnaire');

  const module = { exports: {} };
  let created;
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../utils/api.js'), 'utf8'), {
    module, wx: { getStorageSync() {}, request(options) {
      if (options.url.endsWith('/api/sessions')) created = options.data;
      options.success({ statusCode: 200, data: { id: 'session' } });
    } }
  });
  await module.exports.createSession({ dataMode: 'real_device', durationMinutes: 10 });
  assert.equal(created.sourceMode, 'ppg');
  await module.exports.createSession({ dataMode: 'simulated_device', durationMinutes: 10 });
  assert.equal(created.sourceMode, 'simulation');
  console.log('PASS: hardware connection verification, real/simulated/questionnaire routing');
})().catch(error => { console.error(error); process.exitCode = 1; });
