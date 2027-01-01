"""Windowed activity and stillness estimation.

Binarization follows pyActigraphy recording.utils._binarized_data (> threshold,
missing values excluded). Raw acceleration to ENMO is a project adapter.
pyActigraphy is distributed under GPL-3.0. See docs/体动算法说明.md.
"""
from __future__ import annotations

import numpy as np


def _result(values: np.ndarray, threshold: float, unit: str) -> dict:
    valid = values[np.isfinite(values)]
    if len(valid) < 5 or len(valid) < 0.8 * len(values):
        return {"usable": False, "motion": None, "stillnessPct": None,
                "reason": "insufficient_valid_epochs", "validEpochs": len(valid)}
    active = valid > threshold
    fraction = float(np.mean(active))
    return {"usable": True, "motion": round(fraction, 4),
            "stillnessPct": round(100 * (1 - fraction), 2),
            "activeEpochs": int(active.sum()), "validEpochs": len(valid),
            "threshold": threshold, "unit": unit, "reason": "",
            "meanActivity": round(float(np.mean(valid)), 6)}


def from_counts(counts, threshold: float) -> dict:
    """One device activity count per equal-duration epoch."""
    v = np.asarray(counts, dtype=float)
    if v.ndim != 1 or not np.isfinite(threshold) or threshold < 0:
        raise ValueError("invalid counts or threshold")
    if np.any(v[np.isfinite(v)] < 0):
        raise ValueError("counts must be non-negative")
    return _result(v, threshold, "device-counts") | {"method": "pyactigraphy-binarization"}


def from_acceleration(samples, fs: float, threshold_g: float = 0.02,
                      epoch_seconds: float = 1.0) -> dict:
    """Convert calibrated XYZ in g to mean ENMO per epoch, then binarize."""
    a = np.asarray(samples, dtype=float)
    if (a.ndim != 2 or a.shape[1] != 3 or not np.isfinite(fs)
            or fs < 5 or fs > 2000 or not np.isfinite(epoch_seconds)
            or not 0.5 <= epoch_seconds <= 60):
        raise ValueError("expected Nx3 acceleration in g and valid sampling parameters")
    if not np.isfinite(threshold_g) or threshold_g < 0:
        raise ValueError("invalid threshold")
    n = int(round(fs * epoch_seconds))
    epochs = len(a) // n
    if not epochs:
        return _result(np.array([]), threshold_g, "g") | {"method": "enmo-binarization"}
    blocks = a[:epochs*n].reshape(epochs, n, 3)
    valid = np.all(np.isfinite(blocks), axis=(1, 2))
    enmo = np.full(epochs, np.nan)
    enmo[valid] = np.maximum(np.linalg.norm(blocks[valid], axis=2) - 1.0, 0).mean(axis=1)
    return _result(enmo, threshold_g, "g") | {
        "method": "enmo-binarization", "epochSeconds": n / fs}
