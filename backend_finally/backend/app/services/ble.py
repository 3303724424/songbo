"""Single local cheez_ble receiver. No simulator fallback."""
from __future__ import annotations

import math
import sys
import threading
import time
from collections import deque

ADDRESS = "CC:00:09:13:07:27"
NAME = "cheez_ble"
DATA_CHARACTERISTIC = "0000fff2-0000-1000-8000-00805f9b34fb"


def parse_record(line: str) -> tuple[float, float | None, float | None]:
    parts = line.strip().split(",")
    if len(parts) != 3:
        raise ValueError("expected ADC,HR,HRV")
    adc = float(parts[0].strip())
    if not math.isfinite(adc):
        raise ValueError("nonfinite ADC")
    def optional_value(raw, maximum):
        try:
            value = float(raw.strip())
            return value if math.isfinite(value) and 0 < value <= maximum else None
        except ValueError:
            return None
    # ADC is the primary signal. Invalid device metadata must not discard it.
    return adc, optional_value(parts[1], 300), optional_value(parts[2], 1000)


class Receiver:
    def __init__(self):
        self.lock = threading.RLock()
        self.thread = None
        self.stop = threading.Event()
        self.status = {"state": "idle", "deviceName": NAME, "address": ADDRESS}
        self.session = None

    def snapshot(self):
        with self.lock:
            status = dict(self.status)
        last = status.get("lastPacketAt")
        status["receiving"] = bool(status["state"] == "streaming" and last and time.time() - last < 3)
        return status

    def update(self, **values):
        with self.lock:
            self.status.update(values)

    def start(self, session, fs, hrv_unit, characteristic, framing):
        with self.lock:
            if self.thread and self.thread.is_alive():
                if self.session is session:
                    return self.snapshot()
                raise RuntimeError("BLE device is already assigned to another session")
            self.session = session
            self.stop.clear()
            # Never stitch ADC windows across a disconnect/reconnect.
            with session._lock:
                session.ppg_samples.clear()
                session.band_wave_samples.clear()
                session.band_wave_fs = None
                session.band_rate_points.clear()
                session.band_last_packet = None
                session.band_last_frame = None
                session.band_last_eval = None
                session.band_metrics = None
                session.band_respiration.reset()
            self.status = {"state": "connecting", "deviceName": NAME, "address": ADDRESS,
                           "sessionId": session.id, "fs": fs, "hrvUnit": hrv_unit,
                           "packets": 0, "invalidPackets": 0, "lastPacketAt": None}
            self.thread = threading.Thread(target=self._run, args=(session, fs, hrv_unit, characteristic, framing),
                                           daemon=True, name="cheez-ble")
            self.thread.start()
            return self.snapshot()

    def disconnect(self, session):
        if self.session is session:
            self.stop.set()

    def _run(self, session, fs, hrv_unit, characteristic, framing):
        try:
            self._receive(session, fs, hrv_unit, characteristic, framing)
        except Exception as exc:
            self.update(state="error", error=f"{type(exc).__name__}: {exc}")
        finally:
            with session._lock:
                if session.device and session.device.get("source") == "ble":
                    session.device["connected"] = False
                session._checkpoint(force=True)
            if self.snapshot()["state"] != "error":
                self.update(state="disconnected")

    def _receive(self, session, fs, hrv_unit, characteristic, framing):
        records = deque(maxlen=10000)
        packet_lock = threading.Lock()
        buffers = {}
        selected = None
        count = invalid = dropped = 0

        def notification(key, data):
            nonlocal selected, count, invalid, dropped
            key = str(key).lower()
            if selected is not None and key != selected:
                return
            try:
                chunk = bytes(data).decode("ascii")
            except UnicodeDecodeError:
                invalid += 1
                return
            if framing == "line":
                combined = buffers.get(key, "") + chunk
                lines = combined.split("\n")
                buffers[key] = lines.pop()
                if len(buffers[key]) > 512:
                    buffers[key] = ""
                    invalid += 1
            else:
                lines = chunk.splitlines()
            for line in lines:
                if not line.strip():
                    continue
                try:
                    record = parse_record(line)
                except ValueError:
                    invalid += 1
                    continue
                if selected is None:
                    selected = key
                if len(records) == records.maxlen:
                    dropped += 1
                records.append(record)
                count += 1
                self.update(state="streaming", characteristic=key, packets=count,
                            invalidPackets=invalid, droppedRecords=dropped, lastPacketAt=time.time())

        def locked_notification(key, data):
            with packet_lock:
                notification(key, data)

        try:
            with NativeConnection(self.stop, self.update, characteristic, locked_notification):
                if selected is None:
                    self.update(state="waiting_data")
                wait_start = time.monotonic()
                while not self.stop.is_set() and session.state != "report":
                    self.stop.wait(1)
                    with packet_lock:
                        batch = list(records)
                        records.clear()
                    self.update(invalidPackets=invalid, droppedRecords=dropped)
                    if batch:
                        if session.state != "wait_device" and not session.real_band:
                            return
                        if session.state == "wait_device":
                            session.bind_device(ADDRESS, "ble")
                        session.add_band_samples(batch, fs, hrv_unit)
                        with session._lock:
                            session.device["connected"] = True
                    elif selected is None and time.monotonic() - wait_start > 20:
                        raise RuntimeError("No valid ADC,HR,HRV data received; verify notification format/framing")
                    elif selected is not None and not self.snapshot()["receiving"]:
                        with session._lock:
                            if session.device:
                                session.device["connected"] = False
                        if time.time() - (self.snapshot().get("lastPacketAt") or 0) > 20:
                            raise RuntimeError("BLE notification stream disconnected or stopped")
        finally:
            # The native context has unsubscribed. Preserve accepted records that
            # arrived after the last processing batch instead of silently losing them.
            with packet_lock:
                trailing = list(records)
                records.clear()
            if trailing:
                with session._lock:
                    session._record_raw(trailing, fs, hrv_unit, "ble", time.time())
                    session._checkpoint(force=True)
            if dropped:
                with session._lock:
                    session.recording_error = f"BLE receive queue dropped {dropped} records"
                    session._checkpoint(force=True)



class NativeConnection:
    """Windows WinRT GATT transport, polling operation status with bounded timeouts.

    Bleak installs the WinRT Python bindings; using them here avoids a blocked
    asyncio socket/IOCP loop on restricted Windows processes.
    """
    def __init__(self, stop, update, characteristic, callback):
        self.stop = stop
        self.update = update
        self.characteristic = characteristic
        self.callback = callback
        self.device = None
        self.services = []
        self.subscriptions = []

    def wait(self, op, seconds=15):
        deadline = time.monotonic() + seconds
        while int(op.status) == 0:
            if time.monotonic() >= deadline or self.stop.wait(.05):
                op.cancel()
                raise TimeoutError("Windows GATT operation timed out or cancelled")
        return op.get_results()

    def __enter__(self):
        try:
            return self.open()
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def open(self):
        if sys.platform != "win32":
            raise RuntimeError("This receiver requires Windows")
        from winrt.windows.devices.bluetooth import BluetoothLEDevice, BluetoothCacheMode
        from winrt.windows.devices.bluetooth.advertisement import BluetoothLEAdvertisementWatcher, BluetoothLEScanningMode
        from winrt.windows.devices.bluetooth.genericattributeprofile import (
            GattCommunicationStatus, GattCharacteristicProperties, GattClientCharacteristicConfigurationDescriptorValue)
        address = int(ADDRESS.replace(":", ""), 16)
        seen = threading.Event()
        addr_type = []
        watcher = BluetoothLEAdvertisementWatcher()
        watcher.scanning_mode = BluetoothLEScanningMode.ACTIVE

        def found(_sender, args):
            if args.bluetooth_address == address and args.is_connectable:
                addr_type[:] = [args.bluetooth_address_type]
                seen.set()

        token = watcher.add_received(found)
        try:
            watcher.start()
            deadline = time.monotonic() + 12
            while not seen.wait(.2):
                if self.stop.is_set() or time.monotonic() >= deadline:
                    raise TimeoutError("cheez_ble not found; turn on the band and Bluetooth")
            self.update(state="connecting", advertised=True)
            self.device = self.wait(BluetoothLEDevice.from_bluetooth_address_async(address, addr_type[0]))
        finally:
            watcher.stop()
            watcher.remove_received(token)
        if self.device is None:
            # Some Windows drivers expose a device-interface ID before address lookup works.
            # Restrict lookup to the known target; never connect to an arbitrary advertiser.
            from winrt.windows.devices.enumeration import DeviceInformation, DeviceInformationKind
            query = BluetoothLEDevice.get_device_selector_from_bluetooth_address(address)
            try:
                devices = self.wait(DeviceInformation.find_all_async(
                    query, ["System.Devices.Aep.DeviceAddress"], DeviceInformationKind.ASSOCIATION_ENDPOINT), 12)
                target = ADDRESS.lower().replace(":", "")
                for info in devices:
                    if target in info.id.lower().replace(":", ""):
                        self.device = self.wait(BluetoothLEDevice.from_id_async(info.id), 12)
                        if self.device is not None:
                            break
            except PermissionError as exc:
                raise RuntimeError("已发现 cheez_ble，但 Windows 拒绝 GATT 设备访问。请用正常登录的 Windows 用户启动后端，并关闭其他占用手环的应用。") from exc
        if self.device is None:
            raise RuntimeError("已发现 cheez_ble，但无法打开 GATT。请确认手环未被其他手机或软件占用，并在 Windows 正常登录账户下重试。")
        result = self.wait(self.device.get_gatt_services_async(BluetoothCacheMode.UNCACHED), 20)
        if result.status != GattCommunicationStatus.SUCCESS:
            raise RuntimeError(f"GATT service discovery failed: {result.status}")
        self.services = list(result.services)
        candidates = []
        props = GattCharacteristicProperties
        for service in self.services:
            res = self.wait(service.get_characteristics_async(BluetoothCacheMode.UNCACHED))
            if res.status == GattCommunicationStatus.SUCCESS:
                candidates.extend(c for c in res.characteristics if c.characteristic_properties & (props.NOTIFY | props.INDICATE))
        self.update(state="subscribing", characteristics=[str(c.uuid) for c in candidates])
        if self.characteristic:
            candidates = [c for c in candidates if str(c.uuid).lower() == self.characteristic.lower()]
        for c in candidates:
            def handler(sender, args):
                self.callback(str(sender.uuid), bytes(args.characteristic_value))
            token = c.add_value_changed(handler)
            mode = (GattClientCharacteristicConfigurationDescriptorValue.NOTIFY
                    if c.characteristic_properties & props.NOTIFY
                    else GattClientCharacteristicConfigurationDescriptorValue.INDICATE)
            try:
                res = self.wait(c.write_client_characteristic_configuration_descriptor_async(mode), 8)
                if res != GattCommunicationStatus.SUCCESS:
                    raise RuntimeError(str(res))
                self.subscriptions.append((c, token))
            except Exception:
                c.remove_value_changed(token)
        if not self.subscriptions:
            raise RuntimeError("No GATT notification characteristic could be subscribed")
        return self

    def __exit__(self, *_args):
        for c, token in self.subscriptions:
            try:
                c.remove_value_changed(token)
            except Exception:
                pass
        for service in self.services:
            try:
                service.close()
            except Exception:
                pass
        if self.device is not None:
            self.device.close()


receiver = Receiver()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Probe cheez_ble GATT notifications")
    parser.add_argument("--seconds", type=float, default=10)
    parser.add_argument("--characteristic", default=DATA_CHARACTERISTIC)
    args = parser.parse_args()
    stop = threading.Event()
    counter = [0]

    def display(key, data):
        counter[0] += 1
        if counter[0] <= 20:
            print("notify", key, repr(data), flush=True)

    try:
        with NativeConnection(stop, lambda **status: print(status, flush=True),
                              args.characteristic, display):
            print("GATT subscribed; waiting for notifications", flush=True)
            stop.wait(max(1, min(args.seconds, 60)))
            print("notifications:", counter[0], flush=True)
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", flush=True)
        raise SystemExit(1)
