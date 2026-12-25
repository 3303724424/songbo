# 颂钵 B 组 · 算法与后台后端

状态判定引擎 + **放松程度判定** + **颂钵推荐** + 会话服务 + 会话日志，供 C 组（UI）与 D 组（跑测）调用。
**仅用于放松辅助演示，不做医疗诊断，不承诺疗效。**

> 接口与算法口径见 `docs/B组接口与算法说明.md`（给 A/C/D 组看的那份）。

## 1. 环境

```powershell
# 已创建（Python 3.11）
mamba env list                      # 应能看到 songbo-b
mamba run -n songbo-b python -V

cd backend
mamba run -n songbo-b python -m pip install -r requirements.txt
```

> 本机 PowerShell 没跑过 `mamba shell init`，所以 `mamba activate` 不可用；
> 一律用 `mamba run -n songbo-b <命令>` 即可（无需激活）。

## 2. 跑起来

```powershell
cd backend

# 启动服务（端口按需改，8000/8001/8010 已被其它项目占用）
mamba run -n songbo-b uvicorn app.main:app --host 127.0.0.1 --port 8005 --reload
```

| 地址 | 内容 |
| --- | --- |
| `http://127.0.0.1:8005/` | **观测面板**（推荐先看这个） |
| `http://127.0.0.1:8005/docs` | 交互式 API 文档 |
| `http://127.0.0.1:8005/api` | 接口导航 JSON |

### 起不来？先看是不是端口被占

```
ERROR: [Errno 10048] error while attempting to bind on address ('127.0.0.1', 8005)
```

10048 是 Windows 的**端口占用**错误，和代码无关：多半是上次的 uvicorn 没退干净（或另一个终端还开着）。两条命令解决：

```powershell
.\scripts\run.ps1 -Task stop -Port 8005   # 结束占用该端口的进程
.\scripts\run.ps1 -Task dev  -Port 8006   # 或者换一个端口
```

**直接跑 `uvicorn app.main:app` 时会先自检端口**，被占时不再抛 10048，而是直接告诉你谁占的：

```
[启动失败] 端口 8005 已被占用（占用进程 PID 34188）
  最常见原因：上一次的 uvicorn 没有退干净。
  两种处理：
    1) 释放端口：  .\scripts\run.ps1 -Task stop -Port 8005
    2) 换一个端口：… --port 8006
```

> `--reload` 模式会跳过这道自检：uvicorn 的父进程先建 socket 再拉起子进程 import 模块，
> 探测可能撞上"自己"。需要用 `--reload` 时请走 `.\scripts\run.ps1 -Task dev`，它在启动前已经查过端口。

> 另有一个易混点：如果服务起来了但 `/api/health` 里 `version` 还是旧版本，
> 说明 8005 上跑的是**残留的旧进程**，不是你的新代码 —— 同样用 `-Task stop` 清掉再起。
> `/api/health` 里有 `processId`，可以和 `netstat -ano | findstr :8005` 查到的 PID 直接对。



## 3. 观测面板能看到什么

`app/static/index.html`，单文件、无构建、无外部 CDN，刷新即用。

- **实时生理数据**：呼吸率 / 心率 / HRV / EDA / 体动 / 信号质量，每项都标
  `radar` / `simulation` / `missing` 来源，并与个人基线中位数并排对比。
- **个人基线**：采集进度条、已收帧数、基线各指标中位数。
- **放松程度**：四档（紧张 / 偏紧 / 平和 / 放松）、放松度双向条（← 紧张 / 基线 / 放松 →）、
  目标镇静度、「是否需要提示」与「该档已持续 N 秒 / 阈值 M 秒」、主导指标 chips、一句话依据。
- **颂钵推荐**：Top-1 的**所属镇静档位**/编号/得分/音量/淡入/基频/理由/禁忌，
  以及 2-3 名候选与规则版本号。候选的 VAD 匹配度会一并显示，方便核对"为什么是这一段"。
  平和与放松仍给候选，只是不弹窗。
- **状态机**：7 个状态条，当前态高亮、走过的态标记。
- **趋势判定**：持续紧张计时条、stressScore 条、越过阈值的指标 chips。
  播放与复测期间仍按帧更新，不会冻在触发值上。
- **趋势曲线**：最近 4 分钟的 stressScore / 心率 / 呼吸 / HRV。
- **会话交互**：按状态自动切换——基线进度、播放建议弹窗、播放倒计时（含暂停/停止）、
  复测进度、自评表单（紧张度/舒适度/再使用意愿/不适）、结果页三种表述。
- **事件流**：状态变迁、质量原因、用户操作、追溯链路，带时间戳。
- **会话信息**：会话 ID、场景、时钟、算法版本、声景版本、日志事件数。

顶部横幅会明确标注「当前为模拟数据」——真实雷达未接入前，所有生理值都由模拟器生成。

## 4. 其他跑法

```powershell
# 快捷入口（推荐，自带端口占用检查）
.\scripts\run.ps1 -Task dev                 # 起服务，默认 8005
.\scripts\run.ps1 -Task dev -Port 8006      # 换端口
.\scripts\run.ps1 -Task stop                # 释放被占用的端口
.\scripts\run.ps1 -Task test                # 跑测试
.\scripts\run.ps1 -Task replay -Scenario sustained_tension -Demo

# 走 HTTP 跑一次完整会话（服务需已启动，适合联调和演示）
mamba run -n songbo-b python -m scripts.demo_session --port 8005
mamba run -n songbo-b python -m scripts.demo_session --port 8005 --scenario steady
mamba run -n songbo-b python -m scripts.demo_session --port 8005 --scenario motion_artifact
mamba run -n songbo-b python -m scripts.demo_session --port 8005 --scenario sustained_tension --on-suggest decline

# 进程内回放（不起服务，直接看算法判定并写日志）
mamba run -n songbo-b python -m scripts.replay_scenario --list
mamba run -n songbo-b python -m scripts.replay_scenario --scenario sustained_tension --demo

# 自动化验收
mamba run -n songbo-b python -m pytest tests -q
```

> 不要用 `scripts/demo_session.ps1`：Windows PowerShell 5.1 会把不带 BOM 的
> UTF-8 脚本里的中文字符串解析错，该文件已标记为废弃，请用同名 Python 版本。

## 5. 目录

```
backend/
├── app/
│   ├── schemas.py       # A 组统一数据契约 + B 组 API DTO（含面板用的 latestFrame、放松度字段）
│   ├── config.py        # 全部阈值/时间参数（含放松档位阈值、演示压缩档）
│   ├── scenarios.py     # 10 个固定场景 + 4 个用户画像
│   ├── simulator.py     # 生理数据模拟器（三种 sourceMode）
│   ├── baseline.py      # 个人基线（中位数+MAD+生理学尺度下限）
│   ├── state_machine.py # 状态判定引擎（4 道防误触发闸门）
│   ├── emotion.py       # 放松度四档判定 + 互补推荐（模块名是历史遗留）
│   ├── vector.py        # 状态向量：放松度/压力/推荐同源的唯一真源（v3.0.0 只喂 HR + HRV）
│   ├── data/
│   │   ├── emotion_rules.json   # 四档放松程度 + 互补适配矩阵（改这里，不改代码）
│   │   └── audio_catalog.json   # 223 条音频库（由脚本生成，不要手改）
│   ├── session.py       # 会话编排（含放松度每帧更新与推荐冻结）
│   ├── store.py         # 会话日志（JSONL）
│   ├── datasource.py    # A 组数据流接入 + 清洗
│   ├── manager.py       # 会话管理 + 追溯视图
│   ├── api.py           # REST + WebSocket + 静态面板
│   ├── static/index.html# 观测面板（单文件，无构建）
│   └── main.py          # uvicorn 入口
├── scripts/
│   ├── demo_session.py     # 走 HTTP 跑完整会话（联调/演示）
│   ├── replay_scenario.py  # 进程内回放（不上服务）
│   └── run.ps1             # dev / test / replay / list 快捷方式
├── tests/               # 场景 35 项 + 放松度/推荐 44 项 + 报警 14 项 + 结果 7 项 + 接口 16 项（共 116）
└── data/sessions/       # 运行期生成的会话日志（不要提交）
```

## 6. 三条演示脚本的预期

服务已启动、面板打开后，用面板顶部选择场景即可：

| 脚本 | 场景 | 预期输出 |
| --- | --- | --- |
| 平稳 | `steady` | `采集基线 → 持续监测`，全程不弹建议 |
| 紧张触发 | `recover_after_playback` | 采集基线 → 建议弹窗 → 播放 30s → 复测 → 「趋势更平稳」 |
| 异常 | `motion_artifact` | `数据不足`（体动过强），不弹建议 |

面板里「时间轴」选「真实时长」即得到真实 3 分钟基线 / 2-3 分钟判定 / 3 分钟播放。

## 7. 常用接口

| 用途 | 接口 |
| --- | --- |
| 建会话 | `POST /api/sessions` |
| 开始采集基线 | `POST /api/sessions/{id}/start` |
| 推进（回放/联调） | `POST /api/sessions/{id}/tick {"dt":1.0}` |
| 用户确认/拒绝/暂停/恢复/停止 | `POST /api/sessions/{id}/intervention {"action":"accept"}` |
| 自评 | `POST /api/sessions/{id}/self-report` |
| **当前放松档位 + Top-N 推荐** | `GET /api/sessions/{id}/relaxation` |
| **只要推荐（可调 limit）** | `GET /api/sessions/{id}/recommendation?limit=3` |
| **四档定义与切点（C 组写文案用）** | `GET /api/relaxation/levels` |
| **音频清单** | `GET /api/audio/catalog` |
| 追溯链路 | `GET /api/sessions/{id}/trace` |
| 原始日志 | `GET /api/sessions/{id}/export` |
| 实时状态 | `WS /ws/sessions/{id}` |
| A 组数据入口 | `POST /api/frames` |
| A 组断网补发（≤600 帧） | `POST /api/frames/batch` |

## 8. 放松程度与推荐

v3.0.0 起只用**心率**与 **HRV** 两个指标，不再判定具体情绪，只给一维放松程度并分四档。

| 层 | 做什么 | 代码 |
| --- | --- | --- |
| 状态向量 | 只保留 HR / HRV（`settings.active_metrics`），其余指标即使有数据也不参与 | `vector.build_vector` |
| 放松度 | `relaxation = −(0.65·z_HRV + 0.35·z_HR)`，正值更放松 | `vector.map_axes` → `EmotionResult.relaxation` |
| 分档 | ≤−0.8 紧张 / (−0.8,−0.3] 偏紧 / (−0.3,0.6] 平和 / >0.6 放松 | `emotion.classify` |
| 推荐 | 互补映射：越紧张给越深的音频；同档内按"离目标镇静度多近"排序 | `emotion.recommend` |

**为什么能把两个指标合成一维**：心率和 HRV 方向一致——心率升高、HRV 降低都意味着交感更占优。两者加权求和就是一个"副交感相对交感"的标量，不需要再拆成两个轴。

**权重 0.65 / 0.35 的理由**：HRV 对交感激活更敏感，心率受体位、体温、情绪等更多因素干扰，所以 HRV 权重更高。

**只有紧张与偏紧会弹窗**（规则表 `suggest: true`）。平和与放松仍会在面板上给出候选、可以手动播，但不会主动打断用户——已经平和了还弹窗，等于为了演示效果打扰人。

### 音频按镇静深度分四档

223 条素材按「镇静度」重新分了四档，不再按情绪分：

```
镇静度 calmness = 0.28·低频占比 + 0.26·余韵 + 0.20·暗度
                + 0.14·起振柔和 + 0.12·无脉动
```

五个分量都指向"听感上更容易安静下来"。切点用**绝对阈值** 0.42 / 0.54 / 0.66（均值 0.537 ± 0.7σ），分布是 **D0 65 / D1 45 / D2 44 / D3 69**——最深的档最多，这才是颂钵素材的真实样貌。用等分位切会强行切成四等份，等于谎称素材天然均衡。

目录：`颂钵音频_分类_v3/D0_最轻` ~ `D3_最深`，逐条记录在 `manifest.csv`。

### 推荐打分

```
score = 0.72 × 档位适配度      # 紧张→D3、偏紧→D2、平和→D1、放松→D0
      + 0.13 × 镇静度贴合      # 同档内，离目标镇静度越近越前
      + 0.15 × 基频贴合        # 同档内，基频越接近目标越前
      − 0.15（本场刚放过）
      − 0.06 × 同档已选条数
```

**基频贴合（v3.2.0）**：本库 223 条素材实测 Spearman(f0, 镇静度) = **−0.664**，
越深沉的音频基频越低。所以目标基频随紧张程度变化：

```
targetHz = 90 × (600/90)^(1 − targetCalmness)     # 越紧张越低
基频贴合 = clamp(1 − |log2(f0 / targetHz)| / 2, 0, 1)
```

用倍频程而不是赫兹差：80→160 Hz 与 800→1600 Hz 听感上是同一件事。
基频缺失时给 0.5 中性分，不因坏字段踢掉候选。

**为什么适配度仍是 0.72**：相邻档适配度差至少 0.45，`0.45 × 0.72 = 0.324`，
大于类内两项满分之和 0.28。这保证“紧张给 D3、放松给 D0”的档位主序
不会被类内微调翻掉——基频只决定同档内选哪一段。

**边界状态降权（v3.3.0）**：`relaxation` 接近 0 时档位本身可能在分界附近抖，
目标基频不该被当成精确值。基频权重按
`0.6 + 0.4 × min(1, |relaxation| / 2)` 打折，越靠近分界越轻，状态明确时恢复满权重。

**基频多样性（v3.3.0）**：同档内若候选与已选音频相差小于 0.25 个八度，每条降权 0.03，
避免 Top-3 三段基频几乎一样、听感同质。理由里会写「与已选音频基频接近」。

**目标镇静度是连续变化的**，不是档位固定值：

```
target = clamp(0.48 − 0.18 × relaxation, 0.10, 0.92)
```

取固定值的话，同一档内从"很紧张"到"刚过线"推荐的三段音频完全一样，用户会觉得"怎么老是这几段"。

实测：

| 状态 | 放松度 | 档位 | 首选音频（镇静度 / 基频） |
| --- | --- | --- | --- |
| 很紧张 | −3.00 | 紧张 | D3-012（0.80 / 108 Hz） |
| 中度紧张 | −1.00 | 紧张 | D3-067（0.67 / 164 Hz） |
| 偏紧 | −0.50 | 偏紧 | D2-011（0.61 / 205 Hz） |
| 平和 | 0.00 | 平和 | D1-035（0.44 / 258 Hz） |
| 放松 | +2.65 | 放松 | D0-064（0.18 / 474 Hz） |

加入基频前，放松状态会选中 1843 Hz 的极端高频，紧张状态选 195 Hz 的偏亮音频；
加入后首选分别落到 474 Hz 与 108 Hz，这就是这一项的实际作用。

### 触发：档位持续才提示

非平静档位要**持续 60 秒**（演示 15 秒）才弹窗，档位一变立即重新计时。

**数据短暂抖动不会撤销已经弹出的提示**。这一条踩过坑：原来掉一帧数据就切到 `data_unavailable`，状态回 steady，冷却到期又弹一次，用户看到的是"弹窗闪一下消失、过一会儿又弹"。

### 四档的阈值为什么这么切

平和档覆盖 0 两侧各 0.3，是为了让静息状态的抖动落在同一档里。如果把分界压在 0 或 −0.1，每一帧抖动都会在「偏紧」和「平和」之间翻，而偏紧是要弹窗的——那就变成了无意义的打扰。

### 尺度下限与 z 截断

基线尺度取 `max(1.4826×MAD, 中位数×3%, 生理下限)`，生理下限按**自然变异**给：心率 3.0 次/分、HRV 5.0 ms。z 截断在 ±5。

> 踩过的坑：最初按传感器分辨力给下限（呼吸 0.5），持续紧张场景里四个指标有三个撞到 5.0 上限，界面表现为"所有数据都异常、怎么都不变"，其实是量程用尽了。

### 停止与播放

- 淡出强制 ≤1 秒，从源头保证"按停止 1 秒内没声"。
- 素材中位 82 秒、130 条短于 180 秒播放时长，`playback.loop` 必须被播放器读取，否则播到一半没声。
- 音量按档位给：D0 0.38、D1 0.36、D2 0.34、D3 0.32（越深越轻，避免突然的重低频）。

## 9. 结果评估：谁听完没观察到改善

每次会话结束给一个 `Outcome`，两个问题分开答：

| 问题 | 字段 |
| --- | --- |
| 这次数据里看到了什么 | `verdict` = `improved` / `no_clear_change` / `insufficient_data` / `not_attempted` |
| 能不能据此评价这个人 | `conclusive`（**只有真实雷达数据才是 true**） |

**双证据判定（v3.3.0）**：不再只看复测压力分。

- 播放前的对照值取最近 15 个有效帧的**均值**，不用单帧触发值——单帧噪声足以把结论翻过来。
- 改善要求两路同时成立：压力分均值 ≤ 判定线，**且**放松度回升 ≥ 0.2。
- 压力分达标但放松度没动，判「未观察到改善」，理由会写明“压力分已达标，但放松度未同步回升”。
- `confidence` 是证据充分度，不是概率：`0.6 × 样本因子 + 0.4 × 两路一致性`。

`no_clear_change` 会拆原因，其中「一直没缓解」对应 `persistentNegative`——
播放后 ≥80% 的判定仍落在「紧张 / 偏紧」上。

### 受试者自评（v3.3.0）

自评**只能由受试者本人**通过会话专属链接填写：

```
GET  /self-report/{token}          # 受试者页面，不含算法结论
GET  /api/self-report/{token}      # 是否可填、题目文案
POST /api/self-report/{token}      # 提交一次，提交后会话结束
```

- 操作台只显示链接、复制按钮和「待提交 / 已提交」，**没有滑杆、没有提交按钮**；
- `POST /api/sessions/{id}/self-report` 现在返回 403，明确拒绝操作者代填；
- 受试者页面不展示放松档位、推荐音频或结果判定，避免影响主观回答；
- 提交后不可修改，重复提交返回 400。

标记规则：**只有「播放过 + 能下结论 + 未改善」才进待回看名单**。

```powershell
curl "http://127.0.0.1:8005/api/outcomes?verdict=no_clear_change"
curl "http://127.0.0.1:8005/api/outcomes?followUp=true"
```

`summary.evaluable` 是 0 时，说明当前全是模拟数据，
**任何「谁没效果」的结论都不成立**——不要拿它去汇报。

## 10. 生命体征报警

这是一条**独立于放松提示**的安全通道。放松提示回答「比平时紧张多少」，
报警回答「有没有到危险值」——两者判据不同，不能合并。

### 为什么不用放松度报警

放松度是相对个人基线的偏离。基线心率 50 的人升到 90 已经很紧张，但离危险还远；
基线 100 的人静息就是 100，分档正常却不该被忽略。**危险必须用绝对值判断。**

### 规则与阈值

| 规则 | 条件 | 级别 | 确认窗口 | 解除线 |
| --- | --- | --- | --- | --- |
| 心率过高 | ≥ 150 次/分 | 危急 | 3 秒 | < 140 |
| 心率过低 | ≤ 40 次/分 | 危急 | 3 秒 | > 50 |
| HRV 极低 | ≤ 8 ms | 危急 | 12 秒 | > 11 |
| 心率偏高 | ≥ 120 次/分 | 警戒 | 10 秒 | < 110 |
| 心率偏低 | ≤ 50 次/分 | 警戒 | 10 秒 | > 60 |
| HRV 偏低 | ≤ 15 ms | 警戒 | 12 秒 | > 18 |
| HRV 异常偏高 | ≥ 200 ms | 警戒 | 10 秒 | < 180 |

几点设计：

- **确认窗口**：临界值要连续满足才报警，单帧尖峰不报。危急 3 秒（安全优先），
  警戒 10 秒（降噪优先）。
- **清除回差**：回到阈值附近不算恢复，要越过解除线并稳定 8 秒才解除，
  避免在阈值上反复触发。
- **同向只留最高级**：HRV 7 同时命中极低和偏低，只报「HRV 极低」，理由不重复。
- **HRV 异常偏高按伪影处理**：漏拍、体动、心律不齐都会让它虚高，
  不能当成「更放松」。文案会明说这一点。

### 通道独立性

| 场景 | 放松提示 | 生命体征报警 |
| --- | --- | --- |
| 用户拒绝过播放 | 本场静音 | **照常报警** |
| 在冷却期内 | 不提示 | **照常报警** |
| 基线采集 / 播放 / 复测期间 | 各自规则 | **每帧都评估** |
| 数据中断 | 停止判断 | 报警保持，标记「无法确认是否解除」 |

危急报警还会**自动暂停声景**（`intervention_paused=true`），让人先处理报警；
解除后不自动恢复播放，由用户决定是否继续。

### 确认不是解除

`POST /api/sessions/{id}/alarm/ack` 只做一件事：关掉声音、停止重复提示。
报警状态保持到**指标回到安全范围并稳定 8 秒**。理由很简单：点一下按钮
不能证明心率已经正常。

### 面板行为

- 固定横幅压在建议弹窗之上（z-index 900），危急红色呼吸光晕、警戒琥珀色；
- 危急每 2.5 秒三声短鸣，确认后立即静音；警戒只响一声；
- 横幅里直接给处置建议，并附固定免责句「不构成诊断，出现不适请就医」；
- 会话结束后不再鸣响，但未解除的报警会写进日志 `alarm_at_session_end`。

### 接口字段

`SessionView` 新增：

```
alarmActive / alarmSeverity / alarmTitle / alarmMessage / alarmAdvice
alarmReasons / alarmTriggeredAt / alarmAcknowledged / alarmDataStale
alarmCount / alarmRulesVersion / alarmDisclaimer
```

日志新增：`alarm_triggered`、`alarm_escalated`、`alarm_cleared`、
`alarm_acknowledged`、`intervention_paused_by_alarm`、`alarm_at_session_end`。

### 阈值怎么定

按常见成人静息与运动生理范围取的**保守筛查线**，不是诊断标准：
心率 150/40 属明显异常，120/50 属需要关注；RMSSD 8/15 ms 属极低与偏低。
这些值集中写在 `config.py` 的 `alarm_*`，现场可按人群调整。

