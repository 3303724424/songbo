"""五音颂钵体验会话状态机。

流程：
    wait_device ──绑手环──► questionnaire ──提交8题──► baseline(180s)
        ──基线满──► recommend ──开始──► playing(40min, 6阶段) ──► report
"""

from __future__ import annotations

import json
import math
import random
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

from ..core import adaptive as AD
from ..core import metrics as M
from ..core import weighted_score as WS
from ..core import phy as PHY
from ..core import ppg as P
from ..core import respiration_rrest as RESP
from ..core.respiration_stability import RespirationStability
from ..core import tension as TX
from ..core import wuyin as W
from ..core.config import BASE, STAGES, Settings
from . import baseline_store
from . import recording as REC
from . import audio_lib as A
from . import bowl_audio as B
from ..core import three_track as TT
from . import report as R

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
SESS_DIR = DATA_DIR / "sessions"

STATES = (
    "wait_device",
    "questionnaire",
    "baseline",
    "recommend",
    "playing",
    "transition",
    "report",
)

# 模拟用户画像（无真实手环时的演示数据）
PROFILE = {
    "hr": 74.0,
    "rmssd": 30.0,
    "br": 16.0,
    "spo2": 98.0,
    "motion": 0.42,
}

# 听后 1 秒微反馈（《问卷说明》V3.1 5.2：明显放松 / 一般平静 / 不太贴合）
FEEDBACK_LEVELS = {
    "relaxed": "明显放松",
    "calm": "一般平静",
    "mismatch": "不太贴合",
}


class SessionError(Exception):
    """业务错误，路由层转 HTTP 4xx。"""

    def __init__(self, message: str, code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass
class Session:
    id: str
    user_name: str
    demo: bool
    state: str
    created_at: float
    settings: Settings = field(default_factory=lambda: BASE)

    device: dict | None = None
    answers: dict[str, str] | None = None
    mood_before: dict | None = None
    mood_after: dict | None = None
    feedback: dict | None = None
    tension: dict | None = None
    tension_questionnaire: dict | None = None
    tension_fused: dict | None = None

    # 手环 / PPG 侧
    ppg_samples: list[float] = field(default_factory=list)
    ppg_fs: float = P.DEFAULT_FS
    ppg_spo2: float | None = None
    vitals: dict | None = None
    phy_baseline: dict | None = None
    physio_weighting: dict | None = None
    scoring_age: int | None = None
    scoring_timezone_offset: int | None = None
    historical_baseline: dict | None = None
    baseline_user_id: str | None = None
    activity_vitals: dict | None = None
    last_frame_timestamp: float | None = None
    band_last_packet: float | None = None
    band_last_frame: float | None = None
    band_sample_count: int = 0
    band_wave_samples: list[float] = field(default_factory=list)
    band_wave_fs: float | None = None
    band_rate_points: list[tuple[float, int]] = field(default_factory=list)
    band_last_eval: float | None = None
    band_metrics: dict | None = None
    band_respiration: RespirationStability = field(default_factory=RespirationStability)

    @property
    def real_band(self) -> bool:
        return bool(self.device and self.device.get("source") == "ble")

    mini_mode: str | None = None
    mini_paused_at: float | None = None
    mini_finished_elapsed: float | None = None
    questionnaire_started_at: float | None = None
    baseline_started_at: float | None = None
    baseline_frames: list[dict] = field(default_factory=list)
    playback_started_at: float | None = None
    play_frames: list[dict] = field(default_factory=list)
    tension_trend: list[dict] = field(default_factory=list)
    _sim_cursor: float = 0.0
    adaptive: dict = field(default_factory=dict)
    _unsafe_since: dict = field(default_factory=dict)

    wuyin: dict | None = None
    recommendation: dict | None = None
    bowl_pool: list[dict] = field(default_factory=list)   # 服务端备选池（3–4 首，含当前主推）
    bowl_index: int = 0
    trial_pool: list[dict] = field(default_factory=list)  # 问卷期试听池
    trial_index: int = 0
    transition: dict | None = None
    _pending_audio: dict | None = None
    report: dict | None = None
    report_id: str | None = None
    session_count: int = 1
    baseline_guide: dict | None = None
    baseline_guides: list[dict] = field(default_factory=list)

    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False)
    _raw_batch: int = 0
    _last_checkpoint: float | None = None
    recording_error: str | None = None

    def _record(self, kind: str, rows) -> None:
        try:
            REC.append(SESS_DIR, self.id, kind, rows)
        except (OSError, ValueError) as exc:
            self.recording_error = f"{kind}: {exc}"
            # Do not stop analysis because the disk is unavailable.
            try:
                self._log("recording_error", {"kind": kind, "error": str(exc)})
            except OSError:
                pass

    def _record_raw(self, rows, fs, hrv_unit, source, now) -> None:
        self._raw_batch += 1
        self._record("raw", (
            {"batch": self._raw_batch, "sample_index": i, "received_at_unix": now,
             "phase": self.state, "source": source, "fs_hz": fs, "adc": row[0],
             "device_hr": row[1], "device_hrv": row[2], "hrv_unit": hrv_unit}
            for i, row in enumerate(rows)
        ))

    def _record_frame(self, f, phase, at) -> None:
        self._record("frames", [{**f, "phase": phase, "at": at,
                                 "recordingSource": f.get("recordingSource", f.get("src"))}])

    def _checkpoint(self, *, force=False) -> None:
        """Atomic snapshot every ten seconds of active processing; CSVs write immediately."""
        with self._lock:
            now = time.monotonic()
            if not force and self._last_checkpoint is not None and now - self._last_checkpoint < 10:
                return
            from .manager import manager
            try:
                manager.save(self)
                self._last_checkpoint = now
            except OSError as exc:
                self.recording_error = f"snapshot: {exc}"
                self._last_checkpoint = now  # throttle retries
                try:
                    self._log("session_save_error", {"error": str(exc)})
                except OSError:
                    pass

    # ------------------------------------------------------------ helpers ----
    @property
    def baseline_seconds(self) -> float:
        return self.settings.baseline_seconds

    @property
    def playback_seconds(self) -> float:
        return self.settings.playback_seconds

    def _elapsed(self, started: float | None, now: float) -> float:
        if started is None:
            return 0.0
        return max(0.0, now - started)

    def _log(self, event: str, data: dict | None = None) -> None:
        SESS_DIR.mkdir(parents=True, exist_ok=True)
        rec = {"ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "event": event, **(data or {})}
        with (SESS_DIR / f"{self.id}.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def _set_state(self, state: str, reason: str = "") -> None:
        if state == self.state:
            return
        old, self.state = self.state, state
        self._log("state_changed", {"from": old, "to": state, "reason": reason})
        self._checkpoint(force=True)

    # ------------------------------------------------------------- steps ----
    def bind_device(self, device_id: str, source: str = "band", now: float | None = None) -> dict:
        with self._lock:
            if self.state != "wait_device":
                raise SessionError("当前不在绑定手环阶段")
            if not device_id or not str(device_id).strip():
                raise SessionError("deviceId 不能为空")
            now = now if now is not None else time.time()
            self.device = {
                "deviceId": str(device_id).strip(),
                "source": source,
                "boundAt": round(now, 3),
                "connected": True,
            }
            self._log("device_bound", {"deviceId": self.device["deviceId"], "source": source})
            self._set_state("questionnaire", "手环已绑定")
            return self.view(now)

    def start_questionnaire(self, now: float | None = None) -> dict:
        with self._lock:
            if self.state != "questionnaire":
                raise SessionError("当前不在问卷阶段", 409)
            now = now if now is not None else time.time()
            if self.questionnaire_started_at is None:
                self.questionnaire_started_at = now
                self._log("questionnaire_started", {})
            self._seed_trial_pool()
            return {
                "sessionId": self.id,
                "startedAt": round(self.questionnaire_started_at, 3),
                "questions": QUESTIONNAIRE,
                "quickChoices": {
                    "purpose": [{"key": k, "label": v} for k,v in
                                WS.specification()["modeB"]["purposeLabels"].items()],
                    "feeling": [{"key": k, "label": v} for k,v in
                                WS.specification()["modeB"]["feelingLabels"].items()],
                },
                "trial": self.trial_view(),
            }

    def submit_questionnaire(
        self,
        answers: dict[str, str],
        mood_before: dict | None = None,
        now: float | None = None,
        age: int | None = None,
        history: dict | None = None,
        timezone_offset: int | None = None,
    ) -> dict:
        with self._lock:
            if self.state != "questionnaire":
                raise SessionError("当前不在问卷阶段", 409)
            clean = self._validate_answers(answers)
            now = now if now is not None else time.time()
            self.answers = clean
            self.scoring_age = age
            self.scoring_timezone_offset = timezone_offset
            if history is not None:
                self.historical_baseline = {k: float(v) for k, v in history.items()
                                            if k in ("hr", "rmssd", "br") and 0 < v < 1000}
            self.mood_before = _clean_mood(mood_before)
            # 紧绷程度：问卷 + 体验前自评，一提交就算，采集期即可展示
            self.tension = TX.tension_of(
                clean, self.mood_before, when=datetime.fromtimestamp(now)
            )
            self.tension_questionnaire = dict(self.tension)
            self.baseline_started_at = now
            self.baseline_frames = []
            if self.real_band:
                self.ppg_samples.clear()
                self.band_last_frame = None
                self.band_last_eval = None
                self.band_metrics = None
                self.band_respiration.reset()
            # 基线 180 秒引导词（工作梳理行 9）：采集一开始就要有人声引导
            self.baseline_guides = [_voice_view(item) for item in A.baseline_voice_queue(self.id, self.baseline_seconds)]
            self.baseline_guide = self.baseline_guides[0] if self.baseline_guides else None
            self._log(
                "questionnaire_submitted",
                {"answers": clean, "moodBefore": self.mood_before, "now": round(now, 3),
                 "baselineGuide": (self.baseline_guide or {}).get("id"),
                 "baselineGuides": [guide["id"] for guide in self.baseline_guides],
                 "tension": (self.tension or {}).get("score")},
            )
            self._set_state("baseline", "问卷已提交，开始采集基线")
            return self.view(now)

    def _validate_answers(self, answers: dict[str, str]) -> dict[str, str]:
        if not isinstance(answers, dict):
            raise SessionError("answers 必须是对象")
        if str(answers.get("mode", "A")).upper() == "B":
            if answers.get("purpose") not in WS.PURPOSE or answers.get("feeling") not in WS.FEELING:
                raise SessionError("模式 B 需要有效的 purpose 和 feeling")
            return {"mode": "B", "purpose": answers["purpose"], "feeling": answers["feeling"]}
        need = [f"q{i}" for i in range(1, 9)]
        out: dict[str, str] = {}
        for k in need:
            v = answers.get(k) or answers.get(k.upper())
            if not v:
                raise SessionError(f"缺少题目 {k}")
            out[k] = str(v).strip().upper()
        if out["q1"] not in W.SCENES:
            raise SessionError("q1 选项无效")
        for k in ("q2", "q3", "q4", "q5", "q6"):
            if out[k] not in W.OPTION_SCORE:
                raise SessionError(f"{k} 选项无效")
        if out["q7"] not in W.ENERGIES:
            raise SessionError("q7 选项无效")
        if out["q8"] not in W.TIMBRES:
            raise SessionError("q8 选项无效")
        return out

    # -------------------------------------------------------------- frames ----
    def add_frame(self, frame: dict, now: float | None = None) -> None:
        """接收外部生理帧（真实手环）。基线期入基线，播放期入播放。"""
        with self._lock:
            now = now if now is not None else time.time()
            if self.mini_paused_at or self.mini_mode == "questionnaire":
                return
            if frame.get("timestamp") is not None:
                stamp = float(frame["timestamp"])
                if not math.isfinite(stamp) or stamp > now + 5 or stamp < now - 300:
                    raise SessionError("timestamp 须为最近 300 秒内的 Unix 秒时间戳")
                if self.last_frame_timestamp is not None and stamp <= self.last_frame_timestamp:
                    raise SessionError("timestamp 必须递增")
                if self.state not in ("baseline", "playing"):
                    raise SessionError("当前阶段不接收生理帧", 409)
                self.last_frame_timestamp = stamp
                now = stamp
            f = {
                "hr": _num(frame.get("hr")),
                "rmssd": _num(frame.get("rmssd")),
                "br": _num(frame.get("br")),
                "spo2": _num(frame.get("spo2")),
                "motion": _num(frame.get("motion")),
                "stillnessPct": _num(frame.get("stillnessPct")),
                "src": frame.get("src") or "band",
            }
            if frame.get("recordingSource"):
                f["recordingSource"] = frame["recordingSource"]
            if frame.get("hrvValidPct") is not None:
                f["hrvValidPct"] = _num(frame.get("hrvValidPct"))
            if frame.get("quality") is not None:
                f["quality"] = _num(frame.get("quality"))
            if frame.get("rr"):
                f["rr"] = [float(x) for x in frame["rr"] if x]
            progress = 0.0
            if self.state == "baseline":
                elapsed = self._elapsed(self.baseline_started_at, now)
                f["t"] = round(elapsed, 1)
                progress = min(1.0, max(0.0, elapsed / max(self.baseline_seconds, 1.0)))
                self.baseline_frames.append(f)
                self._record_frame(f, "baseline", now)
                self._checkpoint()
            elif self.state == "playing":
                elapsed = self._elapsed(self.playback_started_at, now)
                f["t"] = round(elapsed, 1)
                progress = min(1.0, max(0.0, elapsed / max(self.playback_seconds, 1.0)))
                self.play_frames.append(f)
                self._record_frame(f, "playing", now)
                self._record_tension_trend(now)
                self._checkpoint()

    # ---------------------------------------------------------------- ppg ----
    def add_ppg(
        self,
        samples: list[float] | None = None,
        fs: float | None = None,
        spo2: float | None = None,
        line: str | None = None,
        now: float | None = None,
        recording_source: str = "ppg_http",
    ) -> dict:
        """喂入 PPG 原始采样（或设备一行 ADC,HR,HRV）→ 算心率/HRV → 落一帧。

        缓冲区只留最近 60 秒，够算 20–30 个心搏；算出的帧进 baseline / playing，
        与手环直推的帧走同一条路（所以报告与曲线不用区分来源）。
        """
        with self._lock:
            now = time.time() if now is None else now
            parsed = {}
            if line:
                from .ble import parse_record
                try:
                    row = parse_record(line)
                except ValueError as exc:
                    raise SessionError("Expected ADC,HR,HRV") from exc
                return self.add_band_samples([row], fs, "ms", now, recording_source="ppg_line")
            fs = float(fs or self.ppg_fs or P.DEFAULT_FS)
            if abs(fs - self.ppg_fs) > 1e-6:
                self.ppg_samples = []
                self.ppg_fs = fs
            if spo2 is not None:
                self.ppg_spo2 = float(spo2)
            if samples:
                values = [float(v) for v in samples if v is not None]
                self._record_raw(((v, None, None) for v in values), fs, None, recording_source, now)
                self.ppg_samples.extend(values)
                keep = int(fs * 60)
                if len(self.ppg_samples) > keep:
                    self.ppg_samples = self.ppg_samples[-keep:]

            need = int(P.MIN_SECONDS * fs)
            if len(self.ppg_samples) < need:
                self.vitals = {
                    "ok": False, "usable": False, "fs": fs,
                    "samples": len(self.ppg_samples), "need": need,
                    "note": f"缓存中（{len(self.ppg_samples)}/{need} 点，约 {P.MIN_SECONDS:.0f} 秒起算）",
                }
                self._record("vitals", [REC.vital_row(self.vitals, phase=self.state,
                                                         source=recording_source, now=now)])
                self._checkpoint()
                return self.vitals

            m = P.metrics(self.ppg_samples, fs=fs, spo2=self.ppg_spo2,
                          device_hr=parsed.get("deviceHr"))
            respiratory = RESP.estimate(self.ppg_samples, fs)
            m["respiration"] = respiratory
            m["br"] = respiratory["br"] if m.get("usable") and respiratory["usable"] else None
            m["at"] = round(now if now is not None else time.time(), 3)
            self.vitals = m
            self._record("vitals", [REC.vital_row(m, phase=self.state, source=recording_source, now=now)])
            if m.get("usable"):
                self.add_frame(P.frame_of(m) | {"quality": m.get("quality"), "br": m.get("br"),
                                                 "recordingSource": recording_source}, now=now)
            self._checkpoint()
            return self.vitals

    def band_waveform(self) -> dict:
        """Latest 8 seconds of actual ADC records, independent of analysis validity."""
        with self._lock:
            return {"fs": self.band_wave_fs, "samples": list(self.band_wave_samples),
                    "at": self.band_last_packet, "totalSamples": self.band_sample_count}

    def add_band_samples(self, rows, fs=None, hrv_unit="ms", now=None, *, recording_source="ble") -> dict:
        """Use device HRV for functional testing; retain ADC-derived PRV for comparison."""
        from statistics import median
        with self._lock:
            now = time.time() if now is None else now
            if not rows:
                return self.vitals or {}
            self._record_raw(rows, fs, hrv_unit, recording_source, now)
            if self.band_last_packet is not None and now - self.band_last_packet > 3:
                self.band_wave_samples.clear()
                self.ppg_samples.clear()  # never join separated waveform segments
                self.band_rate_points.clear()
                self.band_last_eval = None
                self.band_metrics = None
                self.band_respiration.reset()
            self.band_last_packet = now
            self.band_sample_count += len(rows)
            if fs != self.band_wave_fs:
                self.band_wave_samples.clear()
                self.band_wave_fs = fs
            self.band_wave_samples.extend(float(row[0]) for row in rows)
            self.band_wave_samples = self.band_wave_samples[-int((fs or 125) * 8):]
            if fs is not None and fs != self.ppg_fs:
                self.ppg_samples.clear()
                self.ppg_fs = fs
                self.band_rate_points.clear()
                self.band_last_eval = None
                self.band_metrics = None
                self.band_respiration.reset()
            self.ppg_samples.extend(row[0] for row in rows)
            self.ppg_samples = self.ppg_samples[-int((fs or 1000) * 60):]
            hrs = [row[1] for row in rows if row[1] is not None]
            hrvs = [row[2] for row in rows if row[2] is not None]
            hr = float(median(hrs)) if hrs else None
            hrv = float(median(hrvs)) if hrvs else None
            # Count incoming ADC records over wall time, not BLE notification count.
            self.band_rate_points.append((now, self.band_sample_count))
            self.band_rate_points = [p for p in self.band_rate_points if now - p[0] <= 15]
            oldest = self.band_rate_points[0]
            observed_fs = ((self.band_sample_count - oldest[1]) / (now - oldest[0])
                           if now - oldest[0] >= 10 else None)
            rate_ok = (fs is not None and (observed_fs is None or
                       abs(observed_fs - fs) <= .15 * fs))
            if not rate_ok:
                self.band_metrics = None
                self.band_respiration.reset()
                self.band_last_eval = None
                if fs is not None:
                    self.ppg_samples.clear()
            elif self.band_last_eval is None or now - self.band_last_eval >= .9:
                self.band_metrics = P.pulse_hrv(self.ppg_samples, fs)
                self.band_last_eval = now
            ppg = self.band_metrics or {"usable": False, "rmssd": None,
                   "note": ("请确认 PPG 采样率" if fs is None else
                            "ADC 接收速率与固件采样率偏差过大，重新缓存"),
                   "quality": None, "windowSeconds": 0.0}
            # Firmware sends 100 when not worn. Conservatively exclude this
            # ambiguous value; do not substitute ADC-derived HRV into the main metric.
            valid_hrvs = [v for v in hrvs if math.isfinite(v) and v > 0 and v != 100]
            device_value = (float(median(valid_hrvs)) if valid_hrvs and
                            len(valid_hrvs) * 2 > len(rows) else None)
            rmssd = (device_value * (1000 if hrv_unit == "s" else 1)
                     if device_value is not None and hrv_unit in ("ms", "s") else None)
            hrv_note = ("硬件 HRV（暂按 RMSSD 接口使用，仅功能测试，精度未验证）"
                        if rmssd is not None else
                        "硬件 HRV 无效或可能为未佩戴预设值 100" if hrv_unit != "unknown" else
                        "硬件 HRV 单位未知，暂不参与计算")
            device_hr = hr
            if hr is None and ppg.get("usable"):
                hr = ppg.get("hr")
            result = {"ok": hr is not None, "usable": hr is not None and rmssd is not None, "src": "band",
                      "adc": rows[-1][0], "hr": hr, "deviceHr": device_hr, "deviceHrv": hrv,
                      "hrvUnit": "ms", "hrvSource": "device_hrv", "deviceHrvUnit": hrv_unit,
                      "rmssd": rmssd, "hrvUsable": rmssd is not None,
                      "ppgHr": ppg.get("hr"), "sdnn": ppg.get("sdnn"), "pnn50": ppg.get("pnn50"),
                      "ppgHrv": ppg, "hrvNote": hrv_note,
                      "observedFs": round(observed_fs, 1) if observed_fs is not None else None,
                      "br": None, "spo2": None,
                      "motion": None, "fs": fs, "samples": len(self.ppg_samples),
                      "totalSamples": self.band_sample_count, "at": now,
                      "quality": ppg.get("quality")}
            respiratory = self.band_respiration.update(self.ppg_samples, fs, now, rate_ok=rate_ok)
            result["respiration"] = respiratory
            result["br"] = respiratory["br"]  # never use historical display values for scoring
            self.vitals = result
            self._record("vitals", [REC.vital_row(result, phase=self.state, source=recording_source, now=now)])
            if self.state in ("baseline", "playing") and hr is not None and (
                    self.state != "baseline" or rmssd is not None) and (
                    self.band_last_frame is None or now - self.band_last_frame >= 0.9):
                self.add_frame({"hr": hr, "rmssd": rmssd, "br": result["br"],
                                "src": "band", "recordingSource": recording_source}, now=now)
                self.band_last_frame = now
            if (self.state == "playing" and self.playback_started_at is not None and
                    self._elapsed(self.playback_started_at, now) >= self.playback_seconds):
                self.settle(now)
            self._checkpoint()
            return result

    def _sim_frame(self, t: float, total: float, seed: int) -> dict:
        """演示用生理帧：随进度逐步放松（心率降、RMSSD 升、体动降）。"""
        rng = random.Random(seed + int(t))
        p = min(1.0, max(0.0, t / max(total, 1.0)))
        ease = p * p * (3 - 2 * p)
        hr = PROFILE["hr"] - 10.0 * ease + rng.uniform(-1.6, 1.6)
        rmssd = PROFILE["rmssd"] + 24.0 * ease + rng.uniform(-2.0, 2.0)
        # 呼吸率与血氧为低权重辅助指标：模拟值保持在正常范围（BR 12–17 次/分、SpO2 96.5–99.5%）
        br = max(12.0, min(17.0, PROFILE["br"] - 2.6 * ease + rng.uniform(-0.35, 0.35)))
        motion = max(0.02, PROFILE["motion"] - 0.34 * ease + rng.uniform(-0.03, 0.03))
        spo2 = max(96.5, min(99.5, PROFILE["spo2"] + 0.5 * ease + rng.uniform(-0.25, 0.25)))
        # 4 个 RR 片段，中心值按心率换算，波动按 RMSSD 近似
        base_rr = 60000.0 / max(hr, 30.0)
        rr = [round(base_rr + rng.gauss(0, rmssd * 0.35), 1) for _ in range(4)]
        return {
            "t": round(t, 1),
            "hr": round(hr, 1),
            "rmssd": round(rmssd, 1),
            "br": round(br, 1),
            "spo2": round(spo2, 1),
            "motion": round(motion, 3),
            "rr": rr,
            "src": "sim",
        }

    def _simulate_until(self, now: float) -> None:
        """没有真实帧时按时间补齐模拟帧（只补到当前时刻）。

        一旦这段时间已有真实帧（`src` 为 ppg / band），就不再补模拟帧——否则
        真实数据会和编出来的曲线混在一起，报告与紧绷度都被稀释。
        """
        if self.real_band or self.mini_mode == "questionnaire":
            return
        if self.state == "baseline" and self.baseline_started_at is not None:
            if _has_real_frames(self.baseline_frames):
                return
            elapsed = self._elapsed(self.baseline_started_at, now)
            target = min(int(elapsed), int(self.baseline_seconds))
            start = len(self.baseline_frames)
            if elapsed >= 1.0 and start <= target:
                seed = hash(self.id) & 0xFFFF
                for s in range(start, target + 1):
                    f = self._sim_frame(s, self.baseline_seconds, seed)
                    if self.mini_mode: 
                        f.pop('motion', None); f.pop('spo2', None)
                    f["t"] = float(s)
                    self.baseline_frames.append(f)
                self._record("frames", ({**f, "phase": "baseline", "at": self.baseline_started_at + f["t"],
                                          "recordingSource": "sim"} for f in self.baseline_frames[start:]))
        elif self.state == "playing" and self.playback_started_at is not None:
            if _has_real_frames(self.play_frames):
                return
            elapsed = min(self._elapsed(self.playback_started_at, now), self.playback_seconds)
            target = int(elapsed)
            start = len(self.play_frames)
            if elapsed >= 1.0 and start <= target:
                seed = hash(self.id) & 0xFFFF
                for s in range(start, target + 1):
                    f = self._sim_frame(s, self.playback_seconds, seed)
                    if self.mini_mode: 
                        f.pop('motion', None); f.pop('spo2', None)
                    f["t"] = float(s)
                    self.play_frames.append(f)
                self._record("frames", ({**f, "phase": "playing", "at": self.playback_started_at + f["t"],
                                          "recordingSource": "sim"} for f in self.play_frames[start:]))
                self._sim_cursor = float(target)

    # ------------------------------------------------------------ progress ----
    def settle(self, now: float | None = None) -> None:
        """按真实时间推进状态（懒结算，无后台线程）。"""
        with self._lock:
            now = now if now is not None else time.time()
            if self.mini_paused_at is not None:
                return
            self._simulate_until(now)
            if self.state == "baseline" and self.baseline_started_at is not None:
                if self._elapsed(self.baseline_started_at, now) >= self.baseline_seconds:
                    if self.real_band and (len(self.baseline_frames) < max(10, int(self.baseline_seconds * .75))
                            or self.band_last_frame is None or now - self.band_last_frame > 3):
                        return
                    self._finish_baseline(now)
            elif self.state == "playing" and self.playback_started_at is not None:
                self._record_tension_trend(now)
                if self.mini_mode is None:
                    self._adapt(now)
                if self.state != "playing":
                    return
                if self._elapsed(self.playback_started_at, now) >= self.playback_seconds:
                    self._finish_playback(now)
            elif self.state == "transition" and self.transition is not None:
                if self.playback_started_at is not None:
                    self._record_tension_trend(now)
                if now - float(self.transition.get("startedAt") or 0) >= float(self.transition.get("seconds") or 0):
                    self._finish_transition(now)

    def _adapt(self, now: float) -> None:
        """仅用真实设备数据控制分档；缺档时保留推荐信息并要求暂停。"""
        elapsed = self._elapsed(self.playback_started_at, now)
        real = [f for f in self.play_frames if f.get("src") in ("band", "ppg")]
        if not real:
            return
        last = real[-1]
        # 数据过期时不使用旧值继续触发切换。
        if elapsed - last.get("t", 0) > self.settings.frame_timeout_seconds:
            self.adaptive["quality"] = "stale"
            self._unsafe_since.clear()
            return
        flags = {
            "hr": (last.get("hr") is not None and (last["hr"] > 120 or last["hr"] < 45), 60),
            "br": (last.get("br") is not None and (last["br"] > 28 or last["br"] < 8), 60),
            "spo2": (last.get("spo2") is not None and last["spo2"] < 90, 30),
        }
        for key, (bad, seconds) in flags.items():
            if not bad:
                self._unsafe_since.pop(key, None)
                continue
            since = self._unsafe_since.setdefault(key, elapsed)
            if elapsed - since >= seconds:
                self.adaptive.update(safetyFlag="SAFE_ABORT", reason=key)
                self._log("safety_abort", {"metric": key})
                self._finish_playback(now)
                return
        if last.get("spo2") is not None and last["spo2"] < 94:
            self.adaptive["safetyFlag"] = "CHECK_FIT"
        else:
            self.adaptive["safetyFlag"] = "OK"
        result = AD.decide(real, self.baseline_frames, self.adaptive, elapsed,
                           sleep=(self.wuyin or {}).get("scene") == "sleep")
        self.adaptive = result
        state = result.get("detectedState")
        if not state or result.get("quality") != "device" or not self.recommendation:
            return
        action = dict(AD.ACTION[state])
        if state == "S3" and elapsed < self.playback_seconds - 180:
            return
        if result.get("appliedState") == state:
            return
        tone = (self.recommendation.get("audio") or {}).get("tone")
        tier = action["trackTier"]
        matches = [i for i in A.list_audio("bowl", True)
                   if i.get("tone") == tone and i.get("trackTier") == tier
                   and A.audio_path(i).is_file()]
        item = sorted(matches, key=lambda i: str(i["id"]))[0] if matches else None
        if item:
            audio = B.resolve(tone, library_item=item, gain_db=action["volumeDb"])
        else:
            # 模拟音不冒充已制作的分档音源。
            result["audioAction"] = {**action, "available": False, "trackId": None}
            return
        audio.update(trackTier=tier, crossfadeSec=action["crossfadeSec"])
        self.recommendation["audio"] = audio
        self.recommendation["bowl"] = item
        result.update(appliedState=state, audioAction={**action, "available": True,
                      "trackId": audio["trackId"], "url": audio["url"]})
        self._log("adaptive_track", {"state": state, "trackId": audio["trackId"]})

    def _finish_baseline(self, now: float) -> None:
        if not self.baseline_frames:
            self._simulate_until(self.baseline_started_at + self.baseline_seconds)
        when = self._parse_when()

        # 生理链路：基线帧 → 个人基线 → 生理紧绷度 + 生理五行权重（生效时参与五音计分）
        self.phy_baseline = PHY.baseline_from_frames(self.baseline_frames)
        cur_window = self.baseline_frames[-PHY.REFERENCE_FRAMES:]
        self.wuyin = WS.recommendation(self.answers or {}, self._scoring_when(), self.baseline_frames,
                                        self.scoring_age, self.historical_baseline)
        detail = self.wuyin["scoringDetail"]
        try:
            baseline_store.save(self.baseline_user_id, detail)
        except OSError:
            self._log("baseline_store_error", {})
        self.physio_weighting = {
            "applied": bool(detail["bins"]), "source": detail["source"],
            "weights": detail["effectiveWeights"], "bins": detail["bins"],
            "values": detail["values"], "note": "百分制分档线性加权",
        }
        self.wuyin["afterScores"] = self.wuyin["scores"]  # 体验前画像（体验后由报告再估）

        phy_t = PHY.tension_from_frames(cur_window, self.phy_baseline)
        self.tension_fused = PHY.fuse(self.tension_questionnaire or self.tension, phy_t)
        self.tension = self.tension_fused

        # 紧绷度 → 播放参数修正（起手音量 / 进场留白）。
        # 主推音已由「问卷基础分 × 生理权重 + 六气/时段」定出，这里不再用紧绷度换音，
        # 避免同一份生理数据被算两遍、两处结论互相打架。
        decision = W.tension_route(
            self.wuyin["dominant"], self.wuyin["energy"], (self.tension or {}).get("score")
        )
        decision["primaryTone"] = self.wuyin["primary"]["tone"]
        decision["backupTone"] = self.wuyin["backup"]["tone"]
        decision["changed"] = False
        decision["rule"] = "百分制综合分排序"
        decision["base"] = {"primaryTone": decision["primaryTone"],
                            "backupTone": decision["backupTone"], "rule": decision["rule"]}
        decision["reason"] = "紧绷度仅调整播放参数，选音按综合分排序"
        decision["toneSource"] = "subjective+watch+season+time" if self.wuyin.get("physioApplied") else "subjective+season+time"
        ref = AD.summary(self.baseline_frames)
        low_stim = ((ref["br"] is not None and ref["br"] >= 18
                     and ref["still"] is not None and ref["still"] < 65)
                    or (self.wuyin["dominant"] == "fire"
                        and ref["hr"] is not None and ref["hr"] >= 90))
        decision["initialTier"] = "low_stim" if low_stim else "main"
        self.wuyin["toneDecision"] = decision
        self.wuyin["toneByTension"] = decision["primaryTone"]
        self.wuyin["toneChangedByTension"] = decision["changed"]

        pick = A.pick_bowl(
            decision["primaryTone"],
            self.wuyin["scene"],
            self.wuyin["timbre"] if self.wuyin["scoringDetail"]["mode"] == "A" else None,
            backup_tone=decision["backupTone"],
            size=int(self.settings.bowl_pool_size),
        )
        self.bowl_pool = pick.get("pool") or []
        self.bowl_index = 0
        bg = A.pick_background(self.wuyin["scene"])
        voice = A.pick_voice("arrive", seed=self.id)
        voices = {st: _voice_view(A.pick_voice(st, seed=self.id)) for st in A.VOICE_STAGES}
        voices.pop("baseline", None)  # 基线引导词已在采集期用掉
        # 查表组合优先使用登记的资产 ID。缺失资产显式标记，不冒充命中。
        scene = self.wuyin["scene"]
        answers = self.answers or {}
        mode_b = self.wuyin["scoringDetail"]["mode"] == "B"
        state = ({"excited":"A", "tense":"A", "tired":"C", "low":"C",
                  "confused":"C", "calm":"B"}.get(answers.get("feeling"), "B")
                 if mode_b else answers.get("q7", "B"))
        timbre = "nature_mix" if mode_b else self.wuyin["timbre"]
        combination = TT.lookup(self.wuyin["dominant"], decision["primaryTone"],
                                state, scene, timbre)
        if combination:
            def find_asset(asset_id, role):
                return next((item for item in A.list_audio(role, True)
                             if item["id"] == asset_id and A.audio_path(item).is_file()), None)
            exact_bowl = find_asset(combination["A"], "bowl")
            if exact_bowl:
                pick = {"primary": exact_bowl, "backup": None,
                        "matchLevel": "matrix", "candidates": 1}
            else:
                pick["matchLevel"] = "matrix_asset_missing"
            bg = find_asset(combination["B"], "bg")
            voice = find_asset(combination["C"], "voice")
            # 恢复场景不等于用户明确选择唤醒。
            closing, closing_enabled = TT.closing_for(combination, scene, when.hour,
                                                       wake=False)
            voices["arrive"] = _voice_view(voice)
            closing_item = find_asset(f"{closing}_voice_dry", "voice") or find_asset(closing, "voice")
            voices["closing"] = _voice_view(closing_item) if closing_enabled else None
        else:
            closing, closing_enabled = None, False
        profile = decision.get("profile") or {}
        # 音频统一走 bowl_audio：库里有真实录音就用，没有就用模拟钵音（接口不变）
        audio = B.resolve(
            decision["primaryTone"],
            gain_db=profile.get("gainDb", 0.0),
            lead_in=profile.get("leadInSeconds", 0),
            library_item=pick["primary"],
        )
        tier_items = [i for i in A.list_audio("bowl", True)
                      if i.get("tone") == decision["primaryTone"]
                      and i.get("trackTier") == decision["initialTier"]
                      and A.audio_path(i).is_file()]
        if tier_items and not combination:
            item = sorted(tier_items, key=lambda i: str(i["id"]))[0]
            audio = B.resolve(decision["primaryTone"], library_item=item,
                              gain_db=-2.0 if low_stim else 0.0)
            audio.update(trackTier=decision["initialTier"], crossfadeSec=5)
            pick["primary"] = item
        self.recommendation = {
            "threeTrack": ({**combination, "closingAsset": closing,
                            "closingVoiceEnabled": closing_enabled,
                            "assetsReady": bool(exact_bowl and bg and voice)}
                           if combination else None),
            "matchLevel": pick["matchLevel"],
            "candidates": pick["candidates"],
            "bowl": pick["primary"],
            "backup": pick["backup"],
            "background": bg,
            "voice": _voice_view(voice),
            "voices": voices,
            "audioPending": pick["primary"] is None,
            "audio": audio,
            "toneDecision": decision,
            "playProfile": decision["profile"],
        }
        self._log(
            "baseline_completed",
            {
                "wuyin": {
                    "dominant": self.wuyin["dominant"],
                    "primaryTone": self.wuyin["primaryTone"],
                    "toneUsed": decision["primaryTone"],
                    "energy": self.wuyin["energy"],
                    "dominantWithoutPhysio": self.wuyin.get("dominantWithoutPhysio"),
                    "physioApplied": self.wuyin.get("physioApplied"),
                },
                "physioWeights": {
                    "applied": (self.physio_weighting or {}).get("applied"),
                    "weights": (self.physio_weighting or {}).get("weights"),
                    "signals": (self.physio_weighting or {}).get("signals"),
                    "source": (self.physio_weighting or {}).get("source"),
                },
                "tension": {
                    "score": (self.tension or {}).get("score"),
                    "source": (self.tension or {}).get("source"),
                    "physiology": (self.tension or {}).get("physiologyScore"),
                },
                "phyBaseline": {
                    "ok": self.phy_baseline.get("ok"),
                    "hrMedian": self.phy_baseline.get("hrMedian"),
                    "rmssdMedian": self.phy_baseline.get("rmssdMedian"),
                    "frames": self.phy_baseline.get("hrFrames"),
                    "source": self.phy_baseline.get("source"),
                },
                "toneChangedByTension": decision["changed"],
                "matchLevel": pick["matchLevel"],
                "audioPending": pick["primary"] is None,
                "now": round(now, 3),
            },
        )
        self._set_state("recommend", "基线采集完成，生成五音推荐")

    def start_playback(self, now: float | None = None) -> dict:
        with self._lock:
            now = now if now is not None else time.time()
            if self.state == "recommend":
                if self.recommendation is None:
                    raise SessionError("尚未生成推荐", 409)
                self.playback_started_at = now
                self.play_frames = []
                self.tension_trend = []
                self._record_tension_trend(now)
                if self.real_band:
                    self.ppg_samples.clear()
                    self.band_last_frame = None
                    self.band_last_eval = None
                    self.band_metrics = None
                    self.band_respiration.reset()
                self._sim_cursor = 0.0
                self._log("playback_started", {"now": round(now, 3)})
                self._set_state("playing", "开始单音轨播放" if self.mini_mode else "开始 40 分钟三音轨播放")
            elif self.state != "playing":
                raise SessionError("当前不能开始播放", 409)
            return self.view(now)

    def _tension_for_window(self, frames: list[dict], *, include_no_change=False) -> dict | None:
        """Use the existing physiology + questionnaire fusion unchanged."""
        p = PHY.tension_from_frames(frames, self.phy_baseline)
        if not p.get("ok"):
            # The existing algorithm abstains when deviation is insignificant.
            # With enough valid readings, identify the questionnaire fallback
            # explicitly rather than inventing a physiological score.
            if (include_no_change and p.get("isReal") and p.get("hrZ") is not None
                    and p.get("hrvZ") is not None and self.tension_questionnaire):
                return {**PHY.fuse(self.tension_questionnaire, p), "source": "questionnaire_no_change"}
            return None
        return PHY.fuse(self.tension_questionnaire or {}, p) or None

    def _record_tension_trend(self, now: float) -> None:
        """Fixed 5-second playback checkpoints; reconstruct missed ticks from
        timestamped frames, never using later samples or invented values."""
        if self.playback_started_at is None:
            return
        elapsed = min(self._elapsed(self.playback_started_at, now), self.playback_seconds)
        step = 5
        end = int(elapsed // step) * step
        tick = int(self.tension_trend[-1]["t"]) + step if self.tension_trend else 0
        previous_count = len(self.tension_trend)
        while tick <= end:
            if tick == 0:
                result = self.tension if self.tension else None
                status = "baseline" if result and result.get("score") is not None else "missing"
            else:
                recent = [f for f in self.play_frames if tick - 60 <= float(f.get("t", 0)) <= tick
                          and PHY.is_real_source(f.get("src"))]
                valid = [f for f in recent if f.get("hr") is not None and f.get("rmssd") is not None]
                fresh = bool(valid and tick-float(valid[-1].get("t", 0)) <= self.settings.frame_timeout_seconds)
                result = self._tension_for_window(recent, include_no_change=True) if fresh else None
                status = "valid" if result and result.get("score") is not None else "missing"
            score = result.get("score") if result else None
            self.tension_trend.append({"t": tick, "at": round(self.playback_started_at + tick, 3),
                "score": score, "source": result.get("source") if result and score is not None else None,
                "status": status, "level": result.get("levelZh") if result and score is not None else None,
                "physiologyScore": result.get("physiologyScore") if result and score is not None else None})
            tick += step
        if len(self.tension_trend) > previous_count:
            self._record("tension", self.tension_trend[previous_count:])

    def _finish_playback(self, now: float) -> None:
        self._record_tension_trend(now)
        self._build_report(now)
        self._log("playback_finished", {"now": round(now, 3)})
        self._set_state("report", "播放结束，生成报告")
        # Finish-time persistence must not depend on optional user feedback.
        from .manager import manager
        try:
            manager.save(self)
        except OSError:
            self._log("session_save_error", {})


    def _build_report(self, now: float) -> None:
        stats = M.compute_report_stats(
            self.baseline_frames,
            self.play_frames,
            self.mood_before,
            self.mood_after,
            strict_measured=self.real_band,
        )
        if self.wuyin is None:
            self.wuyin = WS.recommendation(self.answers or {}, self._scoring_when(), self.baseline_frames,
                                           self.scoring_age, self.historical_baseline)
        if self.report_id is None:
            self.report_id = _make_report_id(datetime.fromtimestamp(self.created_at))
        before = self.tension or TX.tension_of(
            self.answers or {}, self.mood_before, when=self._parse_when()
        )
        after = TX.tension_of(self.answers or {}, self.mood_after, when=self._parse_when()) if self.mood_after else None
        # 体验后同样按"问卷 + 生理"融合：用最后 2 分钟的帧相对个人基线
        if after is not None and self.phy_baseline and self.play_frames:
            p_after = PHY.tension_from_frames(self.play_frames[-60:], self.phy_baseline)
            after = PHY.fuse(after, p_after)
        self.report = R.build_report(
            user_name=self.user_name,
            start_time=datetime.fromtimestamp(self.created_at),
            duration_min=int(round((self.mini_finished_elapsed if self.mini_finished_elapsed is not None else self.playback_seconds) / 60)),
            session_count=self.session_count,
            report_id=self.report_id,
            wuyin=self.wuyin,
            stats=stats,
            mood_before=self.mood_before,
            mood_after=self.mood_after,
            tension_before=before,
            tension_after=after,
            bowl_audio=(self.recommendation or {}).get("audio"),
        )
        self.report["tensionTrend"] = list(self.tension_trend)
        self.report["tensionTrendIntervalSeconds"] = 5
        if self.real_band:
            self.report["measuredOnly"] = True

    def submit_mood_after(self, mood: dict, now: float | None = None) -> dict:
        """体验后主观自评（区 2D）。播放中或结束后均可提交。"""
        with self._lock:
            if self.state not in ("playing", "report"):
                raise SessionError("当前阶段不能提交体验后自评", 409)
            self.mood_after = _clean_mood(mood)
            if self.state == "report":
                # 已生成报告则重算
                self._build_report(now or time.time())
            self._checkpoint(force=True)
            return self.view(now)

    def submit_feedback(self, level: str, now: float | None = None) -> dict:
        """听后 1 秒微反馈（《问卷说明》5.2）。

        按规范只回写五个字段：track_id / primary_element / energy_state / six_qi / feedback_level。
        """
        with self._lock:
            key = str(level or "").strip().lower()
            if key not in FEEDBACK_LEVELS:
                raise SessionError(f"feedback_level 必须是 {'/'.join(FEEDBACK_LEVELS)} 之一")
            wuyin = self.wuyin or {}
            recommendation = self.recommendation or {}
            audio = recommendation.get("audio") or {}
            self.feedback = {
                "track_id": audio.get("trackId") or (recommendation.get("bowl") or {}).get("id"),
                "primary_element": wuyin.get("dominant"),
                "energy_state": wuyin.get("energy"),
                "six_qi": (wuyin.get("sixQi") or {}).get("name"),
                "feedback_level": key,
            }
            self._log("feedback_submitted", dict(self.feedback))
            return self.view(now)

    def live_tension(self, now: float | None = None) -> dict | None:
        """播放中的实时紧绷度：最近 60 秒帧相对个人基线，再与问卷分融合。"""
        if not self.phy_baseline or not self.phy_baseline.get("ok"):
            return None
        if self.real_band and self.state == "playing" and (
                self.band_last_frame is None or (now if now is not None else time.time()) - self.band_last_frame > 3):
            return None
        frames = self.play_frames if self.state in ("playing", "report") else self.baseline_frames
        if not frames:
            return None
        last = frames[-1].get("t") or 0.0
        recent = [f for f in frames if (f.get("t") or 0.0) >= last - 60]
        return self._tension_for_window(recent)

    def view(self, now: float | None = None) -> dict:
        now = now if now is not None else time.time()
        self.settle(now)
        if self.state in ("baseline", "playing", "transition"):
            self._checkpoint()
        b_elapsed = self._elapsed(self.baseline_started_at, now) if self.baseline_started_at else 0.0
        p_elapsed = self._elapsed(self.playback_started_at, now) if self.playback_started_at else 0.0
        p_elapsed = min(p_elapsed, self.playback_seconds)

        stage = None
        if self.state in ("playing", "report"):
            stage = self._stage_at(p_elapsed)

        return {
            "id": self.id,
            "recording": {"error": self.recording_error, "checkpointIntervalSeconds": 10},
            "userName": self.user_name,
            "demo": self.demo,
            "state": self.state,
            "createdAt": round(self.created_at, 3),
            "device": self.device,
            "baseline": {
                "seconds": self.baseline_seconds,
                "elapsed": round(min(b_elapsed, self.baseline_seconds), 1),
                "remaining": round(max(0.0, self.baseline_seconds - b_elapsed), 1),
                "progress": round(min(1.0, b_elapsed / self.baseline_seconds) if self.baseline_seconds else 0, 3),
                "frames": len(self.baseline_frames),
            },
            "playback": {
                "seconds": self.playback_seconds,
                "elapsed": round(p_elapsed, 1),
                "remaining": round(max(0.0, self.playback_seconds - p_elapsed), 1),
                "progress": round(p_elapsed / self.playback_seconds, 3) if self.playback_seconds else 0,
                "stage": stage,
                "stages": STAGES,
            },
            "wuyin": self.wuyin,
            "recommendation": self._public_recommendation(),
            "transition": self.transition,
            "trialTrack": self._trial_track(),
            "baselineGuide": self.baseline_guide,
            "baselineGuides": self.baseline_guides,
            "baselineGuideGapSeconds": 10,
            "tension": self.tension,
            "tensionQuestionnaire": self.tension_questionnaire,
            "tensionLive": self.live_tension(now),
            "tensionTrend": list(self.tension_trend),
            "tensionTrendIntervalSeconds": 5,
            "adaptive": self.adaptive,
            "vitals": self.vitals,
            "phyBaseline": self.phy_baseline,
            "report": self.report,
            "moodBefore": self.mood_before,
            "moodAfter": self.mood_after,
            "feedback": self.feedback,
            "audioPending": bool(self.state in ("recommend",) and self.recommendation and self.recommendation.get("audioPending")),
        }

    def _public_recommendation(self) -> dict | None:
        """下发前端的推荐视图：不含备选清单/备选曲目，只有当前可播曲目。"""
        if not self.recommendation:
            return None
        return {k: v for k, v in self.recommendation.items() if k != "backup"}

    def _stage_at(self, t: float) -> dict:
        scale = self.playback_seconds / 2400.0
        for s in STAGES:
            if s["start"] * scale <= t < s["end"] * scale:
                return s
        return STAGES[-1] if t >= 2400 * scale else STAGES[0]

    # ------------------------------------------------------- 换曲 / 转场 ----
    def _seed_trial_pool(self) -> None:
        """试听池：与播放态同一套服务端选曲口径，前端只拿当前一首。"""
        items = sorted(A.list_audio("bowl", True), key=lambda i: str(i["id"]))
        if items:
            self.trial_pool = [
                {"id": i["id"], "url": f"/api/audio/{i['id']}/file",
                 "durationSeconds": i.get("durationSeconds"), "mock": False}
                for i in items[:max(2, int(self.settings.bowl_pool_size))]
            ]
        else:
            self.trial_pool = [
                {"id": f"mock-{tone}", "url": f"/api/bowl/audio/mock-{tone}",
                 "durationSeconds": B.DEFAULT_SECONDS, "mock": True}
                for tone in B.tones()
            ]
        if self.trial_index >= len(self.trial_pool):
            self.trial_index = 0

    def _trial_track(self) -> dict | None:
        if not self.trial_pool:
            self._seed_trial_pool()
        if not self.trial_pool:
            return None
        return dict(self.trial_pool[self.trial_index % len(self.trial_pool)])

    def trial_view(self) -> dict:
        """试听态视图：只给当前一首，不含试听清单。"""
        return {"track": self._trial_track(), "total": len(self.trial_pool)}

    def _current_tone(self) -> str:
        audio_tone = ((self.recommendation or {}).get("audio") or {}).get("tone")
        if audio_tone:
            return audio_tone
        item = self._current_library_item() or {}
        return item.get("tone") or ((self.wuyin or {}).get("primary") or {}).get("tone") or "gong"

    def _current_library_item(self) -> dict | None:
        if 0 <= self.bowl_index < len(self.bowl_pool):
            return self.bowl_pool[self.bowl_index]
        return (self.recommendation or {}).get("bowl")

    def _pick_next_audio(self) -> dict:
        """按匹配度取下一首：先轮备选池，轮完随机兜底；库空时轮到其它五音模拟音。"""
        pool = self.bowl_pool
        current_id = ((self.recommendation or {}).get("audio") or {}).get("trackId")
        if pool:
            for step in range(1, len(pool) + 1):
                i = (self.bowl_index + step) % len(pool)
                if pool[i]["id"] != current_id and pool[i]["id"] != (self._current_library_item() or {}).get("id"):
                    self.bowl_index = i
                    return B.resolve(pool[i].get("tone") or self._current_tone(), library_item=pool[i])
            # 备选轮完 → 随机兜底
            others = [i for i in A.list_audio("bowl", True) if i["id"] != current_id]
            if others:
                item = random.choice(others)
                for idx, p in enumerate(pool):
                    if p["id"] == item["id"]:
                        self.bowl_index = idx
                        break
                return B.resolve(item.get("tone") or self._current_tone(), library_item=item)
        tone = random.choice([t for t in B.tones() if f"mock-{t}" != current_id])
        return B.resolve(tone)

    def next_bowl(self, now: float | None = None) -> dict:
        """切换下一首：试听态轮试听池，播放态轮本场 3–4 首备选池。"""
        with self._lock:
            now = now if now is not None else time.time()
            if self.state == "questionnaire":
                self._seed_trial_pool()
                if len(self.trial_pool) < 2:
                    raise SessionError("试听素材不足，无法切换")
                self.trial_index = (self.trial_index + 1) % len(self.trial_pool)
                self._log("trial_switched", {"track": self.trial_pool[self.trial_index]["id"]})
                return self.view(now)
            if self.state not in ("recommend", "playing"):
                raise SessionError("当前阶段不能切换曲目")
            if not self.recommendation:
                raise SessionError("尚未生成推荐，无法切换")
            audio = self._pick_next_audio()
            self.recommendation["audio"] = audio
            self.recommendation["bowl"] = self._current_library_item()
            self._log("bowl_switched", {"track": audio.get("trackId"), "now": round(now, 3)})
            return self.view(now)

    def reselect_bowl(self, now: float | None = None) -> dict:
        """反馈「不太贴合」后的换曲：选好下一首 → 转场 → 切入新曲。"""
        with self._lock:
            if (self.feedback or {}).get("feedback_level") != "mismatch":
                raise SessionError("仅在反馈「不太贴合」时可转场换曲")
            if self.state not in ("recommend", "playing"):
                raise SessionError("当前阶段不能转场换曲")
            if not self.recommendation:
                raise SessionError("尚未生成推荐，无法换曲")
            now = now if now is not None else time.time()
            current = ((self.recommendation or {}).get("audio") or {}).get("trackId")
            target = self._pick_next_audio()
            seconds = float(self.settings.transition_seconds)
            self._pending_audio = target
            self.transition = {
                "from": current,
                "to": target.get("trackId"),
                "url": target.get("url"),
                "seconds": seconds,
                "startedAt": round(now, 3),
            }
            self._log("transition_started", dict(self.transition))
            self._set_state("transition", "反馈不太贴合，转场换曲")
            return self.view(now)

    def _finish_transition(self, now: float) -> None:
        if self._pending_audio is not None and self.recommendation is not None:
            self.recommendation["audio"] = self._pending_audio
            self.recommendation["bowl"] = self._current_library_item()
        self._pending_audio = None
        self.transition = None
        self._log("transition_completed", {"now": round(now, 3)})
        self._set_state("playing", "转场结束，切入新曲")

    def _scoring_when(self) -> datetime:
        if self.scoring_timezone_offset is None:
            return self._parse_when()
        tz = timezone(timedelta(minutes=self.scoring_timezone_offset))
        return datetime.fromtimestamp(self.created_at, tz)

    def _parse_when(self) -> datetime:
        return datetime.fromtimestamp(self.created_at)


def _has_real_frames(frames: list[dict]) -> bool:
    """这段帧里是否有真实设备数据（PPG / 手环）；只有模拟帧时继续补模拟帧。"""
    return any((f.get("src") not in (None, "", "sim")) for f in frames)


def _voice_view(item: dict | None) -> dict | None:
    """引导词条目 → 前端可直接播放的最小视图（带文稿与播放地址）。"""
    if item is None:
        return None
    return {
        "id": item["id"],
        "title": item.get("title"),
        "stage": item.get("stage"),
        "setNo": item.get("setNo"),
        "text": item.get("text"),
        "fileUrl": f"/api/audio/{item['id']}/file",
        "durationSeconds": item.get("durationSeconds"),
    }


def _num(v: Any) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _clean_mood(mood: dict | None) -> dict | None:
    if not mood:
        return None
    out: dict[str, float] = {}
    for k, v in mood.items():
        n = _num(v)
        if n is not None:
            out[str(k)] = max(1.0, min(10.0, n))
    return out or None


def _make_report_id(when: datetime) -> str:
    return f"WY{when.strftime('%Y%m%d%H%M')}-{uuid.uuid4().hex[:4].upper()}"


# 问卷定义（前端渲染用；与 wuyin 引擎的选项映射一致）
def _scale() -> list[dict]:
    return [
        {"key": "A", "label": "完全不符合"},
        {"key": "B", "label": "不太符合"},
        {"key": "C", "label": "一般"},
        {"key": "D", "label": "比较符合"},
        {"key": "E", "label": "非常符合"},
    ]

QUESTIONNAIRE: list[dict] = [
    {"id": "q1", "title": "此刻打开声音，您最想要哪一种陪伴？", "options": [
        {"key": "A", "label": "心情不错，随便听听今天的专属声音"},
        {"key": "B", "label": "给大脑留点白，静心放空一会儿"},
        {"key": "C", "label": "沉淀一下思绪，更专注地做手头的事"},
        {"key": "D", "label": "卸下忙碌的节奏，让身心慢慢舒缓"},
        {"key": "E", "label": "轻轻蓄个电，找回松弛轻盈的状态"},
        {"key": "F", "label": "告别白天喧嚣，安稳迎接好眠"},
    ]},
    {"id": "q2", "title": "平时做事利落、喜欢舒展开阔，久坐后爱伸个懒腰？", "options": _scale()},
    {"id": "q3", "title": "反应敏锐、热情明亮，容易被新鲜有趣的事点亮？", "options": _scale()},
    {"id": "q4", "title": "做事周全踏实，偏爱温暖安稳的节奏，饭后想小憩？", "options": _scale()},
    {"id": "q5", "title": "在意环境整洁与分寸感，容易被清透、有留白的事物触动？", "options": _scale()},
    {"id": "q6", "title": "享受独处与余地，偏爱深邃沉静、有包裹感的氛围？", "options": _scale()},
    {"id": "q7", "title": "如果用画面形容此刻的内在能量，更接近哪一种？", "options": [
        {"key": "A", "label": "正盛·偏外放：脑子转得快、能量挺足，想把节奏慢慢收稳"},
        {"key": "B", "label": "平缓·刚刚好：不紧不慢、挺自在，想顺着当下状态听"},
        {"key": "C", "label": "微蓄·偏内收：忙了一阵略感倦意，想被温和托住"},
    ]},
    {"id": "q8", "title": "您今天更想听见哪种颂钵声音质地？", "options": [
        {"key": "A", "label": "低沉浑厚：慢慢漾开的深层共振，适合放空与安眠"},
        {"key": "B", "label": "清脆空灵：透亮绵长的泛音，适合净心与轻盈提神"},
        {"key": "C", "label": "自然融音：颂钵搭配轻柔的雨声、溪流或微风声"},
    ]},
]





