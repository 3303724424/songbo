const app = getApp();
const { profileEntries } = require('../../utils/prototype-data');
const store = require('../../utils/records-store');
const api = require('../../utils/api');

Page({
  data: {
    statusBarHeight: 20,
    stats: [],
    entries: profileEntries,
    loggedIn: false,
    userName: ''
  },

  onLoad() {
    try {
      const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : wx.getSystemInfoSync();
      if (info && info.statusBarHeight) this.setData({ statusBarHeight: info.statusBarHeight });
    } catch (error) { /* default height */ }
  },

  onShow() {
    const tab = this.getTabBar && this.getTabBar();
    if (tab) tab.setData({ selected: 4, hidden: false });
    this.refresh();
  },

  async refresh() {
    const records = await store.list();
    const minutes = records.reduce((sum, r) => sum + Math.max(0, Number(r.durationSeconds) || 0), 0);
    const latest = records.slice().sort((a, b) => Number(b.at) - Number(a.at))[0];
    this.setData({
      stats: [
        { label: '体验次数', value: String(records.length) },
        { label: '聆听时长', value: `${Math.floor(minutes / 60)} 分钟` },
        { label: '最近状态', value: latest ? (latest.feedback || '已完成') : '—' }
      ],
      entries: profileEntries,
      loggedIn: !!app.globalData.user,
      userName: app.globalData.user ? (app.globalData.user.name || '微信用户') : '未登录'
    });
  },

  allowLogin() {
    let deviceId = wx.getStorageSync('songbo_device_id');
    if (!deviceId) {
      deviceId = `dev-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
      wx.setStorageSync('songbo_device_id', deviceId);
    }
    wx.login({
      success: async result => {
        if (!result.code) { wx.showToast({ title: '微信登录失败', icon: 'none' }); return; }
        try {
          const user = await api.login(result.code, '', deviceId);
          app.globalData.user = { id: user.userId, name: user.nickname || '微信用户', mode: user.mode };
          wx.setStorageSync('songbo_user', app.globalData.user);
          wx.setStorageSync('songbo_auth_token', user.token);
          await store.importLegacy();
          await store.syncPending();
          await this.refresh();
          wx.showToast({ title: '已登录并同步', icon: 'success' });
        } catch (error) { wx.showToast({ title: error.message, icon: 'none' }); }
      }, fail: () => wx.showToast({ title: '微信登录失败', icon: 'none' })
    });
  },

  logout() {
    app.globalData.user = null;
    wx.removeStorageSync('songbo_user');
    wx.removeStorageSync('songbo_auth_token');
    this.refresh();
  },

  handleEntry(e) {
    const key = e.currentTarget.dataset.key;
    if (key === 'favorites') {
      wx.switchTab({ url: '/pages/favorites/favorites' });
      return;
    }
    if (key === 'records') {
      wx.navigateTo({ url: '/pages/records/records' });
      return;
    }
      if (key === 'devices') {
        wx.navigateTo({ url: '/pages/devices/devices' });
        return;
      }
      if (key === 'about') {
        wx.navigateTo({ url: '/pages/about/about' });
        return;
      }
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  }
});
