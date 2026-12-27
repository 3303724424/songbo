const app = getApp();
const {
  SEARCH_COPY: COPY,
  SEARCH_CHIPS,
  searchTracks,
  recentIsSample,
  readStatusBarHeight
} = require('../../utils/prototype-discovery');
const { createPreviewController } = require('../../utils/prototype-preview');
const { recordRecent } = require('../../utils/prototype-store');

Page({
  data: {
    statusBarHeight: 20,
    copy: COPY,
    chips: SEARCH_CHIPS.map(label => ({ label, active: false })),
    query: '',
    activeChip: '',
    listTitle: COPY.recentTitle,
    listEn: COPY.recentEn,
    results: [],
    empty: false,
    activeTrackId: ''
  },

  onLoad() {
    this.setData({ statusBarHeight: readStatusBarHeight() });
    this.preview = createPreviewController(
      ({ playingId }) => {
        this.setData({
          activeTrackId: playingId,
          results: this.data.results.map(item => ({ ...item, playing: item.id === playingId }))
        });
      },
      () => wx.showToast({ title: '试听暂不可用，请稍后重试', icon: 'none' })
    );
    this.refreshResults('', '');
  },

  onShow() {
    // 从其他页面试听后返回时刷新“最近聆听”；输入或场景筛选期间不覆盖结果。
    if (!String(this.data.query || '').trim() && !this.data.activeChip) this.refreshResults('', '');
  },

  onHide() { if (this.preview) this.preview.pause(); },
  onUnload() { if (this.preview) this.preview.destroy(); },

  refreshResults(query, chip) {
    const source = searchTracks(query, chip);
    const currentId = this.data.activeTrackId;
    const stillVisible = Boolean(currentId) && source.some(item => item.id === currentId);
    if (currentId && !stillVisible && this.preview) this.preview.pause();
    const results = source.map(item => ({
      ...item,
      playing: stillVisible && currentId === item.id
    }));
    const filtering = Boolean(String(query || '').trim() || chip);
    this.setData({
      results,
      activeTrackId: stillVisible ? currentId : '',
      empty: results.length === 0,
      listTitle: filtering ? COPY.resultTitle : COPY.recentTitle,
      listEn: filtering ? 'RESULTS' : COPY.recentEn,
      chips: SEARCH_CHIPS.map(label => ({ label, active: label === chip }))
    });
  },

  onSearchInput(e) {
    const query = e && e.detail ? String(e.detail.value || '') : '';
    this.setData({ query });
    this.refreshResults(query, this.data.activeChip);
  },

  tapChip(e) {
    const label = e && e.currentTarget && e.currentTarget.dataset ? e.currentTarget.dataset.label : '';
    if (!SEARCH_CHIPS.includes(label)) return;
    const next = this.data.activeChip === label ? '' : label;
    this.setData({ activeChip: next });
    this.refreshResults(this.data.query, next);
  },

  clearSearch() {
    this.setData({ query: '', activeChip: '' });
    this.refreshResults('', '');
  },

  toggleTrack(e) {
    if (!this.preview) return;
    const id = e && e.currentTarget && e.currentTarget.dataset ? e.currentTarget.dataset.id : '';
    if (!id) return;
    const item = this.data.results.find(result => result.id === id);
    const started = this.preview.toggle(id);
    if (started && item && item.contentId) recordRecent(item.contentId);
  },

  goBack() {
    if (getCurrentPages().length > 1) wx.navigateBack();
    else wx.switchTab({ url: '/pages/home/home' });
  }
});
