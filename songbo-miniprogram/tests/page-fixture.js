// 载入实际小程序页面。每个测试文件由 node --test 在独立进程内运行。
module.exports = function fixture(globalData = {}) {
  const storage = {};
  const routes = [];
  const app = { globalData };
  global.getApp = () => app;
  global.wx = {
    getWindowInfo: () => ({ statusBarHeight: 44, windowWidth: 375, windowHeight: 667 }),
    getStorageSync: key => storage[key] ?? '',
    setStorageSync(key, value) { storage[key] = value; },
    navigateTo({ url }) { routes.push(url); },
    redirectTo({ url }) { routes.push(url); },
    reLaunch({ url }) { routes.push(url); },
    showToast() {}, showModal() {}, showLoading() {}, hideLoading() {}, hideTabBar() {},
    createSelectorQuery() {
      return { in() { return this; }, select() { return this; }, boundingClientRect() { return this; }, exec() {} };
    },
    request(options) { throw new Error('Unexpected request ' + options.url); }
  };
  function load(name) {
    let def;
    global.Page = value => { def = value; };
    const file = require.resolve('../pages/' + name + '/' + name);
    delete require.cache[file];
    require(file);
    const page = { ...def, data: JSON.parse(JSON.stringify(def.data)),
      setData(next, cb) { Object.assign(this.data, next); if (cb) cb(); } };
    if (page.onLoad) page.onLoad({});
    return page;
  }
  return { app, routes, storage, load };
};
