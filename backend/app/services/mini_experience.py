"""Present ccy sessions in the state and data format used by the mini program."""
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from ..core import weighted_score
from . import bowl_audio
from .session import Session, SessionError


class StartExperience(BaseModel):
    dataMode: Literal["real_device", "simulated_device"] = "simulated_device"
    questionnaire: dict[str, str]
    totalSeconds: float = Field(default=780, ge=240, le=3780, allow_inf_nan=False)


class PlaybackAction(BaseModel):
    action: Literal["accept", "pause", "resume", "stop"]
    withVoiceGuide: bool = False


def score_answers(answers: dict[str, str], now: float) -> dict:
    clean = Session.validate_answers(answers)
    if clean.get("mode") == "B":
        raise SessionError("小程序使用八题问卷", 422)
    return weighted_score.recommendation(clean, datetime.fromtimestamp(now), [])


def playing_audio(audio: dict) -> dict:
    return {
        "audioId": f"ccy-{audio['trackId']}",
        "title": audio["title"],
        "durationSeconds": audio["durationSeconds"],
    }


def questionnaire_plan(result: dict, audio: dict | None = None) -> dict:
    primary = result["primary"]
    title = f"{primary['toneZh']}《{primary['track']}》"
    audio = audio or bowl_audio.resolve(primary["tone"])
    slot = result["timeSlot"]
    six_qi = result["sixQi"]
    return {
        **playing_audio(audio),
        "title": title,
        "trackTitle": title,
        "trackId": Path(primary["file"]).stem,
        "schemaVersion": "4.1.0",
        "source": "ccy",
        "reason": result["reason"],
        "dominantElement": result["dominant"],
        "energyState": result["energy"],
        "sixQi": six_qi["name"],
        "sixQiElement": six_qi["element"],
        "timeElement": slot["element"],
        "baseScores": result["scoringDetail"]["subjectiveScores"],
        "scores": result["scores"],
        "physioApplied": result["physioApplied"],
    }


@dataclass
class MiniExperience:
    session: Session
    data_mode: str
    initial_plan: dict
    answers: dict[str, str]
    paused_at: float | None = None
    finished_at: float | None = None
    guiding: bool = False
    closed: bool = False

    @classmethod
    def create(cls, manager, request: StartExperience, now: float):
        result = score_answers(request.questionnaire, now)
        session = manager.create()
        session.settings = replace(session.settings, playback_seconds=request.totalSeconds - 180)
        real = request.dataMode == "real_device"
        session.bind_device("mini-ppg" if real else "mini-sim", "ppg_bridge" if real else "sim", now)
        return cls(session, request.dataMode, questionnaire_plan(result), request.questionnaire)

    def start(self, now: float) -> dict:
        with self.session._lock:
            if self.session.state == "questionnaire":
                self.session.submit_questionnaire(self.answers, now=now)
            return self.view(now)

    def ingest(self, frame: dict, now: float) -> None:
        session = self.session
        with session._lock:
            if self.closed or self.paused_at is not None or session.state not in ("baseline", "playing"):
                return
            if session.band_last_frame is not None and now - session.band_last_frame < 0.9:
                return
            session.add_frame(frame, now)
            session.band_last_frame = now

    def action(self, request: PlaybackAction, now: float) -> dict:
        with self.session._lock:
            session = self.session
            if self.closed or self.finished_at is not None:
                return self.view(now)
            if request.action == "accept":
                if session.state == "recommend" and request.withVoiceGuide:
                    self.guiding = True
                elif session.state in ("recommend", "playing"):
                    session.start_playback(now)
                    self.guiding = False
            elif request.action == "pause" and session.state in ("playing", "transition"):
                if self.paused_at is None:
                    self.paused_at = now
            elif request.action == "resume":
                if self.guiding:
                    session.start_playback(now)
                    self.guiding = False
                if self.paused_at is not None:
                    paused_for = now - self.paused_at
                    session.playback_started_at += paused_for
                    if session.transition:
                        session.transition["startedAt"] += paused_for
                    self.paused_at = None
            elif request.action == "stop":
                self.finish(now)
            return self.view(now)

    def finish(self, now: float) -> None:
        with self.session._lock:
            if self.finished_at is None:
                stop_at = self.paused_at if self.paused_at is not None else now
                if self.session.baseline_started_at is not None:
                    self.session.finish_playback(stop_at)
                else:
                    self.closed = True
                self.finished_at = stop_at

    def view(self, now: float) -> dict:
        session = self.session
        with session._lock:
            current = next((stamp for stamp in (self.finished_at, self.paused_at) if stamp is not None), now)
            session.settle(current)
            if session.state == "report" and self.finished_at is None:
                self.finished_at = current
            baseline = min(session.baseline_seconds, session._elapsed(session.baseline_started_at, current))
            playback = min(session.playback_seconds, session._elapsed(session.playback_started_at, current))
            state = {
                "wait_device": "idle", "questionnaire": "idle", "baseline": "baseline_collecting",
                "recommend": "relaxation_suggested", "playing": "intervention_running",
                "transition": "intervention_running", "report": "post_session",
            }[session.state]
            if self.closed:
                state = "ended"
            elif self.paused_at is not None and self.finished_at is None:
                state = "intervention_paused"
            elif self.guiding and session.state == "recommend":
                state = "intervention_guiding"
            audio = (session.recommendation or {}).get("audio")
            heart = {frame["t"]: frame["hr"] for frame in session.baseline_frames if frame.get("hr") is not None}
            heart.update({round(session.baseline_seconds + frame["t"], 1): frame["hr"]
                          for frame in session.play_frames if frame.get("hr") is not None})
            timeline = [{"at": at, "bpm": heart[at]} for at in sorted(heart)]
            tension = [{"at": session.baseline_seconds + row["t"], "tension": row["score"] / 10}
                       for row in session.tension_trend if row.get("score") is not None]
            if not tension and session.tension and session.tension.get("score") is not None:
                tension = [{"at": 0, "tension": session.tension["score"] / 10}]
            return {
                "id": session.id,
                "engine": "ccy",
                "state": state,
                "dataMode": self.data_mode,
                "clock": round(baseline + playback, 1),
                "baselineProgress": baseline / session.baseline_seconds,
                "totalSeconds": session.baseline_seconds + session.playback_seconds,
                "interventionSeconds": session.playback_seconds,
                "interventionElapsed": round(playback, 1),
                "recommendations": [playing_audio(audio)] if audio else [],
                "fiveTonePlan": questionnaire_plan(session.wuyin, audio) if session.wuyin else self.initial_plan,
                "heartRateTimeline": timeline,
                "liveHeartRateTimeline": timeline[-120:],
                "tensionTimeline": tension,
                "safetyFlag": session.adaptive.get("safetyFlag"),
            }
