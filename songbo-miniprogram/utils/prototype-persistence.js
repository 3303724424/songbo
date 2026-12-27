// 原型本地状态持久化：设备/授权/方案/问卷选择/进行中会话/最近一次会话。
// 仅使用本机 storage；后端账号与设备同步未接入时，这些键就是可替换的本地数据源。
const KEYS = {
  devices: 'songbo_prototype_devices_v1',
  plan: 'songbo_prototype_plan_v1',
  preferences: 'songbo_prototype_preferences_v1',
  activeSession: 'songbo_prototype_active_session_v1',
  lastSession: 'songbo_prototype_last_session_v1'
};

function clone(value) {
  if (value === undefined || value === null) return value;
  try { return JSON.parse(JSON.stringify(value)); } catch (error) { return null; }
}

function readJson(key) {
  if (typeof wx === 'undefined' || typeof wx.getStorageSync !== 'function') return null;
  try {
    const value = wx.getStorageSync(key);
    if (!value || typeof value !== 'object') return null;
    return clone(value);
  } catch (error) {
    return null;
  }
}

function writeJson(key, value) {
  if (typeof wx === 'undefined' || typeof wx.setStorageSync !== 'function') return false;
  try {
    wx.setStorageSync(key, clone(value));
    return true;
  } catch (error) {
    return false;
  }
}

function removeKey(key) {
  if (typeof wx === 'undefined' || typeof wx.removeStorageSync !== 'function') return false;
  try { wx.removeStorageSync(key); return true; } catch (error) { return false; }
}

function readDevices() { return readJson(KEYS.devices); }

function saveDevices(devices) {
  if (!devices || typeof devices !== 'object') return false;
  return writeJson(KEYS.devices, {
    heartRate: false,
    connected: Boolean(devices.connected),
    simulated: Boolean(devices.simulated),
    consent: Boolean(devices.consent),
    synced: Boolean(devices.synced),
    skipped: Boolean(devices.skipped),
    battery: Number(devices.battery) || 86,
    dataMode: devices.dataMode || (devices.connected ? 'simulated_device' : 'local-demo')
  });
}

function readPlan() { return readJson(KEYS.plan); }

function savePlan(plan) {
  if (!plan || typeof plan !== 'object') return false;
  return writeJson(KEYS.plan, plan);
}

function readPreferences() { return readJson(KEYS.preferences); }

function savePreferences(preferences) {
  if (!preferences || typeof preferences !== 'object') return false;
  return writeJson(KEYS.preferences, preferences);
}

function readActiveSession() { return readJson(KEYS.activeSession); }

function saveActiveSession(snapshot) {
  if (!snapshot || typeof snapshot !== 'object') return false;
  return writeJson(KEYS.activeSession, snapshot);
}

function clearActiveSession() {
  return removeKey(KEYS.activeSession);
}

function readLastSession() { return readJson(KEYS.lastSession); }

function saveLastSession(summary) {
  if (!summary || typeof summary !== 'object') return false;
  return writeJson(KEYS.lastSession, summary);
}

// App.onLaunch 调用：把本机保存的设备、方案、选择和会话恢复到 globalData。
// 任何损坏/旧格式数据都只忽略对应字段，不影响 App 启动。
function hydrateApp(app, options) {
  const globalData = app && app.globalData;
  if (!globalData) return { restored: [] };
  const restored = [];
  const devices = readDevices();
  if (devices) {
    globalData.devices = Object.assign({}, globalData.devices || {}, devices, { heartRate: false });
    restored.push('devices');
  }
  const plan = readPlan();
  if (plan) {
    globalData.plan = Object.assign({}, globalData.plan || {}, plan);
    restored.push('plan');
  }
  const preferences = readPreferences();
  if (preferences) {
    globalData.preferences = Object.assign({}, globalData.preferences || {}, preferences);
    restored.push('preferences');
  }
  if (!options || options.sessions !== false) {
    const active = readActiveSession();
    if (active && active.state) {
      globalData.activePrototypeSession = active;
      restored.push('activeSession');
    }
    const last = readLastSession();
    if (last) {
      globalData.lastPrototypeSession = last;
      restored.push('lastSession');
    }
  }
  return { restored };
}

module.exports = {
  KEYS,
  clone,
  readDevices,
  saveDevices,
  readPlan,
  savePlan,
  readPreferences,
  savePreferences,
  readActiveSession,
  saveActiveSession,
  clearActiveSession,
  readLastSession,
  saveLastSession,
  hydrateApp
};
