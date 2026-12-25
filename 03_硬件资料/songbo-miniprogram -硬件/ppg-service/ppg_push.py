"""PPG 数据上行推送工具

用途：本机连着蓝牙（只有本机能拿到数据），把它主动 POST 到对方后端。
      断网或对方服务挂了会进本地队列，恢复后自动补传，不丢数据。

用法：
    python ppg_push.py --url https://对方域名/api/ppg/realtime --token abc123
    python ppg_push.py --url http://192.168.1.20:8000/api/ppg/realtime --token abc123
    python ppg_push.py --url ... --token ... --source serial --port COM5
"""

from __future__ import annotations

import argparse
import json
import time
from collections import deque

import httpx

from ppg_engine import PPGEngine


def run(args):
    eng = PPGEngine(source=args.source, port=args.port, window_sec=60.0)
    eng.start()

    queue: deque = deque(maxlen=args.max_queue)
    headers = {"Content-Type": "application/json"}
    if args.token:
        headers["X-Token"] = args.token

    last_obj = None
    sent = failed = 0
    backoff = 1.0
    t_report = time.time()

    print(f"推送目标: {args.url}")
    print(f"数据源: {args.source}，每 {args.interval}s 推一帧，Ctrl+C 结束\n")

    with httpx.Client(timeout=args.timeout) as client:
        try:
            while True:
                cur = eng.latest
                if cur and cur is not last_obj:
                    last_obj = cur
                    if cur.get("state") == "ok" or args.send_all:
                        queue.append(cur)

                while queue:
                    try:
                        r = client.post(args.url, json=queue[0], headers=headers)
                        r.raise_for_status()
                        queue.popleft()
                        sent += 1
                        backoff = 1.0
                    except Exception as e:
                        failed += 1
                        wait = min(backoff, 10.0)
                        print(f"推送失败（{type(e).__name__}），{wait:.0f}s 后重试，队列 {len(queue)} 条")
                        time.sleep(wait)
                        backoff = min(backoff * 2, 10.0)
                        break

                if time.time() - t_report >= 10:
                    hr = eng.latest.get("hr") if eng.latest else None
                    print(f"  已发送 {sent} 帧，失败 {failed} 次，待发 {len(queue)}，当前心率 {hr}")
                    t_report = time.time()

                time.sleep(args.interval)
        except KeyboardInterrupt:
            eng.stop()
            print(f"\n结束。共发送 {sent} 帧，失败 {failed} 次，未发出 {len(queue)} 条")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True, help="对方接收数据的完整地址")
    ap.add_argument("--token", default="", help="鉴权 token，放在 X-Token 头")
    ap.add_argument("--interval", type=float, default=1.0, help="推送间隔秒")
    ap.add_argument("--timeout", type=float, default=5.0)
    ap.add_argument("--source", default="ble", choices=["ble", "serial"])
    ap.add_argument("--port", default="COM5")
    ap.add_argument("--max-queue", type=int, default=600, help="断网最多缓存多少帧")
    ap.add_argument("--send-all", action="store_true", help="连 warming_up 等状态也一起推")
    run(ap.parse_args())
