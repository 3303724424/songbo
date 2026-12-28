const app = getApp();
const {
  EMOTION_COPY: COPY,
  DEFAULT_EMOTION,
  emotionOptions,
  normalizeEmotion,
  readStatusBarHeight
} = require('../../utils/prototype-discovery');
const survey = require('../../utils/prototype-survey');

Page({
  data: {
    statusBarHeight: 20,
    copy: COPY,
    selectedId: DEFAULT_EMOTION,
    options: emotionOptions(DEFAULT_EMOTION)
  },

  onLoad() {
    this.setData({ statusBarHeight: readStatusBarHeight(), options: emotionOptions(this.data.selectedId) });
  },

  chooseEmotion(e) {
    const id = normalizeEmotion(e && e.currentTarget && e.currentTarget.dataset ? e.currentTarget.dataset.id : '');
    this.setData({ selectedId: id, options: emotionOptions(id) });
  },

  startMatching() {
    const emotionId = normalizeEmotion(this.data.selectedId);
    app.globalData.emotionPreset = emotionId;
    app.globalData.surveyPreset = {
      emotionId,
      directionId: survey.directionForEmotion(emotionId)
    };
    wx.navigateTo({ url: '/pages/devices/devices?flow=survey' });
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  }
});
