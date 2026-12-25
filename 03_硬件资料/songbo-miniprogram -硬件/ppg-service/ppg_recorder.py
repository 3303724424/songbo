"""Cheez PPG 蓝牙数据录制工具

用法：
    python ppg_recorder.py             # 录 30 秒，自动存 CSV
    python ppg_recorder.py 60          # 录 60 秒
    python ppg_recorder.py 60 my.csv   # 指定文件名

输出：CSV 文件，列为
    时间戳(秒), 序号, PPG原始ADC, 心率bpm, 血氧%
"""

import asyncio
import csv
import sys
import time
from datetime import datetime
from pathlib import Path

from bleak import BleakClient

ADDR = "CC:00:09:13:07:27"
RX = "0000FFF2-0000-1000-8000-00805F9B34FB"
SAMPLE_RATE = 125.0  # 官方标称采样率，用于推算每个采样点的时间


async def main(seconds: float, out_path: Path):
    buf = bytearray()
    rows = []
    t0 = time.time()
    truncated = 0

    def on_data(_s, data: bytearray):
        buf.extend(data)
        while True:
            idx = buf.find(b"\n")
            if idx < 0:
                break
            raw = bytes(buf[:idx])
            del buf[: idx + 1]
            line = raw.decode("ascii", "ignore").strip()
            if line.count(",") != 2:
                continue
            try:
                ppg, hr, spo2 = [int(x) for x in line.split(",")]
            except ValueError:
                continue
            n = len(rows) + 1
            rows.append(
                (
                    round(time.time() - t0, 3),
                    n,
                    round((n - 1) / SAMPLE_RATE, 4),
                    ppg,
                    hr,
                    spo2,
                )
            )

    print(f"连接 {ADDR} ...")
    async with BleakClient(ADDR, timeout=20.0) as c:
        print(f"已连接，开始录制 {seconds:.0f} 秒，请把手指或手腕贴住传感器并保持不动\n")
        await c.start_notify(RX, on_data)
        last = 0
        while time.time() - t0 < seconds:
            await asyncio.sleep(1)
            if len(rows) != last:
                print(f"  已收到 {len(rows)} 行（{len(rows)/(time.time()-t0):.0f} 行/秒）")
                last = len(rows)
        await c.stop_notify(RX)

    if not rows:
        print("\n没有收到数据。检查：传感器是否贴皮肤、设备是否被其他程序占用")
        return

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["到达时间(秒)", "序号", "采样时间(秒)", "PPG原始ADC", "心率bpm", "血氧%"])
        w.writerows(rows)

    dur = rows[-1][0]
    hr_vals = [r[4] for r in rows if r[4] > 0]
    spo2_vals = [r[5] for r in rows if r[5] > 0]
    ppg_vals = [r[3] for r in rows]

    print(f"\n=== 录制完成 ===")
    print(f"文件: {out_path}")
    print(f"共 {len(rows)} 行，时长 {dur:.1f}s，采样率 {len(rows)/dur:.1f} 行/秒")
    print(f"PPG 原始值: {min(ppg_vals)} ~ {max(ppg_vals)}")
    if hr_vals:
        print(f"心率: 平均 {sum(hr_vals)/len(hr_vals):.0f} bpm，范围 {min(hr_vals)}~{max(hr_vals)}")
    else:
        print("心率: 全是 0（传感器没贴到皮肤）")
    if spo2_vals:
        print(f"血氧: 平均 {sum(spo2_vals)/len(spo2_vals):.0f}%")


if __name__ == "__main__":
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 30.0
    if len(sys.argv) > 2:
        target = Path(sys.argv[2])
    else:
        target = Path(__file__).with_name(
            f"ppg_{datetime.now():%Y%m%d_%H%M%S}.csv"
        )
    asyncio.run(main(secs, target))
