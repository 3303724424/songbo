"""颂钵项目 B 组（算法与后台）后端服务。

模块划分：
- schemas      : 对外数据契约（A 组统一数据流 + B 组 API DTO）
- config       : 全部阈值/时间参数（支持演示压缩时间）
- scenarios    : 8 个固定心率场景
- simulator    : 场景驱动的心率数据模拟器
- baseline     : 个人基线（稳健统计）
- state_machine: 状态判定引擎（含防误触发）
- vector       : 心率状态向量（压力/推荐兼容字段的唯一真源）
- emotion      : 仅心率三分类（躁动/平静/低缓）+ 颂钵推荐规则表
- outcome      : 会话结果评估（是否观察到改善、能否据此评价用户）
- session      : 会话编排
- store        : 会话日志落盘（JSONL，可追溯）
- datasource   : A 组统一数据流接入适配
- api / main   : FastAPI REST + WebSocket
"""

__version__ = "1.7.0"

ALGORITHM_VERSION = "heart-rate-hrv-ppg-1.7.0"
