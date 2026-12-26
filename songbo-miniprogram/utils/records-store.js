const api = require('./api');

function user() { return getApp().globalData.user; }
function key() { const u = user(); return u && u.id ? `songbo_records_${u.id}` : 'songbo_saved_records'; }
function local() { return wx.getStorageSync(key()) || []; }
function merge(a, b) {
  const byId = {};
  [...a, ...b].forEach(r => { if (r && r.id) byId[r.id] = r; });
  return Object.values(byId).sort((x, y) => Number(x.at) - Number(y.at));
}
async function list() {
  if (!user() || !wx.getStorageSync('songbo_auth_token')) return local();
  try {
    const remote = (await api.listRecords()).items || [];
    const pending = local();
    const all = merge(remote, pending);
    wx.setStorageSync(key(), all.slice(-50));
    syncPending().catch(error => console.warn('待同步记录稍后重试：', error.message));
    return all;
  } catch (error) {
    console.warn('记录读取失败，显示本机缓存：', error.message);
    return local();
  }
}
async function save(record) {
  const next = merge(local(), [record]);
  wx.setStorageSync(key(), next.slice(-50));
  if (user() && wx.getStorageSync('songbo_auth_token')) {
    try { await api.saveRecord(record); return { storage: 'synced' }; }
    catch (error) { console.warn('记录待同步：', error.message); return { storage: 'local', reason: error.message }; }
  }
  return { storage: 'local', reason: '登录后可同步到账号' };
}
async function syncPending() {
  if (!user() || !wx.getStorageSync('songbo_auth_token')) return;
  const remote = (await api.listRecords()).items || [];
  const ids = new Set(remote.map(r => r.id));
  for (const r of local()) if (!ids.has(r.id)) await api.saveRecord(r);
}
async function importLegacy() {
  const u = user();
  if (!u || !u.id) return;
  const owner = wx.getStorageSync('songbo_legacy_records_owner');
  const old = wx.getStorageSync('songbo_saved_records') || [];
  if (!old.length || (owner && owner !== u.id)) return;
  if (!owner) {
    const approved = await new Promise(resolve => wx.showModal({
      title: '导入本机旧记录', content: `发现 ${old.length} 条本机体验记录，是否归入当前账号并同步？`,
      success: result => resolve(!!result.confirm), fail: () => resolve(false)
    }));
    if (!approved) return;
    wx.setStorageSync('songbo_legacy_records_owner', u.id);
  }
  wx.setStorageSync(key(), merge(local(), old));
  await syncPending();
}
module.exports = { list, save, local, syncPending, importLegacy };
