# Batch 07 · 全站本地数据闭环（统一曲目目录 / 收藏 / 最近聆听 / 我的概览）

本批接在 Batch 0–6 的 32 屏原型 MVP 之后，不新增设计稿之外的页面，按原型中已有的收藏心（五音颂钵/自然之声/引导冥想）、收藏页、搜索“最近聆听”和“我的”统计，把此前分散在各页面的本地 mock 状态收口为同一套本地数据。**仍为纯前端本地演示：不调用后端、不连接硬件、不修改 `backend_heart/`，不虚构 HTTP 地址或请求参数。**

## 已完成

1. **统一曲目目录 `utils/prototype-catalog.js`（新增）**
   - 以 9 条 canonical 曲目统一原本在首页、探索、自然、收藏、搜索和三个详情页重复出现的 8 首曲目与“静水流深”演示条目；集中维护标题、音名、时长、收藏/收听统计、封面、缩略图和收藏副标。
   - `normalizeTrackId()` 将各页面历史展示 id（`gui`、`morning-bowl`、`morning-meditate`、`moon-water`、`focus-bowl`）归一到 canonical id（`guixin`、`morning`、`moonlight`、`focus-echo` 等）；未知 id 返回空串。
   - `favoriteProjection()` 输出与原型收藏卡片逐字一致的 `{ id, title, meta, stats, cover }`；默认收藏仍为 `guixin / morning / quiet-lamp` 三条。
   - `prototype-data.js` 与 `prototype-discovery.js` 的曲目投影改为从统一目录派生，保留各页原有展示 id、文案、统计与素材，不改变已验证的页面结构。

2. **收藏统一持久化 `utils/prototype-store.js`**
   - 延续本机 key `songbo_prototype_favorites_v1`，新增 `isFavorite()`、`toggleFavorite()`（返回 `{ favorited, changed, items }`）；保留原有 `readFavorites / writeFavorites / favoriteItems / favoriteCount / removeFavorite / resetFavorites` 兼容导出。
   - 默认三条来自原型；旧页面 id 落入 storage 时读取会归一、去重并写回 canonical；用户清空收藏后保持空数组，不再错误回退默认三条；storage 不可用时退回当前进程内存态，不发起网络请求。
   - 新增最近聆听本机 key `songbo_prototype_recent_v1`、`readRecentIds / recordRecent / clearRecent`：只接受统一目录曲目，最近在前、去重、最多 6 条。

3. **详情页收藏心接入同一收藏域 `createDetailPageDefinition`**
   - 五音颂钵（hero `guixin`）、自然之声（hero `jue-nature`）、引导冥想（hero `quiet-lamp`）的 `hearted` 在 `onLoad/onShow` 读取本机收藏状态；默认已收藏的宫音《归心》显示实心。
   - 点按心形 `toggleFavorite()` 持久化新增或移除收藏，并更新 toast；从收藏页移除后返回详情页会回显空心，详情页新收藏也会出现在收藏 tab 与“我的”收藏数中。
   - 仅在试听真正开始（非暂停）时写入最近聆听：hero 与列表曲目分别记录 canonical id（如自然之声列表 `moon-water` 记录为 `moonlight`）。

4. **各入口试听与搜索“最近聆听”闭环**
   - 首页推荐、探索列表、收藏页卡片、自然页“静水流深”、详情页与搜索结果在开始本地试听时记录最近聆听；暂停不会重复写入或改变顺序。
   - `searchTracks('', '')` 无筛选时优先读取本机最近聆听并映射为搜索结果的展示 id；无可用记录或 storage 不可用时回退原型默认两条（宫音《归心》/徵音《晨间清音》）。
   - 搜索页新增 `onShow`：仅在无输入、无场景筛选时刷新最近列表，不覆盖筛选态；输入/场景 chip 的本地匹配逻辑保持不变。

5. **“我的”聆听概览派生 `utils/prototype-profile.js`（新增）**
   - 收藏声音数继续读取本机收藏；已保存体验数为原型演示基线 13 次 + 本机 `songbo_prototype_reviews_v1` 保存条数，与五音档案 `buildArchive()` 的累计口径一致。
   - 最近方案分钟优先取当前 `globalData.preferences.duration`，其次 `globalData.plan.durationText`，再次最近保存记录的 `durationMinutes`，无数据回退原型 `10 分钟` 样稿。
   - `pages/profile/profile.js` 在 `onShow` 用 `buildProfileOverview()` 刷新三项统计；`profile.wxml` 底部说明改为“统计含原型演示基线，本地保存与收藏仅存当前设备；不登录、不接入云端或真实硬件”。

6. **后端数据接入位（清晰预留，不虚构接口）**
   - 接入位 1（内容目录/搜索）：`utils/prototype-catalog.js` 与 `utils/prototype-discovery.js`。当前全部曲目、时长、频率、收藏/喜欢/收听数字、缩略图和搜索范围均为原型本地演示；后续由后端提供声音目录、曲目详情、搜索排序时，保持返回字段并替换目录/搜索投影来源。
   - 接入位 2（收藏/最近聆听）：`utils/prototype-store.js`。当前仅读写本机 storage 的两组本地 mock；后续账号服务需提供收藏列表查询、收藏/取消收藏、最近聆听读取与试听上报能力，并处理登录态与跨设备合并。
   - 接入位 3（个人概览/五音档案/最近方案）：`utils/prototype-profile.js` 与 `utils/prototype-records.js`。当前读本机保存记录、收藏与进程内偏好/方案；后续用户服务需提供个人统计汇总、五音档案/体验记录保存与查询、最近方案读取能力。
   - 以上模块内均有中文接入位注释；未定义任何后端 URL、HTTP 方法、路径或请求体，也不表示已有可用接口。

## 改动文件

- 新增：`songbo-miniprogram/utils/prototype-catalog.js`、`utils/prototype-profile.js`、`tests/prototype-local-data.test.js`。
- 修改：`utils/prototype-store.js`、`utils/prototype-data.js`、`utils/prototype-discovery.js`。
- 修改页面：`pages/home/home.js`、`pages/explore/explore.js`、`pages/favorites/favorites.js`、`pages/nature/nature.js`、`pages/search/search.js`、`pages/profile/profile.js`、`pages/profile/profile.wxml`。
- 调整测试：`tests/prototype-discovery.test.js`（详情心形同步默认收藏/取消收藏）、`tests/profile-record-stats.test.js`（改为真实本机收藏+复测保存+最近方案聚合断言）。
- 文档：`BATCH_07.md`（本文件）、`EXECUTION_PLAN.md`、`PENDING_COPY.md`。
- 未修改：`backend_heart/**`、`utils/api.js`、`utils/records-store.js`、旧 `pages/player/**`、`app.json` 路由与页面视觉结构。

## 验证结果

| 检查 | 结果 |
| --- | --- |
| 改动 JS `node --check` | 通过（新增/修改 10 个 JS 文件，0 失败）。 |
| 全量 Node 测试（9 个） | 全部 exit 0：既有 8 个 + 新增 `prototype-local-data.test.js`。 |
| 新增 `prototype-local-data.test.js` | 覆盖 canonical 目录与跨页别名、默认/旧 id 收藏迁移、清空保持空、最近聆听顺序/去重/上限/异常回退、搜索最近与筛选隔离、详情心形持久化和试听最近上报、首页/探索/自然/收藏/搜索页面接线、我的概览分钟优先级、无网络/旧 api/硬件调用静态边界。 |
| `git diff --check` | 通过。 |
| 微信开发者工具官方模拟器（worktree `mvp-07-local-data`） | **通过**：①五音颂钵初始心形为实心、点按后 `hearted:false` 且本机收藏只剩 `['morning','quiet-lamp']`，收藏页显示 2 条；②自然之声初始空心、点按后 `hearted:true` 并写入 `['jue-nature','morning','quiet-lamp']`，收藏页显示 3 条且“角音《林间轻响》”在首位；③收藏页实际点卡片试听写入最近聆听 `jue-nature`，搜索默认“最近聆听”只显示该实际记录；④搜索输入“商”仍筛出《雨后清音》《专注回声》，点后者试听写入 `focus-echo`，清除后最近顺序为《专注回声》《林间轻响》；⑤体验复测离线样稿勾选保存后写入 1 条本机记录，返回“我的”显示 `14 次 / 3 段 / 10 分钟`；⑥`wechatide_logs` console errors 为空。验收后已清理模拟器测试 storage，恢复默认态。 |

## 当前已知边界与待确认

1. 统一目录、标题、时长、频率、收藏/喜欢/收听数字、搜索排序仍是原型样稿；试听仍共用 `assets/singing-bowl-preview.wav`，不代表各曲真实音轨。
2. 收藏与最近聆听仅保存在当前设备/当前项目；不登录、不跨设备同步、不上云；清空 storage 或换设备会恢复默认收藏和默认最近两条。
3. “最近聆听”只记录本次原型页面实际开始试听的曲目（最多 6 条，按试听开始重排），不等同于完整声浴聆听时长统计；非搜索目录条目（如“静水流深”“一盏安静”）不会出现在搜索最近列表，若最近仅有这些条目则回退默认两条。
4. “我的”体验次数与最近方案仍带原型演示基线；真实账号统计、五音推荐算法、真实硬件/后端接口不在本批范围。
5. 原 Batch 6 待确认的五志映射、收藏与云端账号关系、详情/列表统一详情路由、正式上线演示标识文案仍待产品确认；本批已先解决原型范围内的本机收藏联动。

## 下一批计划

Batch 7 稳定并合入 `qianduan` 后，如继续：等待真实后端提供内容目录、账号收藏/最近聆听、个人概览/档案接口后，以本批三个接入位替换本地 mock；业务侧优先确认 PENDING_COPY 中 Q7 不适分流、午休 40 分钟/方案时长动态化、五志与 Q1/五音映射及正式演示标识口径。
