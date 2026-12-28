const app = getApp();
const api = require('../../utils/api');
const flow = require('../../utils/experience-flow');
const {
  DEVICE_PAGE_COPY: COPY,
  createInitialDeviceState
} = require('../../utils/prototype-device-plan');
const persistence = require('../../utils/prototype-persistence');

Page({
  data: {
    statusBarHeight: 20,
    copy: { ...COPY, lead: '选择是否连接手环，然后填写问卷。', idleMeta: '可选模拟数据或本机硬件采集服务',
      connectedName: '手环数据', connectedMeta: '将在开场引导期间采集体征',
      connectedStatus: '已选择', syncLabel: '继续填写问卷', sheetDevice: '使用模拟手环数据',
      sheetOther: '连接本机硬件采集服务', demoNote: '模拟手环用于演示；真实手环需先启动本机采集服务。' },
    connected: false,
    consent: false,
    showSheet: false,
    syncReady: false,
    dataMode: ''
  },

  onLoad(options) {
    this.surveyFirst = options && options.flow === 'survey';
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      if (info && info.statusBarHeight) this.setData({ statusBarHeight: info.statusBarHeight });
    } catch (error) { /* default height */ }
    const devices = app.globalData.devices || {};
    if (devices.heartRate) {
      this.applyState({ connected: true, consent: Boolean(devices.consent), showSheet: false, dataMode: devices.dataMode });
    } else {
      this.applyState(createInitialDeviceState());
    }
  },

  onShow() {
    const devices = app.globalData.devices || {};
    if (devices.heartRate) {
      this.applyState({ showSheet: false, connected: true, consent: Boolean(devices.consent), dataMode: devices.dataMode });
    } else this.applyState(createInitialDeviceState());
  },

  applyState(state) {
    this._state = state;
    this.setData({
      connected: Boolean(state.connected),
      consent: Boolean(state.consent),
      showSheet: Boolean(state.showSheet),
      syncReady: Boolean(state.connected && state.consent),
      dataMode: state.dataMode || ''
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
    const state = { connected: true, consent: false, showSheet: false, dataMode: 'simulated_device' };
    this.applyState(state);
    this.storeDevices({
      heartRate: true,
      connected: true,
      simulated: true,
      consent: false,
      synced: false,
      dataMode: 'simulated_device'
    });
    wx.showToast({ title: '已选择模拟手环', icon: 'none' });
  },

  async connectOther() {
    if (this._connecting) return;
    this._connecting = true;
    this.applyState(createInitialDeviceState());
    this.storeDevices({ heartRate: false, consent: false, connected: false });
    wx.showLoading({ title: '正在检查手环', mask: true });
    try {
      const status = await api.request('/api/devices/ppg');
      if (!status.connected || !status.signalUsable) throw new Error(status.message || '尚未收到有效手环数据');
      const state = { connected: true, consent: false, showSheet: false, dataMode: 'real_device' };
      this.applyState(state);
      this.storeDevices({ heartRate: true, connected: true, simulated: false,
        consent: false, dataMode: 'real_device' });
      wx.showToast({ title: '已收到手环数据', icon: 'success' });
    } catch (error) {
      wx.showModal({ title: '手环尚未连接', content: error.message, showCancel: false });
    } finally { this._connecting = false; wx.hideLoading(); }
  },

  toggleConsent() {
    if (!this.data.connected) {
      wx.showToast({ title: '请先选择手环', icon: 'none' });
      return;
    }
    const next = { ...this._state, consent: !this.data.consent };
    this.applyState(next);
    this.storeDevices({ ...(app.globalData.devices || {}), consent: next.consent });
  },

  storeDevices(devices) {
    app.globalData.devices = devices;
    persistence.saveDevices(devices);
  },

  async begin(dataMode) {
    if (this._starting || this._connecting) return;
    if (this.surveyFirst) {
      wx.navigateTo({ url: '/pages/survey/survey' });
      return;
    }
    try { flow.choices(app); }
    catch (error) {
      wx.navigateTo({ url: '/pages/survey/survey' });
      return;
    }
    this._starting = true;
    wx.showLoading({ title: '正在准备体验' });
    try {
      await flow.start(app, dataMode);
      this.storeDevices({ ...(app.globalData.devices || {}),
        heartRate: dataMode !== 'questionnaire', dataMode });
      wx.navigateTo({ url: '/pages/listening/listening' });
    } catch (error) {
      wx.showModal({ title: '暂时无法开始', content: error.message, showCancel: false });
    } finally { this._starting = false; wx.hideLoading(); }
  },

  syncBaseline() {
    if (!this.data.connected) {
      wx.showToast({ title: '请先选择手环', icon: 'none' });
      return;
    }
    if (!this.data.consent) {
      wx.showToast({ title: '请先勾选同意数据用途说明', icon: 'none' });
      return;
    }
    return this.begin(this.data.dataMode);
  },

  skipDevice() {
    this.storeDevices({
      heartRate: false,
      connected: false,
      simulated: false,
      consent: false,
      synced: false,
      skipped: true,
      dataMode: 'questionnaire'
    });
    this.applyState(createInitialDeviceState());
    return this.begin('questionnaire');
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  }
});
