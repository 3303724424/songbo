# Batch 06 · 发现类独立子页（五音颂钵 / 自然之声 / 引导冥想 / 搜索 / 此刻想要 / 关于 / 五音小知识）

本批按 OpenPencil 页 `26:322` 的画框 `26:467` 02b 五志场景、`26:503` 29 五音颂钵、`26:504` 30 自然之声、`26:505` 31 引导冥想、`26:506` 32 搜索、`26:517` 关于、`26:518` 五音小知识，新增 7 个独立原型页面并替换首页/个人页旧占位 toast。全部目录、试听、筛选、收藏状态与信息展示均纯本地，不连接硬件或后端。

## 已完成

1. **集中本地工具 `utils/prototype-discovery.js`**：
   - `COLLECTIONS` 三个详情目录：`soundbowl` 五音曲库、`natural` 自然声库、`meditation` 引导冥想；每页 hero 标题/副标/头图/栏目标题与两条演示曲目（缩略图、时长场景、收藏/喜欢/收听演示统计）；
   - `searchTracks(query, chip)` 纯函数：无查询无场景返回最近两条；支持按五音/曲目名/副标/场景标签本地包含匹配与场景 chip 组合筛选；非法 chip 视为无筛选；无结果返回空；
   - `EMOTIONS` 五志场景与默认“思 · 宫”，`emotionOptions/normalizeEmotion`；
   - `FIVE_TONES` 五音列表、`INFO_PAGES.about/knowledge` 文案、`infoViewModel`；
   - `createDetailPageDefinition(key, app)` 复用三详情页的本地状态/试听/收藏/问卷入口。
2. **五音颂钵 `pages/soundbowl/soundbowl`（26:503）**：暖绿碗摄影 hero + 顶栏“五音颂钵 / 知心 ZHIXIN”；`SOUND BOWL / 宫音《归心》 / 10 分钟 · 土·脾·思 · C3 130.81 Hz`；半透明“▶ 试听”胶囊与右侧圆形收藏心；暖米面板“五音曲库 / MORE TO EXPLORE”；两条曲目 `徵音《晨间清音》 5分钟 开启清晨`、`商音《专注回声》 15分钟 恢复专注`，带缩略图中心播放钮、演示统计与箭头；底部深绿“五音定制 · 开始匹配”按钮。
3. **自然之声 `pages/natural-sounds/natural-sounds`（26:504）**：`NATURAL SOUND / 角音《林间轻响》 / 8 分钟 · 叶间微风，溪水潺潺`；自然声库两条 `商音《雨后清音》 12分钟 春日微雨`、`羽音《月色微光》 20分钟 月下湖水`；结构与试听/收藏/CTA 同上。
4. **引导冥想 `pages/meditation/meditation`（26:505）**：`MEDITATION / 羽音《一盏安静》 / 20 分钟 · 沉静呼吸，慢慢入睡`；引导冥想两条 `羽音《烛光入梦》 15分钟 入睡准备`、`徵音《晨间清音》 5分钟 晨间冥想`；结构与试听/收藏/CTA 同上。
5. **详情页交互（三页共用工厂 + `styles/discovery.wxss`）**：
   - hero “试听”与列表两条曲目均为本地播停切换；使用现有 `prototype-preview` 单实例控制器，共用 `assets/singing-bowl-preview.wav`；播放中 hero 胶囊显示暂停双条、列表缩略图中心变暂停双条；`onHide` 暂停、`onUnload` 销毁；
   - 收藏心为本地 UI 演示状态，点按在 `♡/♥` 间切换并 toast“已收藏（本地演示）/已取消收藏”，不写账号/云端；
   - “五音定制 · 开始匹配”清空一次性 surveyPreset 并 `navigateTo('/pages/survey/survey')`；底部小字说明试听为通用短示例、目录统计为原型样稿。
6. **搜索 `pages/search/search`（26:506）**：暖绿/暖米 hero“搜索 / SOUND LIBRARY / 声音库 / 按五音、场景或曲目名称搜索。”；面板顶部米白圆角搜索框（新 `search-line.svg` 图标 + 真 `<input>` + placeholder“搜索宫、商、角、徵、羽或曲目”，有输入或筛选时显示“清除”）；“按场景查找 / BROWSE”四个 chip 清晨/睡前/专注/放松，点选深绿互斥、再点取消；“最近聆听 / RECENTLY PLAYED”列表默认展示宫音《归心》与徵音《晨间清音》。
   - 真实输入 `宫/商/角/徵/羽` 或曲目关键词即时本地筛选，标题切换“搜索结果 / RESULTS”；场景 chip 可与查询组合；无结果展示友好空状态与“查看最近聆听”按钮；清除恢复默认。
   - 结果列表复用详情缩略图与中心播放/暂停按钮，本地试听、`onHide/onUnload` 清理；底部本地演示说明。
7. **此刻想要 `pages/emotion/emotion`（26:467）**：深绿林间铜钵 hero“此刻想要 / FIVE EMOTIONS / 哪句话更像此刻的你？ / 选一个场景，带着这份感受开始匹配。”；面板“此刻的感受 / YOUR MOOD”五条场景：
   - 心里有点烦，想松一口气 — 怒 · 角
   - 心情很雀跃，想慢慢静下来 — 喜 · 徵
   - 有件事总在脑子里打转 — 思 · 宫（默认深绿选中）
   - 有些难过，想安静地待一会儿 — 悲 · 商
   - 心里没底，想找一点安全感 — 恐 · 羽
   - 五选一互斥高亮、可换选；提示“进入问卷后，仍可修改你的选择。”；CTA“五音定制 · 开始匹配”写 `globalData.emotionPreset`、清空 surveyPreset 并跳问卷；底部声明五志仅文化主题展示，不构成医疗/心理诊断。未擅自把五志映射成问卷选项（等待产品确认映射）。
8. **关于钵语知心 `pages/about/about`（26:517）**：暖绿头图“关于钵语知心 / ZHIXIN / 让声音回归自然 / 宫、商、角、徵、羽，各有不同的音色与意境。”；面板“钵语知心 / FIVE TONES”五音列表：宫 土·脾·思→归心、商 金·肺·悲→专注回声、角 木·肝·怒→林间轻响、徵 火·心·喜→晨间清音、羽 水·肾·恐→月色微光；免责声明“五音对应关系源自传统文化。体验内容与模拟手环数据仅用于演示，不用于医疗诊断。”；底部“返回首页”。长标题在顶栏左移避让品牌/胶囊，官方截图核对。
9. **五音小知识 `pages/knowledge/knowledge`（26:518）**：复用 info 模板，仅标题/导航“五音小知识”、hero“听见五音”、面板“五音与五志”，同五音列表/免责声明/返回首页；替换首页小知识旧 article 跳转为新页。
10. **入口接线**：
    - `pages/home/home.js`：搜索→search；分类 soundbowl→soundbowl、natural→natural-sounds、meditation→meditation；五音小知识→knowledge；新增 `goEmotion()` 并让首页“此刻想要”行跳 emotion；旧“后续批次”占位 toast 全部移除；
    - `pages/profile/profile.js`：`about` 入口从占位 toast 改为 navigateTo about；
    - `app.json` 注册 7 条新路由。
11. **素材**：从用户已授权可用的旧原型转换成果按需迁入曲目缩略图 `audio-morning.png`、`audio-focus.png`、`audio-moon.png`、`audio-still-water.png`（复用已迁入的 `audio-quiet.png`），以及既有封面 `cover-*.jpg` 作为 hero/部分缩略图；新增手绘 `search-line.svg`；新增共享 `styles/discovery.wxss`、`styles/info.wxss`。
12. **纯本地边界**：所有新页面/工具无 `wx.request`、`utils/api`、蓝牙、后端或真实数据；试听仅本地通用 WAV，统计/曲库/五音对应/场景均为原型演示；关于/知识/五志页面均含非医疗/演示说明。

## 改动文件

- 新增页面目录（每页 js/json/wxml/wxss）：`pages/soundbowl/**`、`pages/natural-sounds/**`、`pages/meditation/**`、`pages/search/**`、`pages/emotion/**`、`pages/about/**`、`pages/knowledge/**`。
- 新增 `songbo-miniprogram/utils/prototype-discovery.js`。
- 新增 `songbo-miniprogram/styles/discovery.wxss`、`styles/info.wxss`。
- 新增 `songbo-miniprogram/assets/prototype/icons/search-line.svg`；迁入 `assets/prototype/audio-{morning,focus,moon,still-water}.png`。
- 修改 `songbo-miniprogram/app.json`、`pages/home/home.js`、`pages/home/home.wxml`、`pages/profile/profile.js`。
- 新增 `songbo-miniprogram/tests/prototype-discovery.test.js`。
- `02_文档中心/04_设计与原型/原型改造/BATCH_06.md`（本文件）。
- AOCI 已由独立 `chore(aoci)` 提交维护：95→**127 条 Entry**，覆盖 130 个基线文件，本批修改/新增两批共 36 条，治理对齐。

## 验证结果

| 检查 | 结果 |
| --- | --- |
| 全量 JS `node --check` | 通过，0 失败。 |
| 全量 JSON 解析 | 通过，0 失败。 |
| `node tests/prototype-discovery.test.js` | exit 0：三套目录配置/素材存在、搜索最近与五音/场景/组合筛选/空结果、五志默认与换选/非法回退、关于/知识视图、详情工厂试听/收藏/问卷/清理、搜索页输入与 chip/清空/试听、五志进入问卷、信息页返回、7 条路由与入口接线/无旧占位/无网络依赖全部通过。 |
| 既有 7 个测试（`hardware-routing`、`player-polling`、`profile-record-stats`、`prototype-listening`、`prototype-records`、`prototype-shell`、`prototype-survey`） | 全部 exit 0；其中 `prototype-shell` 未受新入口影响。 |
| `git diff --check` | 提交前通过。 |
| `aoci status` / `aoci check` | 127 条 Entry 覆盖 130 个基线文件；治理已对齐；E 规模不符 0/127；C7+ 条目 S 覆盖 39/39。 |
| 微信开发者工具官方模拟器 | **通过**：在 `mvp-06-discovery` worktree 打开真实项目；①`pages/soundbowl/soundbowl` 截图核对 hero/试听/收藏/五音曲库两卡/CTA/演示小字；②`pages/search/search` 截图核对搜索框、四场景 chip、最近聆听两卡；实际在 `.search-input` 输入“商”，evaluate 确认 `query:'商', listTitle:'搜索结果', results:['商音《雨后清音》','商音《专注回声》']`；③`pages/emotion/emotion` 截图核对默认第三项深绿、五条场景/CTA/非医疗小字；④`pages/about/about` 截图核对五音列表/免责声明/返回首页，并修正顶栏长标题品牌重叠后复截确认；⑤`wechatide_logs` console errors 为空。 |

## 当前已知边界与待确认

1. **演示目录与统计**：三详情页与搜索结果中的曲目、时长、收藏/喜欢/收听数字均为原型演示；试听只共用 `singing-bowl-preview.wav`，不代表各曲真实音轨，也不声称自然声真实录音；每页底部已注明。
2. **收藏状态**：详情页心形只切换本地页面状态并 toast，不写入云端或账号；与 Batch1 `songbo_prototype_favorites_v1` 收藏 tab 尚未联动，待确认是否统一收藏域模型。
3. **搜索范围**：仅搜索本地 7 条演示目录（五音/曲目/副标/四个场景），不联网、不做拼音/模糊纠错；场景 chip 互斥单选；结果列表只提供播停与展示，不另建二级详情路由。
4. **五志映射**：02b 仅本地记录 `emotionPreset` 并跳转问卷，未把怒/喜/思/悲/恐强行映射为 Q1 方向或五音推荐；如何映射仍待产品确认；页面明确非医疗/心理诊断。
5. **关于/知识内容**：五音与五脏五志对应按原型列表呈现并附传统文化/非医疗声明；未扩展长文章或独立知识库；旧 `pages/article` 保留但首页不再跳它。
6. **素材**：hero 复用既有封面/曲目缩略图并叠色，非原型逐像素摄影；缩略图来自旧转换成果，已按用户授权迁入目标分支。`自然/引导冥想/五音小知识` 与已截图页面共用模板/视图配置，由自动测试覆盖运行时断言；官方截图为抽样走查。
7. **演示标识**：详情/搜索/五志底部的小字说明为诚实演示标识，非原型静态文案，已登记 `PENDING_COPY.md` K 节。
8. **AOCI 已收尾**：本批 36 个受影响源码文件已通过机器签发两批（20+16）更新，最终 127 条 Entry 覆盖 130 个基线文件，治理对齐；文档与素材不纳入前端语义索引。

## 收尾

Batch 0–6 的原型 MVP 核心页面、入口、本地演示状态与文档已完成；下一步做最终全站回归、远端状态核对与目标收尾。真实硬件/后端、账号同步、正式 AI 推荐与医疗相关能力仍不在纯前端本地原型范围内，均保留用户确认边界。
