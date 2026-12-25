// Batch 1 的本地收藏状态。默认三条来自原型；所有改动只写本机 storage，不上传。
const { defaultFavorites } = require('./prototype-data');

const FAVORITES_KEY = 'songbo_prototype_favorites_v1';

function readFavorites() {
  try {
    const stored = wx.getStorageSync(FAVORITES_KEY);
    if (Array.isArray(stored)) {
      return stored.filter(id => typeof id === 'string');
    }
  } catch (error) {
    // 本地缓存不可用时退回原型默认值，不阻塞演示。
  }
  return defaultFavorites.map(item => item.id);
}

function writeFavorites(ids) {
  try {
    wx.setStorageSync(FAVORITES_KEY, ids);
  } catch (error) {
    // 存储失败由调用方保持当前内存态，不请求远端。
  }
  return ids;
}

function favoriteItems() {
  const ids = readFavorites();
  return ids.map(id => defaultFavorites.find(item => item.id === id)).filter(Boolean);
}

function favoriteCount() {
  return readFavorites().length;
}

function removeFavorite(id) {
  const ids = readFavorites().filter(item => item !== id);
  writeFavorites(ids);
  return favoriteItems();
}

function resetFavorites() {
  return writeFavorites(defaultFavorites.map(item => item.id));
}

module.exports = {
  FAVORITES_KEY,
  readFavorites,
  writeFavorites,
  favoriteItems,
  favoriteCount,
  removeFavorite,
  resetFavorites
};
