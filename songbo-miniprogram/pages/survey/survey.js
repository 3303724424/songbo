const app = getApp();

Page({
  data: {
    goals: ['放松安定', '准备入睡', '恢复专注', '冥想'],
    durations: ['3 分钟', '10 分钟', '20 分钟'],
    sounds: ['轻柔、留白多', '节奏更清晰', '极低音量'],
    events: ['压力事务', '睡前思绪', '身体疲惫', '没有明确原因'],
    discomforts: ['没有', '有一点不适', '明显不适，不想继续'],
    goal: '放松安定', duration: '10 分钟', sound: '轻柔、留白多',
    event: '没有补充', discomfort: '没有', isReturning: false,
    showAdjust: true, showDetails: false, showDurationPicker: false,
    customMinutes: 15, isCustomDuration: false, showNotice: true
  },
  onShow() { wx.hideTabBar(); },
  onLoad() {
    const used = wx.getStorageSync('songbo_has_used');
    const p = app.globalData.preferences || {};
    const duration = p.duration || '10 分钟';
    const matched = /^(\d+) 分钟$/.exec(duration);
    this.setData({ isReturning: !!used, showAdjust: !used, goal: p.goal === '尽快安静下来' ? '放松安定' : (p.goal || '放松安定'), duration, sound: p.sound || '轻柔、留白多', customMinutes: matched ? Number(matched[1]) : 15, isCustomDuration: !this.data.durations.includes(duration), showNotice: true });
  },
  startSurvey() { this.setData({ showNotice: false }); },
  selectGoal(e) { this.setData({ goal: e.currentTarget.dataset.value }); },
  selectDuration(e) { this.setData({ duration: e.currentTarget.dataset.value, isCustomDuration: false }); },
  openDurationPicker() { this.setData({ showDurationPicker: true }); },
  closeDurationPicker() { this.setData({ showDurationPicker: false }); },
  stopTap() {},
  customMinuteChange(e) { this.setData({ customMinutes: Number(e.detail.value) }); },
  chooseQuickMinute(e) { this.setData({ customMinutes: Number(e.currentTarget.dataset.value) }); },
  confirmCustomDuration() { this.setData({ duration: `${this.data.customMinutes} 分钟`, isCustomDuration: true, showDurationPicker: false }); },
  selectSound(e) { this.setData({ sound: e.currentTarget.dataset.value }); },
  selectEvent(e) { this.setData({ event: e.currentTarget.dataset.value }); },
  selectDiscomfort(e) { this.setData({ discomfort: e.currentTarget.dataset.value }); },
  toggleAdjust() { this.setData({ showAdjust: true }); },
  toggleDetails() { this.setData({ showDetails: !this.data.showDetails }); },
  next() {
    app.globalData.survey = { event: this.data.event, discomfort: this.data.discomfort };
    app.globalData.preferences = { goal: this.data.goal, duration: this.data.duration, sound: this.data.sound };
    app.globalData.session.beforeLevel = null;
    app.globalData.session.mode = this.data.discomfort === '明显不适，不想继续' ? 'alternative' : 'bowl';
    wx.navigateTo({ url: '/pages/devices/devices' });
  }
});
