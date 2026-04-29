from __future__ import annotations

import itertools
import json
import math
import os
import re
import time
from dataclasses import dataclass, asdict, replace
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

try:
    import databento as db
except Exception:
    db = None

try:
    from statsmodels.tsa.stattools import adfuller, kpss
except Exception:
    adfuller = None
    kpss = None

APP_TITLE = "FUTURES RENKO MEAN REVERSION RESEARCH LAB"
APP_VERSION = "rmr_v13"

MARKET_PRESETS = {
    "CL - WTI Crude Oil": {
        "dataset": "GLBX.MDP3",
        "symbol": "CL.v.0",
        "point_value": 1000.0,
        "default_brick": 0.10,
        "brick_sweep": "0.05,0.075,0.10,0.125,0.15",
        "fee_per_side_dollars": 2.50,
        "slippage_points_per_side": 0.01,
        "notes": "Core benchmark WTI setup. Good starting point for the oil research stack.",
    },
    "MCL - Micro WTI": {
        "dataset": "GLBX.MDP3",
        "symbol": "MCL.v.0",
        "point_value": 100.0,
        "default_brick": 0.05,
        "brick_sweep": "0.025,0.05,0.075,0.10",
        "fee_per_side_dollars": 0.85,
        "slippage_points_per_side": 0.01,
        "notes": "Same oil behaviour with smaller contract size for account-friendly testing.",
    },
    "MES - Micro E-mini S&P 500": {
        "dataset": "GLBX.MDP3",
        "symbol": "MES.v.0",
        "point_value": 5.0,
        "default_brick": 1.00,
        "brick_sweep": "0.50,0.75,1.00,1.25,1.50",
        "fee_per_side_dollars": 0.85,
        "slippage_points_per_side": 0.25,
        "notes": "Equity index mean reversion candidate. Test around U.S. cash-session windows.",
    },
    "MGC - Micro Gold": {
        "dataset": "GLBX.MDP3",
        "symbol": "MGC.v.0",
        "point_value": 10.0,
        "default_brick": 0.50,
        "brick_sweep": "0.50,0.75,1.00,1.25,1.50",
        "fee_per_side_dollars": 0.85,
        "slippage_points_per_side": 0.10,
        "notes": "Micro gold often gives clean snapback behaviour after short-term overextension.",
    },
    "M6E - Micro EUR/USD": {
        "dataset": "GLBX.MDP3",
        "symbol": "M6E.v.0",
        "point_value": 12500.0,
        "default_brick": 0.00050,
        "brick_sweep": "0.00030,0.00050,0.00075,0.00100",
        "fee_per_side_dollars": 0.85,
        "slippage_points_per_side": 0.00010,
        "notes": "FX mean-reversion test market. Use finer brick steps and stricter session windows.",
    },
    "Custom / manual": {
        "dataset": "GLBX.MDP3",
        "symbol": "CL.v.0",
        "point_value": 1000.0,
        "default_brick": 0.10,
        "brick_sweep": "0.05,0.10,0.15",
        "fee_per_side_dollars": 0.0,
        "slippage_points_per_side": 0.0,
        "notes": "No auto-overwrite. Use this when you want to type everything manually.",
    },
}

# ------------------------------------------------------------
# General helpers
# ------------------------------------------------------------

def safe_float(value, default=np.nan):
    try:
        return float(value)
    except Exception:
        return default


def safe_int(value, default=0):
    try:
        return int(value)
    except Exception:
        return default


def standardize_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        raise ValueError("Input data is empty.")
    out = df.copy()
    rename_map = {}
    for c in out.columns:
        lc = str(c).strip().lower()
        if lc in ["timestamp", "time", "datetime", "date", "ts_event"]:
            rename_map[c] = "Date"
        elif lc == "open":
            rename_map[c] = "Open"
        elif lc == "high":
            rename_map[c] = "High"
        elif lc == "low":
            rename_map[c] = "Low"
        elif lc == "close":
            rename_map[c] = "Close"
        elif lc == "volume":
            rename_map[c] = "Volume"
    out = out.rename(columns=rename_map)
    needed = ["Date", "Open", "High", "Low", "Close"]
    missing = [c for c in needed if c not in out.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")
    out["Date"] = pd.to_datetime(out["Date"], utc=True, errors="coerce")
    out = out.dropna(subset=["Date"]).sort_values("Date").drop_duplicates("Date")
    for c in ["Open", "High", "Low", "Close"]:
        out[c] = pd.to_numeric(out[c], errors="coerce")
    if "Volume" not in out.columns:
        out["Volume"] = 0.0
    out["Volume"] = pd.to_numeric(out["Volume"], errors="coerce").fillna(0.0)
    out = out.dropna(subset=["Open", "High", "Low", "Close"])
    return out.set_index("Date")


def collapse_duplicate_timestamp_rows(df: pd.DataFrame, ts_col: str = "Date") -> pd.DataFrame:
    if df is None or df.empty:
        return df.copy()
    out = df.copy()
    out[ts_col] = pd.to_datetime(out[ts_col], utc=True, errors="coerce")
    out = out.dropna(subset=[ts_col]).sort_values(ts_col)
    return out.groupby(ts_col, as_index=False, sort=True).last()


def compute_rsi(series: pd.Series, length: int = 2) -> pd.Series:
    length = max(1, int(length))
    delta = series.diff()
    up = delta.clip(lower=0.0)
    down = -delta.clip(upper=0.0)
    avg_up = up.ewm(alpha=1/length, adjust=False, min_periods=length).mean()
    avg_down = down.ewm(alpha=1/length, adjust=False, min_periods=length).mean()
    rs = avg_up / avg_down.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    return rsi


def rolling_zscore(series: pd.Series, window: int) -> pd.Series:
    mean = series.rolling(window, min_periods=window).mean()
    std = series.rolling(window, min_periods=window).std(ddof=0)
    return (series - mean) / std.replace(0, np.nan)


def rolling_percent_b(series: pd.Series, window: int, num_std: float) -> pd.Series:
    ma = series.rolling(window, min_periods=window).mean()
    std = series.rolling(window, min_periods=window).std(ddof=0)
    upper = ma + num_std * std
    lower = ma - num_std * std
    return (series - lower) / (upper - lower).replace(0, np.nan)


def rolling_lag1_acf(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window, min_periods=window).apply(
        lambda x: pd.Series(x).autocorr(lag=1), raw=False
    )


def _adf_pvalue(arr: pd.Series) -> float:
    if adfuller is None:
        return np.nan
    x = pd.Series(arr).dropna().astype(float)
    if len(x) < 20:
        return np.nan
    try:
        return float(adfuller(x, autolag="AIC")[1])
    except Exception:
        return np.nan


def _kpss_pvalue(arr: pd.Series) -> float:
    if kpss is None:
        return np.nan
    x = pd.Series(arr).dropna().astype(float)
    if len(x) < 20:
        return np.nan
    try:
        return float(kpss(x, regression="c", nlags="auto")[1])
    except Exception:
        return np.nan


def rolling_adf_pvalue(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window, min_periods=window).apply(_adf_pvalue, raw=False)


def rolling_kpss_pvalue(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window, min_periods=window).apply(_kpss_pvalue, raw=False)


def _hurst_exponent(arr: pd.Series, max_lag: int = 20) -> float:
    x = pd.Series(arr).dropna().astype(float)
    if len(x) < max_lag + 5:
        return np.nan
    lags = range(2, max_lag + 1)
    tau = []
    for lag in lags:
        diff = x.diff(lag).dropna()
        if len(diff) == 0:
            tau.append(np.nan)
        else:
            tau.append(np.sqrt(np.std(diff)))
    tau = np.array(tau, dtype=float)
    valid = np.isfinite(tau) & (tau > 0)
    if valid.sum() < 5:
        return np.nan
    poly = np.polyfit(np.log(np.array(list(lags))[valid]), np.log(tau[valid]), 1)
    return float(poly[0] * 2.0)


def rolling_hurst(series: pd.Series, window: int, max_lag: int = 20) -> pd.Series:
    return series.rolling(window, min_periods=window).apply(lambda x: _hurst_exponent(pd.Series(x), max_lag=max_lag), raw=False)


def _variance_ratio(arr: pd.Series, lag: int = 5) -> float:
    x = pd.Series(arr).dropna().astype(float)
    if len(x) < lag + 5:
        return np.nan
    r1 = x.diff().dropna()
    rk = x.diff(lag).dropna()
    if r1.var(ddof=1) <= 0:
        return np.nan
    return float(rk.var(ddof=1) / (lag * r1.var(ddof=1)))


def rolling_variance_ratio(series: pd.Series, window: int, lag: int = 5) -> pd.Series:
    return series.rolling(window, min_periods=window).apply(lambda x: _variance_ratio(pd.Series(x), lag=lag), raw=False)


def _half_life(arr: pd.Series) -> float:
    x = pd.Series(arr).dropna().astype(float)
    if len(x) < 20:
        return np.nan
    lagged = x.shift(1).dropna()
    delta = x.diff().dropna()
    aligned = pd.concat([lagged, delta], axis=1).dropna()
    if aligned.empty:
        return np.nan
    y = aligned.iloc[:, 1].values
    X = np.column_stack([np.ones(len(aligned)), aligned.iloc[:, 0].values])
    try:
        beta = np.linalg.lstsq(X, y, rcond=None)[0][1]
    except Exception:
        return np.nan
    if beta >= 0:
        return np.nan
    try:
        hl = -np.log(2) / beta
        if not np.isfinite(hl) or hl <= 0:
            return np.nan
        return float(hl)
    except Exception:
        return np.nan


def rolling_half_life(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window, min_periods=window).apply(_half_life, raw=False)


def scale_clip(series: pd.Series, low: float, high: float) -> pd.Series:
    return series.clip(low, high)


def rolling_apply_stride(series: pd.Series, window: int, func, stride: int = 5, min_periods: Optional[int] = None) -> pd.Series:
    window = int(window)
    stride = max(1, int(stride))
    min_periods = int(min_periods or window)
    out = pd.Series(np.nan, index=series.index, dtype=float)
    if len(series) < min_periods:
        return out
    start_idx = min_periods - 1
    for end_i in range(start_idx, len(series), stride):
        window_slice = series.iloc[end_i - window + 1:end_i + 1]
        if window_slice.notna().sum() < min_periods:
            continue
        try:
            out.iloc[end_i] = func(window_slice)
        except Exception:
            out.iloc[end_i] = np.nan
    return out.ffill()


def session_filter(df: pd.DataFrame, timezone_str: str, start_hhmm: str, end_hhmm: str) -> pd.DataFrame:
    start_t = pd.to_datetime(start_hhmm).time()
    end_t = pd.to_datetime(end_hhmm).time()
    local = df.tz_convert(timezone_str).copy()
    if start_t <= end_t:
        mask = (local.index.time >= start_t) & (local.index.time <= end_t)
    else:
        mask = (local.index.time >= start_t) | (local.index.time <= end_t)
    return local.loc[mask].tz_convert("UTC")

# ------------------------------------------------------------
# Databento key autoload
# ------------------------------------------------------------

KEY_FILENAMES = [
    "databento_api_key.txt",
    "databento_key.txt",
    "databento.txt",
    ".env",
    "secrets.toml",
    "config.toml",
]


def _extract_key_from_text(text: str) -> Optional[str]:
    if not text:
        return None
    patterns = [
        r"DATABENTO_API_KEY\s*=\s*['\"]?([^'\"\n\r]+)",
        r"DATABENTO_KEY\s*=\s*['\"]?([^'\"\n\r]+)",
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            return m.group(1).strip()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) == 1 and len(lines[0]) > 10 and "=" not in lines[0]:
        return lines[0]
    return None


def autodiscover_databento_key() -> Tuple[Optional[str], str]:
    env_key = os.getenv("DATABENTO_API_KEY") or os.getenv("DATABENTO_KEY")
    if env_key:
        return env_key.strip(), "environment variable"
    try:
        if "DATABENTO_API_KEY" in st.secrets:
            return str(st.secrets["DATABENTO_API_KEY"]).strip(), "streamlit secrets"
    except Exception:
        pass
    home = Path.home()
    candidates = [
        home,
        home / ".streamlit",
        home / "Desktop",
        home / "OneDrive" / "Desktop",
        Path.cwd(),
        Path(__file__).resolve().parent,
    ]
    seen = set()
    for base in candidates:
        if not base.exists():
            continue
        for fn in KEY_FILENAMES:
            path = (base / fn).resolve()
            if str(path) in seen or not path.exists() or not path.is_file():
                continue
            seen.add(str(path))
            try:
                key = _extract_key_from_text(path.read_text(encoding="utf-8", errors="ignore"))
                if key:
                    return key, str(path)
            except Exception:
                continue
    return None, "not found"

# ------------------------------------------------------------
# Databento fetch
# ------------------------------------------------------------

def _normalize_databento_range(start_date, end_date) -> Tuple[pd.Timestamp, pd.Timestamp]:
    start_ts = pd.Timestamp(start_date)
    end_ts = pd.Timestamp(end_date)
    if start_ts.tzinfo is None:
        start_ts = start_ts.tz_localize("UTC")
    else:
        start_ts = start_ts.tz_convert("UTC")
    if end_ts.tzinfo is None:
        end_ts = end_ts.tz_localize("UTC")
    else:
        end_ts = end_ts.tz_convert("UTC")
    end_ts = end_ts + pd.Timedelta(days=1)
    return start_ts, end_ts


def _stype_for_symbol(symbol: str) -> str:
    return "continuous" if re.search(r"\.[cvn]\.\d+$", symbol) else "raw_symbol"


def _extract_available_end_from_error(message: str) -> Optional[pd.Timestamp]:
    m = re.search(r"available up to '([^']+)'", str(message))
    if not m:
        return None
    try:
        return pd.Timestamp(m.group(1)).tz_convert("UTC") if pd.Timestamp(m.group(1)).tzinfo else pd.Timestamp(m.group(1)).tz_localize("UTC")
    except Exception:
        return None


def fetch_databento_1m(dataset: str, symbol: str, start_date, end_date, key: str) -> pd.DataFrame:
    if db is None:
        raise ImportError("databento package is not installed.")
    if not key:
        raise ValueError("Databento API key not found.")
    start_ts, end_ts = _normalize_databento_range(start_date, end_date)
    client = db.Historical(key)
    stype_in = _stype_for_symbol(symbol)

    def _request(request_end: pd.Timestamp):
        return client.timeseries.get_range(
            dataset=dataset,
            schema="ohlcv-1m",
            symbols=[symbol],
            stype_in=stype_in,
            start=start_ts.isoformat(),
            end=request_end.isoformat(),
        )

    try:
        raw = _request(end_ts)
    except Exception as exc:
        maybe_end = _extract_available_end_from_error(str(exc))
        if maybe_end is None:
            raise
        st.warning(
            "Requested end was beyond Databento's currently available range, so the app automatically retried "
            f"using the latest available end: {maybe_end.isoformat()}"
        )
        raw = _request(maybe_end)

    df = raw.to_df().reset_index()
    if df.empty:
        raise ValueError("Databento returned no rows for this date range.")
    out = pd.DataFrame({
        "Date": pd.to_datetime(df["ts_event"], utc=True),
        "Open": pd.to_numeric(df["open"], errors="coerce"),
        "High": pd.to_numeric(df["high"], errors="coerce"),
        "Low": pd.to_numeric(df["low"], errors="coerce"),
        "Close": pd.to_numeric(df["close"], errors="coerce"),
        "Volume": pd.to_numeric(df.get("volume", 0), errors="coerce").fillna(0),
    })
    return standardize_ohlcv(out)

# ------------------------------------------------------------
# Renko build
# ------------------------------------------------------------


def build_renko_close_only(minute_df: pd.DataFrame, brick_size: float) -> pd.DataFrame:
    """
    Build a deterministic *classic reversal* close-only Renko stream from minute closes.

    Key point:
    - continuation bricks require a 1-brick move
    - reversal bricks require a 2-brick move
    - the first reversal brick is offset by one brick, so the chart forms the
      expected 45-degree staircase instead of side-by-side blocks
    """
    base_cols = ["Date", "Open", "High", "Low", "Close", "Direction", "BrickIndex", "SourceClose"]
    if minute_df.empty:
        return pd.DataFrame(columns=base_cols)

    brick_size = float(brick_size)
    if brick_size <= 0:
        raise ValueError("brick_size must be > 0")

    closes = minute_df["Close"].astype(float)
    rows = []
    last_close = float(closes.iloc[0])
    last_direction = 0
    brick_idx = 0

    for ts, px in closes.iloc[1:].items():
        px = float(px)

        while True:
            made_brick = False

            if last_direction == 0:
                if px >= last_close + brick_size:
                    brick_open = float(last_close)
                    brick_close = float(last_close + brick_size)
                    direction = 1
                    made_brick = True
                elif px <= last_close - brick_size:
                    brick_open = float(last_close)
                    brick_close = float(last_close - brick_size)
                    direction = -1
                    made_brick = True
                else:
                    break

            elif last_direction == 1:
                if px >= last_close + brick_size:
                    brick_open = float(last_close)
                    brick_close = float(last_close + brick_size)
                    direction = 1
                    made_brick = True
                elif px <= last_close - (2.0 * brick_size):
                    # Classic Renko reversal: skip one brick and print the first
                    # reversal block offset diagonally.
                    brick_open = float(last_close - brick_size)
                    brick_close = float(last_close - (2.0 * brick_size))
                    direction = -1
                    made_brick = True
                else:
                    break

            else:  # last_direction == -1
                if px <= last_close - brick_size:
                    brick_open = float(last_close)
                    brick_close = float(last_close - brick_size)
                    direction = -1
                    made_brick = True
                elif px >= last_close + (2.0 * brick_size):
                    brick_open = float(last_close + brick_size)
                    brick_close = float(last_close + (2.0 * brick_size))
                    direction = 1
                    made_brick = True
                else:
                    break

            if not made_brick:
                break

            brick_high = max(brick_open, brick_close)
            brick_low = min(brick_open, brick_close)
            brick_idx += 1
            rows.append({
                "Date": ts,
                "Open": brick_open,
                "High": brick_high,
                "Low": brick_low,
                "Close": brick_close,
                "Direction": int(direction),
                "BrickIndex": int(brick_idx),
                "SourceClose": px,
            })
            last_close = brick_close
            last_direction = direction

    if not rows:
        return pd.DataFrame(columns=base_cols)

    renko = pd.DataFrame(rows)
    renko["Date"] = pd.to_datetime(renko["Date"], utc=True)
    return renko

# ------------------------------------------------------------
# Mean reversion indicator engine
# ------------------------------------------------------------

def build_indicator_frame(renko_df: pd.DataFrame, p: "RMRParams") -> pd.DataFrame:
    if renko_df.empty:
        return pd.DataFrame()

    keep_cols = [c for c in ["Date", "Open", "High", "Low", "Close", "Direction", "BrickIndex"] if c in renko_df.columns]
    rf = renko_df[keep_cols].copy()
    if "BrickIndex" not in rf.columns:
        rf["BrickIndex"] = np.arange(1, len(rf) + 1)
    rf = rf.sort_values(["BrickIndex", "Date"]).reset_index(drop=True)
    price = rf["Close"].astype(float)

    rf["mean"] = price.rolling(p.mean_window, min_periods=p.mean_window).mean()
    rf["zscore"] = rolling_zscore(price, p.z_window)
    rf["zscore_ma"] = rf["zscore"].rolling(p.zscore_ma_length, min_periods=p.zscore_ma_length).mean()
    rf["percent_b"] = rolling_percent_b(price, p.bb_window, p.bb_std)
    rf["rsi"] = compute_rsi(price, p.rsi_length)
    rf["lag1_acf"] = rolling_apply_stride(price, p.acf_window, lambda x: pd.Series(x).autocorr(lag=1), stride=p.stat_stride, min_periods=p.acf_window)
    rf["adf_pvalue"] = rolling_apply_stride(price, p.stat_window, _adf_pvalue, stride=p.stat_stride, min_periods=p.stat_window)
    rf["kpss_pvalue"] = rolling_apply_stride(price, p.stat_window, _kpss_pvalue, stride=p.stat_stride, min_periods=p.stat_window)
    rf["hurst"] = rolling_apply_stride(price, p.stat_window, lambda x: _hurst_exponent(pd.Series(x), max_lag=p.hurst_max_lag), stride=p.stat_stride, min_periods=p.stat_window)
    rf["variance_ratio"] = rolling_apply_stride(price, p.stat_window, lambda x: _variance_ratio(pd.Series(x), lag=p.vr_lag), stride=p.stat_stride, min_periods=p.stat_window)
    rf["half_life"] = rolling_apply_stride(price, p.stat_window, _half_life, stride=p.stat_stride, min_periods=p.stat_window)

    z_abs = rf["zscore"].abs()
    b_dist = (rf["percent_b"] - 0.5).abs() * 2.0
    rsi_dist = ((rf["rsi"] - 50).abs() / 50.0)
    rf["stretch_score"] = (
        scale_clip((z_abs / p.z_extreme) * 100.0, 0, 100) * p.w_z
        + scale_clip(b_dist * 100.0, 0, 100) * p.w_percent_b
        + scale_clip(rsi_dist * 100.0, 0, 100) * p.w_rsi
    ) / max(p.w_z + p.w_percent_b + p.w_rsi, 1e-9)

    adf_score = scale_clip((0.10 - rf["adf_pvalue"]) / 0.10 * 100.0, 0, 100)
    kpss_score = scale_clip((rf["kpss_pvalue"] / 0.10) * 100.0, 0, 100)
    hurst_score = scale_clip((0.55 - rf["hurst"]) / 0.20 * 100.0, 0, 100)
    vr_score = scale_clip((1.05 - rf["variance_ratio"]) / 0.30 * 100.0, 0, 100)
    rf["regime_score"] = (
        adf_score * p.w_adf
        + kpss_score * p.w_kpss
        + hurst_score * p.w_hurst
        + vr_score * p.w_vr
    ) / max(p.w_adf + p.w_kpss + p.w_hurst + p.w_vr, 1e-9)

    acf_score = scale_clip((-rf["lag1_acf"] / 0.30) * 100.0, 0, 100)
    hl_score = scale_clip((p.half_life_cap - rf["half_life"]) / p.half_life_cap * 100.0, 0, 100)
    rf["speed_score"] = (acf_score * p.w_acf + hl_score * p.w_half_life) / max(p.w_acf + p.w_half_life, 1e-9)

    rf["combined_score"] = (
        rf["stretch_score"] * p.w_stretch_bucket
        + rf["regime_score"] * p.w_regime_bucket
        + rf["speed_score"] * p.w_speed_bucket
    ) / max(p.w_stretch_bucket + p.w_regime_bucket + p.w_speed_bucket, 1e-9)

    upside_stretch = scale_clip(((rf["zscore"] / p.z_extreme).clip(lower=0.0)) * 100.0, 0, 100)
    downside_stretch = scale_clip(((-rf["zscore"] / p.z_extreme).clip(lower=0.0)) * 100.0, 0, 100)
    upside_stretch = (upside_stretch + scale_clip((rf["percent_b"] - 0.5).clip(lower=0.0) * 200, 0, 100) + scale_clip((rf["rsi"] - 50).clip(lower=0.0) * 2, 0, 100)) / 3.0
    downside_stretch = (downside_stretch + scale_clip((0.5 - rf["percent_b"]).clip(lower=0.0) * 200, 0, 100) + scale_clip((50 - rf["rsi"]).clip(lower=0.0) * 2, 0, 100)) / 3.0
    rf["upside_stretch_score"] = upside_stretch
    rf["downside_stretch_score"] = downside_stretch
    rf["direction_strength"] = np.maximum(upside_stretch, downside_stretch)
    rf["direction_bias"] = np.select(
        [upside_stretch > downside_stretch, downside_stretch > upside_stretch],
        ["short_reversion", "long_reversion"],
        default="neutral",
    )

    rf["zscore_reenter_from_high"] = (rf["zscore"].shift(1) >= p.z_trigger_high) & (rf["zscore"] < p.z_trigger_high)
    rf["zscore_reenter_from_low"] = (rf["zscore"].shift(1) <= -p.z_trigger_high) & (rf["zscore"] > -p.z_trigger_high)
    rf["rsi_exit_high"] = (rf["rsi"].shift(1) >= p.rsi_overbought) & (rf["rsi"] < p.rsi_overbought)
    rf["rsi_exit_low"] = (rf["rsi"].shift(1) <= p.rsi_oversold) & (rf["rsi"] > p.rsi_oversold)
    rf["mean_cross_down"] = (price.shift(1) >= rf["mean"].shift(1)) & (price < rf["mean"])
    rf["mean_cross_up"] = (price.shift(1) <= rf["mean"].shift(1)) & (price > rf["mean"])
    rf["opposite_brick"] = rf["Direction"] != rf["Direction"].shift(1)

    rf["zscore_ma_cross_up"] = (rf["zscore"].shift(1) <= rf["zscore_ma"].shift(1)) & (rf["zscore"] > rf["zscore_ma"])
    rf["zscore_ma_cross_down"] = (rf["zscore"].shift(1) >= rf["zscore_ma"].shift(1)) & (rf["zscore"] < rf["zscore_ma"])
    lookback = max(1, int(p.zscore_ma_extreme_lookback))
    rf["zscore_recent_extreme_low"] = rf["zscore"].rolling(lookback, min_periods=1).min() <= -p.z_trigger_high
    rf["zscore_recent_extreme_high"] = rf["zscore"].rolling(lookback, min_periods=1).max() >= p.z_trigger_high

    return rf


def align_higher_frame_to_lower(lower_frame: pd.DataFrame, higher_frame: pd.DataFrame) -> pd.DataFrame:
    if lower_frame is None or lower_frame.empty:
        return pd.DataFrame()
    if higher_frame is None or higher_frame.empty:
        out = lower_frame[["Date"]].copy()
        out["hf_long_setup_active"] = False
        out["hf_short_setup_active"] = False
        out["hf_long_direction_ok"] = False
        out["hf_short_direction_ok"] = False
        out["hf_score_ok"] = False
        out["hf_combined_score"] = np.nan
        out["hf_direction_bias"] = "neutral"
        return out

    left = lower_frame[["Date"]].sort_values("Date").reset_index().rename(columns={"index": "_idx"})
    right_cols = [
        "Date", "hf_long_setup_active", "hf_short_setup_active",
        "hf_long_direction_ok", "hf_short_direction_ok",
        "hf_score_ok", "hf_combined_score", "hf_direction_bias",
        "hf_stretch_score", "hf_regime_score", "hf_speed_score"
    ]
    right = higher_frame[right_cols].sort_values("Date").drop_duplicates("Date", keep="last").reset_index(drop=True)
    merged = pd.merge_asof(left, right, on="Date", direction="backward")
    merged = merged.sort_values("_idx").drop(columns=["_idx"]).reset_index(drop=True)
    for c in ["hf_long_setup_active", "hf_short_setup_active", "hf_long_direction_ok", "hf_short_direction_ok", "hf_score_ok"]:
        merged[c] = merged[c].fillna(False).astype(bool)
    merged["hf_direction_bias"] = merged["hf_direction_bias"].fillna("neutral")
    return merged


def _build_stateful_higher_setup_state(higher_frame: pd.DataFrame, long_setup: pd.Series, short_setup: pd.Series) -> tuple[pd.Series, pd.Series]:
    """
    Keep the higher-timeframe setup active until the opposite z-score MA cross occurs.
    This is cleaner than expiring the setup after an arbitrary fixed number of bars.
    """
    idx = higher_frame.index
    cross_up = higher_frame["zscore_ma_cross_up"].fillna(False).astype(bool)
    cross_down = higher_frame["zscore_ma_cross_down"].fillna(False).astype(bool)
    long_setup = long_setup.fillna(False).astype(bool)
    short_setup = short_setup.fillna(False).astype(bool)

    state = 0  # 1 = long setup active, -1 = short setup active, 0 = neutral
    long_active = []
    short_active = []

    for ls, ss, cu, cd in zip(long_setup.to_numpy(), short_setup.to_numpy(), cross_up.to_numpy(), cross_down.to_numpy()):
        if state == 1 and cd:
            state = 0
        elif state == -1 and cu:
            state = 0

        if ls:
            state = 1
        elif ss:
            state = -1

        long_active.append(state == 1)
        short_active.append(state == -1)

    return pd.Series(long_active, index=idx, dtype=bool), pd.Series(short_active, index=idx, dtype=bool)


def build_higher_filter_alignment(use_df: pd.DataFrame, p: RMRParams, progress_callback=None) -> pd.DataFrame:
    if not bool(getattr(p, "use_higher_speed_filter", False)):
        return pd.DataFrame()

    higher_brick = float(getattr(p, "higher_filter_brick_size", 0.0) or 0.0)
    if higher_brick <= 0:
        return pd.DataFrame()

    if progress_callback is not None:
        try:
            progress_callback(0.33, f"Building higher-speed Renko filter ({higher_brick:.2f})...")
        except Exception:
            pass

    higher_renko = build_renko_close_only(use_df, higher_brick)
    if higher_renko.empty:
        return pd.DataFrame()

    higher_frame = build_indicator_frame(higher_renko, p).copy()
    higher_frame["hf_combined_score"] = higher_frame["combined_score"]
    higher_frame["hf_stretch_score"] = higher_frame["stretch_score"]
    higher_frame["hf_regime_score"] = higher_frame["regime_score"]
    higher_frame["hf_speed_score"] = higher_frame["speed_score"]
    higher_frame["hf_direction_bias"] = higher_frame["direction_bias"]

    higher_frame["hf_long_direction_ok"] = (higher_frame["direction_bias"] == "long_reversion") & (higher_frame["downside_stretch_score"] >= float(getattr(p, "higher_filter_direction_threshold", p.direction_threshold)))
    higher_frame["hf_short_direction_ok"] = (higher_frame["direction_bias"] == "short_reversion") & (higher_frame["upside_stretch_score"] >= float(getattr(p, "higher_filter_direction_threshold", p.direction_threshold)))
    higher_frame["hf_score_ok"] = higher_frame["combined_score"] >= float(getattr(p, "higher_filter_score_threshold", p.score_threshold))

    h_mode = str(getattr(p, "higher_filter_setup_mode", "zscore_ma_cross"))
    h_validity_mode = str(getattr(p, "higher_filter_validity_mode", "until_opposite_cross"))
    h_lookback = max(1, int(getattr(p, "higher_filter_setup_lookback", 6)))

    if h_mode == "combined_score":
        h_long_setup = higher_frame["hf_score_ok"].copy()
        h_short_setup = higher_frame["hf_score_ok"].copy()
    else:
        h_long_setup = higher_frame["zscore_recent_extreme_low"].fillna(False) & higher_frame["zscore_ma_cross_up"].fillna(False)
        h_short_setup = higher_frame["zscore_recent_extreme_high"].fillna(False) & higher_frame["zscore_ma_cross_down"].fillna(False)

    if h_validity_mode == "fixed_window":
        higher_frame["hf_long_setup_active"] = h_long_setup.rolling(h_lookback, min_periods=1).max().fillna(0).astype(bool)
        higher_frame["hf_short_setup_active"] = h_short_setup.rolling(h_lookback, min_periods=1).max().fillna(0).astype(bool)
    else:
        long_active, short_active = _build_stateful_higher_setup_state(higher_frame, h_long_setup, h_short_setup)
        higher_frame["hf_long_setup_active"] = long_active
        higher_frame["hf_short_setup_active"] = short_active
    return higher_frame

# ------------------------------------------------------------
# Backtest

# ------------------------------------------------------------
# Backtest
# ------------------------------------------------------------

@dataclass
class RMRParams:
    symbol: str = "CL.v.0"
    point_value: float = 1000.0
    contracts: int = 1
    sizing_mode: str = "fixed_contracts"
    risk_per_trade_pct: float = 1.0
    max_contracts: int = 10
    compound_equity: bool = True
    timezone_str: str = "America/New_York"
    session_start_hhmm: str = "00:00"
    session_end_hhmm: str = "23:59"
    brick_size: float = 0.25
    side_mode: str = "both"

    strategy_mode: str = "combined_score"
    entry_framework: str = "setup_window_then_timing"
    score_threshold: float = 50.0
    direction_threshold: float = 45.0
    timing_mode: str = "zscore_reentry"
    exit_mode: str = "zscore_to_zero"
    stop_bricks: float = 4.0
    target_bricks: float = 4.0
    max_bricks_in_trade: int = 20
    one_trade_per_day: bool = False
    setup_lookback_bricks: int = 6
    cooldown_bricks: int = 0
    fresh_signal_only: bool = True

    mean_window: int = 20
    z_window: int = 40
    zscore_ma_length: int = 20
    zscore_ma_extreme_lookback: int = 6
    bb_window: int = 20
    bb_std: float = 2.0
    rsi_length: int = 2
    acf_window: int = 30
    stat_window: int = 80
    stat_stride: int = 5
    hurst_max_lag: int = 20
    vr_lag: int = 5
    half_life_cap: float = 20.0
    z_extreme: float = 2.0
    z_trigger_high: float = 2.0
    rsi_overbought: float = 80.0
    rsi_oversold: float = 20.0

    use_combined_gate: bool = True
    use_direction_gate: bool = True
    use_stretch_gate: bool = False
    use_regime_gate: bool = False
    use_speed_gate: bool = False

    use_higher_speed_filter: bool = False
    higher_filter_brick_size: float = 0.10
    higher_filter_setup_mode: str = "zscore_ma_cross"
    higher_filter_mode: str = "direction_plus_setup"
    higher_filter_validity_mode: str = "until_opposite_cross"
    higher_filter_setup_lookback: int = 6
    higher_filter_score_threshold: float = 50.0
    higher_filter_direction_threshold: float = 45.0

    min_stretch_score: float = 0.0
    min_regime_score: float = 0.0
    min_speed_score: float = 0.0

    fee_per_side_dollars: float = 0.0
    slippage_points_per_side: float = 0.0
    start_capital: float = 100000.0

    w_z: float = 1.0
    w_percent_b: float = 1.0
    w_rsi: float = 1.0
    w_adf: float = 1.0
    w_kpss: float = 1.0
    w_hurst: float = 1.0
    w_vr: float = 1.0
    w_acf: float = 1.0
    w_half_life: float = 1.0
    w_stretch_bucket: float = 1.0
    w_regime_bucket: float = 1.0
    w_speed_bucket: float = 1.0


def apply_slippage_to_price(price: float, side: int, slippage_points_per_side: float, is_entry: bool) -> float:
    slip = float(slippage_points_per_side)
    if slip == 0:
        return float(price)
    price = float(price)
    if side == 1:
        return price + slip if is_entry else price - slip
    return price - slip if is_entry else price + slip


def round_turn_fees_dollars(contracts: int, fee_per_side_dollars: float) -> float:
    return 2.0 * float(contracts) * float(fee_per_side_dollars)

def round_turn_slippage_dollars(contracts: int, point_value: float, slippage_points_per_side: float) -> float:
    return 2.0 * float(contracts) * float(point_value) * float(slippage_points_per_side)

def effective_equity_for_sizing(current_equity: float, start_capital: float, compound_equity: bool) -> float:
    return float(current_equity if compound_equity else start_capital)

def contracts_for_trade(p: RMRParams, sizing_equity: float, stop_distance_points: float | None) -> int:
    if p.sizing_mode == "fixed_contracts":
        return max(0, int(p.contracts))

    if stop_distance_points is None or stop_distance_points <= 0 or p.point_value <= 0:
        return 0

    risk_dollars = float(sizing_equity) * (float(p.risk_per_trade_pct) / 100.0)
    risk_per_contract = float(stop_distance_points) * float(p.point_value)
    if risk_per_contract <= 0:
        return 0

    contracts = int(np.floor(risk_dollars / risk_per_contract))
    if contracts < 1:
        return 0
    return min(int(p.max_contracts), contracts)


def entry_signal_for_row(row: pd.Series, p: RMRParams) -> Tuple[bool, bool]:
    return bool(row.get("long_candidate", False)), bool(row.get("short_candidate", False))


def _max_consecutive(mask: pd.Series) -> int:
    best = 0
    cur = 0
    for v in mask.fillna(False).astype(bool).tolist():
        if v:
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return int(best)


def compute_trade_stats(trades_df: pd.DataFrame, start_capital: float) -> Tuple[pd.DataFrame, Dict[str, float]]:
    if trades_df is None or trades_df.empty:
        equity_df = pd.DataFrame(columns=["Date", "Equity"])
        stats = {
            "Trades": 0, "Win%": 0.0, "Loss%": 0.0, "Return%": 0.0, "PF": 0.0,
            "AvgTrade$": 0.0, "AvgTradePoints": 0.0, "AvgWin$": 0.0, "AvgLoss$": 0.0,
            "PayoffRatio": 0.0, "Expectancy$": 0.0, "MaxDD%": 0.0, "Sharpe": 0.0, "PnL$": 0.0,
            "LongestWinStreak": 0, "LongestLossStreak": 0, "AvgBricksInTrade": 0.0, "MedianBricksInTrade": 0.0,
            "LongTrades": 0, "ShortTrades": 0, "LongWin%": 0.0, "ShortWin%": 0.0,
            "TotalFees$": 0.0, "TotalSlippage$": 0.0, "AvgCost$": 0.0, "AvgContracts": 0.0, "MaxContracts": 0,
        }
        return equity_df, stats

    trades_df = trades_df.sort_values("ExitTime").reset_index(drop=True).copy()
    equity_df = pd.DataFrame({
        "Date": pd.to_datetime(trades_df["ExitTime"], utc=True),
        "Equity": start_capital + trades_df["PnLDollars"].cumsum(),
    })
    eq = equity_df["Equity"]
    peak = eq.cummax()
    dd = (eq / peak - 1).min() * 100.0 if len(eq) else 0.0
    gross_profit = trades_df.loc[trades_df["PnLDollars"] > 0, "PnLDollars"].sum()
    gross_loss = -trades_df.loc[trades_df["PnLDollars"] < 0, "PnLDollars"].sum()
    pf = gross_profit / gross_loss if gross_loss > 0 else np.nan
    rets = eq.pct_change().dropna()
    sharpe = float((rets.mean() / rets.std()) * np.sqrt(252)) if len(rets) > 2 and rets.std() > 0 else 0.0
    winners = trades_df[trades_df["PnLDollars"] > 0]
    losers = trades_df[trades_df["PnLDollars"] < 0]
    avg_win = float(winners["PnLDollars"].mean()) if not winners.empty else 0.0
    avg_loss = float(losers["PnLDollars"].mean()) if not losers.empty else 0.0
    win_rate = float((trades_df["PnLDollars"] > 0).mean() * 100.0)
    payoff = (avg_win / abs(avg_loss)) if avg_loss < 0 else 0.0
    expectancy = (win_rate/100.0) * avg_win + (1 - win_rate/100.0) * avg_loss
    long_trades = trades_df[trades_df["Side"] == "Long"]
    short_trades = trades_df[trades_df["Side"] == "Short"]
    stats = {
        "Trades": int(len(trades_df)),
        "Win%": win_rate,
        "Loss%": float((trades_df["PnLDollars"] < 0).mean() * 100.0),
        "Return%": float(((float(eq.iloc[-1]) / start_capital) - 1.0) * 100.0) if start_capital else 0.0,
        "PF": float(pf) if pd.notna(pf) else 0.0,
        "AvgTrade$": float(trades_df["PnLDollars"].mean()),
        "AvgTradePoints": float(trades_df["PnLPoints"].mean()),
        "AvgWin$": avg_win,
        "AvgLoss$": avg_loss,
        "PayoffRatio": float(payoff),
        "Expectancy$": float(expectancy),
        "MaxDD%": float(dd) if pd.notna(dd) else 0.0,
        "Sharpe": float(sharpe),
        "PnL$": float(trades_df["PnLDollars"].sum()),
        "TotalFees$": float(trades_df["FeesDollars"].sum()) if "FeesDollars" in trades_df.columns else 0.0,
        "TotalSlippage$": float(trades_df["SlippageDollars"].sum()) if "SlippageDollars" in trades_df.columns else 0.0,
        "AvgCost$": float(((trades_df["FeesDollars"] if "FeesDollars" in trades_df.columns else 0) + (trades_df["SlippageDollars"] if "SlippageDollars" in trades_df.columns else 0)).mean()) if len(trades_df) else 0.0,
        "LongestWinStreak": _max_consecutive(trades_df["PnLDollars"] > 0),
        "LongestLossStreak": _max_consecutive(trades_df["PnLDollars"] < 0),
        "AvgBricksInTrade": float(trades_df["BricksHeld"].mean()) if "BricksHeld" in trades_df.columns else 0.0,
        "MedianBricksInTrade": float(trades_df["BricksHeld"].median()) if "BricksHeld" in trades_df.columns else 0.0,
        "LongTrades": int(len(long_trades)),
        "ShortTrades": int(len(short_trades)),
        "LongWin%": float((long_trades["PnLDollars"] > 0).mean() * 100.0) if not long_trades.empty else 0.0,
        "ShortWin%": float((short_trades["PnLDollars"] > 0).mean() * 100.0) if not short_trades.empty else 0.0,
        "TotalFees$": float(trades_df.get("FeesDollars", pd.Series(dtype=float)).sum()),
        "TotalSlippage$": float(trades_df.get("SlippageDollars", pd.Series(dtype=float)).sum()),
        "AvgCost$": float((trades_df.get("FeesDollars", pd.Series(dtype=float)) + trades_df.get("SlippageDollars", pd.Series(dtype=float))).mean()) if len(trades_df) else 0.0,
        "AvgContracts": float(trades_df.get("Contracts", pd.Series(dtype=float)).mean()) if len(trades_df) else 0.0,
        "MaxContracts": int(trades_df.get("Contracts", pd.Series(dtype=float)).max()) if len(trades_df) else 0,
    }
    return equity_df, stats


def run_backtest(minute_df: pd.DataFrame, p: RMRParams, progress_callback=None) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, float], Dict[str, float], pd.DataFrame]:
    def _update(frac: float, msg: str):
        if progress_callback is not None:
            try:
                progress_callback(frac, msg)
            except Exception:
                pass

    _update(0.02, "Applying time window filter...")
    use_df = session_filter(minute_df, p.timezone_str, p.session_start_hhmm, p.session_end_hhmm)
    if use_df.empty:
        raise ValueError("No rows left after time-window filter.")

    _update(0.10, f"Building Renko bricks from {len(use_df):,} minute bars...")
    renko = build_renko_close_only(use_df, p.brick_size)
    if renko.empty:
        raise ValueError("No Renko bricks were created for this brick size / date range.")

    _update(0.25, f"Built {len(renko):,} Renko bricks. Calculating indicator frame...")
    frame = build_indicator_frame(renko, p)
    if frame.empty:
        raise ValueError("Indicator frame is empty.")
    frame["TradeDate"] = pd.to_datetime(frame["Date"], utc=True).dt.tz_convert(p.timezone_str).dt.date

    higher_alignment = pd.DataFrame()
    higher_frame = pd.DataFrame()
    if p.use_higher_speed_filter:
        higher_frame = build_higher_filter_alignment(use_df, p, progress_callback=_update)
        if not higher_frame.empty:
            higher_alignment = align_higher_frame_to_lower(frame, higher_frame)
            for col in higher_alignment.columns:
                if col != "Date":
                    frame[col] = higher_alignment[col].values
        else:
            frame["hf_long_setup_active"] = False
            frame["hf_short_setup_active"] = False
            frame["hf_long_direction_ok"] = False
            frame["hf_short_direction_ok"] = False
            frame["hf_score_ok"] = False
            frame["hf_combined_score"] = np.nan
            frame["hf_direction_bias"] = "neutral"
    else:
        frame["hf_long_setup_active"] = True
        frame["hf_short_setup_active"] = True
        frame["hf_long_direction_ok"] = True
        frame["hf_short_direction_ok"] = True
        frame["hf_score_ok"] = True
        frame["hf_combined_score"] = np.nan
        frame["hf_direction_bias"] = "neutral"

    _update(0.40, "Building signal diagnostics...")
    frame["score_ok"] = frame["combined_score"] >= float(p.score_threshold)
    frame["stretch_ok"] = frame["stretch_score"] >= float(p.min_stretch_score)
    frame["regime_ok"] = frame["regime_score"] >= float(p.min_regime_score)
    frame["speed_ok"] = frame["speed_score"] >= float(p.min_speed_score)
    frame["min_filters_ok"] = frame["stretch_ok"] & frame["regime_ok"] & frame["speed_ok"]
    frame["long_bias_ok"] = (frame["direction_bias"] == "long_reversion") & (frame["downside_stretch_score"] >= float(p.direction_threshold))
    frame["short_bias_ok"] = (frame["direction_bias"] == "short_reversion") & (frame["upside_stretch_score"] >= float(p.direction_threshold))

    if p.timing_mode == "none":
        frame["long_time_ok"] = True
        frame["short_time_ok"] = True
    elif p.timing_mode == "zscore_reentry":
        frame["long_time_ok"] = frame["zscore_reenter_from_low"].fillna(False)
        frame["short_time_ok"] = frame["zscore_reenter_from_high"].fillna(False)
    elif p.timing_mode == "rsi_exit_extreme":
        frame["long_time_ok"] = frame["rsi_exit_low"].fillna(False)
        frame["short_time_ok"] = frame["rsi_exit_high"].fillna(False)
    elif p.timing_mode == "mean_cross":
        frame["long_time_ok"] = frame["mean_cross_up"].fillna(False)
        frame["short_time_ok"] = frame["mean_cross_down"].fillna(False)
    elif p.timing_mode == "opposite_brick":
        frame["long_time_ok"] = frame["opposite_brick"].fillna(False) & (frame["Direction"] == 1)
        frame["short_time_ok"] = frame["opposite_brick"].fillna(False) & (frame["Direction"] == -1)
    elif p.timing_mode == "zscore_ma_cross":
        frame["long_time_ok"] = frame["zscore_ma_cross_up"].fillna(False)
        frame["short_time_ok"] = frame["zscore_ma_cross_down"].fillna(False)
    else:
        raise ValueError(f"Unknown timing_mode: {p.timing_mode}")

    long_gate = pd.Series(True, index=frame.index)
    short_gate = pd.Series(True, index=frame.index)
    if p.use_combined_gate:
        long_gate &= frame["score_ok"]
        short_gate &= frame["score_ok"]
    if p.use_direction_gate:
        long_gate &= frame["long_bias_ok"]
        short_gate &= frame["short_bias_ok"]
    if p.use_stretch_gate:
        long_gate &= frame["stretch_ok"]
        short_gate &= frame["stretch_ok"]
    if p.use_regime_gate:
        long_gate &= frame["regime_ok"]
        short_gate &= frame["regime_ok"]
    if p.use_speed_gate:
        long_gate &= frame["speed_ok"]
        short_gate &= frame["speed_ok"]

    if p.use_higher_speed_filter:
        hf_mode = str(p.higher_filter_mode)
        if hf_mode == "direction_only":
            long_gate &= frame["hf_long_direction_ok"].fillna(False)
            short_gate &= frame["hf_short_direction_ok"].fillna(False)
        elif hf_mode == "setup_only":
            long_gate &= frame["hf_long_setup_active"].fillna(False)
            short_gate &= frame["hf_short_setup_active"].fillna(False)
        elif hf_mode == "combined_only":
            long_gate &= frame["hf_score_ok"].fillna(False)
            short_gate &= frame["hf_score_ok"].fillna(False)
        elif hf_mode == "direction_plus_combined":
            long_gate &= frame["hf_long_direction_ok"].fillna(False) & frame["hf_score_ok"].fillna(False)
            short_gate &= frame["hf_short_direction_ok"].fillna(False) & frame["hf_score_ok"].fillna(False)
        else:
            long_gate &= frame["hf_long_direction_ok"].fillna(False) & frame["hf_long_setup_active"].fillna(False)
            short_gate &= frame["hf_short_direction_ok"].fillna(False) & frame["hf_short_setup_active"].fillna(False)

    frame["long_gate_ok"] = long_gate
    frame["short_gate_ok"] = short_gate

    if p.strategy_mode == "combined_score":
        base_long = long_gate
        base_short = short_gate
        if p.entry_framework == "combined_score_only":
            frame["long_candidate"] = base_long
            frame["short_candidate"] = base_short
            frame["long_setup_active"] = base_long
            frame["short_setup_active"] = base_short
        elif p.entry_framework == "combined_plus_timing_same_brick":
            frame["long_candidate"] = base_long & frame["long_time_ok"]
            frame["short_candidate"] = base_short & frame["short_time_ok"]
            frame["long_setup_active"] = base_long
            frame["short_setup_active"] = base_short
        else:
            lookback = max(1, int(p.setup_lookback_bricks))
            frame["long_setup_active"] = base_long.rolling(lookback, min_periods=1).max().fillna(0).astype(bool)
            frame["short_setup_active"] = base_short.rolling(lookback, min_periods=1).max().fillna(0).astype(bool)
            frame["long_candidate"] = frame["long_setup_active"] & frame["long_time_ok"]
            frame["short_candidate"] = frame["short_setup_active"] & frame["short_time_ok"]
    elif p.strategy_mode == "zscore_ma_cross":
        core_long = frame["zscore_recent_extreme_low"].fillna(False) & frame["zscore_ma_cross_up"].fillna(False)
        core_short = frame["zscore_recent_extreme_high"].fillna(False) & frame["zscore_ma_cross_down"].fillna(False)
        base_long = core_long & long_gate
        base_short = core_short & short_gate
        frame["long_setup_active"] = base_long
        frame["short_setup_active"] = base_short
        frame["long_candidate"] = base_long
        frame["short_candidate"] = base_short
    else:
        raise ValueError(f"Unknown strategy_mode: {p.strategy_mode}")

    if p.fresh_signal_only:
        frame["long_candidate"] = frame["long_candidate"] & (~frame["long_candidate"].shift(1).fillna(False))
        frame["short_candidate"] = frame["short_candidate"] & (~frame["short_candidate"].shift(1).fillna(False))

    diagnostics = {
        "renko_bricks": int(len(frame)),
        "score_ok_bars": int(frame["score_ok"].sum()),
        "long_gate_ok_bars": int(frame["long_gate_ok"].sum()),
        "short_gate_ok_bars": int(frame["short_gate_ok"].sum()),
        "long_candidates": int(frame["long_candidate"].sum()),
        "short_candidates": int(frame["short_candidate"].sum()),
        "max_combined": float(frame["combined_score"].max()) if frame["combined_score"].notna().any() else np.nan,
        "p95_combined": float(frame["combined_score"].quantile(0.95)) if frame["combined_score"].notna().any() else np.nan,
        "long_setup_active_bars": int(frame["long_setup_active"].sum()),
        "short_setup_active_bars": int(frame["short_setup_active"].sum()),
        "use_higher_speed_filter": bool(p.use_higher_speed_filter),
        "higher_long_setup_active_bars": int(frame["hf_long_setup_active"].sum()) if "hf_long_setup_active" in frame.columns else 0,
        "higher_short_setup_active_bars": int(frame["hf_short_setup_active"].sum()) if "hf_short_setup_active" in frame.columns else 0,
        "higher_long_direction_ok_bars": int(frame["hf_long_direction_ok"].sum()) if "hf_long_direction_ok" in frame.columns else 0,
        "higher_short_direction_ok_bars": int(frame["hf_short_direction_ok"].sum()) if "hf_short_direction_ok" in frame.columns else 0,
        "strategy_mode": p.strategy_mode,
        "entry_framework": p.entry_framework,
        "fresh_signal_only": bool(p.fresh_signal_only),
        "cooldown_bricks": int(p.cooldown_bricks),
    }

    _update(0.60, "Scanning signals and simulating trades...")
    trades = []
    pos = 0
    entry_price = np.nan
    entry_score = np.nan
    entry_time = None
    entry_bias = ""
    entry_contracts = 0
    entry_equity = float(p.start_capital)
    realized_equity = float(p.start_capital)
    stop_price = np.nan
    target_price = np.nan
    bricks_in_trade = 0
    daily_flag = {}
    cooldown_remaining = 0
    total_rows = len(frame)
    heartbeat = max(200, total_rows // 25)

    for i, (_, row) in enumerate(frame.iterrows(), start=1):
        if i == 1 or i % heartbeat == 0 or i == total_rows:
            _update(0.60 + 0.35 * (i / max(1, total_rows)), f"Scanning signals... {i:,}/{total_rows:,} Renko rows")
        ts = row["Date"]
        price_raw = float(row["Close"])
        trade_date = row["TradeDate"]

        if pos == 0:
            if cooldown_remaining > 0:
                cooldown_remaining -= 1
                continue
            if p.one_trade_per_day and daily_flag.get(trade_date, False):
                continue
            long_ok, short_ok = entry_signal_for_row(row, p)
            if p.side_mode == "long_only":
                short_ok = False
            elif p.side_mode == "short_only":
                long_ok = False
            if long_ok and short_ok:
                long_strength = float(row.get("downside_stretch_score", 0.0))
                short_strength = float(row.get("upside_stretch_score", 0.0))
                short_ok = short_strength > long_strength
                long_ok = not short_ok
            if not long_ok and not short_ok:
                continue
            pos = 1 if long_ok else -1
            entry_price = float(price_raw)
            entry_score = float(row.get("combined_score", np.nan))
            entry_time = ts
            entry_bias = row.get("direction_bias", "")
            stop_dist = p.stop_bricks * p.brick_size if p.stop_bricks > 0 else None
            target_dist = p.target_bricks * p.brick_size if p.target_bricks > 0 else None
            sizing_equity = effective_equity_for_sizing(realized_equity, p.start_capital, p.compound_equity)
            entry_contracts = contracts_for_trade(p, sizing_equity=sizing_equity, stop_distance_points=stop_dist)
            if entry_contracts <= 0:
                pos = 0
                entry_price = np.nan
                entry_score = np.nan
                entry_time = None
                entry_bias = ""
                continue
            entry_equity = sizing_equity
            stop_price = entry_price - stop_dist if (stop_dist is not None and pos == 1) else (entry_price + stop_dist if stop_dist is not None else np.nan)
            target_price = entry_price + target_dist if (target_dist is not None and pos == 1) else (entry_price - target_dist if target_dist is not None else np.nan)
            bricks_in_trade = 0
            daily_flag[trade_date] = True
            continue

        bricks_in_trade += 1
        exit_reason = None
        if pos == 1:
            if np.isfinite(stop_price) and price_raw <= stop_price:
                exit_reason = "stop_hit"
            elif np.isfinite(target_price) and price_raw >= target_price:
                exit_reason = "target_hit"
            elif p.exit_mode == "zscore_to_zero" and safe_float(row.get("zscore"), np.nan) >= 0:
                exit_reason = "zscore_to_zero"
            elif p.exit_mode == "mean_touch" and pd.notna(row.get("mean")) and price_raw >= float(row.get("mean")):
                exit_reason = "mean_touch"
            elif p.exit_mode == "opposite_bias" and row.get("direction_bias") == "short_reversion":
                exit_reason = "opposite_bias"
            elif p.exit_mode == "zscore_ma_cross_back" and bool(row.get("zscore_ma_cross_down", False)):
                exit_reason = "zscore_ma_cross_back"
            elif bricks_in_trade >= int(p.max_bricks_in_trade):
                exit_reason = "max_bricks"
        elif pos == -1:
            if np.isfinite(stop_price) and price_raw >= stop_price:
                exit_reason = "stop_hit"
            elif np.isfinite(target_price) and price_raw <= target_price:
                exit_reason = "target_hit"
            elif p.exit_mode == "zscore_to_zero" and safe_float(row.get("zscore"), np.nan) <= 0:
                exit_reason = "zscore_to_zero"
            elif p.exit_mode == "mean_touch" and pd.notna(row.get("mean")) and price_raw <= float(row.get("mean")):
                exit_reason = "mean_touch"
            elif p.exit_mode == "opposite_bias" and row.get("direction_bias") == "long_reversion":
                exit_reason = "opposite_bias"
            elif p.exit_mode == "zscore_ma_cross_back" and bool(row.get("zscore_ma_cross_up", False)):
                exit_reason = "zscore_ma_cross_back"
            elif bricks_in_trade >= int(p.max_bricks_in_trade):
                exit_reason = "max_bricks"

        if exit_reason is None:
            continue
        exit_price = float(price_raw)
        pnl_points = (exit_price - entry_price) * pos
        gross_pnl_dollars = pnl_points * p.point_value * int(entry_contracts)
        fees_dollars = round_turn_fees_dollars(int(entry_contracts), p.fee_per_side_dollars)
        slippage_dollars = round_turn_slippage_dollars(int(entry_contracts), p.point_value, p.slippage_points_per_side)
        pnl_dollars = gross_pnl_dollars - fees_dollars - slippage_dollars
        ret_pct = (pnl_dollars / entry_equity) * 100.0 if entry_equity else 0.0
        trades.append({
            "EntryTime": entry_time,
            "ExitTime": ts,
            "Side": "Long" if pos == 1 else "Short",
            "EntryPrice": entry_price,
            "ExitPrice": exit_price,
            "EntryCombinedScore": entry_score,
            "EntryBias": entry_bias,
            "EntryEquity": entry_equity,
            "Contracts": int(entry_contracts),
            "ExitReason": exit_reason,
            "BricksHeld": bricks_in_trade,
            "PnLPoints": pnl_points,
            "GrossPnLDollars": gross_pnl_dollars,
            "FeesDollars": fees_dollars,
            "SlippageDollars": slippage_dollars,
            "PnLDollars": pnl_dollars,
            "NetReturnPct": ret_pct,
        })
        realized_equity += pnl_dollars
        pos = 0
        entry_price = np.nan
        entry_score = np.nan
        entry_time = None
        entry_bias = ""
        stop_price = np.nan
        target_price = np.nan
        bricks_in_trade = 0
        cooldown_remaining = max(0, int(p.cooldown_bricks))

    if pos != 0 and entry_time is not None and not frame.empty:
        row = frame.iloc[-1]
        price_raw = float(row["Close"])
        ts = row["Date"]
        exit_price = float(price_raw)
        pnl_points = (exit_price - entry_price) * pos
        gross_pnl_dollars = pnl_points * p.point_value * int(entry_contracts)
        fees_dollars = round_turn_fees_dollars(int(entry_contracts), p.fee_per_side_dollars)
        slippage_dollars = round_turn_slippage_dollars(int(entry_contracts), p.point_value, p.slippage_points_per_side)
        pnl_dollars = gross_pnl_dollars - fees_dollars - slippage_dollars
        ret_pct = (pnl_dollars / entry_equity) * 100.0 if entry_equity else 0.0
        trades.append({
            "EntryTime": entry_time,
            "ExitTime": ts,
            "Side": "Long" if pos == 1 else "Short",
            "EntryPrice": entry_price,
            "ExitPrice": exit_price,
            "EntryCombinedScore": entry_score,
            "EntryBias": entry_bias,
            "EntryEquity": entry_equity,
            "Contracts": int(entry_contracts),
            "ExitReason": "end_of_test",
            "BricksHeld": bricks_in_trade,
            "PnLPoints": pnl_points,
            "GrossPnLDollars": gross_pnl_dollars,
            "FeesDollars": fees_dollars,
            "SlippageDollars": slippage_dollars,
            "PnLDollars": pnl_dollars,
            "NetReturnPct": ret_pct,
        })
        realized_equity += pnl_dollars

    trades_df = pd.DataFrame(trades)
    equity_df, stats = compute_trade_stats(trades_df, p.start_capital)
    if trades_df.empty:
        _update(1.0, "Finished: no trades generated.")
    else:
        _update(1.0, f"Finished: {len(trades_df)} trades.")
    return trades_df, equity_df, frame, stats, diagnostics, higher_frame


def run_sweep(minute_df: pd.DataFrame, base_params: RMRParams, sweep_config: Dict[str, List], progress_callback=None) -> pd.DataFrame:
    keys = list(sweep_config.keys())
    values = [v if len(v) > 0 else [getattr(base_params, k)] for k, v in sweep_config.items()]
    rows = []
    combos = list(itertools.product(*values))
    total = len(combos)
    for i, combo in enumerate(combos, start=1):
        if progress_callback is not None:
            progress_callback(i - 1, total)
        params = replace(base_params)
        combo_map = dict(zip(keys, combo))
        for k, v in combo_map.items():
            setattr(params, k, v)
        try:
            trades_df, equity_df, _, stats, diagnostics, _ = run_backtest(minute_df, params)
            rows.append({**combo_map, **stats, "Trades": int(stats["Trades"])})
        except Exception as exc:
            rows.append({**combo_map, "Trades": 0, "Return%": np.nan, "PF": np.nan, "Sharpe": np.nan, "Error": str(exc)})
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    sort_col = "Sharpe" if "Sharpe" in out.columns else out.columns[-1]
    return out.sort_values(sort_col, ascending=False, na_position="last").reset_index(drop=True)

@st.cache_data(show_spinner=False, ttl=1800)
def fetch_databento_1m_cached(dataset: str, symbol: str, start_date, end_date, key: str) -> pd.DataFrame:
    return fetch_databento_1m(dataset=dataset, symbol=symbol, start_date=start_date, end_date=end_date, key=key)


# ------------------------------------------------------------
# Plots
# ------------------------------------------------------------

def recent_slice(df: pd.DataFrame, bars: int) -> pd.DataFrame:
    if df is None or df.empty:
        return df.copy()
    bars = max(50, int(bars))
    return df.tail(bars).copy()


def add_gapless_xaxis(fig: go.Figure):
    fig.update_xaxes(type="category")
    return fig


def plot_research_overview(frame: pd.DataFrame, bars: int, title: str = "WTI Renko Mean Reversion Overview") -> go.Figure:
    ds = recent_slice(frame, bars).copy()
    if ds.empty:
        return go.Figure()

    x = ds["BrickIndex"] if "BrickIndex" in ds.columns else pd.RangeIndex(start=1, stop=len(ds) + 1, step=1)
    hover_dates = pd.to_datetime(ds["Date"], utc=True).dt.strftime("%Y-%m-%d %H:%M UTC") if "Date" in ds.columns else pd.Series([""] * len(ds))
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=[0.50, 0.22, 0.28])

    open_vals = ds["Open"] if "Open" in ds.columns else ds["Close"].shift(1).fillna(ds["Close"])
    high_vals = ds["High"] if "High" in ds.columns else pd.concat([open_vals, ds["Close"]], axis=1).max(axis=1)
    low_vals = ds["Low"] if "Low" in ds.columns else pd.concat([open_vals, ds["Close"]], axis=1).min(axis=1)

    fig.add_trace(
        go.Candlestick(
            x=x,
            open=open_vals,
            high=high_vals,
            low=low_vals,
            close=ds["Close"],
            name="Renko Blocks",
            customdata=np.column_stack([hover_dates]),
            hovertemplate=(
                "Brick %{x}<br>"
                "Time %{customdata[0]}<br>"
                "Open %{open:.2f}<br>"
                "High %{high:.2f}<br>"
                "Low %{low:.2f}<br>"
                "Close %{close:.2f}<extra></extra>"
            ),
        ),
        row=1,
        col=1,
    )
    fig.add_trace(go.Scatter(x=x, y=ds["mean"], mode="lines", name="Rolling Mean", line=dict(width=2)), row=1, col=1)
    fig.add_trace(go.Scatter(x=x, y=ds["zscore"], mode="lines", name="Z-score", line=dict(width=2)), row=2, col=1)
    if "zscore_ma" in ds.columns:
        fig.add_trace(go.Scatter(x=x, y=ds["zscore_ma"], mode="lines", name="Z-score MA", line=dict(width=2, dash="dot")), row=2, col=1)
    fig.add_hline(y=2, line_dash="dash", row=2, col=1)
    fig.add_hline(y=-2, line_dash="dash", row=2, col=1)
    fig.add_hline(y=0, line_dash="dot", row=2, col=1)
    fig.add_trace(go.Scatter(x=x, y=ds["combined_score"], mode="lines", name="Combined Score", line=dict(width=2)), row=3, col=1)
    fig.add_trace(go.Scatter(x=x, y=ds["stretch_score"], mode="lines", name="Stretch", line=dict(width=1.8)), row=3, col=1)
    fig.add_trace(go.Scatter(x=x, y=ds["regime_score"], mode="lines", name="Regime", line=dict(width=1.8)), row=3, col=1)
    fig.add_trace(go.Scatter(x=x, y=ds["speed_score"], mode="lines", name="Speed", line=dict(width=1.8)), row=3, col=1)
    fig.update_layout(height=920, template="plotly_dark", title=title)
    fig.update_xaxes(rangeslider_visible=False, title_text="Renko Brick #", type="linear")
    fig.update_yaxes(title_text="Price", row=1, col=1)
    fig.update_yaxes(title_text="Z-score", row=2, col=1)
    fig.update_yaxes(title_text="Score", row=3, col=1, range=[0, 100])
    return fig


def plot_dual_speed_overview(lower_frame: pd.DataFrame, higher_frame: pd.DataFrame, lower_bars: int, higher_bars: int) -> tuple[go.Figure, go.Figure]:
    lower_title = f"Execution Renko ({safe_float(lower_frame['brick_size'].iloc[-1], np.nan):.3f})" if lower_frame is not None and not lower_frame.empty and 'brick_size' in lower_frame.columns else "Execution Renko"
    higher_title = f"Higher Filter Renko ({safe_float(higher_frame['brick_size'].iloc[-1], np.nan):.3f})" if higher_frame is not None and not higher_frame.empty and 'brick_size' in higher_frame.columns else "Higher Filter Renko"
    return (
        plot_research_overview(lower_frame, lower_bars, title=lower_title),
        plot_research_overview(higher_frame, higher_bars, title=higher_title),
    )


def plot_equity_and_trades(equity_df: pd.DataFrame, trades_df: pd.DataFrame) -> go.Figure:
    fig = make_subplots(rows=3, cols=1, shared_xaxes=False, vertical_spacing=0.09, row_heights=[0.46, 0.24, 0.30])
    if equity_df is not None and not equity_df.empty:
        fig.add_trace(go.Scatter(x=equity_df["Date"], y=equity_df["Equity"], mode="lines", name="Equity", line=dict(width=2)), row=1, col=1)
    if trades_df is not None and not trades_df.empty:
        pnl = trades_df["PnLDollars"].astype(float)
        colors = np.where(pnl >= 0, "#00CC96", "#EF553B")
        fig.add_trace(go.Bar(x=np.arange(1, len(trades_df) + 1), y=pnl, name="Per-trade PnL $", marker_color=colors, showlegend=False), row=2, col=1)
        pos = trades_df[trades_df["PnLDollars"] >= 0]["PnLDollars"]
        neg = trades_df[trades_df["PnLDollars"] < 0]["PnLDollars"]
        if not pos.empty:
            fig.add_trace(go.Histogram(x=pos, name="Winning trades", marker_color="#00CC96", opacity=0.75, nbinsx=25), row=3, col=1)
        if not neg.empty:
            fig.add_trace(go.Histogram(x=neg, name="Losing trades", marker_color="#EF553B", opacity=0.75, nbinsx=25), row=3, col=1)
        fig.update_layout(barmode="overlay")
    fig.update_layout(height=900, template="plotly_dark", title="Equity Curve, Per-Trade PnL, and Distribution")
    fig.update_yaxes(title_text="Equity", row=1, col=1)
    fig.update_yaxes(title_text="Trade PnL $", row=2, col=1)
    fig.update_yaxes(title_text="Count", row=3, col=1)
    fig.update_xaxes(title_text="Trade #", row=2, col=1)
    fig.update_xaxes(title_text="PnL $ bins", row=3, col=1)
    return fig

# ------------------------------------------------------------
# App
# ------------------------------------------------------------

def metric_label_from_score(score: float) -> str:
    if pd.isna(score):
        return "n/a"
    if score >= 75:
        return "strong"
    if score >= 55:
        return "workable"
    if score >= 40:
        return "mixed"
    return "weak"


def render_stat_cards(stats: Dict[str, float]):
    r1 = st.columns(6)
    r1[0].metric("Trades", f"{int(stats.get('Trades', 0))}")
    r1[1].metric("Win%", f"{stats.get('Win%', 0.0):.1f}")
    r1[2].metric("Return%", f"{stats.get('Return%', 0.0):.2f}")
    r1[3].metric("PnL$", f"{stats.get('PnL$', 0.0):,.0f}")
    r1[4].metric("PF", f"{stats.get('PF', 0.0):.2f}")
    r1[5].metric("Sharpe", f"{stats.get('Sharpe', 0.0):.2f}")

    r2 = st.columns(6)
    r2[0].metric("Avg Win $", f"{stats.get('AvgWin$', 0.0):,.0f}")
    r2[1].metric("Avg Loss $", f"{stats.get('AvgLoss$', 0.0):,.0f}")
    r2[2].metric("Payoff", f"{stats.get('PayoffRatio', 0.0):.2f}")
    r2[3].metric("Expectancy $", f"{stats.get('Expectancy$', 0.0):,.0f}")
    r2[4].metric("MaxDD%", f"{stats.get('MaxDD%', 0.0):.2f}")
    r2[5].metric("Avg Bricks", f"{stats.get('AvgBricksInTrade', 0.0):.1f}")

    r3 = st.columns(6)
    r3[0].metric("Longest win streak", f"{int(stats.get('LongestWinStreak', 0))}")
    r3[1].metric("Longest loss streak", f"{int(stats.get('LongestLossStreak', 0))}")
    r3[2].metric("Long trades", f"{int(stats.get('LongTrades', 0))}")
    r3[3].metric("Short trades", f"{int(stats.get('ShortTrades', 0))}")
    r3[4].metric("Long Win%", f"{stats.get('LongWin%', 0.0):.1f}")
    r3[5].metric("Short Win%", f"{stats.get('ShortWin%', 0.0):.1f}")


def app():
    st.set_page_config(page_title=APP_TITLE, layout="wide")
    st.title(APP_TITLE)
    st.caption("Multi-market futures Renko mean-reversion research tool using 1-minute Databento data, with switchable combined-score and Z-score-MA engines, independent filter gates, optional higher-speed Renko filter logic, timing triggers, sizing controls, and sweep optimization.")

    databento_key, key_source = autodiscover_databento_key()

    if "market_preset" not in st.session_state:
        st.session_state["market_preset"] = "CL - WTI Crude Oil"
    if "applied_market_preset" not in st.session_state:
        st.session_state["applied_market_preset"] = None

    def _apply_market_preset_state() -> None:
        preset_name = st.session_state.get("market_preset", "CL - WTI Crude Oil")
        preset = MARKET_PRESETS.get(preset_name, MARKET_PRESETS["CL - WTI Crude Oil"])
        if preset_name == "Custom / manual":
            st.session_state["applied_market_preset"] = preset_name
            return
        st.session_state["dataset"] = preset["dataset"]
        st.session_state["symbol"] = preset["symbol"]
        st.session_state["point_value"] = float(preset["point_value"])
        st.session_state["brick_size"] = float(preset["default_brick"])
        st.session_state["higher_filter_brick_size"] = float(max(preset["default_brick"], 0.10))
        st.session_state["sweep_brick_sizes"] = preset["brick_sweep"]
        st.session_state["fee_per_side_dollars"] = float(preset["fee_per_side_dollars"])
        st.session_state["slippage_points_per_side"] = float(preset["slippage_points_per_side"])
        st.session_state["applied_market_preset"] = preset_name

    if st.session_state.get("applied_market_preset") != st.session_state.get("market_preset"):
        _apply_market_preset_state()

    with st.sidebar:
        st.header("Market / data")
        if databento_key:
            st.success("Databento key auto-loaded")
            st.caption(f"Source: {key_source}")
        else:
            st.error("No Databento key found")

        market_preset = st.selectbox(
            "Market preset",
            list(MARKET_PRESETS.keys()),
            key="market_preset",
            on_change=_apply_market_preset_state,
            help="Choose a preset market to auto-fill symbol, point value, default brick suggestion, and baseline cost assumptions.",
        )
        preset = MARKET_PRESETS.get(market_preset, MARKET_PRESETS["CL - WTI Crude Oil"])
        st.caption(preset.get("notes", ""))

        dataset = st.text_input("Dataset", key="dataset")
        symbol = st.text_input("Primary symbol", key="symbol")
        start_date = st.date_input("Start date", value=pd.Timestamp("2025-01-01").date())
        end_date = st.date_input("End date", value=pd.Timestamp.utcnow().date())
        timezone_str = st.selectbox("Time zone for trading window", ["America/New_York", "UTC", "Europe/London"], index=0)
        session_start_hhmm = st.text_input("Trading window start (HH:MM)", value="00:00")
        session_end_hhmm = st.text_input("Trading window end (HH:MM)", value="23:59")
        recent_bars = st.slider("Recent Renko bars to display", min_value=100, max_value=1200, value=300, step=50)

        st.header("Sizing")
        start_capital = st.number_input("Start capital ($)", min_value=100.0, value=float(st.session_state.get("start_capital", 100000.0)), step=1000.0, format="%.2f", key="start_capital")
        point_value = st.number_input("Point value ($ per 1.0 point)", min_value=0.01, value=float(st.session_state.get("point_value", preset["point_value"])), step=0.01, key="point_value")
        sizing_mode = st.selectbox("Sizing mode", ["fixed_contracts", "risk_percent_equity"], index=0)
        fixed_contracts = st.number_input("Fixed contracts", min_value=1, value=1, step=1, disabled=(sizing_mode != "fixed_contracts"))
        risk_per_trade_pct = st.number_input("Risk per trade (% equity)", min_value=0.01, value=1.00, step=0.10, format="%.2f", disabled=(sizing_mode != "risk_percent_equity"))
        max_contracts = st.number_input("Max contracts", min_value=1, value=10, step=1, disabled=(sizing_mode != "risk_percent_equity"))
        compound_equity = st.checkbox("Compound equity", value=True, disabled=(sizing_mode != "risk_percent_equity"))

        st.header("Renko / strategy")
        brick_size = st.number_input("Brick size", min_value=0.00001, value=float(st.session_state.get("brick_size", preset["default_brick"])), step=0.01, format="%.5f", key="brick_size")
        side_mode = st.selectbox("Side mode", ["both", "long_only", "short_only"], index=0)
        strategy_mode = st.selectbox("Strategy mode", ["combined_score", "zscore_ma_cross"], index=0, help="combined_score = use the bucketed score engine directly. zscore_ma_cross = use Z-score vs its own MA as the primary entry engine, then optionally gate it with combined/direction/stretch/regime/speed filters.")
        entry_framework = st.selectbox("Combined-score entry framework", ["setup_window_then_timing", "combined_plus_timing_same_brick", "combined_score_only"], index=0, help="combined_score_only = direct state-based entry. combined_plus_timing_same_brick = threshold + timing on the same brick. setup_window_then_timing = keep the setup active for a few bricks and wait for the trigger.")
        timing_mode = st.selectbox("Timing trigger", ["zscore_reentry", "rsi_exit_extreme", "mean_cross", "opposite_brick", "zscore_ma_cross", "none"], index=0)
        exit_mode = st.selectbox("Exit mode", ["zscore_to_zero", "mean_touch", "opposite_bias", "zscore_ma_cross_back"], index=0)
        score_threshold = st.slider("Combined score threshold", min_value=0, max_value=100, value=50)
        direction_threshold = st.slider("Direction-bias threshold", min_value=0, max_value=100, value=45)
        setup_lookback_bricks = st.slider("Setup lookback bricks", min_value=1, max_value=20, value=6, help="Only used by setup_window_then_timing.")
        zscore_ma_extreme_lookback = st.slider("Z-score MA extreme lookback", min_value=1, max_value=20, value=6, help="For zscore_ma_cross mode, require an extreme to have occurred within this many bricks.")
        fresh_signal_only = st.checkbox("Fresh signal only", value=True, help="Only fire a new entry when the candidate turns from false to true. This cuts down repeated entries while a condition stays active.")
        cooldown_bricks = st.number_input("Cooldown bricks after exit", min_value=0, value=0, step=1, help="Skip new entries for this many Renko bricks after a trade closes.")
        stop_bricks = st.number_input("Stop in bricks", min_value=0.0, value=4.0, step=0.5)
        target_bricks = st.number_input("Target in bricks", min_value=0.0, value=4.0, step=0.5)
        max_bricks_in_trade = st.number_input("Max bricks in trade", min_value=1, value=20, step=1)
        one_trade_per_day = st.checkbox("Max one trade per day", value=False)

        st.header("Indicator settings")
        mean_window = st.slider("Price mean window", min_value=5, max_value=100, value=20)
        z_window = st.slider("Z-score window", min_value=10, max_value=200, value=40)
        zscore_ma_length = st.slider("Z-score MA length", min_value=2, max_value=100, value=20)
        bb_window = st.slider("Bollinger window", min_value=10, max_value=100, value=20)
        bb_std = st.number_input("Bollinger stdev", min_value=0.5, max_value=4.0, value=2.0, step=0.1)
        rsi_length = st.slider("RSI length", min_value=2, max_value=20, value=2)
        acf_window = st.slider("Lag-1 ACF window", min_value=10, max_value=100, value=30)
        stat_window = st.slider("Stat window", min_value=30, max_value=300, value=80)
        stat_stride = st.slider("Heavy-stat stride (speed vs precision)", min_value=1, max_value=20, value=5)
        hurst_max_lag = st.slider("Hurst max lag", min_value=5, max_value=50, value=20)
        vr_lag = st.slider("Variance ratio lag", min_value=2, max_value=20, value=5)
        half_life_cap = st.slider("Half-life cap for speed scoring", min_value=5, max_value=100, value=20)
        z_extreme = st.slider("Z-score extreme level", min_value=1.0, max_value=4.0, value=2.0, step=0.1)
        z_trigger_high = st.slider("Z-score re-entry / trigger level", min_value=0.5, max_value=4.0, value=2.0, step=0.1)
        rsi_overbought = st.slider("RSI overbought", min_value=50, max_value=99, value=80)
        rsi_oversold = st.slider("RSI oversold", min_value=1, max_value=50, value=20)
        st.subheader("Optional filter gates")
        use_combined_gate = st.checkbox("Require combined-score gate", value=True)
        use_direction_gate = st.checkbox("Require direction-bias gate", value=True)
        use_stretch_gate = st.checkbox("Require stretch floor", value=False)
        min_stretch_score = st.slider("Stretch floor", min_value=0, max_value=100, value=0)
        use_regime_gate = st.checkbox("Require regime floor", value=False)
        min_regime_score = st.slider("Regime floor", min_value=0, max_value=100, value=0)
        use_speed_gate = st.checkbox("Require speed floor", value=False)
        min_speed_score = st.slider("Speed floor", min_value=0, max_value=100, value=0)
        st.caption("Turn these gates on or off to isolate pieces of the model or combine them into a stronger stack. Higher stride = faster runs but slightly less precise heavy statistics.")

        st.subheader("Higher-speed filter")
        use_higher_speed_filter = st.checkbox("Use higher-speed Renko filter", value=False, help="Example: use 0.10 Renko as the filter and 0.05 Renko as the execution engine.")
        higher_filter_brick_size = st.number_input("Higher filter brick size", min_value=0.00001, value=float(st.session_state.get("higher_filter_brick_size", max(float(brick_size), 0.10))), step=0.01, format="%.5f", key="higher_filter_brick_size")
        higher_filter_setup_mode = st.selectbox("Higher filter setup source", ["zscore_ma_cross", "combined_score"], index=0, help="How the higher-speed filter decides that a valid setup exists.")
        higher_filter_mode = st.selectbox("Higher filter mode", ["direction_plus_setup", "direction_only", "setup_only", "combined_only", "direction_plus_combined"], index=0)
        higher_filter_validity_mode = st.selectbox(
            "Higher filter validity",
            ["until_opposite_cross", "fixed_window"],
            index=0,
            help="until_opposite_cross keeps the higher setup active until the higher z-score MA crosses back the other way. fixed_window expires it after a chosen number of higher-filter bars."
        )
        if higher_filter_validity_mode == "fixed_window":
            higher_filter_setup_lookback = st.slider("Higher filter setup lookback", min_value=1, max_value=20, value=6)
        else:
            higher_filter_setup_lookback = int(st.session_state.get("higher_filter_setup_lookback", 6))
            st.caption("Higher setup stays active until the opposite higher z-score MA cross invalidates it.")
        higher_filter_score_threshold = st.slider("Higher filter score threshold", min_value=0, max_value=100, value=50)
        higher_filter_direction_threshold = st.slider("Higher filter direction threshold", min_value=0, max_value=100, value=45)

        st.subheader("Costs")
        fee_per_side_dollars = st.number_input("Fee per side ($ per contract)", min_value=0.0, value=float(st.session_state.get("fee_per_side_dollars", preset["fee_per_side_dollars"])), step=0.25, key="fee_per_side_dollars")
        slippage_points_per_side = st.number_input("Slippage per side (points)", min_value=0.0, value=float(st.session_state.get("slippage_points_per_side", preset["slippage_points_per_side"])), step=0.01, format="%.5f", key="slippage_points_per_side")

        st.header("Run controls")
        run_backtest_button = st.button("Run single backtest", type="primary", use_container_width=True)
        clear_single_button = st.button("Clear single backtest result", use_container_width=True)

        st.header("Sweep")
        sweep_brick_sizes = st.text_input("Brick size sweep", value=st.session_state.get("sweep_brick_sizes", preset["brick_sweep"]), key="sweep_brick_sizes")
        sweep_thresholds = st.text_input("Score threshold sweep", value="45,50,55,60,65")
        sweep_windows = st.text_input("Time window sweep", value="00:00-23:59,08:00-11:30,09:00-14:00,13:00-17:00")
        run_sweep_button = st.button("Run sweep", use_container_width=True)
        clear_sweep_button = st.button("Clear sweep result", use_container_width=True)

        if not databento_key:
            st.stop()

    params = RMRParams(
        symbol=symbol,
        point_value=float(point_value),
        contracts=int(fixed_contracts),
        sizing_mode=sizing_mode,
        risk_per_trade_pct=float(risk_per_trade_pct),
        max_contracts=int(max_contracts),
        compound_equity=bool(compound_equity),
        timezone_str=timezone_str,
        session_start_hhmm=session_start_hhmm,
        session_end_hhmm=session_end_hhmm,
        brick_size=float(brick_size),
        side_mode=side_mode,
        strategy_mode=strategy_mode,
        entry_framework=entry_framework,
        score_threshold=float(score_threshold),
        direction_threshold=float(direction_threshold),
        timing_mode=timing_mode,
        exit_mode=exit_mode,
        stop_bricks=float(stop_bricks),
        target_bricks=float(target_bricks),
        max_bricks_in_trade=int(max_bricks_in_trade),
        one_trade_per_day=one_trade_per_day,
        setup_lookback_bricks=int(setup_lookback_bricks),
        cooldown_bricks=int(cooldown_bricks),
        fresh_signal_only=fresh_signal_only,
        mean_window=int(mean_window),
        z_window=int(z_window),
        zscore_ma_length=int(zscore_ma_length),
        zscore_ma_extreme_lookback=int(zscore_ma_extreme_lookback),
        bb_window=int(bb_window),
        bb_std=float(bb_std),
        rsi_length=int(rsi_length),
        acf_window=int(acf_window),
        stat_window=int(stat_window),
        stat_stride=int(stat_stride),
        hurst_max_lag=int(hurst_max_lag),
        vr_lag=int(vr_lag),
        half_life_cap=float(half_life_cap),
        z_extreme=float(z_extreme),
        z_trigger_high=float(z_trigger_high),
        rsi_overbought=float(rsi_overbought),
        rsi_oversold=float(rsi_oversold),
        use_combined_gate=use_combined_gate,
        use_direction_gate=use_direction_gate,
        use_stretch_gate=use_stretch_gate,
        use_regime_gate=use_regime_gate,
        use_speed_gate=use_speed_gate,
        use_higher_speed_filter=use_higher_speed_filter,
        higher_filter_brick_size=float(higher_filter_brick_size),
        higher_filter_setup_mode=higher_filter_setup_mode,
        higher_filter_mode=higher_filter_mode,
        higher_filter_validity_mode=higher_filter_validity_mode,
        higher_filter_setup_lookback=int(higher_filter_setup_lookback),
        higher_filter_score_threshold=float(higher_filter_score_threshold),
        higher_filter_direction_threshold=float(higher_filter_direction_threshold),
        min_stretch_score=float(min_stretch_score),
        min_regime_score=float(min_regime_score),
        min_speed_score=float(min_speed_score),
        fee_per_side_dollars=float(fee_per_side_dollars),
        slippage_points_per_side=float(slippage_points_per_side),
        start_capital=float(start_capital),
    )

    if clear_single_button:
        st.session_state.pop("rmr_single_result", None)
    if clear_sweep_button:
        st.session_state.pop("rmr_sweep_result", None)

    try:
        minute_df = fetch_databento_1m_cached(dataset=dataset, symbol=symbol, start_date=start_date, end_date=end_date, key=databento_key)
        st.success(f"Loaded {len(minute_df):,} 1-minute bars for {symbol}.")
    except Exception as exc:
        st.error(f"Databento request failed: {exc}")
        st.stop()

    if run_backtest_button:
        progress = st.progress(0)
        status_box = st.empty()
        started = time.time()
        def _single_progress(frac, msg):
            progress.progress(min(max(float(frac), 0.0), 1.0))
            status_box.info(msg)
        try:
            trades_df, equity_df, frame, stats, diagnostics, higher_frame = run_backtest(minute_df, params, progress_callback=_single_progress)
            elapsed = time.time() - started
            st.session_state["rmr_single_result"] = {
                "params": asdict(params),
                "trades_df": trades_df,
                "equity_df": equity_df,
                "frame": frame,
                "stats": stats,
                "diagnostics": diagnostics,
                "higher_frame": higher_frame,
                "elapsed_seconds": elapsed,
            }
            progress.progress(1.0)
            status_box.success(f"Single backtest finished in {elapsed:.1f}s.")
        except Exception as exc:
            status_box.error(f"Backtest failed: {exc}")


    if run_sweep_button:
        try:
            brick_values = [float(x.strip()) for x in sweep_brick_sizes.split(",") if x.strip()]
            threshold_values = [float(x.strip()) for x in sweep_thresholds.split(",") if x.strip()]
            windows = [x.strip() for x in sweep_windows.split(",") if x.strip()]
        except Exception as exc:
            st.error(f"Sweep inputs could not be parsed: {exc}")
            brick_values, threshold_values, windows = [], [], []

        if brick_values and threshold_values and windows:
            progress = st.progress(0)
            status = st.empty()
            started = time.time()
            rows = []
            combos = len(brick_values) * len(threshold_values) * len(windows)
            done = 0
            for win in windows:
                try:
                    s, e = [x.strip() for x in win.split("-")]
                except Exception:
                    status.warning(f"Skipping bad window: {win}")
                    continue
                base = replace(params, session_start_hhmm=s, session_end_hhmm=e)
                for b in brick_values:
                    for th in threshold_values:
                        done += 1
                        status.info(f"Running {done}/{combos} | window={win} | brick={b:.2f} | threshold={th:.0f}")
                        progress.progress(min(done / max(1, combos), 1.0))
                        run_params = replace(base, brick_size=b, score_threshold=th)
                        try:
                            trades_df, equity_df, frame, stats, diagnostics = run_backtest(minute_df, run_params)
                            rows.append({
                                "time_window": win,
                                "brick_size": b,
                                "score_threshold": th,
                                **stats,
                                "long_candidates": diagnostics.get("long_candidates", 0),
                                "short_candidates": diagnostics.get("short_candidates", 0),
                            })
                        except Exception as exc:
                            rows.append({
                                "time_window": win,
                                "brick_size": b,
                                "score_threshold": th,
                                "Trades": 0,
                                "Return%": np.nan,
                                "PF": np.nan,
                                "Sharpe": np.nan,
                                "Error": str(exc),
                            })
            sweep_df = pd.DataFrame(rows)
            if not sweep_df.empty:
                if "Sharpe" in sweep_df.columns:
                    sweep_df = sweep_df.sort_values(["Sharpe", "Return%"], ascending=[False, False], na_position="last").reset_index(drop=True)
                elapsed = time.time() - started
                st.session_state["rmr_sweep_result"] = {
                    "params": asdict(params),
                    "sweep_df": sweep_df,
                    "elapsed_seconds": elapsed,
                }
                status.success(f"Sweep finished in {elapsed:.1f}s. {len(sweep_df):,} rows created.")
            else:
                status.warning("Sweep finished, but returned no rows.")


    single_result = st.session_state.get("rmr_single_result")

    single_result = st.session_state.get("rmr_single_result")
    sweep_result = st.session_state.get("rmr_sweep_result")

    tabs = st.tabs(["Overview", "Trades / Equity", "Indicator frame", "Sweep", "Spec"])

    with tabs[0]:
        if not single_result:
            st.info("Set your parameters in the sidebar, then click Run single backtest.")
        else:
            frame = single_result["frame"]
            stats = single_result["stats"]
            last_frame = frame.dropna(subset=["combined_score"])
            last = last_frame.iloc[-1] if not last_frame.empty else None
            if last is not None:
                c1, c2, c3, c4, c5 = st.columns(5)
                c1.metric("Combined", f"{last['combined_score']:.0f}/100", metric_label_from_score(last["combined_score"]))
                c2.metric("Stretch", f"{last['stretch_score']:.0f}/100", metric_label_from_score(last["stretch_score"]))
                c3.metric("Regime", f"{last['regime_score']:.0f}/100", metric_label_from_score(last["regime_score"]))
                c4.metric("Speed", f"{last['speed_score']:.0f}/100", metric_label_from_score(last["speed_score"]))
                c5.metric("Bias", str(last["direction_bias"]).replace("_", " "), f"{last['direction_strength']:.0f}/100")
            higher_frame = single_result.get("higher_frame")
            if params.use_higher_speed_filter and higher_frame is not None and not higher_frame.empty:
                lower_fig, higher_fig = plot_dual_speed_overview(frame, higher_frame, recent_bars, max(80, recent_bars // 3))
                left_col, right_col = st.columns(2)
                with left_col:
                    st.plotly_chart(lower_fig, use_container_width=True)
                with right_col:
                    st.plotly_chart(higher_fig, use_container_width=True)
            else:
                st.plotly_chart(plot_research_overview(frame, recent_bars), use_container_width=True)
            if last is not None:
                st.markdown("### Plain-English read")
                st.write(
                    f"Latest Renko read for {symbol}: combined score {last['combined_score']:.1f}/100, "
                    f"stretch {last['stretch_score']:.1f}, regime {last['regime_score']:.1f}, speed {last['speed_score']:.1f}, "
                    f"bias {str(last['direction_bias']).replace('_', ' ')}."
                )
            render_stat_cards(stats)
            diagnostics = single_result.get("diagnostics", {})
            elapsed = single_result.get("elapsed_seconds", np.nan)
            if diagnostics:
                with st.expander("Run diagnostics", expanded=False):
                    d1, d2, d3, d4, d5, d6 = st.columns(6)
                    d1.metric("Renko bricks", f"{int(diagnostics.get('renko_bricks', 0)):,}")
                    d2.metric("Score OK bars", f"{int(diagnostics.get('score_ok_bars', 0)):,}")
                    d3.metric("Long gate OK", f"{int(diagnostics.get('long_gate_ok_bars', 0)):,}")
                    d4.metric("Short gate OK", f"{int(diagnostics.get('short_gate_ok_bars', 0)):,}")
                    d5.metric("Long candidates", f"{int(diagnostics.get('long_candidates', 0)):,}")
                    d6.metric("Short candidates", f"{int(diagnostics.get('short_candidates', 0)):,}")
                    e1, e2, e3, e4 = st.columns(4)
                    e1.metric("Max combined", f"{safe_float(diagnostics.get('max_combined'), np.nan):.1f}" if pd.notna(safe_float(diagnostics.get('max_combined'), np.nan)) else "n/a")
                    e2.metric("95th %ile combined", f"{safe_float(diagnostics.get('p95_combined'), np.nan):.1f}" if pd.notna(safe_float(diagnostics.get('p95_combined'), np.nan)) else "n/a")
                    e3.metric("Long setup-active bars", f"{int(diagnostics.get('long_setup_active_bars', 0)):,}")
                    e4.metric("Short setup-active bars", f"{int(diagnostics.get('short_setup_active_bars', 0)):,}")
                    st.caption(f"Run time: {elapsed:.1f}s | Heavy-stat stride: {params.stat_stride} | Strategy: {params.strategy_mode} | Entry framework: {params.entry_framework} | Fresh signal only: {params.fresh_signal_only} | Cooldown: {params.cooldown_bricks} bricks | Higher-speed filter: {params.use_higher_speed_filter}")
                    if stats.get('Trades', 0) == 0:
                        st.warning("No trades were generated. Check whether max combined or 95th-percentile combined ever reaches your threshold. If not, the score threshold or optional filters are too strict for this sample. If setup-active bars are non-zero but candidates are zero, the timing trigger is the bottleneck.")
                    st.json(diagnostics)

    with tabs[1]:
        if not single_result:
            st.info("No single backtest result yet.")
        else:
            trades_df = single_result["trades_df"]
            equity_df = single_result["equity_df"]
            stats = single_result["stats"]
            render_stat_cards(stats)
            st.plotly_chart(plot_equity_and_trades(equity_df, trades_df), use_container_width=True)
            if trades_df.empty:
                st.warning("This run produced 0 trades. Use the Run diagnostics section on the Overview tab to see whether the issue is score threshold, bias filter, timing trigger, or simply no candidates.")
            else:
                summary_cols = ["EntryTime", "ExitTime", "Side", "EntryPrice", "ExitPrice", "ExitReason", "BricksHeld", "PnLPoints", "GrossPnLDollars", "FeesDollars", "PnLDollars", "NetReturnPct"]
                st.dataframe(trades_df[summary_cols], use_container_width=True, height=360)
            st.download_button("Download trades CSV", trades_df.to_csv(index=False).encode("utf-8"), file_name="wti_rmr_trades.csv", mime="text/csv")

    with tabs[2]:
        if not single_result:
            st.info("No indicator frame yet. Run single backtest first.")
        else:
            frame = single_result["frame"]
            higher_frame = single_result.get("higher_frame")
            cols = [
                "BrickIndex", "Date", "Open", "High", "Low", "Close", "Direction",
                "zscore", "zscore_ma", "percent_b", "rsi", "lag1_acf", "adf_pvalue", "kpss_pvalue",
                "hurst", "variance_ratio", "half_life", "stretch_score", "regime_score", "speed_score", "combined_score",
                "direction_bias", "direction_strength"
            ]
            st.dataframe(frame[cols].tail(500), use_container_width=True, height=500)
            st.download_button("Download indicator frame CSV", frame.to_csv(index=False).encode("utf-8"), file_name="wti_rmr_indicator_frame.csv", mime="text/csv")
            if params.use_higher_speed_filter and higher_frame is not None and not higher_frame.empty:
                st.markdown("#### Higher filter indicator frame")
                st.dataframe(higher_frame[cols].tail(300), use_container_width=True, height=350)
                st.download_button("Download higher filter frame CSV", higher_frame.to_csv(index=False).encode("utf-8"), file_name="wti_rmr_higher_filter_frame.csv", mime="text/csv")

    with tabs[3]:
        st.write("Sweep brick size, score threshold, and time window to find stronger parameter zones.")
        if not sweep_result:
            st.info("Set sweep values in the sidebar, then click Run sweep.")
        else:
            sweep_df = sweep_result["sweep_df"]
            st.caption(f"Last sweep runtime: {sweep_result.get('elapsed_seconds', np.nan):.1f}s")
            st.dataframe(sweep_df, use_container_width=True, height=450)
            st.download_button("Download sweep CSV", sweep_df.to_csv(index=False).encode("utf-8"), file_name="wti_rmr_sweep.csv", mime="text/csv")

    with tabs[4]:
        st.markdown("### What this first build does")
        st.markdown("""
- pulls 1-minute WTI bars from Databento
- builds close-only Renko bricks
- calculates 9 single-market mean-reversion measures
- creates stretch / regime / speed bucket scores
- creates a combined score and direction bias
- backtests both combined-score and Z-score-MA Renko mean-reversion entry/exit models
- lets you switch between direct combined entries vs setup-window timing
- lets you turn combined, direction, stretch, regime, and speed gates on/off independently
- lets you add fresh-signal-only logic and cooldown bricks to reduce churn
- lets you sweep brick size, score threshold, and time windows
""")
        st.markdown("### Current limitations")
        st.markdown("""
- single-market WTI only; no cointegration module here
- close-only Renko builder rather than intrabar brick path model
- no walk-forward yet
- no Monte Carlo yet
- no walk-forward optimizer yet, but the core research controls are now more flexible and modular
""")
        st.json(asdict(params))

if __name__ == "__main__":
    app()
