# RRest v3.0 呼吸率算法接入与改进

## 真实来源
- 项目：Respiratory Rate Estimation (RRest)，Peter H. Charlton / King's College London，Copyright (C) 2016。
- 官方源码：https://github.com/peterhcharlton/RRest
- 官方文档：https://peterhcharlton.github.io/RRest/algorithms.html
- 本机原版：D:\ccy\AI-Project\songbo\Finally\RRest-master\RRest_v3.0。
- 上游 LICENSE.txt 声明 GPL-3.0-or-later；本项目保留 docs/RRest-GPL-3.0.txt；改进版模块保留作者、来源及 SPDX 标识。对外分发时需遵守适用 GPL 条款。
- Charlton PH et al. (2016). An assessment of algorithms to estimate respiratory rate from the electrocardiogram and photoplethysmogram. Physiological Measurement, 37(4), 610–626. https://doi.org/10.1088/0967-3334/37/4/610
- Charlton PH et al. (2018). Breathing Rate Estimation From the Electrocardiogram and Photoplethysmogram: A Review. IEEE Reviews in Biomedical Engineering, 11, 2–20. https://doi.org/10.1109/RBME.2017.2763681

## 上游模块与适配
- RRest_v3.0/Algorithms/extract_resp_sig/feat_based_extraction/FMe.m：calc_fm（脉搏峰间期）、calc_am（峰谷差）、calc_bw（峰谷均值）。
- 同目录 RS.m：逐搏特征重采样思想；Python 采用线性插值至 4 Hz。
- RRest_v3.0/Algorithms/estimate_rr/FTS.m：去趋势、加窗、FFT 频谱峰值；Python 使用 Hann periodogram。
- RRest_v3.0/Algorithms/fuse_rr/SFu.m：原版要求 BW、AM、FM 皆有效且三路标准差不超过 4；本改进版采用至少两路差值不超过 3 次/分，按频谱质量加权；候选冲突则拒绝。
- 这是基于真实上游实现和数学定义的 Python 子集适配，不是完整 MATLAB 移植。门限是本项目初步工程设置，不代表原作者推荐阈值或已验证临床精度。

## 当前系统
cheez_ble 的 ADC、HR、HRV 三列直接由 BLE 后端接收。原始 ADC 按 125 Hz 缓存 60 秒；至少 30 秒才估算，建议 60 秒，持续滑窗更新。心率和 HRV 仍使用硬件值。HRV=100 保守排除评分。第四项 BR 由 ADC 算法计算，而非设备上传或模拟生成。频率搜索 0.10–0.50 Hz（6–30 次/分），并按逐搏采样率限制上界；不在该范围的呼吸不应视为已验证可测。

双路径预处理：0.5–5 Hz 脉搏检测、低通保留 BW；正反极性判断；异常间期和幅度筛选；拒绝长间断、低调制强度、窄带能量不足和调制冲突。
GET /api/sessions/{id}/vitals：vitals.adc、hr、rmssd（暂代硬件 HRV）、br；respiration 包含 method、usable、reason、channels、usedChannels、windowSeconds。缺失时 br=null，不填假值。网页显示原始 ADC 波形、HR、硬件 HRV 和估算 BR；ADC 不是额外生命体征。

## 验证
python -m pytest -q -p no:cacheprovider tests/test_respiration_rrest.py tests/test_respiration.py tests/test_ble.py
原文记录的历史验证为 19 项通过；2026-12-30 文档修订未重新执行该组测试。合成指定呼吸频率 8/12/15/20/24 次/分、极性反转、弱 FM、平线、纯心搏、白噪声、数据不足，以及 BLE 帧链路。合成测试不是人体准确性实验。应佩戴手环静息采样，并使用同步呼吸带或独立参考呼吸信号对比 MAE、偏差、误差分布和有效输出率；慢呼吸低于 6 次/分或体动时当前算法可能无法有效输出。

## 2026-12-30 修订：时序稳定与数据来源
真实 BLE 通过 respiration_stability.py 每 5 秒评估，初始输出和阶跃变化需连续两次候选一致（差≤3 次/分），最近最多3个候选中位数平滑。候选失效即 br=null，最近 10 秒确认历史只通过 displayBr/displayStatus 展示，不进入评分；断线/采样率异常重置，最近2秒平线、非有限或大量零样本立即拒绝。HTTP /ppg samples 直接走 RRest estimator 并结合 PPG 质量，不启用 BLE 时序确认。该模块体动未接入，不声称运动下有效。当前 SpO2/体动均不计算。
