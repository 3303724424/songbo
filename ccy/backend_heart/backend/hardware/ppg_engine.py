# Adapted from the user-provided ppg-service/ppg_engine.py; transport and quality fixes.
"""Cheez PPG 心率 / HRV 实时计算引擎

数据源：蓝牙 cheez_ble（FFF2 通知）或 串口 COM5（115200）
算法：带通滤波 -> 峰值检测 -> 心跳间隔(IBI) -> 心率 / HRV
输出：每秒计算一次，打包成 JSON 字典

单独运行（每行一个 JSON，可直接被 Python 读取）：
    python ppg_engine.py ble
    python ppg_engine.py serial COM5
"""

from __future__ import annotations

import asyncio
import json
import sys
import threading
import time
from collections import deque

import numpy as np
from scipy.signal import butter, find_peaks, sosfiltfilt

ADDR = "CC:00:09:13:07:27"
RX = "0000FFF2-0000-1000-8000-00805F9B34FB"
FS_NOMINAL = 125.0


class PPGEngine:
    """采集 + 计算。线程安全，可被 HTTP 服务或任意 Python 程序复用。"""

    def __init__(self, source="ble", port="COM5", window_sec=60.0, on_result=None, address=ADDR):
        self.address = address
        self._line_buffer = bytearray()
        self.source = source
        self.port = port
        self.window_sec = window_sec
        self.maxlen = int(FS_NOMINAL * window_sec)

        self._buf = deque(maxlen=self.maxlen)      # (到达时间, ppg, 心率, 血氧)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None

        self.latest = {}
        self.rows_total = 0
        self.t_start = None
        self._last_received_at = None
        self._serial_sample_time = None
        self.on_result = on_result

    # ---------------- 采集 ----------------

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        target = self._run_ble if self.source == "ble" else self._run_serial
        self._thread = threading.Thread(target=target, daemon=True)
        self._thread.start()
        self._compute_thread = threading.Thread(target=self._compute_loop, daemon=True)
        self._compute_thread.start()

    def stop(self):
        self._stop.set()
        for thread in (self._thread, getattr(self, "_compute_thread", None)):
            if thread and thread is not threading.current_thread():
                thread.join(timeout=2)

    def _append(self, ppg, hr, spo2):
        now = time.time()
        with self._lock:
            if self.t_start is None:
                self.t_start = now
            previous_received_at = self._last_received_at
            self._last_received_at = now
            if self.source == "serial":
                # COM5 以约 3 秒一批传输样本；用采样序号重建时间轴。
                if previous_received_at is not None and now - previous_received_at > 6:
                    self._buf.clear()
                    self._serial_sample_time = None
                sample_time = now if self._serial_sample_time is None else self._serial_sample_time + 1.0 / FS_NOMINAL
                self._serial_sample_time = sample_time
            else:
                if self._buf and now - self._buf[-1][0] > 1.0:
                    self._buf.clear()
                sample_time = now
            self._buf.append((sample_time, ppg, hr, spo2))
            self.rows_total += 1

    def _run_serial(self):
        import serial
        while not self._stop.is_set():
            try:
                with serial.Serial(self.port, 115200, timeout=0.2) as sp:
                    sp.reset_input_buffer()
                    self._line_buffer.clear()
                    while not self._stop.is_set():
                        self.feed(sp.read(4096))
            except Exception as e:
                self.latest = {"error": f"串口连接失败: {e}", "state": "disconnected", "ts": time.time()}
                self._stop.wait(3)

    def _run_ble(self):
        async def main():
            from bleak import BleakClient

            self._line_buffer.clear()
            def on_data(_s, data: bytearray):
                self.feed(data)

            async with BleakClient(self.address, timeout=20.0) as c:
                await c.start_notify(RX, on_data)
                while not self._stop.is_set():
                    if not c.is_connected:
                        raise RuntimeError("设备已断开")
                    await asyncio.sleep(0.2)
                await c.stop_notify(RX)

        while not self._stop.is_set():
            try:
                asyncio.run(main())
            except Exception as e:
                self.latest = {"error": f"蓝牙连接失败: {e}", "hint": "3 秒后重试，检查模块灯是否闪烁"}
                for _ in range(30):
                    if self._stop.is_set():
                        return
                    time.sleep(0.1)

    def feed(self, data: bytes):
        """BLE 通知不是完整的一行，保留尾部供下个通知继续拼接。"""
        self._line_buffer.extend(data)
        while b"\n" in self._line_buffer:
            line, _, tail = self._line_buffer.partition(b"\n")
            self._line_buffer = bytearray(tail)
            self._parse(line.decode("ascii", "ignore"))
        if len(self._line_buffer) > 4096:
            self._line_buffer.clear()

    def _parse(self, line: str):
        line = line.strip()
        try:
            fields = [part.strip() for part in line.split(",")]
            if len(fields) == 1:
                # SerialPlot 实测格式：每行一个原始 PPG 样本，心率/血氧需区分来源。
                self._append(float(fields[0]), None, None)
                return
            if len(fields) == 3:
                ppg, hr, spo2 = (float(x) for x in fields)
                self._append(ppg, hr, spo2)
        except (ValueError, OverflowError):
            return

    # ---------------- 计算 ----------------

    def _compute_loop(self):
        while not self._stop.wait(1.0):
            try:
                res = self.compute()
            except Exception as e:
                res = {"error": f"计算失败: {e}", "ts": time.time()}
            if res:
                self.latest = res
                if self.on_result:
                    self.on_result(res)

    def compute(self):
        with self._lock:
            snapshot = list(self._buf)
            last_received_at = self._last_received_at
        n = len(snapshot)
        timeout = 6 if self.source == "serial" else 3
        if not snapshot or last_received_at is None or time.time() - last_received_at > timeout:
            age = round(time.time() - last_received_at, 2) if last_received_at is not None else None
            return {"ts": time.time(), "state": "disconnected", "rows": n,
                    "sample_age_sec": age, "hint": f"最近 {timeout} 秒没有收到新样本"}
        if n < int(FS_NOMINAL * 8):          # 少于 8 秒不出结果
            return {"ts": time.time(), "state": "warming_up", "rows": n}

        arr = np.array([r[1] for r in snapshot], dtype=float)
        t_first, t_last = snapshot[0][0], snapshot[-1][0]
        span = max(t_last - t_first, 1e-6)

        # 实际到达速率（蓝牙会丢包，必须用实测值换算时间，否则心率会偏高）
        fs_eff = (n - 1) / span

        if not 100 <= fs_eff <= 150:
            return {"ts": time.time(), "state": "no_signal", "rows": n, "hint": "采样率异常",
                    "fs_eff": round(fs_eff, 1)}

        if arr.std() < 5:                    # 没有脉动，说明没贴皮肤
            return {
                "ts": time.time(),
                "state": "no_signal",
                "rows": n,
                "ppg_mean": round(float(arr.mean()), 1),
                "hint": "PPG 几乎不动，检查是否贴住皮肤",
            }

        filtered = sosfiltfilt(butter(3, [0.5, 4], btype="bandpass", fs=fs_eff, output="sos"), arr - arr.mean())
        std = float(filtered.std())
        peaks, _ = find_peaks(
            filtered,
            distance=max(int(0.33 * fs_eff), 1),
            prominence=std * 0.6,
            height=0.0,
        )
        if len(peaks) < 4:
            return {"ts": time.time(), "state": "no_signal", "rows": n,
                    "fs_eff": round(fs_eff, 1), "ppg_std": round(float(arr.std()), 2),
                    "peaks": int(len(peaks)), "hint": "波形峰值不足，无法计算心率"}

        ibi = np.diff(peaks) / fs_eff                      # 秒
        valid_range = (ibi > 0.3) & (ibi < 2.0)
        if len(ibi) < 3:
            return {"ts": time.time(), "state": "no_signal", "rows": n}

        # 去掉明显伪影：与近期中位数偏差超过 25% 的间隔
        keep = valid_range.copy()
        for i in range(len(ibi)):
            lo, hi = max(0, i - 4), i
            if hi - lo >= 2:
                ref = float(np.median(ibi[lo:hi]))
                if abs(ibi[i] - ref) / ref > 0.25:
                    keep[i] = False
        ibi_clean = ibi[keep]
        if len(ibi_clean) < 3:
            return {"ts": time.time(), "state": "no_signal", "rows": n,
                    "fs_eff": round(fs_eff, 1), "peaks": int(len(peaks)),
                    "valid_intervals": int(len(ibi_clean)), "hint": "有效心搏间隔不足"}

        hr = 60.0 / float(np.median(ibi_clean))
        adjacent = keep[:-1] & keep[1:]
        differences = np.diff(ibi * 1000.0)[adjacent]
        rr = ibi_clean * 1000.0                             # 毫秒
        rmssd = float(np.sqrt(np.mean(differences ** 2))) if len(differences) >= 10 and span >= 30 else None
        sdnn = float(np.std(rr, ddof=1)) if len(rr) > 1 else 0.0
        pnn50 = float(np.mean(np.abs(differences) > 50) * 100) if len(differences) else 0.0

        # 数据质量以可识别的有效心搏比例为主；串口原始波形量纲因设备不同，
        # 不使用固定幅值阈值，否则 CH340 单列小幅值波形会被误判低质量。
        quality = min(100.0, 100.0 * len(ibi_clean) / max(len(ibi), 1))

        return {
            "ts": round(time.time(), 3),
            "state": "ok",
            "hr": round(hr, 1),
            "hrv": {
                "rmssd": round(rmssd, 1) if rmssd is not None else None,
                "sdnn": round(sdnn, 1),
                "pnn50": round(pnn50, 1),
                "beats": int(len(ibi_clean)),
                "window_sec": round(span, 1),
            },
            "device": {
                "hr": round(snapshot[-1][2], 1) if snapshot[-1][2] is not None else None,
                "spo2": round(snapshot[-1][3], 1) if snapshot[-1][3] is not None else None,
            },
            "signal": {
                "quality": round(quality, 0),
                "ppg_mean": round(float(arr.mean()), 1),
                "ppg_pp": round(float(arr.max() - arr.min()), 1),
                "fs_eff": round(fs_eff, 1),
            },
            "rows": n,
        }

    def waveform(self, seconds=10.0):
        with self._lock:
            snap = list(self._buf)
        k = int(FS_NOMINAL * seconds)
        snap = snap[-k:]
        return {
            "fs": FS_NOMINAL,
            "ppg": [r[1] for r in snap],
            "t": [round(r[0] - snap[0][0], 3) for r in snap] if snap else [],
        }


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "ble"
    port = sys.argv[2] if len(sys.argv) > 2 else "COM5"

    def emit(r):
        print(json.dumps(r, ensure_ascii=False), flush=True)

    eng = PPGEngine(source=src, port=port, on_result=emit)
    eng.start()
    print(f"# 数据源: {src}，每行一个 JSON，Ctrl+C 结束", file=sys.stderr)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        eng.stop()
