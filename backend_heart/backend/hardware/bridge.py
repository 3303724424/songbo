"""本地硬件网关：BLE/串口 → PPG 引擎 → 当前颂钵后台。"""
import argparse
import asyncio
import json
import os
import time
from urllib.request import Request, urlopen
from urllib.error import URLError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["ble", "serial"], default="ble")
    parser.add_argument("--address", help="蓝牙地址；未指定时扫描 cheez_ble")
    parser.add_argument("--port", default="COM5")
    parser.add_argument("--url", default="http://127.0.0.1:8005/api/ppg/realtime")
    args = parser.parse_args()
    from ppg_engine import PPGEngine

    async def discover():
        try:
            from bleak import BleakScanner
            devices = await BleakScanner.discover(timeout=10)
        except Exception as exc:
            from bleak.exc import BleakBluetoothNotAvailableError
            if isinstance(exc, BleakBluetoothNotAvailableError):
                raise RuntimeError(
                    "Windows 未提供可用的蓝牙适配器。请在 Windows 设置中开启蓝牙并确认设备管理器里蓝牙正常；"
                    "如果手环是 USB 接收器/串口设备，请改用 --source serial --port COMx。"
                ) from exc
            raise RuntimeError(f"蓝牙扫描失败：{exc}") from exc
        matches = [d for d in devices if (d.name or "").lower() == "cheez_ble"]
        if len(matches) != 1:
            raise RuntimeError("未找到唯一 cheez_ble，请检查电源或用 --address 指定设备地址")
        return matches[0].address

    address = args.address
    if args.source == "ble" and not address:
        try:
            address = asyncio.run(discover())
        except RuntimeError as exc:
            parser.error(str(exc))
    engine = PPGEngine(source=args.source, port=args.port, address=address)
    engine.start()
    print("硬件网关已启动；Ctrl+C 退出。请勿同时运行其他占用该设备的采集程序。", flush=True)
    last_ts = None
    last_status = None
    try:
        while True:
            packet = engine.latest
            stamp = packet.get("ts")
            if stamp and stamp != last_ts and -2 <= time.time() - stamp <= 3:
                # 网络恢复只发送最新包，不重放缓存污染基线。
                last_ts = stamp
                headers = {"Content-Type": "application/json"}
                token = os.environ.get("SONGBO_PPG_TOKEN")
                if token:
                    headers["X-Token"] = token
                request = Request(args.url, data=json.dumps(packet).encode(), headers=headers, method="POST")
                try:
                    with urlopen(request, timeout=2) as response:
                        response.read()
                    status = packet.get("state", "unknown")
                except (URLError, TimeoutError, OSError) as exc:
                    status = f"后台连接失败：{exc}"
                if status != last_status:
                    if status == "ok":
                        hr = packet.get("hr")
                        quality = (packet.get("signal") or {}).get("quality")
                        print(f"ok：心率={hr} bpm，信号质量={quality}，样本数={packet.get('rows')}", flush=True)
                    else:
                        details = "，".join(f"{key}={packet[key]}" for key in
                            ("rows", "sample_age_sec", "fs_eff", "ppg_std", "peaks", "hint") if key in packet)
                        print(f"{status}：{details or '等待串口数据'}", flush=True)
                    last_status = status
            elif packet.get("error") and packet["error"] != last_status:
                print(packet["error"], flush=True)
                last_status = packet["error"]
            time.sleep(0.2)
    finally:
        engine.stop()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
