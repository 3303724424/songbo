"""PPG 心率 / HRV 实时接口服务（FastAPI）

启动：
    uvicorn ppg_api:app --host 0.0.0.0 --port 8765
    # 或
    python ppg_api.py --source ble
    python ppg_api.py --source serial --port COM5

接口文档：http://127.0.0.1:8765/docs

    GET  /api/health                 服务与设备状态
    GET  /api/latest                 最新一帧（立即返回）
    GET  /api/stream                 SSE 持续推送，每秒一帧
    WS   /ws                         WebSocket 持续推送（小程序用 wx.connectSocket）
    GET  /api/wave?seconds=10        最近 N 秒原始 PPG 波形
    GET  /api/session?seconds=60     阻塞采集一段，返回标准 HRV 报告
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from ppg_engine import PPGEngine

STATE: dict = {"engine": None, "source": "ble", "port": "COM5"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    eng = PPGEngine(source=STATE["source"], port=STATE["port"], window_sec=60.0)
    eng.start()
    STATE["engine"] = eng
    print(f"PPG 引擎已启动，数据源 {STATE['source']}")
    yield
    eng.stop()


app = FastAPI(title="PPG 心率/HRV 接口", version="1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def engine() -> PPGEngine:
    return STATE["engine"]


@app.get("/api/health", summary="服务与设备状态")
def health():
    eng = engine()
    return {
        "ok": True,
        "source": eng.source,
        "rows": eng.rows_total,
        "uptime": round(time.time() - eng.t_start, 1) if eng.t_start else 0,
        "latest_state": eng.latest.get("state", "waiting"),
    }


@app.get("/api/latest", summary="最新一帧心率/HRV")
def latest():
    eng = engine()
    if not eng.latest:
        return {"state": "warming_up", "hint": "刚启动，8 秒后才有结果"}
    return eng.latest


@app.get("/api/wave", summary="最近 N 秒原始 PPG 波形")
def wave(seconds: float = Query(10, ge=1, le=60)):
    return engine().waveform(seconds)


@app.get("/api/session", summary="采集一段并返回完整 HRV 报告")
def session(seconds: float = Query(60, ge=10, le=300)):
    t_end = time.time() + seconds
    while time.time() < t_end:
        time.sleep(0.5)
    result = engine().compute()
    result["session_sec"] = seconds
    return result


@app.get("/api/stream", summary="SSE 持续推送（每秒一帧）")
def stream(interval: float = Query(1.0, ge=0.2, le=5)):
    async def gen():
        last = None
        while True:
            cur = engine().latest
            if cur and cur is not last:
                yield f"data: {json.dumps(cur, ensure_ascii=False)}\n\n"
                last = cur
            await asyncio.sleep(min(interval, 1.0))

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.websocket("/ws")
async def ws(sock: WebSocket):
    await sock.accept()
    last = None
    try:
        while True:
            cur = engine().latest
            if cur and cur is not last:
                await sock.send_text(json.dumps(cur, ensure_ascii=False))
                last = cur
            await asyncio.sleep(0.5)
    except WebSocketDisconnect:
        return


if __name__ == "__main__":
    import uvicorn

    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="ble", choices=["ble", "serial"])
    ap.add_argument("--port", default="COM5", help="串口名，source=serial 时有效")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port-number", type=int, default=8765)
    a = ap.parse_args()

    STATE["source"] = a.source
    STATE["port"] = a.port
    uvicorn.run(app, host=a.host, port=a.port_number)
