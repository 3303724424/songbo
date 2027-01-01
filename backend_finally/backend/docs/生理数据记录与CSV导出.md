# 生理数据持续记录与 CSV 导出

> 2026-12-31；适用内层 backend。保留原有五音推荐与紧绷度算法；体动仍仅预留。

## 存储结构

```text
data/sessions/
  <sessionId>.json       # 会话完整快照
  <sessionId>.jsonl      # 事件日志
  <sessionId>/
    ppg_raw.csv          # 完整接收的有效 ADC 记录及设备 HR、HRV
    vitals.csv           # 每次波形批次处理后的实时指标及质控
    physiology.csv       # 进入基线、播放算法的生理帧
    tension_trend.csv    # 播放期间固定5秒趋势
```

CSV 按会话追加保存；每次批处理或指标/趋势写入均 flush + fsync；不将原始数据仅保留在滚动缓存。分析缓存仍为最近60秒，波形显示为最近8秒。JSON 快照采用临时文件和原子替换，在采集处理/页面轮询时约每10秒保存一次以及每次阶段切换、正常结束、BLE断开、提交体验后自评时保存。意外退出后可读取已落盘的 CSV 及最近快照，但尚未接收、处理或写入的数据不能保证恢复，服务重启不自动恢复进行中的会话。

## 字段定义与来源

| 文件 | 关键字段 | 说明 |
|---|---|---|
| ppg_raw.csv | batch、sample_index、received_at_unix、phase、source、fs_hz、adc、device_hr、device_hrv、hrv_unit | 记录所有进入后端处理的合法 ADC 点，包括分析未通过及未佩戴预设 HRV=100。每批接收/处理时间为Unix秒，同批共用；设备没有发送逐点时间戳/序列号，不能宣称这是逐点绝对采集时间或无丢包。 |
| vitals.csv | received_at_unix、phase、source、hr、rmssd、br、device_hrv、ppg_prv_rmssd、ppg_sdnn、ppg_pnn50、quality、observed_fs、hrv_usable、br_usable、br_reason | BLE每批（约1秒）的最终实时判读，含不可用结果；历史显示值不计入BR。PPG PRV 独立对照，不替代硬件HRV。 |
| physiology.csv | phase、t、at、src、recordingSource、hr、rmssd、br、quality、hrvValidPct、rr | 实际进入基线与播放计算的帧；t为阶段内相对秒，at为Unix秒；不把缺测值补成0。 |
| tension_trend.csv | t、at、score、source、status、level、physiologyScore | 沿用既有每5秒逻辑，缺测留空，避免使用未来样本。 |

source/recordingSource：ble=真实蓝牙路径，ppg_http/ppg_line=外部HTTP数据入口（实际来源需核实），ppg_replay=合成测试回放，sim=演示数据。frames.src 为原有算法兼容来源字段；科研时以 recordingSource 为准，不将测试数据混入实际人体记录。当前未启用体动、不采血氧；新 CSV 不新增体动或血氧数据。

采集过程中包括问卷/推荐阶段的原始数据和实时指标均可记录；算法生理帧只保存实际进入原状态机基线/播放的记录。转场、连接中断、信号不足、设备未佩戴或质控失败时生理帧可能不连续，原始数据不等同于有效生理帧。BLE 接收队列若溢出会返回 droppedRecords 及记录错误，不声称传输无丢失；断开时尝试保存末尾仍在队列中的已解析 ADC。

## 使用

体验页面的“本场数据记录”→“查看 / 导出 CSV”可查询当前会话并逐个下载。下载时添加 UTF-8 BOM 方便 Excel 打开，磁盘 CSV 为 UTF-8。

- GET /api/sessions/{id}/recordings：列出各 CSV 是否可用、文件名、大小及下载 URL。
- GET /api/sessions/{id}/recordings/{kind}：下载；kind 为 raw、vitals、frames、tension。
- 会话完成或服务重启后仍可根据 ID 读取磁盘记录。旧会话若只有 JSON，允许从已有 baselineFrames/playFrames 或 tensionTrend 生成 CSV；缺失的原始 PPG 与判读历史不能恢复。
- 404 表示会话或记录类型不存在/未记录。会话视图 recording.error 提示写入异常，不把写入失败当成功。

## 边界

数据为生理研究敏感信息；默认本机文件保存，服务没有身份认证，勿暴露公网。确保研究参与者同意并按本地数据管理规范保留、备份或删除；不要公开导出含可识别信息的会话。保存的数据及功能测试不能证明硬件 HRV 等于 RMSSD，也不能证明呼吸率或五音推荐有效性。
