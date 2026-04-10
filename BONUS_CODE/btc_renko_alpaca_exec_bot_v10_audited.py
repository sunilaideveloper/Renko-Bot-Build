from __future__ import annotations

import argparse
import math
import os
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from btc_renko_alpaca_exec_bot_v7 import (
    APP_NAME,
    APP_VERSION as BASE_APP_VERSION,
    ArmedSetup,
    _entry_candidate_for_mode,
    _setup_to_dict,
    add_ma_regime_filter,
    add_stochastic_timing_filter,
    apply_cost_bps,
    apply_session_filter,
    build_signal_frame,
    compute_atr,
    fetch_alpaca_crypto_1m_bars,
    suggest_brick_size,
)

APP_VERSION = "v10_1_audited_risk_sizing_fixed"


@dataclass
class BotConfig:
    symbol: str = "BTC/USD"
    start: str = "2026-01-01"
    end: str = "2026-04-01"
    brick_size: float = 250.0
    atr_len: int = 14
    atr_hint_multiple: float = 0.5
    session_mode: str = "ALL"
    timezone_str: str = "UTC"
    session_start_hhmm: str = "00:00"
    session_end_hhmm: str = "23:59"
    starting_capital_usd: float = 10000.0
    risk_sizing_mode: str = "usd"
    risk_per_trade_usd: float = 100.0
    risk_per_trade_pct: float = 1.0
    stop_loss_pct: float = 1.50
    take_profit_pct: float = 0.75
    fee_bps: float = 0.0
    slippage_bps: float = 0.0
    max_hold_bars: int = 240
    api_key: str = ""
    secret_key: str = ""
    use_ma_filter: bool = True
    ma_length: int = 50
    use_ma_slope_filter: bool = False
    ma_slope_lookback: int = 5
    use_flip_chop_filter: bool = False
    flip_chop_lookback_bricks: int = 10
    max_direction_flips: int = 4
    stopout_cooldown_bars: int = 0
    use_stochastic_filter: bool = True
    stoch_k_len: int = 5
    stoch_k_smooth: int = 3
    stoch_d_len: int = 3
    stoch_oversold: float = 20.0
    stoch_overbought: float = 80.0
    stoch_entry_mode: str = "kd_bias"
    execution_mode: str = "armed_stop"
    setup_expiry_bars: int = 3
    entry_buffer_points: float = 0.0
    max_entry_slip_points: float = 125.0
    max_entry_slip_bricks: float = 0.5
    max_extra_bricks_after_signal: int = 0
    max_signal_bricks_in_minute: int = 2
    skip_if_signal_minute_burst: bool = True
    max_open_positions: int = 1


@dataclass
class PositionLayer:
    position_id: int
    side: str
    entry_time: pd.Timestamp
    entry_price: float
    trigger_price: float
    signal_time: pd.Timestamp
    signal_bricks_in_minute: int
    extra_bricks_after_signal: int
    qty: float
    notional_usd: float
    stop_price: float
    target_price: float
    planned_risk_usd: float
    planned_reward_usd: float
    open_positions_after_entry: int
    bars_held: int = 0
    entry_slip_points: float = 0.0
    entry_slip_bricks: float = 0.0


@dataclass
class TradeRecord:
    position_id: int
    side: str
    entry_time: pd.Timestamp
    exit_time: pd.Timestamp
    entry_price: float
    exit_price: float
    trigger_price: float
    entry_slip_points: float
    entry_slip_bricks: float
    qty: float
    entry_notional_usd: float
    pnl_usd: float
    gross_return_pct: float
    net_return_pct: float
    capital_return_pct: float
    planned_risk_usd: float
    planned_reward_usd: float
    realized_r_multiple: float
    exit_reason: str
    bars_held: int
    signal_time: pd.Timestamp
    signal_bricks_in_minute: int
    extra_bricks_after_signal: int
    execution_mode: str
    open_positions_after_entry: int


def resolve_risk_per_trade_usd(cfg: BotConfig) -> float:
    mode = str(getattr(cfg, "risk_sizing_mode", "usd") or "usd").strip().lower()
    if mode == "pct_of_starting_capital":
        return float(cfg.starting_capital_usd) * (float(getattr(cfg, "risk_per_trade_pct", 0.0)) / 100.0)
    return float(getattr(cfg, "risk_per_trade_usd", 0.0))


def risk_to_position_value_usd(risk_per_trade_usd: float, stop_loss_pct: float) -> float:
    stop_loss_pct = float(stop_loss_pct)
    if stop_loss_pct <= 0:
        return 0.0
    return float(risk_per_trade_usd) / (stop_loss_pct / 100.0)


def qty_from_risk_and_entry(entry_price: float, risk_per_trade_usd: float, stop_loss_pct: float) -> float:
    entry_price = float(entry_price)
    stop_loss_pct = float(stop_loss_pct)
    risk_per_trade_usd = float(risk_per_trade_usd)
    if entry_price <= 0 or stop_loss_pct <= 0 or risk_per_trade_usd <= 0:
        return 0.0
    stop_distance_usd = entry_price * (stop_loss_pct / 100.0)
    if stop_distance_usd <= 0:
        return 0.0
    return risk_per_trade_usd / stop_distance_usd


def _build_minute_frame(minute_df_raw: pd.DataFrame, cfg: BotConfig) -> pd.DataFrame:
    minute_df = apply_session_filter(
        minute_df_raw.copy(),
        timezone_str=cfg.timezone_str,
        session_mode=cfg.session_mode,
        session_start_hhmm=cfg.session_start_hhmm,
        session_end_hhmm=cfg.session_end_hhmm,
    )
    if minute_df.empty:
        raise ValueError("No data left after session filter.")

    minute_df = add_ma_regime_filter(
        minute_df,
        cfg.use_ma_filter,
        cfg.ma_length,
        cfg.use_ma_slope_filter,
        cfg.ma_slope_lookback,
    )
    minute_df["ATR14"] = compute_atr(minute_df, cfg.atr_len)
    renko, signals = build_signal_frame(minute_df, cfg.brick_size, cfg.flip_chop_lookback_bricks)
    minute_df = add_stochastic_timing_filter(
        minute_df,
        renko,
        cfg.use_stochastic_filter,
        cfg.stoch_k_len,
        cfg.stoch_k_smooth,
        cfg.stoch_d_len,
        cfg.stoch_oversold,
        cfg.stoch_overbought,
        cfg.stoch_entry_mode,
    )

    minute_df = minute_df.copy()
    for c in signals.columns:
        minute_df[c] = signals[c]

    if cfg.use_flip_chop_filter:
        minute_df["ChopAllowed"] = minute_df["RecentFlipCount"].fillna(0).astype(int) <= int(cfg.max_direction_flips)
    else:
        minute_df["ChopAllowed"] = True

    minute_df["LongAllowed"] = minute_df["LongAllowed"] & minute_df["StochLongAllowed"].fillna(False).astype(bool)
    minute_df["LongAllowed"] = minute_df["LongAllowed"] & minute_df["ChopAllowed"].fillna(False).astype(bool)
    minute_df["ShortAllowed"] = minute_df["ShortAllowed"] & minute_df["ChopAllowed"].fillna(False).astype(bool)
    minute_df["LongSignalAllowed"] = minute_df["LongSignal"] & minute_df["LongAllowed"]
    minute_df["ShortSignalAllowed"] = minute_df["ShortSignal"] & minute_df["ShortAllowed"]
    return minute_df


def _compute_streaks(trade_df: pd.DataFrame) -> Dict[str, int]:
    if trade_df.empty:
        return {"MaxConsecWinners": 0, "MaxConsecLosers": 0, "ScratchCount": 0}

    df = trade_df.copy()
    sort_col = "exit_time" if "exit_time" in df.columns else "entry_time"
    df[sort_col] = pd.to_datetime(df[sort_col], utc=True, errors="coerce")
    df = df.sort_values(sort_col, kind="stable").reset_index(drop=True)
    pnl = pd.to_numeric(df["pnl_usd"], errors="coerce").fillna(0.0)

    max_w = 0
    max_l = 0
    cur_w = 0
    cur_l = 0
    scratch = 0
    for v in pnl:
        if v > 0:
            cur_w += 1
            cur_l = 0
            max_w = max(max_w, cur_w)
        elif v < 0:
            cur_l += 1
            cur_w = 0
            max_l = max(max_l, cur_l)
        else:
            scratch += 1
            cur_w = 0
            cur_l = 0
    return {
        "MaxConsecWinners": int(max_w),
        "MaxConsecLosers": int(max_l),
        "ScratchCount": int(scratch),
    }


def _compute_day_stats(trade_df: pd.DataFrame) -> Dict[str, float]:
    if trade_df.empty:
        return {
            "WinningDays": 0,
            "LosingDays": 0,
            "FlatDays": 0,
            "BestDayPnLUSD": 0.0,
            "WorstDayPnLUSD": 0.0,
        }

    df = trade_df.copy()
    sort_col = "exit_time" if "exit_time" in df.columns else "entry_time"
    df[sort_col] = pd.to_datetime(df[sort_col], utc=True, errors="coerce")
    df = df[df[sort_col].notna()].copy()
    if df.empty:
        return {
            "WinningDays": 0,
            "LosingDays": 0,
            "FlatDays": 0,
            "BestDayPnLUSD": 0.0,
            "WorstDayPnLUSD": 0.0,
        }

    df["trade_day"] = df[sort_col].dt.floor("D")
    day_pnl = df.groupby("trade_day", as_index=False)["pnl_usd"].sum()
    return {
        "WinningDays": int((day_pnl["pnl_usd"] > 0).sum()),
        "LosingDays": int((day_pnl["pnl_usd"] < 0).sum()),
        "FlatDays": int((day_pnl["pnl_usd"] == 0).sum()),
        "BestDayPnLUSD": float(day_pnl["pnl_usd"].max()) if not day_pnl.empty else 0.0,
        "WorstDayPnLUSD": float(day_pnl["pnl_usd"].min()) if not day_pnl.empty else 0.0,
    }


def _compute_exit_reason_stats(trade_df: pd.DataFrame) -> Dict[str, int]:
    out: Dict[str, int] = {
        "ExitStopLoss": 0,
        "ExitTakeProfit": 0,
        "ExitTwoBrickReverse": 0,
        "ExitMaxHold": 0,
        "LosingStopLoss": 0,
        "LosingTwoBrickReverse": 0,
        "LosingMaxHold": 0,
    }
    if trade_df.empty or "exit_reason" not in trade_df.columns:
        return out

    reason_counts = trade_df["exit_reason"].astype(str).value_counts().to_dict()
    out["ExitStopLoss"] = int(reason_counts.get("stop_loss", 0))
    out["ExitTakeProfit"] = int(reason_counts.get("take_profit", 0))
    out["ExitTwoBrickReverse"] = int(reason_counts.get("two_brick_reverse", 0))
    out["ExitMaxHold"] = int(reason_counts.get("max_hold", 0))

    losing = trade_df.loc[pd.to_numeric(trade_df["pnl_usd"], errors="coerce") < 0].copy()
    if not losing.empty:
        losing_counts = losing["exit_reason"].astype(str).value_counts().to_dict()
        out["LosingStopLoss"] = int(losing_counts.get("stop_loss", 0))
        out["LosingTwoBrickReverse"] = int(losing_counts.get("two_brick_reverse", 0))
        out["LosingMaxHold"] = int(losing_counts.get("max_hold", 0))
    return out


def _stats_from_trade_df(trade_df: pd.DataFrame) -> Dict[str, float]:
    empty = {
        "PF": 0.0,
        "PF_Pct": 0.0,
        "Win%": 0.0,
        "Loss%": 0.0,
        "AvgTrade%": 0.0,
        "AvgEntrySlipPoints": 0.0,
        "AvgEntrySlipBricks": 0.0,
        "AvgWinUSD": 0.0,
        "AvgLossUSD": 0.0,
        "AvgWin%": 0.0,
        "AvgLoss%": 0.0,
        "PayoffRatio": 0.0,
        "ExpectancyUSD": 0.0,
        "Expectancy%": 0.0,
        "WinnerCount": 0,
        "LoserCount": 0,
        "GrossProfitUSD": 0.0,
        "GrossLossUSD": 0.0,
        "GrossProfitPct": 0.0,
        "GrossLossPct": 0.0,
        "TotalRealizedPnLUSD": 0.0,
        "AvgRealizedR": 0.0,
    }
    if trade_df.empty:
        return {**empty, **_compute_streaks(trade_df), **_compute_day_stats(trade_df), **_compute_exit_reason_stats(trade_df)}

    df = trade_df.copy()
    pnl = pd.to_numeric(df["pnl_usd"], errors="coerce").fillna(0.0)
    trade_ret = pd.to_numeric(df["net_return_pct"], errors="coerce").fillna(0.0)
    slip_pts = pd.to_numeric(df["entry_slip_points"], errors="coerce").fillna(0.0)
    slip_bricks = pd.to_numeric(df["entry_slip_bricks"], errors="coerce").fillna(0.0)
    r_mult = pd.to_numeric(df.get("realized_r_multiple", pd.Series(index=df.index, dtype=float)), errors="coerce").fillna(0.0)

    winners = df.loc[pnl > 0].copy()
    losers = df.loc[pnl < 0].copy()

    winner_count = int(len(winners))
    loser_count = int(len(losers))
    resolved_count = max(winner_count + loser_count, 1)

    gross_profit_usd = float(pd.to_numeric(winners["pnl_usd"], errors="coerce").sum()) if not winners.empty else 0.0
    gross_loss_usd = float(abs(pd.to_numeric(losers["pnl_usd"], errors="coerce").sum())) if not losers.empty else 0.0
    gross_profit_pct = float(pd.to_numeric(winners["net_return_pct"], errors="coerce").clip(lower=0).sum()) if not winners.empty else 0.0
    gross_loss_pct = float(abs(pd.to_numeric(losers["net_return_pct"], errors="coerce").clip(upper=0).sum())) if not losers.empty else 0.0

    avg_win_usd = float(pd.to_numeric(winners["pnl_usd"], errors="coerce").mean()) if not winners.empty else 0.0
    avg_loss_usd = float(abs(pd.to_numeric(losers["pnl_usd"], errors="coerce").mean())) if not losers.empty else 0.0
    avg_win_pct = float(pd.to_numeric(winners["net_return_pct"], errors="coerce").mean()) if not winners.empty else 0.0
    avg_loss_pct = float(abs(pd.to_numeric(losers["net_return_pct"], errors="coerce").mean())) if not losers.empty else 0.0

    win_pct = float((winner_count / resolved_count) * 100.0)
    loss_pct = float((loser_count / resolved_count) * 100.0)
    pf_usd = float(gross_profit_usd / gross_loss_usd) if gross_loss_usd > 0 else (float("inf") if gross_profit_usd > 0 else 0.0)
    pf_pct = float(gross_profit_pct / gross_loss_pct) if gross_loss_pct > 0 else (float("inf") if gross_profit_pct > 0 else 0.0)
    payoff_ratio = float(avg_win_pct / avg_loss_pct) if avg_loss_pct > 0 else (float("inf") if avg_win_pct > 0 else 0.0)
    expectancy_usd = float((win_pct / 100.0) * avg_win_usd - (loss_pct / 100.0) * avg_loss_usd)
    expectancy_pct = float((win_pct / 100.0) * avg_win_pct - (loss_pct / 100.0) * avg_loss_pct)

    return {
        "PF": pf_usd,
        "PF_Pct": pf_pct,
        "Win%": win_pct,
        "Loss%": loss_pct,
        "AvgTrade%": float(trade_ret.mean()) if len(trade_ret) else 0.0,
        "AvgEntrySlipPoints": float(slip_pts.mean()) if len(slip_pts) else 0.0,
        "AvgEntrySlipBricks": float(slip_bricks.mean()) if len(slip_bricks) else 0.0,
        "AvgWinUSD": avg_win_usd,
        "AvgLossUSD": avg_loss_usd,
        "AvgWin%": avg_win_pct,
        "AvgLoss%": avg_loss_pct,
        "PayoffRatio": payoff_ratio,
        "ExpectancyUSD": expectancy_usd,
        "Expectancy%": expectancy_pct,
        "WinnerCount": winner_count,
        "LoserCount": loser_count,
        "GrossProfitUSD": gross_profit_usd,
        "GrossLossUSD": gross_loss_usd,
        "GrossProfitPct": gross_profit_pct,
        "GrossLossPct": gross_loss_pct,
        "TotalRealizedPnLUSD": float(pnl.sum()),
        "AvgRealizedR": float(r_mult.mean()) if len(r_mult) else 0.0,
        **_compute_streaks(df),
        **_compute_day_stats(df),
        **_compute_exit_reason_stats(df),
    }


def _append_trade(
    trades: List[TradeRecord],
    pos: PositionLayer,
    cfg: BotConfig,
    exit_time: pd.Timestamp,
    exit_price: float,
    exit_reason: str,
    initial_capital: float,
) -> None:
    proceeds = pos.qty * exit_price
    pnl = proceeds - pos.notional_usd
    gross_return_pct = (exit_price / pos.entry_price - 1.0) * 100.0 if pos.entry_price > 0 else 0.0
    net_return_pct = (pnl / pos.notional_usd) * 100.0 if pos.notional_usd > 0 else 0.0
    capital_return_pct = (pnl / initial_capital) * 100.0 if initial_capital > 0 else 0.0
    realized_r_multiple = (pnl / pos.planned_risk_usd) if pos.planned_risk_usd > 0 else 0.0
    trades.append(
        TradeRecord(
            position_id=pos.position_id,
            side=pos.side,
            entry_time=pos.entry_time,
            exit_time=exit_time,
            entry_price=pos.entry_price,
            exit_price=exit_price,
            trigger_price=float(pos.trigger_price),
            entry_slip_points=float(pos.entry_slip_points),
            entry_slip_bricks=float(pos.entry_slip_bricks),
            qty=float(pos.qty),
            entry_notional_usd=float(pos.notional_usd),
            pnl_usd=float(pnl),
            gross_return_pct=float(gross_return_pct),
            net_return_pct=float(net_return_pct),
            capital_return_pct=float(capital_return_pct),
            planned_risk_usd=float(pos.planned_risk_usd),
            planned_reward_usd=float(pos.planned_reward_usd),
            realized_r_multiple=float(realized_r_multiple),
            exit_reason=str(exit_reason),
            bars_held=int(pos.bars_held),
            signal_time=pos.signal_time,
            signal_bricks_in_minute=int(pos.signal_bricks_in_minute),
            extra_bricks_after_signal=int(pos.extra_bricks_after_signal),
            execution_mode=str(cfg.execution_mode),
            open_positions_after_entry=int(pos.open_positions_after_entry),
        )
    )


def backtest_two_brick_execution_aware_multi(
    minute_df_raw: pd.DataFrame, cfg: BotConfig
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, float], pd.DataFrame]:
    if int(cfg.max_open_positions) < 1:
        raise ValueError("max_open_positions must be >= 1")
    if float(cfg.starting_capital_usd) <= 0:
        raise ValueError("starting_capital_usd must be > 0")
    if float(cfg.stop_loss_pct) <= 0:
        raise ValueError("stop_loss_pct must be > 0")
    if float(cfg.take_profit_pct) <= 0:
        raise ValueError("take_profit_pct must be > 0")

    minute_df = _build_minute_frame(minute_df_raw, cfg)

    n = len(minute_df)
    idx = minute_df.index
    if n == 0:
        raise ValueError("No rows available after preprocessing.")

    open_a = minute_df["Open"].to_numpy(dtype=float)
    high_a = minute_df["High"].to_numpy(dtype=float)
    low_a = minute_df["Low"].to_numpy(dtype=float)
    close_a = minute_df["Close"].to_numpy(dtype=float)
    long_signal_a = minute_df["LongSignal"].to_numpy(dtype=bool)
    short_signal_a = minute_df["ShortSignal"].to_numpy(dtype=bool)
    long_allowed_a = minute_df["LongAllowed"].to_numpy(dtype=bool)
    stoch_allowed_a = minute_df["StochLongAllowed"].to_numpy(dtype=bool) if "StochLongAllowed" in minute_df.columns else np.ones(n, dtype=bool)
    maslope_allowed_a = minute_df["MASlopeUp"].to_numpy(dtype=bool) if "MASlopeUp" in minute_df.columns else np.ones(n, dtype=bool)
    chop_allowed_a = minute_df["ChopAllowed"].to_numpy(dtype=bool) if "ChopAllowed" in minute_df.columns else np.ones(n, dtype=bool)
    recent_flip_count_a = minute_df["RecentFlipCount"].to_numpy(dtype=int) if "RecentFlipCount" in minute_df.columns else np.zeros(n, dtype=int)
    stoch_k_a = pd.to_numeric(minute_df["StochK"], errors="coerce").to_numpy(dtype=float) if "StochK" in minute_df.columns else np.full(n, np.nan)
    stoch_d_a = pd.to_numeric(minute_df["StochD"], errors="coerce").to_numpy(dtype=float) if "StochD" in minute_df.columns else np.full(n, np.nan)
    trigger_a = minute_df["TriggerPrice"].to_numpy(dtype=float)
    signal_bricks_a = minute_df["SignalBricksInMinute"].to_numpy(dtype=int)
    extra_bricks_a = minute_df["ExtraBricksAfterSignal"].to_numpy(dtype=int)

    trades: List[TradeRecord] = []
    equity_rows: List[Dict[str, object]] = []
    setup_rows: List[Dict[str, object]] = []

    initial_capital = float(cfg.starting_capital_usd)
    effective_risk_per_trade_usd = float(resolve_risk_per_trade_usd(cfg))
    if effective_risk_per_trade_usd <= 0:
        raise ValueError("effective risk per trade must be > 0")
    effective_risk_pct_of_capital = (effective_risk_per_trade_usd / initial_capital) * 100.0 if initial_capital > 0 else 0.0
    realized_pnl_usd = 0.0

    open_positions: List[PositionLayer] = []
    next_position_id = 1
    peak_open_positions = 0
    armed: Optional[ArmedSetup] = None
    stopout_cooldown_until_index = -1

    first_ts = idx[0]
    equity_rows.append(
        {
            "Date": first_ts,
            "Equity": float(initial_capital),
            "RealizedPnLUSD": 0.0,
            "UnrealizedPnLUSD": 0.0,
            "PositionValue": 0.0,
            "OpenPositions": 0,
        }
    )

    for i in range(n):
        ts = idx[i]
        open_px = open_a[i]
        high_px = high_a[i]
        low_px = low_a[i]
        close_px = close_a[i]

        remaining_positions: List[PositionLayer] = []
        for pos in open_positions:
            pos.bars_held += 1
            exit_reason: Optional[str] = None
            exit_exec: Optional[float] = None

            if low_px <= pos.stop_price:
                exit_reason = "stop_loss"
                exit_exec = apply_cost_bps(pos.stop_price, cfg.slippage_bps + cfg.fee_bps, "sell")
            elif high_px >= pos.target_price:
                exit_reason = "take_profit"
                exit_exec = apply_cost_bps(pos.target_price, cfg.slippage_bps + cfg.fee_bps, "sell")
            elif short_signal_a[i]:
                exit_reason = "two_brick_reverse"
                exit_exec = apply_cost_bps(open_px, cfg.slippage_bps + cfg.fee_bps, "sell")
            elif pos.bars_held >= int(cfg.max_hold_bars):
                exit_reason = "max_hold"
                exit_exec = apply_cost_bps(open_px, cfg.slippage_bps + cfg.fee_bps, "sell")

            if exit_reason is None or exit_exec is None:
                remaining_positions.append(pos)
                continue

            pnl = float(pos.qty * exit_exec - pos.notional_usd)
            _append_trade(
                trades=trades,
                pos=pos,
                cfg=cfg,
                exit_time=ts,
                exit_price=float(exit_exec),
                exit_reason=str(exit_reason),
                initial_capital=initial_capital,
            )
            realized_pnl_usd += pnl
            if exit_reason == "stop_loss" and int(cfg.stopout_cooldown_bars) > 0:
                stopout_cooldown_until_index = max(stopout_cooldown_until_index, i + int(cfg.stopout_cooldown_bars))

        open_positions = remaining_positions

        if armed is not None:
            if i > armed.expiry_index:
                setup_rows.append(_setup_to_dict(armed, "expired", expired_time=ts))
                armed = None
            else:
                candidate = _entry_candidate_for_mode(
                    cfg.execution_mode,
                    armed,
                    i,
                    ts,
                    open_px=open_px,
                    high_px=high_px,
                    close_px=close_px,
                )
                if candidate is not None:
                    if len(open_positions) >= int(cfg.max_open_positions):
                        pass
                    else:
                        setup_ref = armed
                        candidate_fill, entry_reason = candidate
                        slip_points = max(0.0, float(candidate_fill) - float(setup_ref.trigger_price))
                        slip_bricks = slip_points / float(cfg.brick_size) if cfg.brick_size > 0 else np.nan
                        too_much_slip = (slip_points > float(cfg.max_entry_slip_points)) or (slip_bricks > float(cfg.max_entry_slip_bricks))
                        if too_much_slip:
                            setup_rows.append(
                                _setup_to_dict(
                                    setup_ref,
                                    "skip_slip",
                                    fill_time=ts,
                                    candidate_fill=float(candidate_fill),
                                    entry_reason=entry_reason,
                                    slip_points=float(slip_points),
                                    slip_bricks=float(slip_bricks),
                                )
                            )
                            armed = None
                        else:
                            entry_exec = apply_cost_bps(candidate_fill, cfg.slippage_bps + cfg.fee_bps, "buy")
                            qty = float(qty_from_risk_and_entry(entry_exec, effective_risk_per_trade_usd, cfg.stop_loss_pct))
                            layer_position_value = float(qty * entry_exec)
                            open_positions_after_entry = int(len(open_positions) + 1)
                            pos = PositionLayer(
                                position_id=next_position_id,
                                side="long",
                                entry_time=ts,
                                entry_price=float(entry_exec),
                                trigger_price=float(setup_ref.trigger_price),
                                signal_time=setup_ref.signal_time,
                                signal_bricks_in_minute=int(setup_ref.signal_bricks_in_minute),
                                extra_bricks_after_signal=int(setup_ref.extra_bricks_after_signal),
                                qty=float(qty),
                                notional_usd=float(layer_position_value),
                                stop_price=float(entry_exec * (1.0 - cfg.stop_loss_pct / 100.0)),
                                target_price=float(entry_exec * (1.0 + cfg.take_profit_pct / 100.0)),
                                planned_risk_usd=float(effective_risk_per_trade_usd),
                                planned_reward_usd=float(layer_position_value * (cfg.take_profit_pct / 100.0)),
                                open_positions_after_entry=open_positions_after_entry,
                                bars_held=0,
                                entry_slip_points=float(slip_points),
                                entry_slip_bricks=float(slip_bricks),
                            )
                            open_positions.append(pos)
                            peak_open_positions = max(peak_open_positions, len(open_positions))
                            setup_rows.append(
                                _setup_to_dict(
                                    setup_ref,
                                    "filled",
                                    fill_time=ts,
                                    fill_price=float(entry_exec),
                                    entry_reason=entry_reason,
                                    slip_points=float(slip_points),
                                    slip_bricks=float(slip_bricks),
                                    open_positions_after_fill=len(open_positions),
                                    position_id=next_position_id,
                                )
                            )
                            next_position_id += 1
                            armed = None

        if long_signal_a[i] and armed is None:
            setup = ArmedSetup(
                signal_time=ts,
                signal_index=i,
                trigger_price=float(trigger_a[i] + cfg.entry_buffer_points),
                trigger_brick_close=float(trigger_a[i]),
                signal_price_close=float(close_px),
                signal_open=float(open_px),
                signal_high=float(high_px),
                signal_low=float(low_px),
                signal_bricks_in_minute=int(signal_bricks_a[i]),
                extra_bricks_after_signal=int(extra_bricks_a[i]),
                expiry_index=i + max(0, int(cfg.setup_expiry_bars)),
            )

            if i <= int(stopout_cooldown_until_index):
                setup_rows.append(_setup_to_dict(setup, "skip_cooldown", cooldown_until_index=int(stopout_cooldown_until_index)))
            elif cfg.use_ma_slope_filter and not bool(maslope_allowed_a[i]):
                setup_rows.append(_setup_to_dict(setup, "skip_ma_slope", ma_slope=float(minute_df.iloc[i].get("MASlope", np.nan))))
            elif cfg.use_ma_filter and not bool((minute_df["Close"].iloc[i] > minute_df["MA"].iloc[i]) if pd.notna(minute_df["MA"].iloc[i]) else False):
                setup_rows.append(_setup_to_dict(setup, "skip_ma"))
            elif cfg.use_stochastic_filter and not bool(stoch_allowed_a[i]):
                setup_rows.append(
                    _setup_to_dict(
                        setup,
                        "skip_stoch",
                        stoch_k=float(stoch_k_a[i]) if math.isfinite(float(stoch_k_a[i])) else np.nan,
                        stoch_d=float(stoch_d_a[i]) if math.isfinite(float(stoch_d_a[i])) else np.nan,
                        stoch_mode=str(cfg.stoch_entry_mode),
                    )
                )
            elif cfg.use_flip_chop_filter and not bool(chop_allowed_a[i]):
                setup_rows.append(_setup_to_dict(setup, "skip_chop", recent_flip_count=int(recent_flip_count_a[i])))
            elif not bool(long_allowed_a[i]):
                setup_rows.append(_setup_to_dict(setup, "skip_ma"))
            elif cfg.skip_if_signal_minute_burst and (
                int(signal_bricks_a[i]) > int(cfg.max_signal_bricks_in_minute)
                or int(extra_bricks_a[i]) > int(cfg.max_extra_bricks_after_signal)
            ):
                setup_rows.append(_setup_to_dict(setup, "skip_burst"))
            else:
                if cfg.execution_mode == "signal_bar_close_approx":
                    candidate = _entry_candidate_for_mode(
                        cfg.execution_mode,
                        setup,
                        i,
                        ts,
                        open_px=open_px,
                        high_px=high_px,
                        close_px=close_px,
                    )
                    if candidate is not None:
                        candidate_fill, entry_reason = candidate
                        slip_points = max(0.0, float(candidate_fill) - float(setup.trigger_price))
                        slip_bricks = slip_points / float(cfg.brick_size) if cfg.brick_size > 0 else np.nan
                        too_much_slip = (slip_points > float(cfg.max_entry_slip_points)) or (slip_bricks > float(cfg.max_entry_slip_bricks))
                        if too_much_slip:
                            setup_rows.append(
                                _setup_to_dict(
                                    setup,
                                    "skip_slip",
                                    fill_time=ts,
                                    candidate_fill=float(candidate_fill),
                                    entry_reason=entry_reason,
                                    slip_points=float(slip_points),
                                    slip_bricks=float(slip_bricks),
                                )
                            )
                        elif len(open_positions) >= int(cfg.max_open_positions):
                            setup_rows.append(_setup_to_dict(setup, "skip_capacity", capacity=int(cfg.max_open_positions)))
                        else:
                            entry_exec = apply_cost_bps(candidate_fill, cfg.slippage_bps + cfg.fee_bps, "buy")
                            qty = float(qty_from_risk_and_entry(entry_exec, effective_risk_per_trade_usd, cfg.stop_loss_pct))
                            layer_position_value = float(qty * entry_exec)
                            open_positions_after_entry = int(len(open_positions) + 1)
                            pos = PositionLayer(
                                position_id=next_position_id,
                                side="long",
                                entry_time=ts,
                                entry_price=float(entry_exec),
                                trigger_price=float(setup.trigger_price),
                                signal_time=setup.signal_time,
                                signal_bricks_in_minute=int(setup.signal_bricks_in_minute),
                                extra_bricks_after_signal=int(setup.extra_bricks_after_signal),
                                qty=float(qty),
                                notional_usd=float(layer_position_value),
                                stop_price=float(entry_exec * (1.0 - cfg.stop_loss_pct / 100.0)),
                                target_price=float(entry_exec * (1.0 + cfg.take_profit_pct / 100.0)),
                                planned_risk_usd=float(effective_risk_per_trade_usd),
                                planned_reward_usd=float(layer_position_value * (cfg.take_profit_pct / 100.0)),
                                open_positions_after_entry=open_positions_after_entry,
                                bars_held=0,
                                entry_slip_points=float(slip_points),
                                entry_slip_bricks=float(slip_bricks),
                            )
                            open_positions.append(pos)
                            peak_open_positions = max(peak_open_positions, len(open_positions))
                            setup_rows.append(
                                _setup_to_dict(
                                    setup,
                                    "filled",
                                    fill_time=ts,
                                    fill_price=float(entry_exec),
                                    entry_reason=entry_reason,
                                    slip_points=float(slip_points),
                                    slip_bricks=float(slip_bricks),
                                    open_positions_after_fill=len(open_positions),
                                    position_id=next_position_id,
                                )
                            )
                            next_position_id += 1
                    else:
                        setup_rows.append(_setup_to_dict(setup, "skip_untriggered_signal_bar"))
                else:
                    armed = setup
                    setup_rows.append(_setup_to_dict(setup, "armed"))

        position_value = float(sum(pos.qty * close_px for pos in open_positions))
        open_cost_basis = float(sum(pos.notional_usd for pos in open_positions))
        unrealized_pnl_usd = float(position_value - open_cost_basis)
        equity_rows.append(
            {
                "Date": ts,
                "Equity": float(initial_capital + realized_pnl_usd + unrealized_pnl_usd),
                "RealizedPnLUSD": float(realized_pnl_usd),
                "UnrealizedPnLUSD": float(unrealized_pnl_usd),
                "PositionValue": float(position_value),
                "OpenPositions": int(len(open_positions)),
            }
        )

    if armed is not None:
        setup_rows.append(_setup_to_dict(armed, "expired_end_of_data", expired_time=idx[-1]))

    equity_df = pd.DataFrame(equity_rows)
    trade_df = pd.DataFrame([asdict(t) for t in trades])
    setup_df = pd.DataFrame(setup_rows)
    diag_df = minute_df.reset_index().rename(columns={"index": "Date"})
    diag_df = diag_df.merge(equity_df[["Date", "OpenPositions"]], on="Date", how="left")

    eq = pd.to_numeric(equity_df["Equity"], errors="coerce").fillna(initial_capital)
    running_peak = eq.cummax()
    dd = eq / running_peak - 1.0
    max_dd_pct = float(abs(dd.min() * 100.0)) if not dd.empty else 0.0
    ending_equity = float(eq.iloc[-1]) if len(eq) else initial_capital
    total_return_pct = ((ending_equity / initial_capital) - 1.0) * 100.0 if initial_capital > 0 else 0.0

    daily_eq = equity_df.copy()
    daily_eq["Date"] = pd.to_datetime(daily_eq["Date"], utc=True, errors="coerce")
    daily_eq = daily_eq[daily_eq["Date"].notna()].copy()
    if not daily_eq.empty:
        daily_eq["Day"] = daily_eq["Date"].dt.floor("D")
        daily_eq = daily_eq.groupby("Day", as_index=False)["Equity"].last()
        daily_eq["Ret"] = daily_eq["Equity"].pct_change().fillna(0.0)
        ret_std = float(daily_eq["Ret"].std(ddof=0))
        sharpe = float((daily_eq["Ret"].mean() / ret_std) * math.sqrt(365.0)) if ret_std > 0 else 0.0
    else:
        sharpe = 0.0

    setup_status_counts = setup_df["status"].value_counts().to_dict() if not setup_df.empty and "status" in setup_df.columns else {}
    reward_risk_ratio = float(cfg.take_profit_pct / cfg.stop_loss_pct) if float(cfg.stop_loss_pct) > 0 else np.nan
    risk_reward_ratio = float(cfg.stop_loss_pct / cfg.take_profit_pct) if float(cfg.take_profit_pct) > 0 else np.nan
    return_over_maxdd = float(total_return_pct / max_dd_pct) if max_dd_pct > 0 else np.nan
    trade_stats = _stats_from_trade_df(trade_df)
    avg_open_positions = float(pd.to_numeric(equity_df["OpenPositions"], errors="coerce").mean()) if not equity_df.empty else 0.0

    stats: Dict[str, float] = {
        "Trades": int(len(trade_df)),
        "Return%": float(total_return_pct),
        "Sharpe": float(sharpe),
        "MaxDD%": float(max_dd_pct),
        "Return/MaxDD": float(return_over_maxdd) if pd.notna(return_over_maxdd) else np.nan,
        "Signals": int(long_signal_a.sum()),
        "Filled": int(setup_status_counts.get("filled", 0)),
        "Armed": int(setup_status_counts.get("armed", 0)),
        "Expired": int(setup_status_counts.get("expired", 0) + setup_status_counts.get("expired_end_of_data", 0)),
        "SkippedBurst": int(setup_status_counts.get("skip_burst", 0)),
        "SkippedSlip": int(setup_status_counts.get("skip_slip", 0)),
        "SkippedMA": int(setup_status_counts.get("skip_ma", 0)),
        "SkippedMASlope": int(setup_status_counts.get("skip_ma_slope", 0)),
        "SkippedStoch": int(setup_status_counts.get("skip_stoch", 0)),
        "SkippedChop": int(setup_status_counts.get("skip_chop", 0)),
        "SkippedCooldown": int(setup_status_counts.get("skip_cooldown", 0)),
        "SkippedCapacity": int(setup_status_counts.get("skip_capacity", 0)),
        "ConfiguredRewardRisk": float(reward_risk_ratio) if pd.notna(reward_risk_ratio) else np.nan,
        "ConfiguredRiskReward": float(risk_reward_ratio) if pd.notna(risk_reward_ratio) else np.nan,
        "ConfiguredStopLossPct": float(cfg.stop_loss_pct),
        "ConfiguredTakeProfitPct": float(cfg.take_profit_pct),
        "StartingCapitalUSD": float(initial_capital),
        "EndingEquityUSD": float(ending_equity),
        "RiskSizingMode": str(cfg.risk_sizing_mode),
        "RiskPerTradeUSD": float(effective_risk_per_trade_usd),
        "RiskPerTradePctOfCapital": float(effective_risk_pct_of_capital),
        "RiskPerTradeInputUSD": float(cfg.risk_per_trade_usd),
        "RiskPerTradeInputPct": float(getattr(cfg, "risk_per_trade_pct", 0.0)),
        "MaxOpenPositionsConfigured": int(cfg.max_open_positions),
        "PeakOpenPositions": int(peak_open_positions),
        "AvgOpenPositions": float(avg_open_positions),
        **trade_stats,
    }
    return trade_df, equity_df, diag_df, stats, setup_df


def build_cli() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="BTC Renko multi-position execution-aware backtester")
    p.add_argument("--symbol", default="BTC/USD")
    p.add_argument("--start", default="2026-01-01")
    p.add_argument("--end", default="2026-04-01")
    p.add_argument("--brick-size", type=float, default=250.0)
    p.add_argument("--starting-capital-usd", type=float, default=10000.0)
    p.add_argument("--risk-sizing-mode", choices=["usd", "pct_of_starting_capital"], default="usd")
    p.add_argument("--risk-per-trade-usd", type=float, default=100.0)
    p.add_argument("--risk-per-trade-pct", type=float, default=1.0)
    p.add_argument("--stop-loss-pct", type=float, default=1.50)
    p.add_argument("--take-profit-pct", type=float, default=0.75)
    p.add_argument("--max-hold-bars", type=int, default=240)
    p.add_argument("--max-open-positions", type=int, default=1)
    p.add_argument("--use-ma-filter", action="store_true")
    p.add_argument("--ma-length", type=int, default=50)
    p.add_argument("--use-ma-slope-filter", action="store_true")
    p.add_argument("--ma-slope-lookback", type=int, default=5)
    p.add_argument("--use-flip-chop-filter", action="store_true")
    p.add_argument("--flip-chop-lookback-bricks", type=int, default=10)
    p.add_argument("--max-direction-flips", type=int, default=4)
    p.add_argument("--stopout-cooldown-bars", type=int, default=0)
    p.add_argument("--use-stochastic-filter", action="store_true")
    p.add_argument("--stoch-entry-mode", choices=["kd_bias", "kd_cross", "obos"], default="kd_bias")
    p.add_argument("--stoch-k-len", type=int, default=5)
    p.add_argument("--stoch-k-smooth", type=int, default=3)
    p.add_argument("--stoch-d-len", type=int, default=3)
    p.add_argument("--stoch-oversold", type=float, default=20.0)
    p.add_argument("--stoch-overbought", type=float, default=80.0)
    p.add_argument("--execution-mode", choices=["armed_stop", "next_bar_market", "signal_bar_close_approx"], default="armed_stop")
    p.add_argument("--setup-expiry-bars", type=int, default=3)
    p.add_argument("--entry-buffer-points", type=float, default=0.0)
    p.add_argument("--max-entry-slip-points", type=float, default=125.0)
    p.add_argument("--max-entry-slip-bricks", type=float, default=0.5)
    p.add_argument("--max-extra-bricks-after-signal", type=int, default=0)
    p.add_argument("--max-signal-bricks-in-minute", type=int, default=2)
    p.add_argument("--skip-if-signal-minute-burst", action="store_true")
    p.add_argument("--session-mode", choices=["ALL", "CUSTOM"], default="ALL")
    p.add_argument("--timezone", default="UTC")
    p.add_argument("--session-start", default="00:00")
    p.add_argument("--session-end", default="23:59")
    p.add_argument("--fee-bps", type=float, default=0.0)
    p.add_argument("--slippage-bps", type=float, default=0.0)
    p.add_argument("--api-key", default=os.getenv("APCA_API_KEY_ID", ""))
    p.add_argument("--secret-key", default=os.getenv("APCA_API_SECRET_KEY", ""))
    return p


def config_from_args(args: argparse.Namespace) -> BotConfig:
    cfg = BotConfig(
        symbol=str(args.symbol),
        start=str(args.start),
        end=str(args.end),
        brick_size=float(args.brick_size),
        starting_capital_usd=float(args.starting_capital_usd),
        risk_sizing_mode=str(args.risk_sizing_mode),
        risk_per_trade_usd=float(args.risk_per_trade_usd),
        risk_per_trade_pct=float(args.risk_per_trade_pct),
        stop_loss_pct=float(args.stop_loss_pct),
        take_profit_pct=float(args.take_profit_pct),
        max_hold_bars=int(args.max_hold_bars),
        max_open_positions=int(args.max_open_positions),
        use_ma_filter=bool(args.use_ma_filter),
        ma_length=int(args.ma_length),
        use_ma_slope_filter=bool(args.use_ma_slope_filter),
        ma_slope_lookback=int(args.ma_slope_lookback),
        use_flip_chop_filter=bool(args.use_flip_chop_filter),
        flip_chop_lookback_bricks=int(args.flip_chop_lookback_bricks),
        max_direction_flips=int(args.max_direction_flips),
        stopout_cooldown_bars=int(args.stopout_cooldown_bars),
        use_stochastic_filter=bool(args.use_stochastic_filter),
        stoch_entry_mode=str(args.stoch_entry_mode),
        stoch_k_len=int(args.stoch_k_len),
        stoch_k_smooth=int(args.stoch_k_smooth),
        stoch_d_len=int(args.stoch_d_len),
        stoch_oversold=float(args.stoch_oversold),
        stoch_overbought=float(args.stoch_overbought),
        execution_mode=str(args.execution_mode),
        setup_expiry_bars=int(args.setup_expiry_bars),
        entry_buffer_points=float(args.entry_buffer_points),
        max_entry_slip_points=float(args.max_entry_slip_points),
        max_entry_slip_bricks=float(args.max_entry_slip_bricks),
        max_extra_bricks_after_signal=int(args.max_extra_bricks_after_signal),
        max_signal_bricks_in_minute=int(args.max_signal_bricks_in_minute),
        skip_if_signal_minute_burst=bool(args.skip_if_signal_minute_burst),
        session_mode=str(args.session_mode),
        timezone_str=str(args.timezone),
        session_start_hhmm=str(args.session_start),
        session_end_hhmm=str(args.session_end),
        fee_bps=float(args.fee_bps),
        slippage_bps=float(args.slippage_bps),
        api_key=str(args.api_key),
        secret_key=str(args.secret_key),
    )
    if "--skip-if-signal-minute-burst" not in os.sys.argv:
        cfg.skip_if_signal_minute_burst = True
    return cfg


def main() -> int:
    args = build_cli().parse_args()
    cfg = config_from_args(args)
    minute_df = fetch_alpaca_crypto_1m_bars(
        symbol=cfg.symbol,
        start_date=cfg.start,
        end_date=cfg.end,
        api_key=cfg.api_key,
        secret_key=cfg.secret_key,
    )
    _, _, _, stats, _ = backtest_two_brick_execution_aware_multi(minute_df, cfg)
    print(f"{APP_NAME} {APP_VERSION} (base {BASE_APP_VERSION})")
    for k in [
        "Return%",
        "MaxDD%",
        "Sharpe",
        "Trades",
        "Win%",
        "PayoffRatio",
        "Expectancy%",
        "Return/MaxDD",
        "MaxOpenPositionsConfigured",
        "PeakOpenPositions",
        "RiskPerTradeUSD",
    ]:
        print(f"{k}: {stats.get(k)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
