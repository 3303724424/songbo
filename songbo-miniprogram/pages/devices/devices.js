const app = getApp();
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
    syncReady: false
  },

  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      if (info && info.statusBarHeight) this.setData({ statusBarHeight: info.statusBarHeight });
    } catch (error) { /* default height */ }
    persistence.hydrateApp(app, { sessions: false });
    const devices = app.globalData.devices || {};
    if (devices.simulated && devices.connected) {
      this.applyState({ connected: true, consent: Boolean(devices.consent), showSheet: false });
    } else {
      this.applyState(createInitialDeviceState());
    }
  },

  onShow() {
    const devices = app.globalData.devices || {};
    if (devices.simulated && devices.connected && this._state) {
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
    this.storeDevices({
      heartRate: false,
      connected: true,
      simulated: true,
      consent: false,
      synced: false,
      battery: 86,
      dataMode: 'simulated_device'
    });
    wx.showToast({ title: '已选择模拟手环（本地演示）', icon: 'none' });
  },

  connectOther() {
    wx.showToast({ title: '本地演示仅提供模拟手环', icon: 'none' });
  },

  toggleConsent() {
    if (!this.data.connected) {
      wx.showToast({ title: '请先连接模拟手环（本地演示）', icon: 'none' });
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

  syncBaseline() {
    if (!this.data.connected) {
      wx.showToast({ title: '请先连接模拟手环（本地演示）', icon: 'none' });
      return;
    }
    if (!this.data.consent) {
      wx.showToast({ title: '请先勾选同意数据用途说明', icon: 'none' });
      return;
    }
    this.storeDevices({
      heartRate: false,
      connected: true,
      simulated: true,
      consent: true,
      synced: true,
      battery: 86,
      dataMode: 'simulated_device'
    });
    wx.showToast({ title: '已记录本地同步状态（不采集真实数据）', icon: 'none' });
    wx.navigateTo({ url: '/pages/listening/listening' });
  },

  skipDevice() {
    this.storeDevices({
      heartRate: false,
      connected: false,
      simulated: false,
      consent: false,
      synced: false,
      skipped: true,
      dataMode: 'local-demo'
    });
    wx.showToast({ title: '未连接手环，继续生成本地五音方案', icon: 'none' });
    wx.redirectTo({ url: '/pages/listening/listening' });
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  }
});
