const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const storage = {};
global.wx = {
  getStorageSync(key) { return Object.prototype.hasOwnProperty.call(storage, key) ? storage[key] : ''; },
  setStorageSync(key, value) { storage[key] = value; },
  getWindowInfo: () => ({ statusBarHeight: 24 }),
  showToast() {},
  switchTab() {},
  navigateTo() {},
  reLaunch() {},
  navigateBack() {}
};

const app = { globalData: { preferences: { duration: '10 分钟' } } };
const prototypeData = require('../utils/prototype-data');
const prototypeProfile = require('../utils/prototype-profile');
const store = require('../utils/prototype-store');
const records = require('../utils/prototype-records');
let definition;
const sandbox = {
  Page: page => { definition = page; },
  getApp: () => app,
  getCurrentPages: () => [{ route: 'pages/profile/profile' }],
  wx: global.wx,
  require: request => {
    if (request === '../../utils/prototype-data') return prototypeData;
    if (request === '../../utils/prototype-profile') return prototypeProfile;
    throw new Error(`unexpected require ${request}`);
  }
};
const source = fs.readFileSync(path.join(__dirname, '../pages/profile/profile.js'), 'utf8');
vm.runInNewContext(source, sandbox, { filename: 'profile.js' });

const page = {
  ...definition,
  data: { ...definition.data, stats: definition.data.stats.map(item => ({ ...item })) },
  setData(patch) { Object.assign(this.data, patch); },
  getTabBar: () => ({ setData() {} })
};
page.onLoad();
page.onShow();
assert.equal(page.data.stats.length, 3);
assert.equal(page.data.stats[0].value, '13 次', '无本机保存记录时为原型 13 次演示基线');
assert.equal(page.data.stats[1].value, '3 段', '收藏数应来自本地收藏状态');
assert.equal(page.data.stats[2].value, '10 分钟');
assert.equal(page.data.entries.map(item => item.key).join(','), 'records,favorites,devices,about');

// 取消收藏后我的页同步减少；保存本地复测后体验次数递增；问卷选择的新时长同步为最近方案。
store.removeFavorite('guixin');
assert.equal(store.favoriteCount(), 2);
page.refresh();
assert.equal(page.data.stats[1].value, '2 段');

const saved = records.saveReview(records.buildReviewRecord({
  session: records.resolveReviewSession({ connected: true, simulatedDevice: true, elapsedSeconds: 300, guideId: 'morning' }),
  feedback: '更放松一些',
  connected: true,
  now: Date.now()
}));
assert.equal(saved.count, 1);
app.globalData.preferences.duration = '20 分钟';
page.refresh();
assert.equal(page.data.stats[0].value, '14 次');
assert.equal(page.data.stats[1].value, '2 段');
assert.equal(page.data.stats[2].value, '20 分钟');

// 与五音档案累计口径一致：13 条样稿基线 + 本地保存条数。
assert.equal(records.buildArchive().stats[0].value, '14 次');

delete global.wx;
console.log('PASS: profile statistics derive from local favorites, saved reviews and latest local plan choice');
