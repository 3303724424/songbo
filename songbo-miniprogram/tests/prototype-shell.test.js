const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.join(__dirname, '..');
const read = rel => fs.readFileSync(path.join(ROOT, rel), 'utf8');
const exists = rel => fs.existsSync(path.join(ROOT, rel));

const data = require('../utils/prototype-data');
const appConfig = JSON.parse(read('app.json'));

// 1. 五个 tab 与当前原型一致；旧的四入口不再是默认导航。
assert.deepEqual(
  appConfig.tabBar.list.map(item => `${item.text}:${item.pagePath}`),
  [
    '首页:pages/home/home',
    '探索:pages/explore/explore',
    '自然:pages/nature/nature',
    '收藏:pages/favorites/favorites',
    '我的:pages/profile/profile'
  ]
);
assert.equal(appConfig.pages[0], 'pages/home/home', '原型起始页应为首页而不是旧 splash');
for (const item of appConfig.tabBar.list) assert.ok(appConfig.pages.includes(item.pagePath));
assert.equal(appConfig.tabBar.custom, true);

// 2. 五页与共享文件均存在。
const pageDirs = ['home', 'explore', 'nature', 'favorites', 'profile'];
for (const name of pageDirs) {
  for (const ext of ['js', 'json', 'wxml', 'wxss']) {
    const rel = `pages/${name}/${name}.${ext}`;
    assert.ok(exists(rel), `${rel} 应存在`);
    assert.ok(read(rel).trim().length > 20, `${rel} 不应为空`);
  }
  const config = JSON.parse(read(`pages/${name}/${name}.json`));
  assert.equal(config.navigationStyle, 'custom');
  assert.ok(read(`pages/${name}/${name}.wxss`).includes('styles/prototype.wxss'));
}
for (const rel of [
  'styles/prototype.wxss',
  'utils/prototype-data.js',
  'utils/prototype-store.js',
  'utils/prototype-preview.js',
  'custom-tab-bar/index.js',
  'custom-tab-bar/index.wxml',
  'custom-tab-bar/index.wxss'
]) assert.ok(exists(rel), `${rel} 应存在`);

// 3. 纯函数数据口径与本地原型逐字一致。
assert.equal(data.quickGoals.map(item => `${item.label}/${item.en}`).join('|'), '放松减压/RELAX|恢复专注/FOCUS|舒缓助眠/SLEEP');
assert.equal(data.categories.map(item => item.title).join('|'), '五音颂钵|自然之声|引导冥想');
assert.equal(data.featured.title, '宫音《归心》');
assert.equal(data.featured.desc, '轻敲之间，听水声缓缓散开。');
assert.equal(data.featured.frequency, 'C3 130.81 Hz');
assert.deepEqual(data.filterExploreTracks('all').map(item => item.id), ['morning', 'moonlight', 'focus-echo']);
assert.deepEqual(data.filterExploreTracks('relax').map(item => item.id), ['morning', 'quiet-lamp']);
assert.deepEqual(data.filterExploreTracks('sleep').map(item => item.id), ['moonlight', 'quiet-lamp', 'candle-dream']);
assert.deepEqual(data.filterExploreTracks('meditate').map(item => item.id), ['quiet-lamp', 'candle-dream', 'moonlight']);
assert.deepEqual(data.filterExploreTracks('focus').map(item => item.id), ['focus-echo']);
assert.equal(data.filterExploreTracks('all').length, 3);
data.filterExploreTracks('all')[0].title = 'changed';
assert.equal(data.exploreTracks[0].title, '徵音《晨间清音》', '筛选不应暴露可变引用');
assert.deepEqual(data.natureItems.map(item => item.title), ['林间溪流', '风过树梢', '细雨落花']);
assert.equal(data.stillWater.meta, '10 分钟 · 林间溪流');
assert.equal(data.defaultFavorites[1].title, '徵音《晨间清音》');
assert.equal(data.defaultFavorites[2].meta, '20 分钟 · 睡前冥想');

// 4. 本地收藏：默认三条，删除只影响本机 storage，可复位。
const storage = {};
global.wx = {
  getStorageSync(key) { return Object.prototype.hasOwnProperty.call(storage, key) ? storage[key] : ''; },
  setStorageSync(key, value) { storage[key] = value; }
};
const store = require('../utils/prototype-store');
assert.equal(store.favoriteCount(), 3);
assert.deepEqual(store.favoriteItems().map(item => item.id), ['guixin', 'morning', 'quiet-lamp']);
const afterRemove = store.removeFavorite('morning');
assert.deepEqual(afterRemove.map(item => item.id), ['guixin', 'quiet-lamp']);
assert.equal(store.favoriteCount(), 2);
assert.deepEqual(storage[store.FAVORITES_KEY], ['guixin', 'quiet-lamp']);
store.resetFavorites();
assert.equal(store.favoriteCount(), 3);
assert.equal(store.favoriteItems().length, 3);
delete global.wx;

// 5. 原型主文字：与 OpenPencil「钵语知心 · 五音交互版」逐字对齐。
const homeWxml = read('pages/home/home.wxml');
for (const text of ['让声音回归自然', 'LET SOUND RETURN TO NATURE', '五音定制', 'AI 智能匹配你的专属颂钵，约 40 秒完成。', '今日五音推荐', '此刻想要', '从五志场景开始匹配']) {
  assert.ok(homeWxml.includes(text), `首页应包含原型文字：${text}`);
}
const exploreWxml = read('pages/explore/explore.wxml');
for (const text of ['按场景听', '全部声音', 'ALL SOUNDS', '清晨、午后或睡前，选一段适合此刻的五音声浴。']) {
  assert.ok(exploreWxml.includes(text), `探索页应包含原型文字：${text}`);
}
const natureWxml = read('pages/nature/nature.wxml');
for (const text of ['听见林间', '自然之声', '与颂钵一起听', 'stillWater']) assert.ok(natureWxml.includes(text));
const favoritesWxml = read('pages/favorites/favorites.wxml');
for (const text of ['喜欢的声音', '我的收藏', '把想再次听见的声音，留在这里。']) assert.ok(favoritesWxml.includes(text));
const profileWxml = read('pages/profile/profile.wxml');
for (const text of ['钵语知心', '我的聆听', 'wx:for="{{stats}}"', 'wx:for="{{entries}}"']) assert.ok(profileWxml.includes(text));
assert.deepEqual(data.profileEntries.map(item => item.title), ['你的五音档案', '我的收藏', '设备与数据', '关于钵语知心']);

// 5b. 2026-12-26 复刻指令：页面内不出现“本地演示”等原型之外的说明小字；纯前端阶段说明只进入 Git/文档/展示片标注。
const activePages = appConfig.pages.map(rel => `${rel}.wxml`);
for (const rel of activePages) {
  const text = read(rel);
  for (const banned of ['本地演示', 'proto-demo-note', 'copy.demoNote', 'review-demo-note', 'survey-complete-demo', 'archive-demo-badge']) {
    assert.ok(!text.includes(banned), `${rel} 不应再出现原型外的演示小字：${banned}`);
  }
}
assert.ok(!/\.proto-demo-note\s*\{/.test(read('styles/prototype.wxss')), '共享样式不再提供常驻演示说明条');
assert.equal(data.featured.title, '宫音《归心》');
// 底部导航 1:1：每一页有选中态实心图标，中心自然保持铜棕实心叶 + 浅杏圆底。
const tabJs = read('custom-tab-bar/index.js');
for (const icon of ['nav-home-active.svg', 'nav-explore-active.svg', 'nav-favorites-active.svg', 'nav-profile-active.svg']) {
  assert.ok(tabJs.includes(icon), `tabBar 应包含选中态图标 ${icon}`);
  assert.ok(exists(`assets/prototype/icons/${icon}`), `选中态图标应存在 ${icon}`);
}
assert.ok(read('custom-tab-bar/index.wxml').includes('selected === index && item.iconActive ? item.iconActive : item.icon'));
assert.ok(read('custom-tab-bar/index.wxss').includes('background: #F2D9AE'));
// 动效借鉴（原生 WXSS 重写，不引入外部运行时）：按压回弹、抽屉、均衡器、脉冲、呼吸光、加载。
const protoCss = read('styles/prototype.wxss');
for (const token of ['cubic-bezier(.34, 1.56, .64, 1)', 'protoEqBounce', 'protoSpin', 'prefers-reduced-motion']) {
  assert.ok(protoCss.includes(token), `共享动效应包含 ${token}`);
}
assert.ok(read('pages/listening/listening.wxss').includes('playerBreathe'));
assert.ok(read('pages/listening/listening.wxml').includes('player-breath'));
assert.ok(read('pages/listening/listening.js').includes('audio.onPlay'));
assert.ok(read('pages/records/records.wxss').includes('archivePulse 1.15s ease-out 3 both'));

// 6. 新页面与试听边界：无后端请求、无旧 api 依赖、无硬件调用。
const changedJs = [
  'app.json',
  'custom-tab-bar/index.js',
  'utils/prototype-data.js',
  'utils/prototype-store.js',
  'utils/prototype-preview.js',
  ...pageDirs.map(name => `pages/${name}/${name}.js`)
];
for (const rel of changedJs) {
  const text = read(rel);
  for (const banned of ['wx.request', 'wx.uploadFile', 'wx.downloadFile', 'wx.connectSocket', 'wx.openBluetoothAdapter', '/utils/api', 'api.js']) {
    assert.ok(!text.includes(banned), `${rel} 不应包含 ${banned}`);
  }
}
assert.ok(!read('pages/home/home.js').includes('/pages/player/player'), 'Batch 1 点击试听只使用本地短音频，不接旧播放器真实链路');
assert.equal(data.previewAudio, '/assets/audio/bowl-gong.mp3');
assert.ok(read('utils/prototype-preview.js').includes("require('./prototype-data')"));
assert.ok(read('custom-tab-bar/index.js').includes('/pages/explore/explore'));
assert.ok(!read('custom-tab-bar/index.js').includes('/pages/experience/experience'));

// 7. 本地静态素材引用存在；未引入整份设计图层。
const allNewText = changedJs.filter(rel => rel.endsWith('.wxml') || rel.endsWith('.js') || rel.endsWith('.json')).map(read).join('\n')
  + pageDirs.map(name => read(`pages/${name}/${name}.wxml`)).join('\n')
  + pageDirs.map(name => read(`pages/${name}/${name}.js`)).join('\n')
  + read('utils/prototype-data.js');
const assetRefs = new Set();
for (const match of allNewText.matchAll(/['"](\/assets\/[^'"]+)['"]/g)) assetRefs.add(match[1]);
for (const match of allNewText.matchAll(/src="(\/assets\/[^"]+)"/g)) assetRefs.add(match[1]);
assert.ok(assetRefs.size >= 10, '应至少引用原型所需的多张本地素材与图标');
for (const asset of assetRefs) assert.ok(exists(asset.slice(1)), `素材不存在：${asset}`);
assert.ok(!exists('assets/prototype/design-canvas.json'), '不应提交整份图层 JSON');

// 8. WXML 基本结构配对与 WXSS 花括号配对。
for (const rel of [...pageDirs.map(name => `pages/${name}/${name}.wxml`), 'custom-tab-bar/index.wxml']) {
  const text = read(rel).replace(/<!--[\s\S]*?-->/g, '');
  const stack = [];
  for (const match of text.matchAll(/<(\/?)([a-zA-Z][\w-]*)([^>]*)>/g)) {
    const closing = match[1] === '/';
    const name = match[2];
    const selfClosing = /\/\s*$/.test(match[3]) || name === 'image' || name === 'input' || name === 'br';
    if (closing) {
      const open = stack.pop();
      assert.equal(open, name, `${rel} 标签错配：期望 </${open}>，实际 </${name}>`);
    } else if (!selfClosing) stack.push(name);
  }
  assert.deepEqual(stack, [], `${rel} 存在未闭合标签：${stack.join(',')}`);
}
for (const rel of [...pageDirs.map(name => `pages/${name}/${name}.wxss`), 'styles/prototype.wxss', 'custom-tab-bar/index.wxss']) {
  const text = read(rel);
  let depth = 0;
  for (const ch of text) {
    if (ch === '{') depth += 1;
    if (ch === '}') depth -= 1;
    assert.ok(depth >= 0, `${rel} 花括号提前闭合`);
  }
  assert.equal(depth, 0, `${rel} 花括号未配对`);
}

console.log('PASS: prototype shell data, five-tab navigation, local favorites, copy and static structure');
