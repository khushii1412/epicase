from __future__ import annotations

import os
from typing import Dict, Any, List, Optional, Tuple

import numpy as np
import pandas as pd
from flask import Flask, jsonify, request
from flask_cors import CORS

# =============================================================================
# App setup
# =============================================================================
app = Flask(__name__)
CORS(app)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "data", "standardized"))

DATASETS = {
    "covid": os.path.join(DATA_DIR, "covid_weekly.csv"),
}

# =============================================================================
# Data loading + normalization
# =============================================================================
def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    rename_map = {
        "Disease": "disease",
        "disease": "disease",
        "State": "state",
        "STATE": "state",
        "state": "state",
        "District": "district",
        "DISTRICT": "district",
        "district": "district",
        "WeekStart": "week_start",
        "week_start": "week_start",
        "week": "week_start",
        "date": "week_start",
        "Cases": "cases",
        "cases": "cases",
    }

    df = df.rename(columns={c: rename_map.get(c, c) for c in df.columns})

    # Ensure required columns exist
    for col in ["disease", "state", "district", "week_start", "cases"]:
        if col not in df.columns:
            if col == "district":
                df[col] = ""
            else:
                raise ValueError(f"Missing required column: {col}")

    # Coerce types
    df["disease"] = df["disease"].astype(str)
    df["state"] = df["state"].astype(str)
    df["district"] = df["district"].fillna("").astype(str)

    df["week_start"] = pd.to_datetime(df["week_start"], errors="coerce")
    df = df.dropna(subset=["week_start"])

    df["cases"] = pd.to_numeric(df["cases"], errors="coerce").fillna(0).astype(int)

    # Sort
    df = df.sort_values(["disease", "state", "district", "week_start"]).reset_index(drop=True)
    return df


def load_dataset(disease_key: str) -> pd.DataFrame:
    if disease_key not in DATASETS:
        raise ValueError(f"Unknown disease_key: {disease_key}")

    path = DATASETS[disease_key]
    if not os.path.exists(path):
        raise FileNotFoundError(f"Dataset missing at {path}")

    df = pd.read_csv(path)
    df = _normalize_columns(df)
    return df


def select_series(
    df: pd.DataFrame,
    disease_key: str,
    state: str,
    district: str = "",
) -> pd.DataFrame:
    sub = df[(df["disease"] == disease_key) & (df["state"] == state)]
    if district:
        sub = sub[sub["district"] == district]
    else:
        # empty district means state-level aggregation (sum districts)
        sub = sub.copy()
        sub["district"] = ""
        sub = (
            sub.groupby(["disease", "state", "district", "week_start"], as_index=False)["cases"]
            .sum()
        )

    sub = sub.sort_values("week_start").reset_index(drop=True)
    return sub


# =============================================================================
# Layer 1 helpers: rolling trend, robust z anomalies, fingerprint
# =============================================================================
def rolling_trend(series: np.ndarray, roll_weeks: int) -> np.ndarray:
    s = pd.Series(series)
    trend = s.rolling(window=roll_weeks, min_periods=max(2, roll_weeks // 2), center=True).mean()
    # fill edges
    trend = trend.fillna(method="bfill").fillna(method="ffill")
    return trend.to_numpy(dtype=float)


def robust_z_scores(residual: np.ndarray) -> np.ndarray:
    r = np.asarray(residual, dtype=float)
    med = np.median(r)
    mad = np.median(np.abs(r - med)) + 1e-9
    # 1.4826 scales MAD to std for normal dist
    z = (r - med) / (1.4826 * mad)
    return z


def fingerprint_metrics(weeks: List[str], cases: np.ndarray, trend: np.ndarray, z: np.ndarray, roll_weeks: int) -> Dict[str, Any]:
    cases = np.asarray(cases, dtype=float)
    if len(cases) == 0:
        return {
            "points": 0,
            "roll_weeks": roll_weeks,
            "peak_week": None,
            "peak_cases": None,
            "volatility_cv": None,
            "strongest_growth_week": None,
            "strongest_weekly_growth": None,
            "anomaly_count": 0,
        }

    peak_idx = int(np.argmax(cases))
    peak_week = weeks[peak_idx]
    peak_cases = int(cases[peak_idx])

    mean = float(np.mean(cases))
    std = float(np.std(cases))
    cv = float(std / (mean + 1e-9))

    growth = np.diff(cases, prepend=cases[0])
    strongest_idx = int(np.argmax(growth))
    strongest_week = weeks[strongest_idx]
    strongest_growth = int(growth[strongest_idx])

    anomaly_count = int(np.sum(np.abs(z) >= 3.0))

    return {
        "points": int(len(cases)),
        "roll_weeks": int(roll_weeks),
        "peak_week": peak_week,
        "peak_cases": peak_cases,
        "volatility_cv": round(cv, 4),
        "strongest_growth_week": strongest_week,
        "strongest_weekly_growth": strongest_growth,
        "anomaly_count": anomaly_count,
    }


# =============================================================================
# Layer 2: stress test (distortion simulation)
# =============================================================================
def apply_distortions(
    df: pd.DataFrame,
    level: float,
    rng: np.random.Generator,
    missing_recent_weeks_max_pct: int = 20,
    underreport_max_pct: int = 30,
    noise_sigma_max_pct: int = 15,
) -> pd.DataFrame:
    """
    Applies:
    - missing recent weeks (drop last k points)
    - under-reporting (scale down)
    - noise (multiplicative)
    """
    sub = df.copy()
    sub = sub.sort_values("week_start").reset_index(drop=True)

    n = len(sub)
    if n < 6:
        return sub

    # 1) missing recent weeks
    miss_pct = (missing_recent_weeks_max_pct / 100.0) * level
    drop_k = int(round(miss_pct * n))
    if drop_k > 0:
        sub = sub.iloc[: max(1, n - drop_k)].reset_index(drop=True)

    # 2) under-reporting scale
    under_pct = (underreport_max_pct / 100.0) * level
    scale = 1.0 - under_pct
    sub["cases"] = (sub["cases"].astype(float) * scale).round().astype(int)

    # 3) noise (multiplicative Gaussian around 1)
    sigma = (noise_sigma_max_pct / 100.0) * level
    if sigma > 0:
        eps = rng.normal(loc=0.0, scale=sigma, size=len(sub))
        mult = np.clip(1.0 + eps, 0.0, None)
        sub["cases"] = (sub["cases"].astype(float) * mult).round().astype(int)

    sub["cases"] = sub["cases"].clip(lower=0)
    return sub


def reliability_score_from_curve(curve: List[Dict[str, Any]]) -> Tuple[str, int, Dict[str, float]]:
    """
    Basic scoring:
    - peak drift: avg |1 - peak_ratio|
    - volatility drift: avg |volatility_diff|
    - anomaly drift: avg |anomaly_diff|
    """
    if not curve:
        return "LOW", 0, {"avg_peak_drift": 1.0, "avg_vol_drift": 1.0, "avg_anom_drift": 10.0}

    peak_drifts = []
    vol_drifts = []
    anom_drifts = []

    for p in curve:
        d = p["delta_vs_base"]
        peak_drifts.append(abs(1.0 - float(d["peak_ratio_vs_base"])))
        vol_drifts.append(abs(float(d["volatility_diff_vs_base"])))
        anom_drifts.append(abs(float(d["anomaly_diff_vs_base"])))

    avg_peak = float(np.mean(peak_drifts))
    avg_vol = float(np.mean(vol_drifts))
    avg_anom = float(np.mean(anom_drifts))

    # convert drifts -> score out of 100
    # smaller drift => higher score
    score = 100.0
    score -= avg_peak * 120.0     # peak stability matters a lot
    score -= avg_vol * 40.0
    score -= avg_anom * 3.0
    score = int(max(0, min(100, round(score))))

    if score >= 80:
        label = "HIGH"
    elif score >= 55:
        label = "MEDIUM"
    else:
        label = "LOW"

    return label, score, {
        "avg_peak_drift": round(avg_peak, 4),
        "avg_vol_drift": round(avg_vol, 4),
        "avg_anom_drift": round(avg_anom, 4),
    }


# =============================================================================
# Layer 3: Change-point + regime detection (no external libs)
# =============================================================================
def detect_change_points(
    weeks: List[str],
    cases: np.ndarray,
    short_win: int = 4,
    long_win: int = 10,
    z_thresh: float = 2.0,
    min_gap: int = 6,
) -> Dict[str, Any]:
    """
    Simple regime shift detector:
    - compute two rolling means (short and long)
    - compute standardized deviation (short - long) / robust scale
    - mark change points when it crosses threshold
    - enforce min_gap between change points

    Returns change points + regime labels.
    """
    cases = np.asarray(cases, dtype=float)
    n = len(cases)
    if n < max(long_win + 2, 12):
        return {"change_points": [], "regimes": [], "meta": {"reason": "too_few_points"}}

    s = pd.Series(cases)
    short = s.rolling(short_win, min_periods=max(2, short_win // 2)).mean().fillna(method="bfill").fillna(method="ffill")
    long = s.rolling(long_win, min_periods=max(2, long_win // 2)).mean().fillna(method="bfill").fillna(method="ffill")

    diff = (short - long).to_numpy(dtype=float)

    # robust scale for diff
    med = np.median(diff)
    mad = np.median(np.abs(diff - med)) + 1e-9
    z = (diff - med) / (1.4826 * mad)

    # candidate change points where signal crosses threshold
    candidates = np.where(np.abs(z) >= z_thresh)[0].tolist()

    # compress candidates into separated points (min_gap)
    cps = []
    last = -10**9
    for idx in candidates:
        if idx - last >= min_gap:
            cps.append(int(idx))
            last = idx

    # Build regimes based on sign of z around segments
    # Regime label per segment: stable/growth/decline
    segments = [0] + cps + [n - 1]
    regimes = []
    for i in range(len(segments) - 1):
        a = segments[i]
        b = segments[i + 1]
        if b <= a:
            continue
        seg_z = z[a:b + 1]
        mean_z = float(np.mean(seg_z))
        if abs(mean_z) < 0.5:
            label = "stable"
        elif mean_z >= 0.5:
            label = "growth"
        else:
            label = "decline"
        regimes.append({
            "start_week": weeks[a],
            "end_week": weeks[b],
            "label": label,
            "mean_signal": round(mean_z, 3),
        })

    # Add peak segment marker: the week of max cases
    peak_idx = int(np.argmax(cases))
    peak_week = weeks[peak_idx]

    return {
        "change_points": [{"index": i, "week_start": weeks[i], "signal_z": round(float(z[i]), 3)} for i in cps],
        "peak": {"index": peak_idx, "week_start": peak_week, "cases": int(cases[peak_idx])},
        "regimes": regimes,
        "meta": {
            "short_win": short_win,
            "long_win": long_win,
            "z_thresh": z_thresh,
            "min_gap": min_gap,
            "points": n,
        },
    }


# =============================================================================
# Routes
# =============================================================================
@app.get("/api/health")
def health():
    return jsonify({"ok": True, "service": "epicase-backend"})


@app.get("/api/list")
def api_list():
    disease_key = request.args.get("disease_key", "covid").strip()
    df = load_dataset(disease_key)
    states = sorted(df["state"].unique().tolist())
    districts_by_state: Dict[str, List[str]] = {}
    for st in states:
        sub = df[df["state"] == st]
        dists = sorted([d for d in sub["district"].unique().tolist() if str(d).strip() != ""])
        districts_by_state[st] = dists
    return jsonify({"disease_key": disease_key, "states": states, "districts_by_state": districts_by_state})


@app.get("/api/timeseries")
def api_timeseries():
    disease_key = request.args.get("disease_key", "covid").strip()
    state = request.args.get("state", "MH").strip()
    district = request.args.get("district", "").strip()

    df = load_dataset(disease_key)
    sub = select_series(df, disease_key, state, district)

    series = []
    for _, row in sub.iterrows():
        series.append({
            "week_start": row["week_start"].date().isoformat(),
            "cases": int(row["cases"]),
        })

    return jsonify({
        "meta": {
            "disease_key": disease_key,
            "state": state,
            "district": district,
            "start": series[0]["week_start"] if series else None,
            "end": series[-1]["week_start"] if series else None,
            "points": len(series),
        },
        "series": series,
    })


@app.get("/api/understanding")
def api_understanding():
    disease_key = request.args.get("disease_key", "covid").strip()
    state = request.args.get("state", "MH").strip()
    district = request.args.get("district", "").strip()
    roll_weeks = int(request.args.get("roll_weeks", "4"))

    df = load_dataset(disease_key)
    sub = select_series(df, disease_key, state, district)

    weeks = [d.date().isoformat() for d in sub["week_start"].tolist()]
    cases = sub["cases"].to_numpy(dtype=float)

    trend = rolling_trend(cases, roll_weeks)
    residual = cases - trend
    z = robust_z_scores(residual)

    anomalies = []
    for i in range(len(weeks)):
        if abs(z[i]) >= 3.0:
            anomalies.append({
                "week_start": weeks[i],
                "cases": int(cases[i]),
                "robust_z": float(z[i]),
            })

    fp = fingerprint_metrics(weeks, cases, trend, z, roll_weeks)

    return jsonify({
        "meta": {
            "disease_key": disease_key,
            "state": state,
            "district": district,
            "roll_weeks": roll_weeks,
            "start": weeks[0] if weeks else None,
            "end": weeks[-1] if weeks else None,
            "points": int(len(weeks)),
        },
        "fingerprint": fp,
        "series": [{"week_start": weeks[i], "cases": int(cases[i]), "trend": float(trend[i])} for i in range(len(weeks))],
        "anomalies": anomalies,
    })


@app.get("/api/stress_test")
def api_stress_test():
    disease_key = request.args.get("disease_key", "covid").strip()
    state = request.args.get("state", "MH").strip()
    district = request.args.get("district", "").strip()
    levels = int(request.args.get("levels", "10"))
    seed = int(request.args.get("seed", "7"))
    roll_weeks = int(request.args.get("roll_weeks", "4"))

    df = load_dataset(disease_key)
    base_df = select_series(df, disease_key, state, district)

    base_weeks = [d.date().isoformat() for d in base_df["week_start"].tolist()]
    base_cases = base_df["cases"].to_numpy(dtype=float)
    base_trend = rolling_trend(base_cases, roll_weeks)
    base_z = robust_z_scores(base_cases - base_trend)
    base_fp = fingerprint_metrics(base_weeks, base_cases, base_trend, base_z, roll_weeks)

    rng = np.random.default_rng(seed)

    curve = []
    for i in range(levels + 1):
        level = 0.0 if levels == 0 else (i / levels)
        distorted = apply_distortions(base_df, level=level, rng=rng)

        weeks = [d.date().isoformat() for d in distorted["week_start"].tolist()]
        cases = distorted["cases"].to_numpy(dtype=float)

        trend = rolling_trend(cases, roll_weeks)
        z = robust_z_scores(cases - trend)
        fp = fingerprint_metrics(weeks, cases, trend, z, roll_weeks)

        peak_ratio = 1.0
        peak_week_changed = False
        if base_fp["peak_cases"] and fp["peak_cases"]:
            peak_ratio = float(fp["peak_cases"]) / float(base_fp["peak_cases"])
            peak_week_changed = fp["peak_week"] != base_fp["peak_week"]

        delta = {
            "peak_ratio_vs_base": round(peak_ratio, 4),
            "peak_week_changed": bool(peak_week_changed),
            "volatility_diff_vs_base": round(float(fp["volatility_cv"] - base_fp["volatility_cv"]), 4) if (fp["volatility_cv"] is not None and base_fp["volatility_cv"] is not None) else 0.0,
            "anomaly_diff_vs_base": int(fp["anomaly_count"] - base_fp["anomaly_count"]),
            "points_vs_base": int(fp["points"] - base_fp["points"]),
        }

        curve.append({
            "level": round(level, 4),
            "distortion_profile": {
                "missing_recent_weeks_max_pct": 20,
                "underreport_max_pct": 30,
                "noise_sigma_max_pct": 15,
            },
            "fingerprint": fp,
            "delta_vs_base": delta,
        })

    label, score, drift = reliability_score_from_curve(curve)

    return jsonify({
        "base_fingerprint": base_fp,
        "reliability": {"label": label, "score": score, **drift},
        "curve": curve,
    })


@app.get("/api/change_points")
def api_change_points():
    disease_key = request.args.get("disease_key", "covid").strip()
    state = request.args.get("state", "MH").strip()
    district = request.args.get("district", "").strip()

    short_win = int(request.args.get("short_win", "4"))
    long_win = int(request.args.get("long_win", "10"))
    z_thresh = float(request.args.get("z_thresh", "2.0"))
    min_gap = int(request.args.get("min_gap", "6"))

    df = load_dataset(disease_key)
    sub = select_series(df, disease_key, state, district)

    weeks = [d.date().isoformat() for d in sub["week_start"].tolist()]
    cases = sub["cases"].to_numpy(dtype=float)

    result = detect_change_points(
        weeks=weeks,
        cases=cases,
        short_win=short_win,
        long_win=long_win,
        z_thresh=z_thresh,
        min_gap=min_gap,
    )

    return jsonify({
        "meta": {"disease_key": disease_key, "state": state, "district": district},
        **result,
    })


if __name__ == "__main__":
    # Run Flask dev server
    app.run(host="127.0.0.1", port=8000, debug=True)
