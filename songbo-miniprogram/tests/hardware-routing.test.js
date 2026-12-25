// 文件名沿用历史名称；原型阶段设备/方案页已改为纯本地演示，不再从页面连接真实硬件或请求后端。
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const logic = require('../utils/prototype-device-plan');

function page(file, app, wx = {}) {
  let definition;
  const runtime = {
    Page: p => { definition = p; },
    getApp: () => app,
    getCurrentPages: () => [{ route: 'pages/home/home' }, { route: file }],
  require: request => {
    if (request === '../../utils/prototype-device-plan') return logic;
    if (request === '../../utils/prototype-persistence') return require('../utils/prototype-persistence');
    throw new Error(`unexpected require ${request}`);
    },
    wx: {
      showToast() {}, navigateBack() {}, navigateTo() {}, redirectTo() {}, switchTab() {},
      request() { throw new Error('prototype device/plan must not call wx.request'); },
      ...wx
    }
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../pages', file), 'utf8'), runtime, { filename: file });
  return { ...definition, data: JSON.parse(JSON.stringify(definition.data)), setData(v) { Object.assign(this.data, v); } };
}

// 纯配置/状态基线。
assert.equal(logic.DEVICE_PAGE_COPY.idleHeading, '连接智能手环');
assert.equal(logic.DEVICE_PAGE_COPY.connectedName, '模拟手环 · 01');
assert.equal(logic.DEVICE_PAGE_COPY.connectedMeta, '电量 86%   ·   下次自动连接');
assert.equal(logic.DEVICE_PAGE_COPY.privacyText, '手环用于建立 3 分钟静息基线、记录体验中心率趋势，并对比体验前后的变化。数据不用于医疗诊断。');
assert.equal(logic.DEVICE_PAGE_COPY.skipLabel, '暂不连接，继续（仍生成五音方案）');
assert.equal(logic.PLAN_PAGE_COPY.trackTitle, '宫音《归心》');
assert.equal(logic.PLAN_PAGE_COPY.meta, '主音 宫   ·   辅音 羽   ·   C3 130.81 Hz');
assert.equal(logic.PLAN_PAGE_COPY.devicesLabel, '继续设置设备');
assert.deepEqual(logic.GUIDE_OPTIONS.map(item => item.label), ['晨光入林', '月色沉湖', '炉火暖居', '随机组合']);
let state = logic.createInitialDeviceState();
assert.deepEqual(state, { connected: false, consent: false, showSheet: false });
assert.equal(logic.syncEnabled(state), false);
state = logic.connectDemo(state);
assert.equal(state.connected, true);
assert.equal(state.simulated, true);
assert.equal(state.consent, false);
assert.equal(state.battery, 86);
assert.equal(logic.syncEnabled(state), false);
assert.equal(logic.toggleConsent(state).consent, true);
assert.equal(logic.syncEnabled({ connected: true, consent: true }), true);
assert.equal(logic.syncEnabled({ connected: false, consent: true }), false);
assert.deepEqual(logic.guideOptions('moon').map(item => item.selected), [false, true, false, false]);
assert.equal(logic.nextGuideId('morning', 'fire'), 'fire');
assert.equal(logic.nextGuideId('fire', 'unknown'), 'fire');
assert.equal(logic.nextGuideId('bogus', 'unknown'), 'morning');
const offlinePlan = logic.buildLocalPlanState({ guideId: 'moon', deviceConnected: false, durationText: '10 分钟' });
assert.equal(offlinePlan.demo, true);
assert.equal(offlinePlan.guideId, 'moon');
assert.equal(offlinePlan.trackTitle, '宫音《归心》');
assert.equal(offlinePlan.bathMinutes, 10);
assert.equal(offlinePlan.baselineMinutes, 0);
assert.equal(offlinePlan.nominalBaselineMinutes, 3);
assert.equal(offlinePlan.closingMinutes, 5);
assert.equal(offlinePlan.totalMinutes, 15);
assert.equal(offlinePlan.totalMinutesConnected, 18);
assert.equal(offlinePlan.totalMinutesOffline, 15);
assert.equal(offlinePlan.durationMinutes, 10);
assert.equal(offlinePlan.durationId, '10');
assert.equal(offlinePlan.durationText, '10 分钟');
assert.equal(offlinePlan.deviceConnected, false);
assert.equal(offlinePlan.realHardware, false);
assert.equal(offlinePlan.realHealthData, false);
const connectedPlan = logic.buildLocalPlanState({ guideId: 'fire', deviceConnected: true, durationText: '20 分钟' });
assert.equal(connectedPlan.baselineMinutes, 3);
assert.equal(connectedPlan.bathMinutes, 20);
assert.equal(connectedPlan.totalMinutes, 28);
assert.equal(connectedPlan.totalMinutesOffline, 25);
assert.equal(connectedPlan.durationText, '20 分钟');
assert.deepEqual(logic.buildPlanMetrics(connectedPlan).map(item => item.label), ['静息基线 3 分', '五音声浴 20 分', '静默收尾 5 分']);
assert.equal(logic.buildPlanNote(connectedPlan), '连接手环全程 28 分钟，不连接则跳过基线，共 25 分钟。');
const customPlan = logic.buildLocalPlanState({ guideId: 'morning', deviceConnected: true, durationId: 'custom-15', durationText: '15 分钟' });
assert.equal(customPlan.bathMinutes, 15);
assert.equal(customPlan.totalMinutes, 23);
assert.equal(customPlan.durationId, 'custom-15');
const lunchPlan = logic.buildLocalPlanState({ guideId: 'morning', deviceConnected: true, durationId: '40', durationText: '40 分钟' });
assert.equal(lunchPlan.isLunch, true);
assert.equal(lunchPlan.bathMinutes, 22);
assert.equal(lunchPlan.totalMinutesConnected, 40);
assert.equal(lunchPlan.totalMinutesOffline, 37);
assert.match(logic.buildPlanNote(lunchPlan), /午休小憩全程 40 分钟/);

(async () => {
  const calls = [];
  const app = { globalData: { devices: {}, preferences: { duration: '10 分钟' }, plan: null } };
  const device = page('devices/devices.js', app, {
    showToast(opts) { calls.push(['toast', opts]); },
    redirectTo(opts) { calls.push(['redirectTo', opts]); },
    navigateTo(opts) { calls.push(['navigateTo', opts]); },
    navigateBack() { calls.push(['navigateBack']); }
  });
  device.onLoad();
  assert.equal(device.data.connected, false);
  assert.equal(device.data.showSheet, false);
  assert.equal(device.data.syncReady, false);
  assert.equal(device.data.copy.idleHeading, '连接智能手环');
  device.syncBaseline();
  assert.equal(calls.pop()[1].title, '请先连接模拟手环（本地演示）');

  device.openSheet();
  assert.equal(device.data.showSheet, true);
  device.closeSheet();
  assert.equal(device.data.showSheet, false);
  device.openSheet();
  device.connectBand();
  assert.equal(device.data.connected, true);
  assert.equal(device.data.showSheet, false);
  assert.equal(device.data.consent, false);
  assert.equal(app.globalData.devices.connected, true);
  assert.equal(app.globalData.devices.simulated, true);
  assert.equal(app.globalData.devices.heartRate, false);
  assert.equal(app.globalData.devices.synced, false);
  assert.equal(calls.pop()[1].title, '已选择模拟手环（本地演示）');

  device.syncBaseline();
  assert.equal(calls.pop()[1].title, '请先勾选同意数据用途说明');
  assert.equal(app.globalData.devices.synced, false);
  device.toggleConsent();
  assert.equal(device.data.consent, true);
  assert.equal(device.data.syncReady, true);
  assert.equal(app.globalData.devices.consent, true);
  device.syncBaseline();
  assert.equal(app.globalData.devices.synced, true);
  assert.equal(app.globalData.devices.heartRate, false);
  assert.equal(app.globalData.devices.simulated, true);
  const syncToast = calls.shift();
  const syncNav = calls.shift();
  assert.match(syncToast[1].title, /不采集真实数据/);
  assert.equal(syncNav[0], 'navigateTo');
  assert.equal(syncNav[1].url, '/pages/listening/listening');

  device.connectOther();
  assert.equal(calls.pop()[1].title, '本地演示仅提供模拟手环');
  device.openSheet();
  device.connectBand();
  assert.equal(device.data.consent, false, '重新选择设备不应沿用旧同意');
  assert.equal(calls.pop()[1].title, '已选择模拟手环（本地演示）');
  app.globalData.devices = { connected: true, simulated: true, consent: true, synced: true };
  device.onShow();
  assert.equal(device.data.connected, true);
  assert.equal(device.data.consent, true);
  device.skipDevice();
  const skipToast = calls.shift();
  const redirect = calls.shift();
  assert.match(skipToast[1].title, /未连接手环/);
  assert.equal(redirect[0], 'redirectTo');
  assert.equal(redirect[1].url, '/pages/listening/listening');
  assert.equal(app.globalData.devices.connected, false);
  assert.equal(app.globalData.devices.skipped, true);
  assert.equal(app.globalData.devices.dataMode, 'local-demo');

  // 方案页：默认宫音样稿、四项引导互斥选择、设备状态只影响本地方案元数据。
  app.globalData.devices = { connected: false, simulated: false };
  const plan = page('plan/plan.js', app, {
    showToast(opts) { calls.push(['toast', opts]); },
    navigateTo(opts) { calls.push(['navigateTo', opts]); },
    navigateBack() { calls.push(['navigateBack']); }
  });
  plan.onLoad();
  assert.equal(plan.data.copy.trackTitle, '宫音《归心》');
  assert.equal(plan.data.selectedGuideId, 'morning');
  assert.deepEqual(plan.data.guides.map(item => item.selected), [true, false, false, false]);
  assert.equal(plan.data.metrics.map(item => item.label).join('|'), '静息基线 3 分|五音声浴 10 分|静默收尾 5 分');
  assert.equal(plan.data.deviceConnected, false);
  plan.selectGuide({ currentTarget: { dataset: { id: 'moon' } } });
  assert.equal(plan.data.selectedGuideId, 'moon');
  assert.deepEqual(plan.data.guides.map(item => item.selected), [false, true, false, false]);
  assert.equal(app.globalData.plan.guideId, 'moon');
  assert.equal(app.globalData.plan.totalMinutes, 15);
  assert.equal(app.globalData.plan.realHardware, false);
  plan.openDevices();
  const openedDevices = calls.pop();
  assert.equal(openedDevices[0], 'navigateTo');
  assert.equal(openedDevices[1].url, '/pages/devices/devices');
  assert.equal(app.globalData.plan.guideId, 'moon');

  app.globalData.devices = { connected: true, simulated: true };
  plan.onShow();
  assert.equal(plan.data.deviceConnected, true);
  plan.selectGuide({ currentTarget: { dataset: { id: 'fire' } } });
  assert.equal(app.globalData.plan.guideId, 'fire');
  assert.equal(app.globalData.plan.baselineMinutes, 3);
  assert.equal(app.globalData.plan.totalMinutes, 18);
  plan.selectGuide({ currentTarget: { dataset: { id: 'not-a-guide' } } });
  assert.equal(plan.data.selectedGuideId, 'fire');

  // 页面与边界：新页面不再调用旧硬件/后端 API。
  for (const rel of ['../pages/devices/devices.js', '../pages/plan/plan.js', '../utils/prototype-device-plan.js']) {
    const source = fs.readFileSync(path.join(__dirname, rel), 'utf8');
    for (const banned of ['wx.request', 'utils/api', 'openBluetoothAdapter', 'startBluetoothDevicesDiscovery', 'createBLEConnection', '/api/devices', '/api/session', '/api/questionnaire-plan']) {
      assert.ok(!source.includes(banned), `${rel} 不应包含 ${banned}`);
    }
  }
  const deviceWxml = fs.readFileSync(path.join(__dirname, '../pages/devices/devices.wxml'), 'utf8');
  for (const token of ['copy.idleHeading', 'copy.connectedHeading', 'copy.privacyTitle', 'copy.consentText', 'copy.syncLabel', 'copy.skipLabel', 'copy.sheetOther', 'copy.sheetCancel', 'bindtap="connectBand"', 'bindtap="toggleConsent"']) {
    assert.ok(deviceWxml.includes(token), `设备页模板应包含：${token}`);
  }
  const planWxml = fs.readFileSync(path.join(__dirname, '../pages/plan/plan.wxml'), 'utf8');
  for (const token of ['copy.guideTitle', 'copy.devicesLabel', 'bindtap="selectGuide"', 'bindtap="openDevices"']) assert.ok(planWxml.includes(token));

  // 旧 utils/api.js 的 sourceMode 映射保持不动，供未来重新接入真实链路时复用。
  const module = { exports: {} };
  let created;
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../utils/api.js'), 'utf8'), {
    module,
    wx: { getStorageSync() {}, request(options) {
      if (options.url.endsWith('/api/sessions')) created = options.data;
      options.success({ statusCode: 200, data: { id: 'session' } });
    } }
  });
  await module.exports.createSession({ dataMode: 'real_device', durationMinutes: 10 });
  assert.equal(created.sourceMode, 'ppg');
  await module.exports.createSession({ dataMode: 'simulated_device', durationMinutes: 10 });
  assert.equal(created.sourceMode, 'simulation');
  console.log('PASS: prototype device/plan local demo, consent gating, guide selection, no-hardware boundary and untouched api mapping');
})().catch(error => { console.error(error); process.exitCode = 1; });
