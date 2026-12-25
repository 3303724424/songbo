// Batch 7：我的页本地聆听概览。
// 后端接入位 3（用户概览/五音档案/方案）：当前从本机收藏、复测保存记录与 globalData
// 中聚合演示数据；后续用户服务提供个人统计、档案汇总与最近方案时，只需替换本模块的
// 数据来源。本模块不发起网络请求，也不把演示基线当成真实采集结果。

const { buildProfileStats } = require('./prototype-data');
const { favoriteCount } = require('./prototype-store');
const { readSavedReviews } = require('./prototype-records');

function normalizePlanLabel(value) {
  if (typeof value === 'number' && Number.isFinite(value) && value > 0) {
    return `${Math.round(value)} 分钟`;
  }
  if (typeof value !== 'string') return '';
  const text = value.trim();
  const matched = text.match(/^(\d{1,3})\s*分钟$/);
  if (matched) return `${Number(matched[1])} 分钟`;
  if (/^\d{1,3}$/.test(text)) return `${Number(text)} 分钟`;
  return '';
}

// 最近方案优先取本次问卷/偏好选择，其次取最近保存记录，最后回退原型 10 分钟样稿。
function latestPlanLabel(app, saved) {
  const globalData = app && app.globalData ? app.globalData : {};
  const preferences = globalData.preferences || {};
  const plan = globalData.plan || {};
  const fromPreferences = normalizePlanLabel(preferences.duration);
  if (fromPreferences) return fromPreferences;
  const fromPlan = normalizePlanLabel(plan.durationText);
  if (fromPlan) return fromPlan;
  if (Array.isArray(saved) && saved.length && saved[0] && Number(saved[0].durationMinutes) > 0) {
    return `${Math.round(Number(saved[0].durationMinutes))} 分钟`;
  }
  return '10 分钟';
}

function buildProfileOverview(app) {
  const saved = readSavedReviews();
  const favorites = favoriteCount();
  const recentPlan = latestPlanLabel(app, saved);
  return {
    savedCount: saved.length,
    favoriteCount: favorites,
    latestPlanLabel: recentPlan,
    stats: buildProfileStats(favorites, {
      savedCount: saved.length,
      latestPlanLabel: recentPlan
    })
  };
}

module.exports = {
  normalizePlanLabel,
  latestPlanLabel,
  buildProfileOverview
};
