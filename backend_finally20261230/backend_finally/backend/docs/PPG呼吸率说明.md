# PPG 呼吸率估计

后端基于 RRest 的逐搏特征提取思路实现 Python 适配版本。RRest 原项目由 Peter H. Charlton / King's College London 发布，采用 GPL-3.0-or-later。参考本地 RRest-master 的 LICENSE.txt 与 RRest_v3.0 中的 FMe、FPt 等模块。本实现并非 MATLAB 全量移植，融合和质量门限为本项目设置，尚需真实数据验证。

## 输入与计算

POST /api/sessions/{id}/ppg，传入等间隔原始 PPG samples 和采样率 fs。建议连续上传至少 60 秒，最短 30 秒。原始波形用于检测脉搏峰。逐搏间期的周期变化提供 FM 呼吸线索，峰谷幅值变化提供 AM 线索。分别插值、去趋势、计算频谱，在 6–30 次/分范围内寻找峰值，两路结果一致时按频谱集中度加权。

现有 HR 和 RMSSD 继续由 PPG 流程计算。单个 HR 或 RMSSD 数值无法唯一确定呼吸率，算法使用随时间变化的逐搏间期和幅值。若设备只能提供汇总值，需要设备直接输出呼吸率，或提供带时间戳的逐搏间期及原始 PPG。

响应的 br 单位为次/分，respiration 包含 usable、reason、channels。数据不足或两路不一致时 br 为 null。GET /api/sessions/{id}/vitals 可读取最近结果。有效 br 随 PPG 生理帧进入现有流程。

## 启动

在 backend 目录执行 pip install -r requirements.txt，然后执行 python -m uvicorn app.main:app --reload。

本算法为研究原型，尚未进行临床或手腕真实数据准确性验证。运动伪影、心律不齐和采样间断会影响结果。建议使用同步呼吸带作为参考评估误差及有效输出率。
