const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.join(__dirname, '..');
const read = rel => fs.readFileSync(path.join(ROOT, rel), 'utf8');
const homeWxml = read('pages/home/home.wxml');
const homeWxss = read('pages/home/home.wxss');
const homeJs = read('pages/home/home.js');
const { quickGoals } = require('../utils/prototype-data');
const persistence = require('../utils/prototype-persistence');

const confirmMsMatch = homeJs.match(/const\s+QUICK_GOAL_CONFIRM_MS\s*=\s*(\d+)\s*;/);
assert.ok(confirmMsMatch, 'home.js 应在模块顶部声明 QUICK_GOAL_CONFIRM_MS 常量');
const QUICK_GOAL_CONFIRM_MS = Number(confirmMsMatch[1]);
assert.ok(
  QUICK_GOAL_CONFIRM_MS >= 120 && QUICK_GOAL_CONFIRM_MS <= 220,
  `QUICK_GOAL_CONFIRM_MS 应在 120–220ms 确认窗口范围，实际 ${QUICK_GOAL_CONFIRM_MS}`
);
const CONFIRM_WAIT_MS = QUICK_GOAL_CONFIRM_MS + 20;
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));

const QUICK_GOALS = [
  { key: 'relax', label: '放松减压', en: 'RELAX', goal: '放松安定' },
  { key: 'focus', label: '恢复专注', en: 'FOCUS', goal: '恢复专注' },
  { key: 'sleep', label: '舒缓助眠', en: 'SLEEP', goal: '准备入睡' }
];

function cssRule(css, selector) {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const match = css.match(new RegExp(`${escaped}\\s*\\{([^}]*)\\}`));
  assert.ok(match, `应存在样式规则 ${selector}`);
  return match[1];
}

function cssSelectors(css) {
  const clean = css.replace(/\/\*[\s\S]*?\*\//g, '');
  return [...clean.matchAll(/(?:^|\})\s*([^{}@]+)\{/g)].map(match => match[1].trim()).filter(Boolean);
}

test('首页快捷项保持统一中性外框，选中与按下态只作用于单个 quick-item', () => {
  assert.equal((homeWxml.match(/class="quick-row"/g) || []).length, 1, '只应有一个 quick-row 外框容器');
  const rowTag = homeWxml.match(/<view\s+class="quick-row"[^>]*>/);
  assert.ok(rowTag, 'quick-row 应保持固定中性 class');
  assert.ok(!/selected|active|hover/i.test(rowTag[0]), '外框本身不得带选中/激活/按下的动态类或属性');

  assert.ok(
    homeWxml.includes(`class="quick-item {{selectedGoalKey === item.key ? 'is-selected' : ''}}"`),
    '每项按 selectedGoalKey===item.key 单独生成 is-selected'
  );
  assert.ok(homeWxml.includes('hover-class="quick-item-hover"'), '每项按下态仍绑定 quick-item-hover');
  assert.ok(homeWxml.includes('hover-start-time="0"'), '按下反馈应及时触发');
  assert.ok(!homeWxml.includes('quick-bg'), 'WXML 中不应再保留逐项底图 quick-bg');
  assert.ok(!homeWxml.includes('item.glass'), 'WXML 中不应再引用逐项磨砂底图');
  assert.ok(
    homeWxml.includes(`aria-label="{{item.label}}{{selectedGoalKey === item.key ? '，已选中' : ''}}"`),
    '辅助技术可识别当前单项选中状态'
  );
  assert.ok(!homeWxml.includes('aria-selected'), '不应给外框或三按钮添加错误的整体 aria-selected');

  assert.ok(!/\.quick-bg\b/.test(homeWxss), 'WXSS 中不应再保留旧逐项底图规则');

  const rowRule = cssRule(homeWxss, '.quick-row');
  assert.match(rowRule, /border-radius:\s*24rpx/, '外框为统一圆角容器');
  assert.match(rowRule, /background:\s*linear-gradient\(/, '外框使用单一暖玻璃背景');
  assert.match(rowRule, /border:\s*1rpx solid rgba\(255,\s*245,\s*220,\s*\.22\)/, '外框保留细边');
  assert.match(rowRule, /backdrop-filter:\s*blur\(12rpx\)/, '外框保留磨砂玻璃质感');
  assert.match(rowRule, /overflow:\s*hidden/, '外框裁切内部项，避免逐项圆角外露');
  assert.match(rowRule, /left:\s*34rpx;[^}]*right:\s*34rpx;[^}]*top:\s*517rpx/, '保持顶部绝对定位安全区');
  assert.match(rowRule, /height:\s*108rpx/, '外框总高保持约108rpx');
  assert.match(rowRule, /padding:\s*4rpx/, '外框内边距为单项高亮留出呼吸空间');
  assert.equal((homeWxss.match(/\.quick-row\s*\{/g) || []).length, 1, '外框只有一条中性基础规则');
  for (const selector of cssSelectors(homeWxss)) {
    if (selector.includes('.quick-row')) {
      assert.equal(selector, '.quick-row', '外框选择器不得带任何选中/按下状态');
    }
  }

  const itemRule = cssRule(homeWxss, '.quick-item');
  assert.match(itemRule, /(?:^|;)\s*background\s*:\s*transparent\s*(?:;|$)/, '单项默认背景透明');
  assert.match(itemRule, /(?:^|;)\s*border\s*:\s*0\s*(?:;|$)/, '单项默认无边框');
  assert.match(itemRule, /(?:^|;)\s*border-radius\s*:\s*(?:0|0rpx)\s*(?:;|$)/, '单项默认无独立圆角');
  assert.match(itemRule, /(?:^|;)\s*box-shadow\s*:\s*none\s*(?:;|$)/, '单项默认无投影');
  assert.match(itemRule, /(?:^|;)\s*flex\s*:\s*1\s*;/, '三项等分排布');
  assert.match(itemRule, /min-width:\s*0/, '三项不产生水平溢出');
  assert.ok(!/\.quick-item\s*\+\s*\.quick-item/.test(homeWxss), '不再保留逐项内部竖分隔线规则');
  const quickItemSelectors = cssSelectors(homeWxss).filter(selector => selector.startsWith('.quick-item'));
  assert.ok(quickItemSelectors.length >= 1, '应存在快捷项样式规则');
  for (const selector of quickItemSelectors) {
    assert.ok(!/border-left/.test(cssRule(homeWxss, selector)), `快捷项规则 ${selector} 不再使用内部竖分隔线`);
  }
  assert.ok(!itemRule.includes('quick-icon') && !itemRule.includes('url('), '单项默认无独立底图');

  const hoverRule = cssRule(homeWxss, '.quick-item-hover');
  assert.match(hoverRule, /background:\s*rgba\(255,\s*231,\s*176,\s*\.10\)/, '按下态为很轻的暖金半透明底');
  assert.match(hoverRule, /box-shadow:\s*inset/, '按下态带轻内描边');
  const hoverSelectors = cssSelectors(homeWxss).filter(selector => selector.includes('quick-item-hover'));
  assert.ok(hoverSelectors.length >= 1, '存在独立按下态规则');
  assert.ok(hoverSelectors.every(selector => !selector.includes('.quick-row')), '按下态不涉及外框');

  const selectedRule = cssRule(homeWxss, '.quick-item.is-selected');
  assert.match(
    selectedRule,
    /background:\s*linear-gradient\(160deg,\s*rgba\(255,\s*224,\s*156,\s*\.18\)\s*0%,\s*rgba\(255,\s*198,\s*112,\s*\.09\)\s*52%,\s*rgba\(255,\s*214,\s*140,\s*\.07\)\s*100%\)/,
    '选中态独立暖金玻璃底渐变（更克制的低 alpha）'
  );
  assert.ok(!/rgba\(255,\s*224,\s*156,\s*\.26\)/.test(selectedRule), '选中态不再使用旧的高 alpha .26 暖金底');
  assert.match(selectedRule, /border-radius:\s*18rpx/, '选中态约18rpx圆角');
  assert.match(selectedRule, /box-shadow:\s*inset[^;]*rgba\(255,\s*224,\s*160,\s*\.58\)/, '选中态含清楚但不过亮的暖金内描边');
  assert.match(selectedRule, /box-shadow:[^;]*0\s+4rpx\s+12rpx/, '选中态带小范围柔和投影');
  for (const selector of cssSelectors(homeWxss)) {
    if (selector.includes('is-selected')) {
      assert.ok(
        selector === '.quick-item.is-selected' || selector.startsWith('.quick-item.is-selected '),
        `选中态样式仅限定在 .quick-item.is-selected 及其后代：${selector}`
      );
    }
  }
  const selectedLabelRule = cssRule(homeWxss, '.quick-item.is-selected .quick-label');
  assert.match(selectedLabelRule, /color:\s*#FFF9E8/, '选中项中文标题为近白暖色');
  assert.match(selectedLabelRule, /font-weight:\s*500/, '选中项中文标题略加重');
  const selectedEnRule = cssRule(homeWxss, '.quick-item.is-selected .quick-en');
  assert.match(selectedEnRule, /color:\s*rgba\(255,\s*246,\s*226,\s*\.98\)/, '选中项英文为近白暖色');
  const selectedIconRule = cssRule(homeWxss, '.quick-item.is-selected .quick-icon');
  assert.match(selectedIconRule, /opacity:/, '选中项图标仅做轻微透明度强调');
  assert.ok(!/(?:^|[;\s{])filter\s*:/.test(homeWxss), '不使用异常滤镜');
});

test('三项快捷目标的顺序、图标、中文/英文标签与数据键保持不变', () => {
  assert.deepEqual(
    quickGoals.map(item => ({
      key: item.key,
      label: item.label,
      en: item.en,
      goal: item.goal
    })),
    QUICK_GOALS
  );
  for (const item of quickGoals) {
    assert.ok(fs.existsSync(path.join(ROOT, item.icon.slice(1))), `缺少快捷图标 ${item.icon}`);
  }
  assert.ok(homeWxml.includes('src="{{item.icon}}"'), '保留每项原始图标');
  assert.ok(homeWxml.includes('class="quick-label">{{item.label}}'), '保留中文标签');
  assert.ok(homeWxml.includes('class="quick-en">{{item.en}}'), '保留英文标签');
  assert.ok(homeWxml.includes('data-key="{{item.key}}"'), '保留每项 key 数据键');
  assert.ok(homeWxml.includes('data-goal="{{item.goal}}"'), '保留每项 goal 数据键');
  assert.ok(homeWxml.includes('bindtap="goGoal"'), '每项仍绑定 goGoal');
  assert.ok(homeWxml.includes('aria-role="button"'), '保留按钮可访问语义');
  assert.equal(quickGoals.length, 3, '仍保留三个并列快捷选项，不退化为单一按钮');
});

test('初始化未选中任何快捷项，依次点击仅保留唯一选中项并写入 goal / preset / 持久化存储', async () => {
  const fixture = require('./page-fixture');
  const { app, routes, storage, load } = fixture({});
  const page = load('home');

  assert.equal(page.data.selectedGoalKey, '', '首次进入不应默认选中某项');
  const selectionKeys = Object.keys(page.data).filter(key => /select/i.test(key));
  assert.deepEqual(selectionKeys, ['selectedGoalKey'], 'data 中只有一个选中键，不存在多选字段');
  assert.ok(!Array.isArray(page.data.selectedGoalKey), '选中态为单值字符串而非数组');

  for (const item of QUICK_GOALS) {
    routes.length = 0;
    page.goGoal({ currentTarget: { dataset: { key: item.key, goal: item.goal } } });
    assert.equal(page.data.selectedGoalKey, item.key, `${item.key} 应成为唯一选中项`);
    assert.equal(app.globalData.preferences.goal, item.goal, `${item.key} 应写入对应 goal`);
    assert.equal(app.globalData.preferences.quickGoalKey, item.key, `${item.key} 应记录 quickGoalKey 供返回恢复`);
    assert.deepEqual(app.globalData.surveyPreset, { goalKey: item.key, goal: item.goal }, `${item.key} 应写入一次性预选`);
    assert.deepEqual(
      storage[persistence.KEYS.preferences],
      { goal: item.goal, quickGoalKey: item.key },
      `${item.key} 应在点击当下立即落盘`
    );
    assert.deepEqual(routes, [], `${item.key} 在确认窗口结束前不得立即导航`);
    const selectedCount = quickGoals.filter(goal => goal.key === page.data.selectedGoalKey).length;
    assert.equal(selectedCount, 1, '任何时刻最多只有一个选中项');
    await delay(CONFIRM_WAIT_MS);
    assert.deepEqual(routes, ['/pages/devices/devices?flow=survey'], `${item.key} 窗口结束后应跳转问卷入口一次`);
  }
  assert.equal(page.data.selectedGoalKey, 'sleep', '连续点击后仅保留最后一次选中项，无旧值残留');
  assert.ok(homeJs.includes('selectedGoalKey: \'\''), 'data 中声明 selectedGoalKey 初始值');
  assert.ok(homeJs.includes("require('../../utils/prototype-persistence')"), 'home.js 应引入原型持久化模块');
  assert.ok(homeJs.includes('persistence.savePreferences(nextPreferences)'), 'home.js 应同步调用 savePreferences(nextPreferences)');
  assert.ok(homeJs.includes('this.setData({ selectedGoalKey: target.key }, () => {'), '先 setData 提交选中态，再在回调中排定确认窗口');
  assert.ok(homeJs.includes('quickGoalKey: target.key'), 'preferences 中写入可供返回恢复的 quickGoalKey');
  assert.ok(homeJs.includes('app.globalData.surveyPreset = { goalKey: target.key, goal: target.goal }'), 'home.js 应写入每项 key 对应的 surveyPreset.goalKey');
  assert.ok(homeJs.includes("wx.navigateTo({ url: '/pages/devices/devices?flow=survey' })"), 'home.js 应跳转问卷入口');
  assert.match(
    homeJs,
    /this\.setData\(\{ selectedGoalKey: target\.key \}, \(\) => \{[\s\S]*?setTimeout\([\s\S]*?wx\.navigateTo\(\{ url: '\/pages\/devices\/devices\?flow=survey' \}\)[\s\S]*?QUICK_GOAL_CONFIRM_MS\s*\)/,
    'setData 回调内用短 setTimeout 再导航'
  );
  assert.ok(!/\bsetInterval\b/.test(homeJs), '不使用 setInterval 或额外轮询');
  assert.match(homeJs, /onShow\(\)\s*\{[\s\S]*?_cancelQuickGoalNavigation\(\)/, 'onShow 进入时清理残留导航任务');
  assert.match(homeJs, /onHide\(\)\s*\{[\s\S]*?_cancelQuickGoalNavigation\(\)[\s\S]*?preview\.pause\(\)/, 'onHide 取消未触发导航并保持试听暂停');
  assert.match(homeJs, /onUnload\(\)\s*\{[\s\S]*?_cancelQuickGoalNavigation\(\)[\s\S]*?preview\.destroy\(\)/, 'onUnload 清理导航定时器并保持试听销毁');
  page.onUnload();
});

test('确认窗口内连点被忽略，窗口结束后可再次切换并重新导航', async () => {
  const fixture = require('./page-fixture');
  const { app, routes, storage, load } = fixture({ preferences: { goal: '尽快安静下来', duration: '10 分钟', theme: 'warm' } });
  const page = load('home');
  routes.length = 0;

  page.goGoal({ currentTarget: { dataset: { key: 'focus' } } });
  page.goGoal({ currentTarget: { dataset: { key: 'sleep' } } });
  assert.equal(page.data.selectedGoalKey, 'focus', '后点不得覆盖先点选中');
  assert.equal(app.globalData.preferences.goal, '恢复专注');
  assert.equal(app.globalData.preferences.quickGoalKey, 'focus');
  assert.deepEqual(storage[persistence.KEYS.preferences], {
    goal: '恢复专注', duration: '10 分钟', theme: 'warm', quickGoalKey: 'focus'
  }, '窗口内连点不得覆盖已落盘目标，且保留其它 preferences 字段');
  assert.deepEqual(routes, [], '窗口内不导航');
  await delay(CONFIRM_WAIT_MS);
  assert.deepEqual(routes, ['/pages/devices/devices?flow=survey'], '窗口结束只导航一次');

  page.goGoal({ currentTarget: { dataset: { key: 'sleep' } } });
  assert.equal(page.data.selectedGoalKey, 'sleep', 'pending 复位后可切换目标');
  assert.equal(app.globalData.preferences.goal, '准备入睡');
  assert.equal(app.globalData.preferences.quickGoalKey, 'sleep');
  assert.equal(app.globalData.preferences.duration, '10 分钟');
  assert.equal(app.globalData.preferences.theme, 'warm');
  assert.deepEqual(storage[persistence.KEYS.preferences], app.globalData.preferences);
  assert.equal(routes.length, 1, '第二次点击后窗口结束前不新增导航');
  await delay(CONFIRM_WAIT_MS);
  assert.deepEqual(routes, [
    '/pages/devices/devices?flow=survey',
    '/pages/devices/devices?flow=survey'
  ], '第二次点击窗口结束后正常导航一次');
  page.onUnload();
});

test('onHide / onUnload 取消窗口内导航，重新 onShow 后可再次正常点击', async () => {
  const fixture = require('./page-fixture');
  const { routes, load } = fixture({});
  const page = load('home');
  let pauseCalls = 0;
  let destroyCalls = 0;
  page.preview = { pause() { pauseCalls += 1; }, destroy() { destroyCalls += 1; } };
  routes.length = 0;

  page.goGoal({ currentTarget: { dataset: { key: 'sleep' } } });
  page.onHide();
  assert.equal(pauseCalls, 1, 'onHide 仍暂停试听');
  assert.equal(routes.length, 0);
  await delay(CONFIRM_WAIT_MS);
  assert.deepEqual(routes, [], 'onHide 后旧确认任务不得迟到跳转');

  page.onShow();
  page.goGoal({ currentTarget: { dataset: { key: 'sleep' } } });
  page.onUnload();
  assert.equal(destroyCalls, 1, 'onUnload 仍销毁试听');
  await delay(CONFIRM_WAIT_MS);
  assert.deepEqual(routes, [], 'onUnload 后旧确认任务不得迟到跳转');

  page.onShow();
  routes.length = 0;
  page.goGoal({ currentTarget: { dataset: { key: 'focus' } } });
  assert.equal(page.data.selectedGoalKey, 'focus');
  assert.deepEqual(routes, []);
  await delay(CONFIRM_WAIT_MS);
  assert.deepEqual(routes, ['/pages/devices/devices?flow=survey'], '清理 pending 后重新点击可正常导航');
  page.onUnload();
});

test('冷重启通过 hydrateApp 从持久化 preferences 恢复首页高亮，损坏或不匹配仍清空', () => {
  const fixture = require('./page-fixture');
  const { app, routes, storage, load } = fixture({});
  let page = load('home');
  page.onShow();
  page.goGoal({ currentTarget: { dataset: { key: 'focus' } } });
  assert.deepEqual(storage[persistence.KEYS.preferences], { goal: '恢复专注', quickGoalKey: 'focus' });
  page.onUnload();

  // 模拟应用重启：清空内存后由真实 hydrateApp 从 storage 恢复。
  app.globalData.preferences = {};
  const restored = persistence.hydrateApp(app);
  assert.ok(restored.restored.includes('preferences'), 'hydrateApp 应恢复 preferences');
  assert.equal(app.globalData.preferences.goal, '恢复专注');
  assert.equal(app.globalData.preferences.quickGoalKey, 'focus');
  page = load('home');
  page.onShow();
  assert.equal(page.data.selectedGoalKey, 'focus', '冷启动后恢复 focus 高亮');
  page.onUnload();

  storage[persistence.KEYS.preferences] = 'CORRUPTED';
  app.globalData.preferences = {};
  const corrupted = persistence.hydrateApp(app);
  assert.equal(corrupted.restored.includes('preferences'), false, '损坏存储不应恢复 preferences');
  page = load('home');
  page.onShow();
  assert.equal(page.data.selectedGoalKey, '', '损坏存储不默认高亮');
  page.onUnload();

  storage[persistence.KEYS.preferences] = { goal: '放松安定', quickGoalKey: 'focus' };
  app.globalData.preferences = {};
  persistence.hydrateApp(app);
  page = load('home');
  page.onShow();
  assert.equal(page.data.selectedGoalKey, '', 'goal 与 quickGoalKey 不匹配时清空');
  page.onUnload();
  assert.deepEqual(routes, [], '冷重启恢复流程不触发导航');
});

test('存储写入抛错不阻断选中与短窗口后的导航', async () => {
  const fixture = require('./page-fixture');
  const { app, routes, storage, load } = fixture({});
  const page = load('home');
  const originalSetStorageSync = global.wx.setStorageSync;
  global.wx.setStorageSync = () => { throw new Error('QUOTA_EXCEEDED'); };
  try {
    routes.length = 0;
    assert.doesNotThrow(() => page.goGoal({ currentTarget: { dataset: { key: 'focus' } } }));
    assert.equal(page.data.selectedGoalKey, 'focus');
    assert.equal(app.globalData.preferences.goal, '恢复专注');
    assert.deepEqual(storage, {}, '存储失败时不写入');
    assert.deepEqual(routes, []);
    await delay(CONFIRM_WAIT_MS);
    assert.deepEqual(routes, ['/pages/devices/devices?flow=survey'], '存储失败仍导航一次');
  } finally {
    global.wx.setStorageSync = originalSetStorageSync;
    page.onUnload();
  }
});

test('返回首页时依据全局 preferences 恢复单项选中，并在不匹配时清除旧高亮', () => {
  const fixture = require('./page-fixture');
  const { app, load } = fixture({});
  const page = load('home');
  let tabState = null;
  page.getTabBar = () => ({ setData(next) { tabState = next; } });

  app.globalData.preferences = { goal: '恢复专注', quickGoalKey: 'focus' };
  page.onShow();
  assert.equal(page.data.selectedGoalKey, 'focus', '返回首页应恢复刚选中的 focus');
  assert.deepEqual(tabState, { selected: 0, hidden: false }, 'onShow 仍保持 tabBar selected/hide 逻辑');
  assert.ok(['早上好', '下午好', '晚上好'].includes(page.data.greeting), 'onShow 仍更新问候语');

  app.globalData.preferences = { goal: '放松安定', quickGoalKey: 'focus' };
  page.onShow();
  assert.equal(page.data.selectedGoalKey, '', '全局 goal 与 quickGoalKey 不一致时清除选中');

  app.globalData.preferences = { goal: '恢复专注', quickGoalKey: 'invalid-key' };
  page.onShow();
  assert.equal(page.data.selectedGoalKey, '', '非法 quickGoalKey 时清除选中');

  app.globalData.preferences = { goal: '恢复专注' };
  page.onShow();
  assert.equal(page.data.selectedGoalKey, '', '缺失 quickGoalKey 时清除选中');

  app.globalData.preferences = undefined;
  page.onShow();
  assert.equal(page.data.selectedGoalKey, '', '无 preferences 时保持未选中');
  assert.deepEqual(tabState, { selected: 0, hidden: false }, '无 preferences 时 onShow 原有逻辑仍执行');
  page.onUnload();
});

test('无效 key 的 goGoal 不导航、不写 preferences/preset/存储、不改变选中态', async () => {
  const fixture = require('./page-fixture');
  const { app, routes, storage, load } = fixture({});
  const page = load('home');
  app.globalData.preferences = { goal: '恢复专注', quickGoalKey: 'focus', theme: 'warm' };
  app.globalData.surveyPreset = { goalKey: 'focus', goal: '恢复专注' };
  page.onShow();
  assert.equal(page.data.selectedGoalKey, 'focus');

  const preferencesBefore = JSON.parse(JSON.stringify(app.globalData.preferences));
  const presetBefore = JSON.parse(JSON.stringify(app.globalData.surveyPreset));
  routes.length = 0;

  page.goGoal({ currentTarget: { dataset: { key: 'unknown', goal: 'hacked' } } });
  page.goGoal({ currentTarget: { dataset: { goal: 'hacked' } } });
  page.goGoal({ currentTarget: { dataset: { key: '', goal: 'hacked' } } });
  page.goGoal({ currentTarget: { dataset: { key: 'relax2', goal: '放松安定' } } });

  assert.deepEqual(routes, [], '无效 key 不得触发导航');
  assert.deepEqual(app.globalData.preferences, preferencesBefore, '无效 key 不得改写 preferences');
  assert.deepEqual(app.globalData.surveyPreset, presetBefore, '无效 key 不得改写 surveyPreset');
  assert.equal(page.data.selectedGoalKey, 'focus', '无效 key 不得改变当前选中项');
  assert.equal(storage[persistence.KEYS.preferences], undefined, '无效 key 不得写入持久化存储');

  // 白名单内 key 即使 dataset.goal 被篡改，也以 quickGoals 中的 goal 为准，并保留其它 preferences 字段。
  routes.length = 0;
  page.goGoal({ currentTarget: { dataset: { key: 'relax', goal: 'hacked' } } });
  assert.equal(page.data.selectedGoalKey, 'relax');
  assert.equal(app.globalData.preferences.goal, '放松安定');
  assert.equal(app.globalData.preferences.quickGoalKey, 'relax');
  assert.equal(app.globalData.preferences.theme, 'warm', '写入 preferences 时保留其他字段');
  assert.deepEqual(app.globalData.surveyPreset, { goalKey: 'relax', goal: '放松安定' });
  assert.deepEqual(storage[persistence.KEYS.preferences], {
    goal: '放松安定', quickGoalKey: 'relax', theme: 'warm'
  }, '持久化保留其他 preferences 字段');
  assert.deepEqual(routes, [], '确认窗口结束前不导航');
  await delay(CONFIRM_WAIT_MS);
  assert.deepEqual(routes, ['/pages/devices/devices?flow=survey']);
  page.onUnload();
});
