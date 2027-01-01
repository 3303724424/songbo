"""Temporal validation of RRest estimates; never relaxes the estimator's gates."""
from dataclasses import dataclass, field
from statistics import median
import math

from . import respiration_rrest as R

EVAL_SECONDS = 5.0
HISTORY_SECONDS = 10.0
AGREEMENT_BPM = 3.0
CONFIRMATIONS = 2
SMOOTH_COUNT = 3


@dataclass
class RespirationStability:
    last_eval: float | None = None
    confirmed_at: float | None = None
    confirmed: float | None = None
    recent: list[float] = field(default_factory=list)
    current: float | None = None
    diagnostic: dict = field(default_factory=dict)

    def reset(self):
        self.last_eval = self.confirmed_at = self.confirmed = self.current = None
        self.recent.clear()
        self.diagnostic = {}

    @staticmethod
    def _recent_signal_invalid(samples, fs):
        # A deterministic hard-failure check, not a loosened physiological gate.
        tail = samples[-max(1, int(2*fs)):]
        return (not all(math.isfinite(v) for v in tail) or max(tail)-min(tail) < 1e-10
                or sum(v == 0 for v in tail) > .9*len(tail))

    def update(self, samples, fs, now, rate_ok=True):
        """Only quality-approved, temporally confirmed estimates enter scoring."""
        if not rate_ok or fs is None:
            self.reset()
            self.diagnostic = {"method": R.METHOD, "reason": "invalid_sampling",
                               "channels": {}, "usedChannels": [], "windowSeconds": 0}
        elif len(samples) < math.ceil(R.MIN_SECONDS * fs):
            self.reset()
            self.diagnostic = {"method": R.METHOD, "reason": "insufficient_duration",
                               "channels": {}, "usedChannels": [],
                               "windowSeconds": round(len(samples)/fs, 1)}
        elif self._recent_signal_invalid(samples, fs):
            # A flat/disconnected ADC tail should invalidate the current score
            # immediately rather than waiting for the next 60 s window evaluation.
            self.current = None
            self.recent.clear()
            self.last_eval = now
            self.diagnostic = {"method": R.METHOD, "reason": "invalid_signal",
                               "channels": {}, "usedChannels": [], "windowSeconds": round(len(samples)/fs, 1)}
        elif self.last_eval is None or now - self.last_eval >= EVAL_SECONDS:
            self.last_eval = now
            raw = R.estimate(samples, fs)
            self.diagnostic = dict(raw)
            raw_br = raw.get("br")
            candidate = float(raw_br) if raw.get("usable") and raw_br is not None else None
            self.diagnostic["rawBr"] = candidate
            self.diagnostic["estimationUsable"] = bool(candidate is not None)
            if candidate is None or not math.isfinite(candidate):
                self.current = None
                self.recent.clear()
            else:
                # Initial confirmation and step changes require consecutive agreement;
                # do not average conflicting respiratory-rate candidates.
                if self.recent and (abs(candidate-self.recent[-1]) > AGREEMENT_BPM or
                                    abs(candidate-median(self.recent)) > AGREEMENT_BPM):
                    self.recent.clear()
                self.recent.append(candidate)
                self.recent = self.recent[-SMOOTH_COUNT:]
                if len(self.recent) >= CONFIRMATIONS:
                    self.current = round(float(median(self.recent)), 1)
                    self.confirmed = self.current
                    self.confirmed_at = now
                else:
                    self.current = None
                    self.diagnostic["reason"] = "awaiting_confirmation"

        age = None if self.confirmed_at is None else round(max(0., now-self.confirmed_at), 1)
        # A last-confirmed value is presentation-only after a failed evaluation.
        historical = self.current is None and age is not None and age <= HISTORY_SECONDS
        status = "live" if self.current is not None else "historical" if historical else "unavailable"
        display = self.current if self.current is not None else self.confirmed if historical else None
        return {**self.diagnostic, "br": self.current, "usable": self.current is not None,
                "displayBr": display, "displayStatus": status, "ageSeconds": age,
                "evaluatedAt": self.last_eval, "updateIntervalSeconds": EVAL_SECONDS}
