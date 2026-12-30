# PPG 呼吸率估计｜当前入口

> 2026-12-30。旧版 respiration.py 的 FM+AM 双路实现已被当前会话的 respiration_rrest.py 替代；旧模块和测试留存，并非当前生产路径。

正式算法文档见 [PPG呼吸率_RRest_v3.md](PPG呼吸率_RRest_v3.md)。

- 输入：原始 ADC PPG，BLE 默认125 Hz，滑窗最多60秒，最少30秒。
- 三路 FM（搏间期）、AM（峰谷幅差）、BW（峰谷均值）；4 Hz 插值、去趋势、Hann 频谱，至少两路一致后质量加权。
- BLE 再经过 respiration_stability.py：5秒评估、连续两次确认、最近3个确认候选的中位数；失效时 br=null，历史 displayBr 不用于评分。
- HTTP /ppg 的 samples 入口直接估算 RRest 并结合 PPG 有效性；不是 BLE 时序确认流程。
- 单个 HR 或 HRV 值不能反推呼吸率；无可靠波形则不计算。同步呼吸参考信号验证之前不得宣称实际人体精度。
