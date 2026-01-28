from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

import ruptures as rpt


def _safe_float(x: Any, default: float = 0.0) -> float:
    try:
        return float(x)
    except Exception:
        return default


def _rolling_smooth(y: np.ndarray, window: int = 3) -> np.ndarray:
    """
    Simple smoothing to reduce noisy change-points.
    Uses rolling median then fill.
    """
    s = pd.Series(y)
    sm = s.rolling(window=window, min_periods=1).median()
    return sm.to_numpy(dtype=float)


def _segment_slope(x: np.ndarray, y: np.ndarray) -> float:
    """
    Returns slope from simple linear fit y ~ a*x + b.
    """
    if len(x) < 2:
        return 0.0
    a = np.polyfit(x, y, 1)[0]
    return float(a)


def _label_regime(slope: float, eps: float = 1e-6) -> str:
    if slope > eps:
        return "growth"
    if slope < -eps:
        return "decline"
    return "stable"


def detect_change_points(
    df: pd.DataFrame,
    roll_weeks: int = 4,
    model: str = "rbf",
    penalty: float = 8.0,
    min_size: int = 6,
) -> Dict[str, Any]:
    """
    Input df must have: week_start (YYYY-MM-DD), cases (int/float)
    Returns change points, regimes, and a few signal-emergence metrics.
    """

    if df.empty:
        return {
            "ok": False,
            "error": "empty series",
            "change_points": [],
            "regimes": [],
            "metrics": {},
        }

    d = df.copy()

    # Ensure types
    d["week_start"] = pd.to_datetime(d["week_start"], errors="coerce")
    d = d.dropna(subset=["week_start"]).sort_values("week_start").reset_index(drop=True)

    d["cases"] = pd.to_numeric(d["cases"], errors="coerce").fillna(0).clip(lower=0)

    # Trend baseline (same concept as Layer 1)
    d["trend"] = d["cases"].rolling(window=int(roll_weeks), min_periods=1).mean()

    # Use log transform for stability on big spikes
    y = np.log1p(d["cases"].to_numpy(dtype=float))
    y = _rolling_smooth(y, window=3)

    # Change-point detection
    # PELT finds optimal segmentation with penalty
    algo = rpt.Pelt(model=model, min_size=int(min_size)).fit(y)
    bkps = algo.predict(pen=float(penalty))  # breakpoints are end indices (1..n), last is n

    n = len(d)
    # Convert to unique valid breakpoints
    bkps = [int(b) for b in bkps if 1 <= int(b) <= n]
    bkps = sorted(list(dict.fromkeys(bkps)))
    if not bkps or bkps[-1] != n:
        bkps.append(n)

    # Build regimes between breakpoints
    regimes: List[Dict[str, Any]] = []
    prev = 0
    x_all = np.arange(n, dtype=float)

    for end in bkps:
        seg = d.iloc[prev:end].copy()
        if seg.empty:
            prev = end
            continue

        xs = x_all[prev:end]
        ys = np.log1p(seg["cases"].to_numpy(dtype=float))

        slope = _segment_slope(xs, ys)
        label = _label_regime(slope)

        regimes.append(
            {
                "start_week": seg["week_start"].iloc[0].date().isoformat(),
                "end_week": seg["week_start"].iloc[-1].date().isoformat(),
                "length_weeks": int(len(seg)),
                "slope_log": slope,
                "label": label,
                "sum_cases": int(seg["cases"].sum()),
                "mean_cases": _safe_float(seg["cases"].mean()),
            }
        )
        prev = end

    # Change points as calendar weeks (where a new regime starts)
    change_points: List[str] = []
    prev = 0
    for end in bkps[:-1]:
        # end is first index AFTER segment end, next segment starts at end
        if 0 <= end < n:
            change_points.append(d.loc[end, "week_start"].date().isoformat())
        prev = end

    # Signal-emergence metrics
    peak_idx = int(d["cases"].idxmax())
    peak_week = d.loc[peak_idx, "week_start"].date().isoformat()
    peak_cases = int(d.loc[peak_idx, "cases"])

    # First growth regime start week (signal emergence)
    first_growth_week: Optional[str] = None
    for r in regimes:
        if r["label"] == "growth":
            first_growth_week = r["start_week"]
            break

    # Lead time from first growth marker to peak (in weeks)
    lead_weeks: Optional[int] = None
    if first_growth_week:
        t0 = pd.to_datetime(first_growth_week)
        tp = pd.to_datetime(peak_week)
        lead_weeks = int(round((tp - t0).days / 7))

    return {
        "ok": True,
        "change_points": change_points,
        "regimes": regimes,
        "metrics": {
            "points": int(n),
            "roll_weeks": int(roll_weeks),
            "peak_week": peak_week,
            "peak_cases": peak_cases,
            "first_growth_week": first_growth_week,
            "lead_weeks_to_peak": lead_weeks,
            "model": model,
            "penalty": float(penalty),
            "min_size": int(min_size),
        },
    }
