"""颂钵项目 B 组（算法与后台）后端服务。

模块划分：
- schemas      : 对外数据契约（A 组统一数据流 + B 组 API DTO）
- config       : 全部阈值/时间参数（支持演示压缩时间）
- scenarios    : 10 个固定场景
- simulator    : 多用户画像的生理数据模拟器
- baseline     : 个人基线（稳健统计）
- state_machine: 状态判定引擎（含防误触发）
- vector       : 状态向量（放松度/压力/推荐同源的唯一真源）
- emotion      : 放松度四档判定 + 互补音频推荐（模块名为历史遗留）
- alarm        : 生命体征报警（绝对危险阈值，独立于放松提示）
- outcome      : 会话结果评估（是否观察到改善、能否据此评价用户）
- session      : 会话编排
- store        : 会话日志落盘（JSONL，可追溯）
- datasource   : A 组统一数据流接入适配
- api / main   : FastAPI REST + WebSocket
"""

__version__ = "0.11.0"

ALGORITHM_VERSION = "b-engine-0.11.0"
