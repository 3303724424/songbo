const app = getApp();
const api = require('../../utils/api');
const flow = require('../../utils/experience-flow');
const {
  DEVICE_PAGE_COPY: COPY,
  createInitialDeviceState,
  connectDemo,
  toggleConsent,
  syncEnabled
} = require('../../utils/prototype-device-plan');
const persistence = require('../../utils/prototype-persistence');

Page({
  data: {
    statusBarHeight: 20,
    copy: COPY,
    connected: false,
    consent: false,
    showSheet: false,
    syncReady: false,
    dataMode: ''
  },

  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      if (info && info.statusBarHeight) this.setData({ statusBarHeight: info.statusBarHeight });
    } catch (error) { /* default height */ }
    const devices = app.globalData.devices || {};
    if (devices.connected && devices.dataMode && devices.dataMode !== 'questionnaire') {
      this.setData({ dataMode: devices.dataMode });
      this.applyState({ connected: true, consent: Boolean(devices.consent), showSheet: false });
    } else {
      this.applyState(createInitialDeviceState());
    }
  },

  onShow() {
    const devices = app.globalData.devices || {};
    if (devices.connected && devices.dataMode && devices.dataMode !== 'questionnaire' && this._state) {
      this.setData({ dataMode: devices.dataMode });
      this.applyState({ ...this._state, connected: true, consent: Boolean(devices.consent) });
    }
  },

  applyState(state) {
    this._state = state;
    this.setData({
      connected: Boolean(state.connected),
      consent: Boolean(state.consent),
      showSheet: Boolean(state.showSheet),
      syncReady: syncEnabled(state)
    });
  },

  openSheet() {
    this.applyState({ ...(this._state || createInitialDeviceState()), showSheet: true });
  },

  closeSheet() {
    if (!this.data.showSheet) return;
    this.applyState({ ...(this._state || createInitialDeviceState()), showSheet: false });
  },

  noop() {},

  connectBand() {
    const state = connectDemo(this._state || createInitialDeviceState());
    this.applyState(state);
    this.setData({ dataMode: 'simulated_device' });
    this.storeDevices({
      heartRate: false,
      connected: true,
      simulated: true,
      consent: false,
      synced: false,
      battery: 86,
      dataMode: 'simulated_device'
    });
    wx.showToast({ title: '已选择模拟手环', icon: 'none' });
  },

  async connectOther() {
    if (this._connecting) return;
    this._connecting = true;
    wx.showLoading({ title: '正在连接手环', mask: true });
    try {
      // 新版本保留本机硬件采集服务入口；失败时仍使用原型提供的模拟手环。
      const status = await api.request('/api/devices/ppg');
      if (!status.connected || !status.signalUsable) {
        throw new Error(status.message || '尚未收到有效手环数据');
      }
      this.setData({ dataMode: 'real_device', showSheet: false });
      this.applyState({ connected: true, consent: false, showSheet: false });
      this.storeDevices({
        heartRate: true, connected: true, simulated: false, consent: false,
        synced: false, dataMode: 'real_device'
      });
      wx.showToast({ title: '已收到手环数据', icon: 'success' });
    } catch (error) {
      wx.showModal({ title: '手环尚未连接', content: error.message, showCancel: false });
    } finally {
      this._connecting = false;
      wx.hideLoading();
    }
  },

  toggleConsent() {
    if (!this.data.connected) {
      wx.showToast({ title: '请先连接模拟手环', icon: 'none' });
      return;
    }
    const next = toggleConsent(this._state);
    this.applyState(next);
    this.storeDevices({ ...(app.globalData.devices || {}), consent: next.consent });
  },

  storeDevices(devices) {
    app.globalData.devices = devices;
    persistence.saveDevices(devices);
  },

  async syncBaseline() {
    if (!this.data.connected) {
      wx.showToast({ title: '请先连接模拟手环', icon: 'none' });
      return;
    }
    if (!this.data.consent) {
      wx.showToast({ title: '请先勾选同意数据用途说明', icon: 'none' });
      return;
    }
    const dataMode = this.data.dataMode === 'real_device' ? 'real_device' : 'simulated_device';
    this.storeDevices({
      ...(app.globalData.devices || {}),
      heartRate: true, connected: true, simulated: dataMode === 'simulated_device',
      consent: true, synced: true, skipped: false, dataMode
    });
    return this.continueWithMode(dataMode, '已选择手环，继续完成问卷');
  },

  async skipDevice() {
    this.storeDevices({
      heartRate: false, connected: false, simulated: false, consent: false,
      synced: false, skipped: true, dataMode: 'questionnaire'
    });
    return this.continueWithMode('questionnaire', '未连接手环，继续完成问卷');
  },

  // 新流程：先选好手环/是否跳过，再进入问卷；是否开始体验只在方案页决定。
  continueWithMode(dataMode, toastTitle) {
    this.setData({ dataMode });
    wx.showToast({ title: toastTitle, icon: 'none' });
    let surveyReady = true;
    try { flow.choices(app); } catch (error) { surveyReady = false; }
    // 首次进入一定是“设备→问卷”；问卷已完成后再调整设备则回到方案，不跳过问卷与方案。
    wx.navigateTo({ url: surveyReady ? '/pages/plan/plan' : '/pages/survey/survey' });
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  }
});
