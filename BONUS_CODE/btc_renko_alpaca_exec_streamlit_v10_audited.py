from __future__ import annotations

import itertools
import math
import sys
from pathlib import Path
from typing import List, Tuple

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from btc_renko_alpaca_exec_bot_v10_audited import (  # noqa: E402
    APP_NAME,
    APP_VERSION,
    BotConfig,
    resolve_risk_per_trade_usd,
    backtest_two_brick_execution_aware_multi,
    fetch_alpaca_crypto_1m_bars,
    suggest_brick_size,
)

st.set_page_config(page_title="BTC Renko Execution Lab", layout="wide")

if "exec_lab_result_v10" not in st.session_state:
    st.session_state["exec_lab_result_v10"] = None
if "exec_lab_opt_results_v10" not in st.session_state:
    st.session_state["exec_lab_opt_results_v10"] = None


@st.cache_data(show_spinner=False, ttl=900)
def load_btc_data(symbol: str, start: str, end: str, api_key: str, secret_key: str) -> pd.DataFrame:
    return fetch_alpaca_crypto_1m_bars(symbol=symbol, start_date=start, end_date=end, api_key=api_key, secret_key=secret_key)


@st.cache_data(show_spinner=False, ttl=900)
def run_single_backtest_cached(cache_key: str, minute_df: pd.DataFrame, cfg_dict: dict):
    cfg = BotConfig(**cfg_dict)
    return backtest_two_brick_execution_aware_multi(minute_df, cfg)


@st.cache_data(show_spinner=False)
def parse_float_grid(raw: str) -> List[float]:
    parts = [p.strip() for p in str(raw).replace("\n", ",").split(",") if p.strip()]
    return [float(p) for p in parts]


@st.cache_data(show_spinner=False)
def parse_int_grid(raw: str) -> List[int]:
    parts = [p.strip() for p in str(raw).replace("\n", ",").split(",") if p.strip()]
    return [int(float(p)) for p in parts]


def _safe_float_series(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce").astype(float)


def format_metric(value: float, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    try:
        f = float(value)
    except Exception:
        return str(value)
    if not math.isfinite(f):
        return "n/a"
    return f"{f:,.{digits}f}"


def build_equity_frame(equity_df: pd.DataFrame) -> pd.DataFrame:
    eq = equity_df.copy()
    eq["Date"] = pd.to_datetime(eq["Date"], utc=True, errors="coerce")
    eq["Equity"] = _safe_float_series(eq["Equity"])
    eq = eq.dropna(subset=["Date", "Equity"]).sort_values("Date").reset_index(drop=True)
    if not eq.empty:
        eq["Peak"] = eq["Equity"].cummax()
        eq["DrawdownPct"] = (eq["Equity"] / eq["Peak"] - 1.0) * 100.0
    return eq


def build_equity_chart(eq_df: pd.DataFrame):
    if eq_df.empty:
        st.info("No equity data to chart.")
        return
    chart = (
        alt.Chart(eq_df)
        .mark_line()
        .encode(
            x=alt.X("Date:T", title="Date"),
            y=alt.Y("Equity:Q", title="Equity", scale=alt.Scale(zero=False)),
            tooltip=[alt.Tooltip("Date:T", title="Date"), alt.Tooltip("Equity:Q", title="Equity", format=",.2f")],
        )
        .properties(height=320, title="Equity Curve")
    )
    st.altair_chart(chart, width="stretch")


def build_drawdown_chart(eq_df: pd.DataFrame):
    if eq_df.empty:
        st.info("No drawdown data to chart.")
        return
    chart = (
        alt.Chart(eq_df)
        .mark_area(opacity=0.45)
        .encode(
            x=alt.X("Date:T", title="Date"),
            y=alt.Y("DrawdownPct:Q", title="Drawdown %"),
            tooltip=[alt.Tooltip("Date:T", title="Date"), alt.Tooltip("DrawdownPct:Q", title="Drawdown %", format=",.2f")],
        )
        .properties(height=220, title="Drawdown")
    )
    st.altair_chart(chart, width="stretch")


def build_trade_pnl_chart(trades_df: pd.DataFrame):
    if trades_df.empty:
        st.info("No trades to chart.")
        return
    temp = trades_df.copy().reset_index(drop=True)
    temp["TradeNo"] = np.arange(1, len(temp) + 1)
    chart = (
        alt.Chart(temp)
        .mark_bar()
        .encode(
            x=alt.X("TradeNo:Q", title="Trade #"),
            y=alt.Y("pnl_usd:Q", title="PnL (USD)"),
            tooltip=[
                alt.Tooltip("TradeNo:Q", title="Trade #"),
                alt.Tooltip("entry_time:T", title="Entry"),
                alt.Tooltip("exit_time:T", title="Exit"),
                alt.Tooltip("entry_slip_points:Q", title="Slip pts", format=",.2f"),
                alt.Tooltip("net_return_pct:Q", title="Trade return %", format=",.3f"),
                alt.Tooltip("realized_r_multiple:Q", title="R multiple", format=",.3f"),
                alt.Tooltip("pnl_usd:Q", title="PnL", format=",.2f"),
                alt.Tooltip("exit_reason:N", title="Exit reason"),
            ],
        )
        .properties(height=260, title="Trade PnL")
    )
    st.altair_chart(chart, width="stretch")


def build_setup_status_chart(setup_df: pd.DataFrame):
    if setup_df.empty or "status" not in setup_df.columns:
        st.info("No setup data to chart.")
        return
    temp = setup_df["status"].value_counts().rename_axis("status").reset_index(name="count")
    chart = (
        alt.Chart(temp)
        .mark_bar()
        .encode(
            x=alt.X("status:N", title="Setup outcome"),
            y=alt.Y("count:Q", title="Count"),
            tooltip=[alt.Tooltip("status:N", title="Status"), alt.Tooltip("count:Q", title="Count")],
        )
        .properties(height=260, title="Setup Outcomes")
    )
    st.altair_chart(chart, width="stretch")


def build_exit_reason_chart(trades_df: pd.DataFrame):
    if trades_df.empty or "exit_reason" not in trades_df.columns:
        st.info("No trade exit data to chart.")
        return
    temp = trades_df["exit_reason"].astype(str).value_counts().rename_axis("exit_reason").reset_index(name="count")
    chart = (
        alt.Chart(temp)
        .mark_bar()
        .encode(
            x=alt.X("exit_reason:N", title="Exit reason"),
            y=alt.Y("count:Q", title="Count"),
            tooltip=[alt.Tooltip("exit_reason:N", title="Exit"), alt.Tooltip("count:Q", title="Count")],
        )
        .properties(height=260, title="Trade Exit Reasons")
    )
    st.altair_chart(chart, width="stretch")


def build_slip_scatter(trades_df: pd.DataFrame):
    if trades_df.empty or "entry_slip_bricks" not in trades_df.columns:
        st.info("No slip data to chart.")
        return
    chart = (
        alt.Chart(trades_df)
        .mark_circle(size=80, opacity=0.75)
        .encode(
            x=alt.X("entry_slip_bricks:Q", title="Entry slip (bricks)"),
            y=alt.Y("net_return_pct:Q", title="Trade return %"),
            tooltip=[
                alt.Tooltip("signal_time:T", title="Signal"),
                alt.Tooltip("entry_time:T", title="Entry"),
                alt.Tooltip("entry_slip_points:Q", title="Slip pts", format=",.2f"),
                alt.Tooltip("entry_slip_bricks:Q", title="Slip bricks", format=",.3f"),
                alt.Tooltip("net_return_pct:Q", title="Trade return %", format=",.3f"),
                alt.Tooltip("exit_reason:N", title="Exit"),
            ],
        )
        .properties(height=260, title="Slip vs Trade Return")
    )
    st.altair_chart(chart, width="stretch")


DAY_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def resolve_timezone(tz_name: str) -> str:
    tz_name = str(tz_name or "UTC").strip() or "UTC"
    try:
        pd.Timestamp("2026-01-01", tz="UTC").tz_convert(tz_name)
        return tz_name
    except Exception:
        return "UTC"



def session_bucket_utc(hour_utc: int) -> str:
    hour_utc = int(hour_utc)
    if 0 <= hour_utc < 8:
        return "Asia (00-08 UTC)"
    if 8 <= hour_utc < 13:
        return "London (08-13 UTC)"
    if 13 <= hour_utc < 21:
        return "US / overlap (13-21 UTC)"
    return "Late / off-hours (21-24 UTC)"



def prepare_trade_timing_frame(trades_df: pd.DataFrame, analysis_timezone: str) -> Tuple[pd.DataFrame, str]:
    if trades_df is None or trades_df.empty:
        return pd.DataFrame(), resolve_timezone(analysis_timezone)

    tz_name = resolve_timezone(analysis_timezone)
    out = trades_df.copy()
    for col in ["entry_time", "exit_time", "signal_time"]:
        if col in out.columns:
            out[col] = pd.to_datetime(out[col], utc=True, errors="coerce")

    out = out.dropna(subset=["entry_time"]).copy()
    if out.empty:
        return out, tz_name

    out["entry_time_local"] = out["entry_time"].dt.tz_convert(tz_name)
    if "exit_time" in out.columns:
        out["exit_time_local"] = out["exit_time"].dt.tz_convert(tz_name)
        out["hold_minutes"] = (out["exit_time"] - out["entry_time"]).dt.total_seconds() / 60.0
    else:
        out["hold_minutes"] = np.nan

    out["entry_date_local"] = out["entry_time_local"].dt.strftime("%Y-%m-%d")
    out["entry_hour_local"] = out["entry_time_local"].dt.hour.astype(int)
    out["entry_hour_local_label"] = out["entry_hour_local"].map(lambda x: f"{int(x):02d}:00")
    out["entry_hour_utc"] = out["entry_time"].dt.hour.astype(int)
    out["entry_dow_num"] = out["entry_time_local"].dt.dayofweek.astype(int)
    out["entry_dow"] = out["entry_dow_num"].map(lambda x: DAY_ORDER[int(x)])
    out["entry_session_utc"] = out["entry_hour_utc"].map(session_bucket_utc)
    out["is_winner"] = pd.to_numeric(out.get("pnl_usd"), errors="coerce").fillna(0.0) > 0
    return out, tz_name



def build_hourly_summary(tdf: pd.DataFrame) -> pd.DataFrame:
    base = pd.DataFrame({"entry_hour_local": list(range(24))})
    base["entry_hour_local_label"] = base["entry_hour_local"].map(lambda x: f"{int(x):02d}:00")
    if tdf.empty:
        base["Trades"] = 0
        base["TotalPnLUSD"] = 0.0
        base["AvgReturnPct"] = 0.0
        base["WinRatePct"] = 0.0
        base["AvgHoldMinutes"] = 0.0
        return base

    grp = tdf.groupby("entry_hour_local", as_index=False).agg(
        Trades=("entry_time", "count"),
        TotalPnLUSD=("pnl_usd", "sum"),
        AvgReturnPct=("net_return_pct", "mean"),
        WinRatePct=("is_winner", lambda s: float(pd.Series(s).mean() * 100.0)),
        AvgHoldMinutes=("hold_minutes", "mean"),
    )
    out = base.merge(grp, on="entry_hour_local", how="left")
    for c in ["Trades", "TotalPnLUSD", "AvgReturnPct", "WinRatePct", "AvgHoldMinutes"]:
        out[c] = pd.to_numeric(out[c], errors="coerce").fillna(0.0)
    return out



def build_weekday_summary(tdf: pd.DataFrame) -> pd.DataFrame:
    base = pd.DataFrame({"entry_dow": DAY_ORDER, "entry_dow_num": list(range(7))})
    if tdf.empty:
        base["Trades"] = 0
        base["TotalPnLUSD"] = 0.0
        base["AvgReturnPct"] = 0.0
        base["WinRatePct"] = 0.0
        return base

    grp = tdf.groupby(["entry_dow_num", "entry_dow"], as_index=False).agg(
        Trades=("entry_time", "count"),
        TotalPnLUSD=("pnl_usd", "sum"),
        AvgReturnPct=("net_return_pct", "mean"),
        WinRatePct=("is_winner", lambda s: float(pd.Series(s).mean() * 100.0)),
    )
    out = base.merge(grp, on=["entry_dow_num", "entry_dow"], how="left")
    for c in ["Trades", "TotalPnLUSD", "AvgReturnPct", "WinRatePct"]:
        out[c] = pd.to_numeric(out[c], errors="coerce").fillna(0.0)
    return out.sort_values("entry_dow_num")



def build_session_summary(tdf: pd.DataFrame) -> pd.DataFrame:
    order = ["Asia (00-08 UTC)", "London (08-13 UTC)", "US / overlap (13-21 UTC)", "Late / off-hours (21-24 UTC)"]
    base = pd.DataFrame({"entry_session_utc": order})
    if tdf.empty:
        base["Trades"] = 0
        base["TotalPnLUSD"] = 0.0
        base["AvgReturnPct"] = 0.0
        base["WinRatePct"] = 0.0
        return base

    grp = tdf.groupby("entry_session_utc", as_index=False).agg(
        Trades=("entry_time", "count"),
        TotalPnLUSD=("pnl_usd", "sum"),
        AvgReturnPct=("net_return_pct", "mean"),
        WinRatePct=("is_winner", lambda s: float(pd.Series(s).mean() * 100.0)),
    )
    out = base.merge(grp, on="entry_session_utc", how="left")
    for c in ["Trades", "TotalPnLUSD", "AvgReturnPct", "WinRatePct"]:
        out[c] = pd.to_numeric(out[c], errors="coerce").fillna(0.0)
    return out



def build_hourly_heatmap_frame(tdf: pd.DataFrame) -> pd.DataFrame:
    grid = pd.MultiIndex.from_product([list(range(7)), list(range(24))], names=["entry_dow_num", "entry_hour_local"]).to_frame(index=False)
    grid["entry_dow"] = grid["entry_dow_num"].map(lambda x: DAY_ORDER[int(x)])
    if tdf.empty:
        grid["Trades"] = 0
        grid["TotalPnLUSD"] = 0.0
        grid["WinRatePct"] = 0.0
        return grid

    grp = tdf.groupby(["entry_dow_num", "entry_dow", "entry_hour_local"], as_index=False).agg(
        Trades=("entry_time", "count"),
        TotalPnLUSD=("pnl_usd", "sum"),
        WinRatePct=("is_winner", lambda s: float(pd.Series(s).mean() * 100.0)),
    )
    out = grid.merge(grp, on=["entry_dow_num", "entry_dow", "entry_hour_local"], how="left")
    for c in ["Trades", "TotalPnLUSD", "WinRatePct"]:
        out[c] = pd.to_numeric(out[c], errors="coerce").fillna(0.0)
    out["entry_hour_local_label"] = out["entry_hour_local"].map(lambda x: f"{int(x):02d}")
    return out



def build_hourly_entries_chart(hourly_df: pd.DataFrame, tz_name: str):
    chart = (
        alt.Chart(hourly_df)
        .mark_bar()
        .encode(
            x=alt.X("entry_hour_local:O", title=f"Entry hour ({tz_name})"),
            y=alt.Y("Trades:Q", title="Trades"),
            tooltip=[
                alt.Tooltip("entry_hour_local_label:N", title="Hour"),
                alt.Tooltip("Trades:Q", title="Trades"),
                alt.Tooltip("TotalPnLUSD:Q", title="PnL $", format=",.2f"),
                alt.Tooltip("WinRatePct:Q", title="Win %", format=",.2f"),
            ],
        )
        .properties(height=260, title="Trades by Entry Hour")
    )
    st.altair_chart(chart, width="stretch")



def build_hourly_pnl_chart(hourly_df: pd.DataFrame, tz_name: str):
    chart = (
        alt.Chart(hourly_df)
        .mark_bar()
        .encode(
            x=alt.X("entry_hour_local:O", title=f"Entry hour ({tz_name})"),
            y=alt.Y("TotalPnLUSD:Q", title="Total PnL (USD)"),
            tooltip=[
                alt.Tooltip("entry_hour_local_label:N", title="Hour"),
                alt.Tooltip("TotalPnLUSD:Q", title="PnL $", format=",.2f"),
                alt.Tooltip("Trades:Q", title="Trades"),
                alt.Tooltip("AvgReturnPct:Q", title="Avg return %", format=",.3f"),
            ],
        )
        .properties(height=260, title="PnL by Entry Hour")
    )
    st.altair_chart(chart, width="stretch")



def build_weekday_pnl_chart(weekday_df: pd.DataFrame):
    chart = (
        alt.Chart(weekday_df)
        .mark_bar()
        .encode(
            x=alt.X("entry_dow:N", sort=DAY_ORDER, title="Day of week"),
            y=alt.Y("TotalPnLUSD:Q", title="Total PnL (USD)"),
            tooltip=[
                alt.Tooltip("entry_dow:N", title="Day"),
                alt.Tooltip("Trades:Q", title="Trades"),
                alt.Tooltip("TotalPnLUSD:Q", title="PnL $", format=",.2f"),
                alt.Tooltip("WinRatePct:Q", title="Win %", format=",.2f"),
            ],
        )
        .properties(height=260, title="PnL by Day of Week")
    )
    st.altair_chart(chart, width="stretch")



def build_session_chart(session_df: pd.DataFrame):
    chart = (
        alt.Chart(session_df)
        .mark_bar()
        .encode(
            x=alt.X("entry_session_utc:N", title="Session bucket (UTC)"),
            y=alt.Y("Trades:Q", title="Trades"),
            tooltip=[
                alt.Tooltip("entry_session_utc:N", title="Session"),
                alt.Tooltip("Trades:Q", title="Trades"),
                alt.Tooltip("TotalPnLUSD:Q", title="PnL $", format=",.2f"),
                alt.Tooltip("WinRatePct:Q", title="Win %", format=",.2f"),
            ],
        )
        .properties(height=260, title="Trades by UTC Session Bucket")
    )
    st.altair_chart(chart, width="stretch")



def build_hourly_heatmap(heat_df: pd.DataFrame, tz_name: str):
    chart = (
        alt.Chart(heat_df)
        .mark_rect()
        .encode(
            x=alt.X("entry_hour_local:O", title=f"Entry hour ({tz_name})"),
            y=alt.Y("entry_dow:N", sort=DAY_ORDER, title="Day of week"),
            color=alt.Color("Trades:Q", title="Trades"),
            tooltip=[
                alt.Tooltip("entry_dow:N", title="Day"),
                alt.Tooltip("entry_hour_local_label:N", title="Hour"),
                alt.Tooltip("Trades:Q", title="Trades"),
                alt.Tooltip("TotalPnLUSD:Q", title="PnL $", format=",.2f"),
                alt.Tooltip("WinRatePct:Q", title="Win %", format=",.2f"),
            ],
        )
        .properties(height=280, title="Trade Frequency Heatmap")
    )
    st.altair_chart(chart, width="stretch")

def build_optimizer_results_chart(opt_df: pd.DataFrame):
    if opt_df.empty:
        st.info("No optimiser results yet.")
        return
    chart = (
        alt.Chart(opt_df)
        .mark_circle(size=90, opacity=0.75)
        .encode(
            x=alt.X("MaxDD%:Q", title="MaxDD %"),
            y=alt.Y("Return%:Q", title="Return %"),
            tooltip=[
                alt.Tooltip("brick_size:Q", title="Brick"),
                alt.Tooltip("stop_loss_pct:Q", title="Stop %", format=",.2f"),
                alt.Tooltip("take_profit_pct:Q", title="Target %", format=",.2f"),
                alt.Tooltip("risk_per_trade_usd:Q", title="Risk/trade $", format=",.2f"),
                alt.Tooltip("max_open_positions:Q", title="Max open"),
                alt.Tooltip("Return%:Q", title="Return %", format=",.2f"),
                alt.Tooltip("MaxDD%:Q", title="MaxDD %", format=",.2f"),
                alt.Tooltip("Win%:Q", title="Win %", format=",.2f"),
            ],
        )
        .properties(height=320, title="Optimiser: Return vs Drawdown")
    )
    st.altair_chart(chart, width="stretch")


def render_sizing_audit(cfg: BotConfig):
    effective_risk_usd = float(resolve_risk_per_trade_usd(cfg))
    effective_risk_pct = (effective_risk_usd / float(cfg.starting_capital_usd) * 100.0) if float(cfg.starting_capital_usd) > 0 else 0.0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Starting capital", f"${cfg.starting_capital_usd:,.2f}")
    c2.metric("Risk sizing mode", "USD" if str(cfg.risk_sizing_mode) == "usd" else "% of starting capital")
    c3.metric("Effective risk / trade", f"${effective_risk_usd:,.2f}")
    c4.metric("Effective risk %", f"{effective_risk_pct:,.2f}%")

    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Configured max open positions", f"{int(cfg.max_open_positions):,}")
    c6.metric("Configured reward / risk", format_metric(float(cfg.take_profit_pct / cfg.stop_loss_pct) if cfg.stop_loss_pct > 0 else np.nan, 2))
    c7.metric("Stop loss %", format_metric(cfg.stop_loss_pct, 2))
    c8.metric("Take profit %", format_metric(cfg.take_profit_pct, 2))

    st.info("Position sizing now uses risk only. Starting capital is the benchmark for returns and drawdown. There is no cash/notional gate blocking fractional spot-style sizing.")


st.title("BTC Renko Execution Lab")
st.caption(f"{APP_NAME} · {APP_VERSION}")
st.markdown(
    "Baseline-first audit version. Engine logic is preserved, the trade ledger is authoritative, and configured ratios are shown separately from realized trade outcomes."
)

with st.sidebar:
    st.header("Data")
    api_key = st.text_input("Alpaca API key", value="", type="password", help="Leave blank if already set in environment.")
    secret_key = st.text_input("Alpaca secret key", value="", type="password", help="Leave blank if already set in environment.")
    symbol = st.text_input("Symbol", value="BTC/USD")
    start = st.date_input("Start date", value=pd.Timestamp("2026-01-01").date())
    end = st.date_input("End date", value=pd.Timestamp("2026-04-01").date())

    st.header("Core strategy")
    brick_size = st.number_input("Brick size", min_value=1.0, value=250.0, step=5.0)
    starting_capital_usd = st.number_input("Starting capital USD", min_value=100.0, value=10000.0, step=100.0)
    risk_sizing_mode = st.selectbox("Risk sizing mode", options=["usd", "pct_of_starting_capital"], index=0, format_func=lambda x: "USD" if x == "usd" else "% of starting capital")
    if risk_sizing_mode == "usd":
        risk_per_trade_usd = st.number_input("Risk per trade USD", min_value=1.0, value=100.0, step=1.0)
        risk_per_trade_pct = (float(risk_per_trade_usd) / float(starting_capital_usd)) * 100.0 if float(starting_capital_usd) > 0 else 0.0
    else:
        risk_per_trade_pct = st.number_input("Risk per trade % of starting capital", min_value=0.01, value=1.0, step=0.05)
        risk_per_trade_usd = float(starting_capital_usd) * (float(risk_per_trade_pct) / 100.0)
    stop_loss_pct = st.number_input("Stop loss %", min_value=0.05, value=1.50, step=0.05)
    take_profit_pct = st.number_input("Take profit %", min_value=0.05, value=0.75, step=0.05)
    max_hold_bars = st.number_input("Max hold bars", min_value=1, value=240, step=1)
    max_open_positions = st.selectbox("Max open positions", options=[1, 2, 3, 4, 5], index=0)

    st.header("MA / regime")
    use_ma_filter = st.checkbox("Use MA filter", value=True)
    ma_length = st.selectbox("MA length", options=[7, 10, 20, 30, 50, 100, 200], index=4)
    use_ma_slope_filter = st.checkbox("Use MA slope filter", value=False)
    ma_slope_lookback = st.number_input("MA slope lookback", min_value=1, value=5, step=1)
    use_flip_chop_filter = st.checkbox("Use direction-flip chop filter", value=False)
    flip_chop_lookback_bricks = st.number_input("Flip/chop lookback bricks", min_value=2, value=10, step=1)
    max_direction_flips = st.number_input("Max direction flips allowed", min_value=1, value=4, step=1)
    stopout_cooldown_bars = st.number_input("Cooldown bars after stopout", min_value=0, value=0, step=1)

    st.header("Stochastic")
    use_stochastic_filter = st.checkbox("Use stochastic timing filter", value=True)
    stoch_entry_mode = st.selectbox("Stochastic timing mode", options=["kd_bias", "kd_cross", "obos"], index=0)
    stoch_k_len = st.number_input("%K length", min_value=2, max_value=100, value=5, step=1)
    stoch_k_smooth = st.number_input("%K smoothing", min_value=1, max_value=50, value=3, step=1)
    stoch_d_len = st.number_input("%D length", min_value=1, max_value=50, value=3, step=1)
    stoch_oversold = st.number_input("Oversold", min_value=0.0, max_value=50.0, value=20.0, step=1.0)
    stoch_overbought = st.number_input("Overbought", min_value=50.0, max_value=100.0, value=80.0, step=1.0)

    st.header("Execution")
    execution_mode = st.selectbox("Execution mode", options=["armed_stop", "next_bar_market", "signal_bar_close_approx"], index=0)
    setup_expiry_bars = st.number_input("Setup expiry bars", min_value=0, value=3, step=1)
    entry_buffer_points = st.number_input("Entry buffer points", min_value=0.0, value=0.0, step=1.0)
    max_entry_slip_points = st.number_input("Max entry slip points", min_value=0.0, value=125.0, step=1.0)
    max_entry_slip_bricks = st.number_input("Max entry slip bricks", min_value=0.0, value=0.5, step=0.05)
    max_extra_bricks_after_signal = st.number_input("Max extra bricks after signal", min_value=0, value=0, step=1)
    max_signal_bricks_in_minute = st.number_input("Max signal bricks in minute", min_value=1, value=2, step=1)
    skip_if_signal_minute_burst = st.checkbox("Skip bursty signal minutes", value=True)

    st.header("Costs / session")
    fee_bps = st.number_input("Fee bps", min_value=0.0, value=0.0, step=0.1)
    slippage_bps = st.number_input("Slippage bps", min_value=0.0, value=0.0, step=0.1)
    session_mode = st.selectbox("Session mode", options=["ALL", "CUSTOM"], index=0)
    timezone_str = st.text_input("Timezone", value="UTC")
    session_start_hhmm = st.text_input("Session start", value="00:00")
    session_end_hhmm = st.text_input("Session end", value="23:59")

cfg_base = BotConfig(
    symbol=str(symbol),
    start=str(start),
    end=str(end),
    brick_size=float(brick_size),
    starting_capital_usd=float(starting_capital_usd),
    risk_sizing_mode=str(risk_sizing_mode),
    risk_per_trade_usd=float(risk_per_trade_usd),
    risk_per_trade_pct=float(risk_per_trade_pct),
    stop_loss_pct=float(stop_loss_pct),
    take_profit_pct=float(take_profit_pct),
    max_hold_bars=int(max_hold_bars),
    max_open_positions=int(max_open_positions),
    use_ma_filter=bool(use_ma_filter),
    ma_length=int(ma_length),
    use_ma_slope_filter=bool(use_ma_slope_filter),
    ma_slope_lookback=int(ma_slope_lookback),
    use_flip_chop_filter=bool(use_flip_chop_filter),
    flip_chop_lookback_bricks=int(flip_chop_lookback_bricks),
    max_direction_flips=int(max_direction_flips),
    stopout_cooldown_bars=int(stopout_cooldown_bars),
    use_stochastic_filter=bool(use_stochastic_filter),
    stoch_entry_mode=str(stoch_entry_mode),
    stoch_k_len=int(stoch_k_len),
    stoch_k_smooth=int(stoch_k_smooth),
    stoch_d_len=int(stoch_d_len),
    stoch_oversold=float(stoch_oversold),
    stoch_overbought=float(stoch_overbought),
    execution_mode=str(execution_mode),
    setup_expiry_bars=int(setup_expiry_bars),
    entry_buffer_points=float(entry_buffer_points),
    max_entry_slip_points=float(max_entry_slip_points),
    max_entry_slip_bricks=float(max_entry_slip_bricks),
    max_extra_bricks_after_signal=int(max_extra_bricks_after_signal),
    max_signal_bricks_in_minute=int(max_signal_bricks_in_minute),
    skip_if_signal_minute_burst=bool(skip_if_signal_minute_burst),
    fee_bps=float(fee_bps),
    slippage_bps=float(slippage_bps),
    session_mode=str(session_mode),
    timezone_str=str(timezone_str),
    session_start_hhmm=str(session_start_hhmm),
    session_end_hhmm=str(session_end_hhmm),
    api_key=str(api_key),
    secret_key=str(secret_key),
)

try:
    minute_df = load_btc_data(cfg_base.symbol, cfg_base.start, cfg_base.end, cfg_base.api_key, cfg_base.secret_key)
    atr_hint = suggest_brick_size(minute_df, cfg_base.atr_len, cfg_base.atr_hint_multiple)
except Exception as exc:
    st.error(f"Failed to load Alpaca BTC data: {exc}")
    st.stop()

render_sizing_audit(cfg_base)

c1, c2, c3 = st.columns(3)
c1.metric("Loaded rows", f"{len(minute_df):,}")
c2.metric("ATR brick hint", format_metric(atr_hint, 2))
c3.metric("Current brick size", format_metric(cfg_base.brick_size, 2))

run_tab, opt_tab, notes_tab = st.tabs(["Single backtest", "Optimiser", "Notes"])

with run_tab:
    run_col, note_col = st.columns([1, 2])
    with run_col:
        run_single = st.button("Run audited backtest", type="primary")
    with note_col:
        st.caption("Run this first. The trade ledger is the source of truth for win rate, average win/loss, payoff, expectancy, streaks, and winning/losing days.")

    if run_single:
        cache_key = str({k: v for k, v in cfg_base.__dict__.items() if k not in {"api_key", "secret_key"}})
        st.session_state["exec_lab_result_v10"] = run_single_backtest_cached(cache_key, minute_df, cfg_base.__dict__)

    if st.session_state["exec_lab_result_v10"] is not None:
        trades_df, equity_df, diag_df, stats, setup_df = st.session_state["exec_lab_result_v10"]
        eq_df = build_equity_frame(equity_df)

        st.subheader("Core")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Return %", format_metric(stats.get("Return%"), 2))
        m2.metric("MaxDD %", format_metric(stats.get("MaxDD%"), 2))
        m3.metric("PF", format_metric(stats.get("PF"), 2))
        m4.metric("Sharpe", format_metric(stats.get("Sharpe"), 2))

        st.subheader("Audited trade stats")
        m5, m6, m7, m8 = st.columns(4)
        m5.metric("Trades", f"{int(stats.get('Trades', 0)):,}")
        m6.metric("Signals", f"{int(stats.get('Signals', 0)):,}")
        m7.metric("Filled setups", f"{int(stats.get('Filled', 0)):,}")
        m8.metric("Trade Win %", format_metric(stats.get("Win%"), 2))

        m9, m10, m11, m12 = st.columns(4)
        m9.metric("Avg win %", format_metric(stats.get("AvgWin%"), 3))
        m10.metric("Avg loss %", format_metric(stats.get("AvgLoss%"), 3))
        m11.metric("Realized payoff ratio", format_metric(stats.get("PayoffRatio"), 2))
        m12.metric("Expectancy %", format_metric(stats.get("Expectancy%"), 3))

        m13, m14, m15, m16 = st.columns(4)
        m13.metric("Configured reward / risk", format_metric(stats.get("ConfiguredRewardRisk"), 2))
        m14.metric("Configured risk / reward", format_metric(stats.get("ConfiguredRiskReward"), 2))
        m15.metric("Avg realized R", format_metric(stats.get("AvgRealizedR"), 3))
        m16.metric("Return / MaxDD", format_metric(stats.get("Return/MaxDD"), 2))

        st.subheader("Capital / position sizing")
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Starting capital", f"${float(stats.get('StartingCapitalUSD', 0.0)):,.2f}")
        k2.metric("Ending equity", f"${float(stats.get('EndingEquityUSD', 0.0)):,.2f}")
        k3.metric("Risk sizing mode", "USD" if str(stats.get('RiskSizingMode', 'usd')) == 'usd' else "% of starting capital")
        k4.metric("Effective risk / trade", f"${float(stats.get('RiskPerTradeUSD', 0.0)):,.2f}")

        k5, k6, k7, k8 = st.columns(4)
        k5.metric("Effective risk %", f"{float(stats.get('RiskPerTradePctOfCapital', 0.0)):,.2f}%")
        k6.metric("Configured max open", f"{int(stats.get('MaxOpenPositionsConfigured', 0)):,}")
        k7.metric("Peak open positions", f"{int(stats.get('PeakOpenPositions', 0)):,}")
        k8.metric("Avg open positions", format_metric(stats.get('AvgOpenPositions'), 2))

        st.subheader("Audit counts")
        a1, a2, a3, a4 = st.columns(4)
        a1.metric("Winners", f"{int(stats.get('WinnerCount', 0)):,}")
        a2.metric("Losers", f"{int(stats.get('LoserCount', 0)):,}")
        a3.metric("Max winners in row", f"{int(stats.get('MaxConsecWinners', 0)):,}")
        a4.metric("Max losers in row", f"{int(stats.get('MaxConsecLosers', 0)):,}")

        a5, a6, a7, a8 = st.columns(4)
        a5.metric("Winning days", f"{int(stats.get('WinningDays', 0)):,}")
        a6.metric("Losing days", f"{int(stats.get('LosingDays', 0)):,}")
        a7.metric("Gross profit $", f"${float(stats.get('GrossProfitUSD', 0.0)):,.2f}")
        a8.metric("Gross loss $", f"${float(stats.get('GrossLossUSD', 0.0)):,.2f}")

        a9, a10, a11, a12 = st.columns(4)
        a9.metric("Exit stop-loss", f"{int(stats.get('ExitStopLoss', 0)):,}")
        a10.metric("Exit take-profit", f"{int(stats.get('ExitTakeProfit', 0)):,}")
        a11.metric("Exit reverse", f"{int(stats.get('ExitTwoBrickReverse', 0)):,}")
        a12.metric("Exit max-hold", f"{int(stats.get('ExitMaxHold', 0)):,}")

        if int(stats.get("LosingTwoBrickReverse", 0)) > 0 or int(stats.get("LosingMaxHold", 0)) > 0:
            st.info(
                "Avg loss below the configured stop can be valid here. This engine can realize losing exits before the stop via two-brick reversal or max-hold. Setup expiry does not close live trades."
            )
        else:
            st.info(
                "If every losing trade exited only by stop, avg loss should cluster near the configured stop. Use the exit-reason counts and trade table below to confirm that."
            )

        build_equity_chart(eq_df)
        build_drawdown_chart(eq_df)

        c1, c2 = st.columns(2)
        with c1:
            build_trade_pnl_chart(trades_df)
        with c2:
            build_setup_status_chart(setup_df)

        c3, c4 = st.columns(2)
        with c3:
            build_exit_reason_chart(trades_df)
        with c4:
            build_slip_scatter(trades_df)


        st.subheader("Time of day / session analysis")
        timed_trades_df, resolved_tz = prepare_trade_timing_frame(trades_df, timezone_str)
        if timed_trades_df.empty:
            st.info("No trade timestamps available for time-of-day analysis.")
        else:
            hourly_df = build_hourly_summary(timed_trades_df)
            weekday_df = build_weekday_summary(timed_trades_df)
            session_df = build_session_summary(timed_trades_df)
            heat_df = build_hourly_heatmap_frame(timed_trades_df)

            unique_days = max(int(timed_trades_df["entry_date_local"].nunique()), 1)
            avg_trades_per_day = float(len(timed_trades_df) / unique_days)
            avg_hold_minutes = float(pd.to_numeric(timed_trades_df["hold_minutes"], errors="coerce").mean()) if "hold_minutes" in timed_trades_df.columns else np.nan
            median_hold_minutes = float(pd.to_numeric(timed_trades_df["hold_minutes"], errors="coerce").median()) if "hold_minutes" in timed_trades_df.columns else np.nan
            active_hours = int((hourly_df["Trades"] > 0).sum())
            most_active_row = hourly_df.sort_values(["Trades", "TotalPnLUSD"], ascending=[False, False]).iloc[0]
            best_pnl_row = hourly_df.sort_values(["TotalPnLUSD", "Trades"], ascending=[False, False]).iloc[0]

            t1, t2, t3, t4, t5 = st.columns(5)
            t1.metric("Avg trades / day", format_metric(avg_trades_per_day, 2))
            t2.metric("Avg hold (mins)", format_metric(avg_hold_minutes, 1))
            t3.metric("Median hold (mins)", format_metric(median_hold_minutes, 1))
            t4.metric("Hours with trades", f"{active_hours:,} / 24")
            t5.metric("Most active hour", f"{int(most_active_row['entry_hour_local']):02d}:00")
            st.caption(f"Hourly and weekday charts use {resolved_tz}. Session buckets remain UTC-based so you can see whether the edge is really spread across the clock or clustering around global liquidity windows.")

            td_left, td_right = st.columns(2)
            with td_left:
                build_hourly_entries_chart(hourly_df, resolved_tz)
                build_weekday_pnl_chart(weekday_df)
            with td_right:
                build_hourly_pnl_chart(hourly_df, resolved_tz)
                build_session_chart(session_df)

            build_hourly_heatmap(heat_df, resolved_tz)

            with st.expander("Hourly / weekday breakdown tables", expanded=False):
                st.markdown(f"**Best PnL hour ({resolved_tz})**: {int(best_pnl_row['entry_hour_local']):02d}:00")
                st.markdown("**Hourly summary**")
                st.dataframe(hourly_df, width="stretch", height=260)
                st.markdown("**Weekday summary**")
                st.dataframe(weekday_df, width="stretch", height=240)
                st.markdown("**Session summary (UTC)**")
                st.dataframe(session_df, width="stretch", height=220)

        st.subheader("Trades")
        st.dataframe(trades_df, width="stretch", height=360)
        st.download_button(
            "Download trades CSV",
            data=trades_df.to_csv(index=False).encode("utf-8"),
            file_name="btc_renko_trades_audited.csv",
            mime="text/csv",
        )

        st.subheader("Setups")
        st.dataframe(setup_df, width="stretch", height=320)
        st.download_button(
            "Download setups CSV",
            data=setup_df.to_csv(index=False).encode("utf-8"),
            file_name="btc_renko_setups_audited.csv",
            mime="text/csv",
        )

with opt_tab:
    st.caption("Constant starting capital. Position sizing is risk-based. Use this to compare max-open settings fairly under the same benchmark capital.")

    o1, o2, o3 = st.columns(3)
    with o1:
        brick_grid = st.text_input("Brick grid", value=str(brick_size))
        risk_grid_label = "Risk/trade USD grid" if risk_sizing_mode == "usd" else "Risk/trade % of starting capital grid"
        risk_grid = st.text_input(risk_grid_label, value=str(int(risk_per_trade_usd)) if risk_sizing_mode == "usd" else str(risk_per_trade_pct))
        stop_grid = st.text_input("Stop % grid", value=str(stop_loss_pct))
    with o2:
        target_grid = st.text_input("Target % grid", value=str(take_profit_pct))
        hold_grid = st.text_input("Max hold bars grid", value=str(max_hold_bars))
        max_open_grid = st.text_input("Max open positions grid", value="1,2,3,4,5")
    with o3:
        slip_grid = st.text_input("Max entry slip points grid", value=str(max_entry_slip_points))
        expiry_grid = st.text_input("Setup expiry bars grid", value=str(setup_expiry_bars))
        cooldown_grid = st.text_input("Cooldown bars grid", value=str(stopout_cooldown_bars))

    run_opt = st.button("Run optimiser")
    if run_opt:
        try:
            brick_vals = parse_float_grid(brick_grid)
            risk_vals = parse_float_grid(risk_grid)
            stop_vals = parse_float_grid(stop_grid)
            target_vals = parse_float_grid(target_grid)
            hold_vals = parse_int_grid(hold_grid)
            max_open_vals = parse_int_grid(max_open_grid)
            slip_vals = parse_float_grid(slip_grid)
            expiry_vals = parse_int_grid(expiry_grid)
            cooldown_vals = parse_int_grid(cooldown_grid)
            combos = list(itertools.product(brick_vals, risk_vals, stop_vals, target_vals, hold_vals, max_open_vals, slip_vals, expiry_vals, cooldown_vals))
        except Exception as exc:
            st.error(f"Invalid grid: {exc}")
            combos = []

        if combos:
            rows = []
            bar = st.progress(0)
            status = st.empty()
            total = len(combos)
            for n, combo in enumerate(combos, start=1):
                brick_v, risk_v, stop_v, target_v, hold_v, max_open_v, slip_v, expiry_v, cooldown_v = combo
                cfg = BotConfig(**cfg_base.__dict__)
                cfg.brick_size = float(brick_v)
                if risk_sizing_mode == "usd":
                    cfg.risk_sizing_mode = "usd"
                    cfg.risk_per_trade_usd = float(risk_v)
                else:
                    cfg.risk_sizing_mode = "pct_of_starting_capital"
                    cfg.risk_per_trade_pct = float(risk_v)
                    cfg.risk_per_trade_usd = float(cfg.starting_capital_usd) * (float(risk_v) / 100.0)
                cfg.stop_loss_pct = float(stop_v)
                cfg.take_profit_pct = float(target_v)
                cfg.max_hold_bars = int(hold_v)
                cfg.max_open_positions = int(max_open_v)
                cfg.max_entry_slip_points = float(slip_v)
                cfg.setup_expiry_bars = int(expiry_v)
                cfg.stopout_cooldown_bars = int(cooldown_v)
                try:
                    _, _, _, stats, _ = backtest_two_brick_execution_aware_multi(minute_df, cfg)
                    rows.append(
                        {
                            "brick_size": brick_v,
                            "risk_sizing_mode": cfg.risk_sizing_mode,
                            "risk_per_trade_input": risk_v,
                            "risk_per_trade_usd": cfg.risk_per_trade_usd,
                            "stop_loss_pct": stop_v,
                            "take_profit_pct": target_v,
                            "max_hold_bars": hold_v,
                            "max_open_positions": max_open_v,
                            "max_entry_slip_points": slip_v,
                            "setup_expiry_bars": expiry_v,
                            "stopout_cooldown_bars": cooldown_v,
                            **stats,
                        }
                    )
                except Exception as exc:
                    rows.append(
                        {
                            "brick_size": brick_v,
                            "risk_sizing_mode": cfg.risk_sizing_mode,
                            "risk_per_trade_input": risk_v,
                            "risk_per_trade_usd": cfg.risk_per_trade_usd,
                            "stop_loss_pct": stop_v,
                            "take_profit_pct": target_v,
                            "max_hold_bars": hold_v,
                            "max_open_positions": max_open_v,
                            "max_entry_slip_points": slip_v,
                            "setup_expiry_bars": expiry_v,
                            "stopout_cooldown_bars": cooldown_v,
                            "error": str(exc),
                        }
                    )
                bar.progress(n / total)
                status.caption(f"Completed {n}/{total}")
            st.session_state["exec_lab_opt_results_v10"] = pd.DataFrame(rows)

    if st.session_state["exec_lab_opt_results_v10"] is not None:
        opt_df = st.session_state["exec_lab_opt_results_v10"].copy()
        if "error" in opt_df.columns:
            bad = opt_df[opt_df["error"].notna()].copy()
            good = opt_df[opt_df["error"].isna()].copy()
        else:
            bad = pd.DataFrame()
            good = opt_df

        if not good.empty:
            sort_cols = [c for c in ["Return/MaxDD", "Return%", "Sharpe"] if c in good.columns]
            if sort_cols:
                good = good.sort_values(sort_cols, ascending=False).reset_index(drop=True)
            st.subheader("Optimiser results")
            st.dataframe(good, width="stretch", height=360)
            build_optimizer_results_chart(good)
            st.download_button(
                "Download optimiser CSV",
                data=good.to_csv(index=False).encode("utf-8"),
                file_name="btc_renko_optimiser_audited.csv",
                mime="text/csv",
            )
        if not bad.empty:
            st.subheader("Optimiser errors")
            st.dataframe(bad, width="stretch", height=220)

with notes_tab:
    st.markdown(
        """
### What this version fixes
- The trade ledger is the authority for win rate, average win/loss, payoff ratio, expectancy, streaks, and winning/losing days.
- Configured reward/risk is separated from realized payoff.
- Risk-per-trade is now a direct sizing control based on USD risk or fixed % of starting capital.
- Fractional spot-style sizing is allowed. There is no cash/notional gate killing otherwise valid runs.
- Avg loss below the configured stop is treated as valid only when the ledger shows earlier losing exits such as two-brick reversal or max-hold.

### What this version does **not** pretend to do
- It does not claim to reproduce the old 66.77% baseline unless you run it against the same base engine and the same BTC minute data.
- It does not mix configured ratios with realized outcomes.
        """
    )
