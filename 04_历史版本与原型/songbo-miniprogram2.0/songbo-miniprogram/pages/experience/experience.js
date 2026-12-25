const app = getApp()
const { tracks } = require('../../utils/catalog')

Page({
  data: {
    categories: [{ id: 'all', name: '全部' }, { id: 'pure', name: '颂钵纯音' }, { id: 'music', name: '轻音乐' }, { id: 'nature', name: '自然声' }],
    selectedCategory: 'all',
    filteredTracks: tracks,
    featured: tracks[0]
  },
  onShow() {
    const tab = this.getTabBar && this.getTabBar()
    if (tab) tab.setData({ selected: 1 })
  },
  selectCategory(e) {
    const selectedCategory = e.currentTarget.dataset.id
    const filteredTracks = tracks.filter(track => selectedCategory === 'all' || track.type === selectedCategory)
    this.setData({ selectedCategory, filteredTracks })
  },
  startTrack(e) {
    const id = e.currentTarget.dataset.id || 'pure-1'
    const track = tracks.find(item => item.id === id)
    if (!track) return
    app.globalData.session = {
      output: '外放',
      beforeLevel: null,
      afterLevel: null,
      mode: 'generic',
      trackTitle: track.title,
      durationMinutes: track.minutes,
      cover: track.cover
    }
    wx.navigateTo({ url: '/pages/player/player' })
  },
  customize() {
    wx.navigateTo({ url: '/pages/survey/survey' })
  }
})
