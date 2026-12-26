// Batch 7：原型收藏、最近聆听与问卷草稿的本机状态。
// 后端接入位 2（用户收藏/最近聆听）：当前仅读写本机 storage 的本地 mock，
// 不登录、不上传；后续账号服务提供收藏增删查与最近聆听同步时，以同名能力替换
// 下列读写实现即可（不预设任何后端 URL 或请求格式）。
const catalog = require('./prototype-catalog');

const FAVORITES_KEY = 'songbo_prototype_favorites_v1';
const DETAIL_HEARTS_KEY = 'songbo_prototype_detail_hearts_v1';
const SURVEY_DRAFT_KEY = 'songbo_prototype_survey_v1';
const RECENT_KEY = 'songbo_prototype_recent_v1';
const RECENT_LIMIT = 6;
const memoryFallback = {};

function readStorage(key) {
  if (typeof wx !== 'undefined' && typeof wx.getStorageSync === 'function') {
    try {
      return wx.getStorageSync(key);
    } catch (error) {
      // 本机 storage 不可用时退回本次进程内存态。
    }
  }
  return Object.prototype.hasOwnProperty.call(memoryFallback, key) ? memoryFallback[key] : undefined;
}

function writeStorage(key, value) {
  if (typeof wx !== 'undefined' && typeof wx.setStorageSync === 'function') {
    try {
      wx.setStorageSync(key, value);
      return true;
    } catch (error) {
      // 本机 storage 不可用时退回本次进程内存态。
    }
  }
  memoryFallback[key] = JSON.parse(JSON.stringify(value));
  return false;
}

function normalizeIds(input, limit) {
  if (!Array.isArray(input)) return [];
  const result = [];
  for (let i = 0; i < input.length; i += 1) {
    const canonical = catalog.normalizeTrackId(input[i]);
    if (canonical && result.indexOf(canonical) < 0) result.push(canonical);
    if (limit && result.length >= limit) break;
  }
  return result;
}

function readFavorites() {
  const stored = readStorage(FAVORITES_KEY);
  if (Array.isArray(stored)) {
    // 兼容旧页面 id（如 gui / morning-bowl）并去重；用户清空后保持空数组。
    return normalizeIds(stored);
  }
  return catalog.DEFAULT_FAVORITE_IDS.slice();
}

function writeFavorites(ids) {
  const normalized = normalizeIds(ids);
  writeStorage(FAVORITES_KEY, normalized);
  return normalized.slice();
}

function favoriteItems() {
  return readFavorites().map(id => catalog.favoriteProjection(id)).filter(Boolean);
}

function favoriteCount() {
  return readFavorites().length;
}

function isFavorite(id) {
  const canonical = catalog.normalizeTrackId(id);
  return Boolean(canonical) && readFavorites().indexOf(canonical) >= 0;
}

function toggleFavorite(id) {
  const canonical = catalog.normalizeTrackId(id);
  if (!canonical) return { favorited: false, changed: false, items: favoriteItems() };
  const ids = readFavorites();
  const existed = ids.indexOf(canonical) >= 0;
  const next = existed
    ? ids.filter(item => item !== canonical)
    : [canonical].concat(ids);
  writeFavorites(next);
  return { favorited: !existed, changed: true, items: favoriteItems() };
}

function removeFavorite(id) {
  const canonical = catalog.normalizeTrackId(id);
  if (!canonical) return favoriteItems();
  const ids = readFavorites().filter(item => item !== canonical);
  writeFavorites(ids);
  clearDetailHeart(canonical);
  return favoriteItems();
}

function resetFavorites() {
  writeStorage(DETAIL_HEARTS_KEY, []);
  return writeFavorites(catalog.DEFAULT_FAVORITE_IDS).map(id => catalog.favoriteProjection(id)).filter(Boolean);
}

// 详情页爱心默认按 OpenPencil 29/30/31 号画框显示为空心；只有用户在本机点过收藏才实心。
// 收藏页仍保留原型的三条样稿列表；点详情爱心会把宫音加入/移出该本机列表，状态彼此同步。
function readDetailHearts() {
  const stored = readStorage(DETAIL_HEARTS_KEY);
  return Array.isArray(stored) ? normalizeIds(stored) : [];
}
function isDetailHearted(id) {
  const canonical = catalog.normalizeTrackId(id);
  return Boolean(canonical) && readDetailHearts().indexOf(canonical) >= 0;
}
function clearDetailHeart(id) {
  const canonical = catalog.normalizeTrackId(id);
  if (!canonical) return;
  const ids = readDetailHearts();
  if (ids.indexOf(canonical) >= 0) writeStorage(DETAIL_HEARTS_KEY, ids.filter(item => item !== canonical));
}
function toggleDetailFavorite(id) {
  const canonical = catalog.normalizeTrackId(id);
  if (!canonical) return false;
  const next = !isDetailHearted(canonical);
  const liked = readDetailHearts();
  const favorites = readFavorites();
  if (next) {
    writeStorage(DETAIL_HEARTS_KEY, [canonical].concat(liked.filter(item => item !== canonical)));
    if (favorites.indexOf(canonical) < 0) writeFavorites([canonical].concat(favorites));
  } else {
    writeStorage(DETAIL_HEARTS_KEY, liked.filter(item => item !== canonical));
    writeFavorites(favorites.filter(item => item !== canonical));
  }
  return next;
}

// 最近聆听只记录本地试听过的统一曲目 id，新的在前并限制为 6 条。
function readRecentIds() {
  const stored = readStorage(RECENT_KEY);
  if (!Array.isArray(stored)) return [];
  return normalizeIds(stored, RECENT_LIMIT);
}

function recordRecent(id) {
  const canonical = catalog.normalizeTrackId(id);
  if (!canonical) return '';
  const next = [canonical].concat(readRecentIds().filter(item => item !== canonical)).slice(0, RECENT_LIMIT);
  writeStorage(RECENT_KEY, next);
  return canonical;
}

function clearRecent() {
  writeStorage(RECENT_KEY, []);
  return [];
}

// 问卷草稿只保存在本机，读写均用深拷贝避免页面直接改到 storage 对象。
function surveyDraft() {
  const stored = readStorage(SURVEY_DRAFT_KEY);
  if (!stored || typeof stored !== 'object') return null;
  try {
    return JSON.parse(JSON.stringify(stored));
  } catch (error) {
    return null;
  }
}

function saveSurveyDraft(draft) {
  const copy = JSON.parse(JSON.stringify(draft));
  writeStorage(SURVEY_DRAFT_KEY, copy);
  return JSON.parse(JSON.stringify(copy));
}

module.exports = {
  FAVORITES_KEY,
  SURVEY_DRAFT_KEY,
  RECENT_KEY,
  RECENT_LIMIT,
  readFavorites,
  writeFavorites,
  favoriteItems,
  favoriteCount,
  isFavorite,
  toggleFavorite,
  removeFavorite,
  resetFavorites,
  isDetailHearted,
  toggleDetailFavorite,
  readRecentIds,
  recordRecent,
  clearRecent,
  surveyDraft,
  saveSurveyDraft
};
