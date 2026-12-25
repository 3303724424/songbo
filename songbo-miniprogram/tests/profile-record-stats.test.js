const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../pages/profile/profile.js'), 'utf8');
const prototypeData = require('../utils/prototype-data');
let favoriteCount = 2;
let definition;
const sandbox = {
  Page: page => { definition = page; },
  wx: {
    getWindowInfo: () => ({ statusBarHeight: 24 }),
    switchTab() {},
    navigateTo() {},
    navigateBack() {},
    showToast() {}
  },
  require: request => {
    if (request === '../../utils/prototype-data') return prototypeData;
    if (request === '../../utils/prototype-store') return { favoriteCount: () => favoriteCount };
    throw new Error(`unexpected require ${request}`);
  }
};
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
assert.equal(page.data.stats[0].value, '13 次');
assert.equal(page.data.stats[1].value, '2 段', '收藏数应来自本地收藏状态');
assert.equal(page.data.stats[2].value, '10 分钟');
assert.equal(page.data.entries.map(item => item.key).join(','), 'records,favorites,devices,about');
favoriteCount = 0;
page.refresh();
assert.equal(page.data.stats[1].value, '0 段');
console.log('PASS: profile statistics use local favorites count and prototype demo baseline');
