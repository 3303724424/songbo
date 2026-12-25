"""交接 PPG 协议与合成信号回归；不替代真实设备验证。"""
import time
import numpy as np
from hardware.ppg_engine import PPGEngine


def signal_engine(seconds=60, hz=1.2):
    engine = PPGEngine()
    now = time.time()
    count = int(125 * seconds)
    for i in range(count):
        engine._buf.append((now - (count - 1 - i) / 125,
                            500 + 150 * np.sin(2 * np.pi * hz * i / 125), 72, 98))
    return engine


def test_split_and_combined_notifications():
    e = PPGEngine()
    e.feed(b"500,7")
    assert e.rows_total == 0
    e.feed(b"2,98\r\n501,73,99\ninvalid\n502,")
    assert e.rows_total == 2
    e.feed(b"74,97\n")
    assert e.rows_total == 3
    assert e._buf[-1][1:] == (502, 74, 97)
    e.feed(b"x" * 5000)
    assert not e._line_buffer


def test_synthetic_pulse_and_hrv_window():
    result = signal_engine().compute()
    assert result["state"] == "ok"
    assert 70 <= result["hr"] <= 74
    assert result["hrv"]["rmssd"] is not None
    assert result["signal"]["quality"] >= 60
    short = signal_engine(seconds=15).compute()
    assert short["hrv"]["rmssd"] is None


def test_stale_and_flat_waveform():
    e = signal_engine()
    e._buf = type(e._buf)(((t - 10, p, h, s) for t, p, h, s in e._buf), maxlen=e.maxlen)
    assert e.compute()["state"] == "disconnected"
    e = signal_engine(hz=0)
    assert e.compute()["state"] == "no_signal"


def test_reconnect_discards_previous_window():
    e = PPGEngine()
    e._buf.append((time.time() - 10, 500, 72, 98))
    e._append(501, 73, 98)
    assert len(e._buf) == 1
    assert e.compute()["state"] == "warming_up"
