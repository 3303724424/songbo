const TAB_LIST = [
  { text: '首页', pagePath: '/pages/home/home', icon: '/assets/prototype/icons/nav-home.svg', iconActive: '/assets/prototype/icons/nav-home-active.svg' },
  { text: '探索', pagePath: '/pages/explore/explore', icon: '/assets/prototype/icons/nav-explore.svg', iconActive: '/assets/prototype/icons/nav-explore-active.svg' },
  { text: '自然', pagePath: '/pages/nature/nature', icon: '/assets/prototype/icons/nav-nature.svg', center: true },
  { text: '收藏', pagePath: '/pages/favorites/favorites', icon: '/assets/prototype/icons/nav-favorites.svg', iconActive: '/assets/prototype/icons/nav-favorites-active.svg' },
  { text: '我的', pagePath: '/pages/profile/profile', icon: '/assets/prototype/icons/nav-profile.svg', iconActive: '/assets/prototype/icons/nav-profile-active.svg' }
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
