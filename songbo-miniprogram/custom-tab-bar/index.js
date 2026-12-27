const TAB_LIST = [
  // 每个 tab 的选中态直接复用 OpenPencil 原稿底部导航切图：墨绿底纹、弧线、原稿图标与文字像素一致。
  { text: '首页', pagePath: '/pages/home/home', bar: '/assets/prototype/original/tabbar-home.png' },
  { text: '探索', pagePath: '/pages/explore/explore', bar: '/assets/prototype/original/tabbar-explore.png' },
  { text: '自然', pagePath: '/pages/nature/nature', bar: '/assets/prototype/original/tabbar-nature.png' },
  { text: '收藏', pagePath: '/pages/favorites/favorites', bar: '/assets/prototype/original/tabbar-favorites.png' },
  { text: '我的', pagePath: '/pages/profile/profile', bar: '/assets/prototype/original/tabbar-profile.png' }
];

Component({
  data: {
    selected: 0,
    hidden: false,
    list: TAB_LIST
  },
  lifetimes: {
    attached() { this.syncSelected(); }
  },
  pageLifetimes: {
    show() { this.syncSelected(); }
  },
  methods: {
    syncSelected() {
      const pages = getCurrentPages();
      const route = pages.length ? `/${pages[pages.length - 1].route}` : '';
      const selected = this.data.list.findIndex(item => item.pagePath === route);
      if (selected >= 0 && selected !== this.data.selected) this.setData({ selected });
    },
    switchTab(e) {
      const { path } = e.currentTarget.dataset;
      if (!path) return;
      const current = this.data.list[this.data.selected];
      if (current && current.pagePath === path) return;
      wx.switchTab({ url: path });
    }
  }
});
