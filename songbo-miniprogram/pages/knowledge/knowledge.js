const { infoViewModel, readStatusBarHeight } = require('../../utils/prototype-discovery');
Page({
  data: { statusBarHeight: 20, view: infoViewModel('knowledge') },
  onLoad() { this.setData({ statusBarHeight: readStatusBarHeight() }); },
  goHome() { wx.switchTab({ url: '/pages/home/home' }); },
  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  }
});
