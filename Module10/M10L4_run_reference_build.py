# module10_lesson4_run_reference_build.py

"""
MODULE 10 - LESSON 4
Run the Reference Build

PURPOSE
-------
This file performs the first true commissioning run of the final reference bot.

Lesson 1 locked the build.
Lesson 2 created the config and runner structure.
Lesson 3 connected the full pipeline.
Lesson 4 now runs that reference machine as a supervised bot session.

This file is NOT just another pipeline demo.
It wraps the connected machine in:
- boot checks
- lifecycle logging
- execution queue creation
- dashboard-facing visibility outputs
- artifact verification
- final run judgement

WHY THIS FILE EXISTS
--------------------
A finished bot is not proven by:
- having modules
- having config
- having a runner
- having a connected pipeline

A finished bot is proven when it can run and leave behind a clean,
readable operational trace.

That is what this file does.

WHAT THIS FILE DOES
-------------------
1. Loads a resolved config from Lesson 2 if provided.
2. Falls back to an internal reference config if needed.
3. Validates the reference run path.
4. Creates a run packet folder for Lesson 4 artifacts.
5. Creates lifecycle events for the boot and run sequence.
6. Processes the reference pipeline symbol by symbol.
7. Routes approved actions into a dry-run or paper-style execution queue.
8. Builds final state and dashboard visibility artifacts.
9. Verifies expected outputs were written.
10. Produces a final run verdict:
    - PASS
    - WARN
    - BLOCKED

IMPORTANT SCOPE NOTE
--------------------
This is still a controlled capstone lesson file.
It does not send real broker orders.
It creates execution queue records and run evidence.

RUN EXAMPLES
------------
Default run:
    python module10_lesson4_run_reference_build.py

Using Lesson 2 resolved config:
    python module10_lesson4_run_reference_build.py --config path/to/resolved_bot_config.json

Paper-style reference run:
    python module10_lesson4_run_reference_build.py --mode paper
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# ============================================================================
# SECTION 1 - INTERNAL FALLBACK CONFIG
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# The lesson should still run cleanly even if the student does not pass in the
# resolved config from Lesson 2.
#
# WHAT THIS REPRESENTS
# --------------------
# A locked reference config for the RENGA Lite path.
# ============================================================================

INTERNAL_FALLBACK_CONFIG: Dict[str, Any] = {
    "build_name": "reference_renga_lite",
    "created_at": "internal_reference",
    "blueprint": {
        "blueprint_name": "reference_renga_lite",
        "blueprint_source": "internal_reference",
        "final_status": "PASS",
        "lock_status": "LOCKED",
        "selections": {
            "data_layer": "databento_futures",
            "renko_engine": "renga_close_only",
            "feature_pack": "trend_stoch_confirmed",
            "strategy": "kd_cross_trend_long_short",
            "validation_path": "backtest_plus_walkforward",
            "risk_logic": "fixed_fractional",
            "execution_mode": "paper_alert_router",
            "dashboard": "streamlit_operator_dashboard",
            "operations_setup": "live_supervised_session",
        },
    },
    "environment": {
        "run_mode": "dry_run",
        "timezone": "America/New_York",
    },
    "paths": {
        "project_root": str((Path.cwd() / "renga_lite_reference_bot").resolve()),
        "config_dir": str((Path.cwd() / "renga_lite_reference_bot" / "config").resolve()),
        "logs_dir": str((Path.cwd() / "renga_lite_reference_bot" / "logs").resolve()),
        "reports_dir": str((Path.cwd() / "renga_lite_reference_bot" / "reports").resolve()),
        "state_dir": str((Path.cwd() / "renga_lite_reference_bot" / "state").resolve()),
        "run_packets_dir": str((Path.cwd() / "renga_lite_reference_bot" / "run_packets").resolve()),
    },
    "symbols": {
        "universe_name": "databento_futures_default_universe",
        "symbols": ["ES.c.0", "NQ.c.0", "GC.c.0"],
        "symbols_file": str((Path.cwd() / "renga_lite_reference_bot" / "config" / "symbols_reference.txt").resolve()),
    },
    "runtime": {
        "session_name": f"reference_renga_lite_dry_run_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}",
        "max_positions": 3,
        "session_filter": "US_RTH",
        "open_lockout_minutes": 5,
        "burst_skip_threshold": 3,
        "dry_run": True,
    },
    "runner_boot_order": [
        "1. Load blueprint",
        "2. Resolve environment",
        "3. Resolve paths",
        "4. Resolve symbols",
        "5. Resolve runtime settings",
        "6. Validate launch packet",
        "7. Create runner manifest",
        "8. Create reporting artifacts",
        "9. Hand off into full pipeline connection (Lesson 3)",
    ],
}


# ============================================================================
# SECTION 2 - REFERENCE CONSTANTS
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# Shared reference values should sit in one visible place rather than being
# scattered through the run logic.
# ============================================================================

BRICK_SIZE_BY_SYMBOL = {
    "ES.c.0": 10.0,
    "NQ.c.0": 20.0,
    "GC.c.0": 5.0,
}

POINT_VALUE_BY_SYMBOL = {
    "ES.c.0": 50.0,
    "NQ.c.0": 20.0,
    "GC.c.0": 100.0,
}

DEFAULT_ACCOUNT_EQUITY = 100_000.0
DEFAULT_RISK_FRACTION = 0.01
DEFAULT_STOP_BRICKS = 2
DEFAULT_SMA_LENGTH = 5
DEFAULT_STOCH_LENGTH = 5
DEFAULT_D_LENGTH = 3
DEFAULT_BARS_PER_SYMBOL = 120


# ============================================================================
# SECTION 3 - DATA MODELS
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# Lesson 4 needs a clean operational trace from each stage of the run.
# These models keep every handoff explicit and readable.
# ============================================================================

@dataclass
class ValidationResult:
    item: str
    status: str
    message: str
    operational_meaning: str
    action: str


@dataclass
class RunEvent:
    timestamp: str
    stage: str
    severity: str
    symbol: str
    message: str
    detail: str


@dataclass
class Bar:
    symbol: str
    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: int


@dataclass
class Brick:
    symbol: str
    confirmed_at: str
    brick_index: int
    direction: str
    open: float
    close: float
    brick_size: float


@dataclass
class FeatureRow:
    symbol: str
    confirmed_at: str
    brick_index: int
    close: float
    sma: Optional[float]
    trend: str
    k_value: Optional[float]
    d_value: Optional[float]
    bullish_cross: bool
    bearish_cross: bool


@dataclass
class StrategyDecision:
    symbol: str
    confirmed_at: str
    brick_index: int
    action: str
    side: str
    reason: str
    close: float


@dataclass
class RiskDecision:
    symbol: str
    confirmed_at: str
    action: str
    side: str
    approved: bool
    quantity: int
    risk_amount: float
    stop_distance_points: float
    per_contract_risk: float
    status: str
    reason: str


@dataclass
class ExecutionDecision:
    symbol: str
    confirmed_at: str
    action: str
    side: str
    route: str
    status: str
    quantity: int
    note: str


@dataclass
class SymbolRunState:
    symbol: str
    bars_processed: int
    bricks_created: int
    features_created: int
    strategy_actions: int
    approved_actions: int
    blocked_actions: int
    skipped_actions: int
    queued_actions: int
    final_position_side: str
    final_position_qty: int
    latest_close: Optional[float]


@dataclass
class ArtifactCheck:
    artifact_name: str
    exists: bool
    status: str
    message: str


# ============================================================================
# SECTION 4 - GENERAL HELPERS
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# These utility helpers keep the rest of the run file readable.
# ============================================================================

def load_config(config_path: Optional[str]) -> Dict[str, Any]:
    """Load a Lesson 2 resolved config if supplied, otherwise use the internal fallback."""
    if config_path is None:
        return INTERNAL_FALLBACK_CONFIG

    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    return json.loads(path.read_text(encoding="utf-8"))


def serialise_for_json(value: Any) -> Any:
    """Convert nested structures into JSON-safe forms."""
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {k: serialise_for_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [serialise_for_json(v) for v in value]
    return value


def make_validation(
    item: str,
    status: str,
    message: str,
    operational_meaning: str,
    action: str,
) -> ValidationResult:
    """Create a structured validation result."""
    return ValidationResult(
        item=item,
        status=status,
        message=message,
        operational_meaning=operational_meaning,
        action=action,
    )


def make_event(
    stage: str,
    severity: str,
    message: str,
    detail: str = "",
    symbol: str = "ALL",
) -> RunEvent:
    """Create a timestamped lifecycle event."""
    return RunEvent(
        timestamp=datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        stage=stage,
        severity=severity,
        symbol=symbol,
        message=message,
        detail=detail,
    )


# ============================================================================
# SECTION 5 - RUN VALIDATION
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# Lesson 4 is a reference-build commissioning file.
# It should only claim a clean PASS run if the incoming config matches the
# supported reference machine.
# ============================================================================

def validate_reference_run_path(config: Dict[str, Any], requested_mode: Optional[str]) -> List[ValidationResult]:
    """Validate whether the incoming config is suitable for the Lesson 4 reference run."""
    results: List[ValidationResult] = []

    blueprint = config["blueprint"]
    selections = blueprint["selections"]

    if blueprint["final_status"] == "BLOCKED":
        results.append(
            make_validation(
                "blueprint_status",
                "BLOCKED",
                "The incoming blueprint is blocked.",
                "The machine design was not approved earlier, so the reference run should not be treated as valid.",
                "Fix the build definition before running the reference bot.",
            )
        )
    else:
        results.append(
            make_validation(
                "blueprint_status",
                "PASS",
                f"Blueprint status is {blueprint['final_status']}.",
                "The machine design is structurally acceptable for a reference run.",
                "No action required.",
            )
        )

    if blueprint["lock_status"] == "LOCKED":
        results.append(
            make_validation(
                "blueprint_lock",
                "PASS",
                "Blueprint is locked.",
                "The machine being run is a formally frozen reference build rather than a floating draft.",
                "No action required.",
            )
        )
    elif blueprint["lock_status"] == "PROVISIONAL":
        results.append(
            make_validation(
                "blueprint_lock",
                "WARN",
                "Blueprint is only provisional.",
                "The run can still be instructive, but it is weaker as an official reference benchmark.",
                "Prefer a LOCKED blueprint before treating this run as the formal benchmark.",
            )
        )
    else:
        results.append(
            make_validation(
                "blueprint_lock",
                "BLOCKED",
                "Blueprint is not locked.",
                "The reference run would be launching from unstable design assumptions.",
                "Do not treat this as the clean benchmark run yet.",
            )
        )

    expected = {
        "renko_engine": "renga_close_only",
        "feature_pack": "trend_stoch_confirmed",
        "strategy": "kd_cross_trend_long_short",
        "risk_logic": "fixed_fractional",
        "execution_mode": "paper_alert_router",
    }

    for item, expected_value in expected.items():
        actual_value = selections.get(item)
        if actual_value == expected_value:
            results.append(
                make_validation(
                    item,
                    "PASS",
                    f"{item} matches the reference value '{expected_value}'.",
                    "This layer is aligned with the official reference run path.",
                    "No action required.",
                )
            )
        else:
            results.append(
                make_validation(
                    item,
                    "BLOCKED",
                    f"{item} is '{actual_value}', but the reference run expects '{expected_value}'.",
                    "The run path does not match the supported reference machine for this lesson.",
                    "Use the reference build or rewrite the run file for that custom path.",
                )
            )

    symbols = config["symbols"]["symbols"]
    if len(symbols) == 0:
        results.append(
            make_validation(
                "symbol_universe",
                "BLOCKED",
                "No symbols were resolved for the run.",
                "The machine has no instrument universe to process.",
                "Add at least one valid symbol before running the reference build.",
            )
        )
    else:
        results.append(
            make_validation(
                "symbol_universe",
                "PASS",
                f"Resolved {len(symbols)} symbols for the reference run.",
                "The machine has a concrete watchlist for the session.",
                "No action required.",
            )
        )

    if requested_mode is not None and requested_mode not in {"dry_run", "paper"}:
        results.append(
            make_validation(
                "requested_mode",
                "BLOCKED",
                f"Requested mode '{requested_mode}' is unsupported.",
                "The lesson only supports dry-run or paper-style commissioning.",
                "Use 'dry_run' or 'paper'.",
            )
        )
    else:
        results.append(
            make_validation(
                "requested_mode",
                "PASS",
                f"Requested mode is '{requested_mode or config['environment']['run_mode']}'.",
                "The lesson can interpret the requested session style.",
                "No action required.",
            )
        )

    return results


def determine_validation_status(results: List[ValidationResult]) -> Tuple[str, Dict[str, int]]:
    """Collapse validation results into one overall run-gate status."""
    counts = {"PASS": 0, "WARN": 0, "BLOCKED": 0}
    for result in results:
        counts[result.status] += 1

    if counts["BLOCKED"] > 0:
        return "BLOCKED", counts
    if counts["WARN"] > 0:
        return "WARN", counts
    return "PASS", counts


# ============================================================================
# SECTION 6 - DATA LAYER
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# The run needs structured input bars for each symbol.
# For teaching clarity, we use a deterministic reference generator.
# ============================================================================

def symbol_price_seed(symbol: str) -> float:
    """Return a stable base price for each symbol."""
    if symbol == "ES.c.0":
        return 5300.0
    if symbol == "NQ.c.0":
        return 18400.0
    if symbol == "GC.c.0":
        return 2360.0
    return 100.0 + float(sum(ord(ch) for ch in symbol) % 300)


def generate_reference_bars(symbol: str, bars_per_symbol: int) -> List[Bar]:
    """
    Generate a deterministic intraday-style bar sequence.

    WHY THIS EXISTS
    ---------------
    The run file needs input that reliably creates:
    - multiple Renko bricks
    - feature rows
    - strategy actions
    - a meaningful operational trace
    """
    base_price = symbol_price_seed(symbol)
    start = datetime(2026, 4, 6, 14, 30)

    volatility_scale = {
        "ES.c.0": 6.0,
        "NQ.c.0": 12.0,
        "GC.c.0": 4.0,
    }.get(symbol, 3.0)

    bars: List[Bar] = []
    previous_close = base_price

    for i in range(bars_per_symbol):
        timestamp = (start + timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S")

        cycle = math.sin(i / 4.0) * volatility_scale
        drift = (i * 0.25) if symbol != "GC.c.0" else (i * 0.12)
        pullback = math.cos(i / 7.0) * (volatility_scale / 2.0)

        close = base_price + drift + cycle + pullback
        open_price = previous_close
        high = max(open_price, close) + (volatility_scale * 0.20)
        low = min(open_price, close) - (volatility_scale * 0.20)
        volume = 1000 + (i * 17)

        bars.append(
            Bar(
                symbol=symbol,
                timestamp=timestamp,
                open=round(open_price, 2),
                high=round(high, 2),
                low=round(low, 2),
                close=round(close, 2),
                volume=volume,
            )
        )
        previous_close = close

    return bars


# ============================================================================
# SECTION 7 - RENKO ENGINE
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# This is the first transformation stage in the reference run.
# It turns time-based bars into confirmed close-only bricks.
# ============================================================================

def build_close_only_renko(symbol: str, bars: List[Bar]) -> List[Brick]:
    """Convert the generated bars into confirmed close-only Renko bricks."""
    brick_size = BRICK_SIZE_BY_SYMBOL.get(symbol, 1.0)
    if not bars:
        return []

    anchor = round(bars[0].close / brick_size) * brick_size
    last_brick_close = anchor
    bricks: List[Brick] = []
    brick_index = 0

    for bar in bars:
        while bar.close >= last_brick_close + brick_size:
            brick_open = last_brick_close
            brick_close = last_brick_close + brick_size
            bricks.append(
                Brick(
                    symbol=symbol,
                    confirmed_at=bar.timestamp,
                    brick_index=brick_index,
                    direction="UP",
                    open=round(brick_open, 2),
                    close=round(brick_close, 2),
                    brick_size=brick_size,
                )
            )
            last_brick_close = brick_close
            brick_index += 1

        while bar.close <= last_brick_close - brick_size:
            brick_open = last_brick_close
            brick_close = last_brick_close - brick_size
            bricks.append(
                Brick(
                    symbol=symbol,
                    confirmed_at=bar.timestamp,
                    brick_index=brick_index,
                    direction="DOWN",
                    open=round(brick_open, 2),
                    close=round(brick_close, 2),
                    brick_size=brick_size,
                )
            )
            last_brick_close = brick_close
            brick_index += 1

    return bricks


# ============================================================================
# SECTION 8 - FEATURE PACK
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# The feature layer converts bricks into measurable market state that the
# strategy layer can use directly.
# ============================================================================

def rolling_mean(values: List[float]) -> Optional[float]:
    """Return the mean of the values, or None if empty."""
    if not values:
        return None
    return sum(values) / len(values)


def build_trend_stoch_features(bricks: List[Brick]) -> List[FeatureRow]:
    """Build the reference trend + stochastic feature pack."""
    features: List[FeatureRow] = []
    close_history: List[float] = []
    k_history: List[float] = []

    for brick in bricks:
        close_history.append(brick.close)

        recent_for_sma = close_history[-DEFAULT_SMA_LENGTH:]
        sma = rolling_mean(recent_for_sma) if len(recent_for_sma) == DEFAULT_SMA_LENGTH else None

        if sma is None:
            trend = "NEUTRAL"
        elif brick.close > sma:
            trend = "BULL"
        elif brick.close < sma:
            trend = "BEAR"
        else:
            trend = "NEUTRAL"

        recent_for_stoch = close_history[-DEFAULT_STOCH_LENGTH:]
        if len(recent_for_stoch) == DEFAULT_STOCH_LENGTH:
            lowest_close = min(recent_for_stoch)
            highest_close = max(recent_for_stoch)
            if highest_close == lowest_close:
                k_value = 50.0
            else:
                k_value = ((brick.close - lowest_close) / (highest_close - lowest_close)) * 100.0
        else:
            k_value = None

        if k_value is not None:
            k_history.append(k_value)

        recent_k = k_history[-DEFAULT_D_LENGTH:]
        d_value = rolling_mean(recent_k) if len(recent_k) == DEFAULT_D_LENGTH else None

        bullish_cross = False
        bearish_cross = False

        if len(features) > 0:
            prev = features[-1]
            if (
                prev.k_value is not None
                and prev.d_value is not None
                and k_value is not None
                and d_value is not None
            ):
                bullish_cross = prev.k_value <= prev.d_value and k_value > d_value
                bearish_cross = prev.k_value >= prev.d_value and k_value < d_value

        features.append(
            FeatureRow(
                symbol=brick.symbol,
                confirmed_at=brick.confirmed_at,
                brick_index=brick.brick_index,
                close=brick.close,
                sma=round(sma, 4) if sma is not None else None,
                trend=trend,
                k_value=round(k_value, 4) if k_value is not None else None,
                d_value=round(d_value, 4) if d_value is not None else None,
                bullish_cross=bullish_cross,
                bearish_cross=bearish_cross,
            )
        )

    return features


# ============================================================================
# SECTION 9 - STRATEGY LAYER
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# Strategy turns measured market state into trade intent.
# It does NOT size or route the action.
# ============================================================================

def run_kd_cross_trend_strategy(features: List[FeatureRow]) -> List[StrategyDecision]:
    """Run the reference K/D cross trend strategy."""
    decisions: List[StrategyDecision] = []
    current_position = "FLAT"

    for row in features:
        if row.bullish_cross and row.trend == "BULL":
            if current_position == "SHORT":
                decisions.append(
                    StrategyDecision(
                        symbol=row.symbol,
                        confirmed_at=row.confirmed_at,
                        brick_index=row.brick_index,
                        action="SHORT_EXIT",
                        side="BUY_TO_COVER",
                        reason="Bullish cross against active short position.",
                        close=row.close,
                    )
                )
                current_position = "FLAT"

            if current_position == "FLAT":
                decisions.append(
                    StrategyDecision(
                        symbol=row.symbol,
                        confirmed_at=row.confirmed_at,
                        brick_index=row.brick_index,
                        action="LONG_ENTRY",
                        side="BUY",
                        reason="Bullish K/D cross with bull trend confirmation.",
                        close=row.close,
                    )
                )
                current_position = "LONG"

        elif row.bearish_cross and row.trend == "BEAR":
            if current_position == "LONG":
                decisions.append(
                    StrategyDecision(
                        symbol=row.symbol,
                        confirmed_at=row.confirmed_at,
                        brick_index=row.brick_index,
                        action="LONG_EXIT",
                        side="SELL",
                        reason="Bearish cross against active long position.",
                        close=row.close,
                    )
                )
                current_position = "FLAT"

            if current_position == "FLAT":
                decisions.append(
                    StrategyDecision(
                        symbol=row.symbol,
                        confirmed_at=row.confirmed_at,
                        brick_index=row.brick_index,
                        action="SHORT_ENTRY",
                        side="SELL_SHORT",
                        reason="Bearish K/D cross with bear trend confirmation.",
                        close=row.close,
                    )
                )
                current_position = "SHORT"

    return decisions


# ============================================================================
# SECTION 10 - RISK LAYER
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# Risk is the permission layer. Strategy intent does not automatically pass.
#
# IMPORTANT
# ---------
# The risk layer also tracks open positions so exits can be judged honestly.
# ============================================================================

class FixedFractionalRiskEngine:
    """Fixed fractional risk engine with symbol-level position tracking."""

    def __init__(self, account_equity: float, risk_fraction: float) -> None:
        self.account_equity = account_equity
        self.risk_fraction = risk_fraction
        self.position_registry: Dict[str, Dict[str, Any]] = {}

    def evaluate(self, decision: StrategyDecision) -> RiskDecision:
        """Evaluate a strategy decision and return an approved, blocked, or skipped risk result."""
        symbol = decision.symbol
        brick_size = BRICK_SIZE_BY_SYMBOL.get(symbol, 1.0)
        point_value = POINT_VALUE_BY_SYMBOL.get(symbol, 1.0)
        risk_amount = self.account_equity * self.risk_fraction
        stop_distance_points = brick_size * DEFAULT_STOP_BRICKS
        per_contract_risk = stop_distance_points * point_value

        if decision.action in {"LONG_ENTRY", "SHORT_ENTRY"}:
            if per_contract_risk <= 0:
                return RiskDecision(
                    symbol=symbol,
                    confirmed_at=decision.confirmed_at,
                    action=decision.action,
                    side=decision.side,
                    approved=False,
                    quantity=0,
                    risk_amount=round(risk_amount, 2),
                    stop_distance_points=round(stop_distance_points, 2),
                    per_contract_risk=round(per_contract_risk, 2),
                    status="BLOCKED",
                    reason="Per-contract risk was invalid.",
                )

            quantity = int(risk_amount // per_contract_risk)

            if quantity < 1:
                return RiskDecision(
                    symbol=symbol,
                    confirmed_at=decision.confirmed_at,
                    action=decision.action,
                    side=decision.side,
                    approved=False,
                    quantity=0,
                    risk_amount=round(risk_amount, 2),
                    stop_distance_points=round(stop_distance_points, 2),
                    per_contract_risk=round(per_contract_risk, 2),
                    status="BLOCKED",
                    reason="Fixed fractional sizing produced zero contracts.",
                )

            side_label = "LONG" if decision.action == "LONG_ENTRY" else "SHORT"
            self.position_registry[symbol] = {"side": side_label, "qty": quantity}

            return RiskDecision(
                symbol=symbol,
                confirmed_at=decision.confirmed_at,
                action=decision.action,
                side=decision.side,
                approved=True,
                quantity=quantity,
                risk_amount=round(risk_amount, 2),
                stop_distance_points=round(stop_distance_points, 2),
                per_contract_risk=round(per_contract_risk, 2),
                status="APPROVED",
                reason="Entry approved by fixed fractional risk logic.",
            )

        if decision.action in {"LONG_EXIT", "SHORT_EXIT"}:
            held = self.position_registry.get(symbol)
            if held is None or held["qty"] <= 0:
                return RiskDecision(
                    symbol=symbol,
                    confirmed_at=decision.confirmed_at,
                    action=decision.action,
                    side=decision.side,
                    approved=False,
                    quantity=0,
                    risk_amount=round(risk_amount, 2),
                    stop_distance_points=round(stop_distance_points, 2),
                    per_contract_risk=round(per_contract_risk, 2),
                    status="SKIPPED",
                    reason="Exit signal arrived but no open position was recorded.",
                )

            quantity = int(held["qty"])
            self.position_registry[symbol] = {"side": "FLAT", "qty": 0}

            return RiskDecision(
                symbol=symbol,
                confirmed_at=decision.confirmed_at,
                action=decision.action,
                side=decision.side,
                approved=True,
                quantity=quantity,
                risk_amount=round(risk_amount, 2),
                stop_distance_points=round(stop_distance_points, 2),
                per_contract_risk=round(per_contract_risk, 2),
                status="APPROVED",
                reason="Exit approved against recorded open position.",
            )

        return RiskDecision(
            symbol=symbol,
            confirmed_at=decision.confirmed_at,
            action=decision.action,
            side=decision.side,
            approved=False,
            quantity=0,
            risk_amount=round(risk_amount, 2),
            stop_distance_points=round(stop_distance_points, 2),
            per_contract_risk=round(per_contract_risk, 2),
            status="BLOCKED",
            reason="Unknown strategy action.",
        )

    def current_position(self, symbol: str) -> Tuple[str, int]:
        """Return the current tracked position for one symbol."""
        held = self.position_registry.get(symbol, {"side": "FLAT", "qty": 0})
        return held["side"], int(held["qty"])


# ============================================================================
# SECTION 11 - EXECUTION LAYER
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# Approved actions still need a run-style route.
#
# RUN BEHAVIOUR
# -------------
# - dry_run -> DRY_RUN_ALERT
# - paper   -> PAPER_ALERT
#
# IMPORTANT
# ---------
# This lesson creates queue records, not real broker orders.
# ============================================================================

def route_execution(run_mode: str, risk_decision: RiskDecision) -> ExecutionDecision:
    """Convert a risk decision into a queueable execution intent."""
    if not risk_decision.approved:
        return ExecutionDecision(
            symbol=risk_decision.symbol,
            confirmed_at=risk_decision.confirmed_at,
            action=risk_decision.action,
            side=risk_decision.side,
            route="NO_ROUTE",
            status=risk_decision.status,
            quantity=risk_decision.quantity,
            note=risk_decision.reason,
        )

    route = "DRY_RUN_ALERT" if run_mode == "dry_run" else "PAPER_ALERT"
    return ExecutionDecision(
        symbol=risk_decision.symbol,
        confirmed_at=risk_decision.confirmed_at,
        action=risk_decision.action,
        side=risk_decision.side,
        route=route,
        status="QUEUED",
        quantity=risk_decision.quantity,
        note=f"{risk_decision.action} routed to {route}.",
    )


# ============================================================================
# SECTION 12 - FULL SYMBOL RUN
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# This is where one symbol is pushed through the full run path:
# - bars
# - bricks
# - features
# - strategy
# - risk
# - execution
# - final state
# - lifecycle events
# ============================================================================

def run_symbol_reference_build(
    symbol: str,
    bars_per_symbol: int,
    run_mode: str,
    risk_engine: FixedFractionalRiskEngine,
) -> Dict[str, Any]:
    """Run the full reference build for one symbol and collect lifecycle events."""
    events: List[RunEvent] = []
    events.append(make_event("SYMBOL_START", "INFO", f"Starting symbol run for {symbol}.", symbol=symbol))

    bars = generate_reference_bars(symbol, bars_per_symbol)
    events.append(
        make_event(
            "DATA",
            "INFO",
            f"Generated {len(bars)} reference bars.",
            detail="Controlled deterministic bar stream created for commissioning run.",
            symbol=symbol,
        )
    )

    bricks = build_close_only_renko(symbol, bars)
    events.append(
        make_event(
            "RENKO",
            "INFO",
            f"Created {len(bricks)} confirmed bricks.",
            detail="Close-only Renko engine completed its transformation stage.",
            symbol=symbol,
        )
    )

    features = build_trend_stoch_features(bricks)
    events.append(
        make_event(
            "FEATURES",
            "INFO",
            f"Built {len(features)} feature rows.",
            detail="Trend and stochastic feature pack prepared strategy-ready market state.",
            symbol=symbol,
        )
    )

    strategy_decisions = run_kd_cross_trend_strategy(features)
    events.append(
        make_event(
            "STRATEGY",
            "INFO",
            f"Generated {len(strategy_decisions)} strategy decisions.",
            detail="Strategy layer converted feature state into trade intent.",
            symbol=symbol,
        )
    )

    risk_decisions: List[RiskDecision] = []
    execution_decisions: List[ExecutionDecision] = []

    for decision in strategy_decisions:
        risk_decision = risk_engine.evaluate(decision)
        risk_decisions.append(risk_decision)

        severity = "INFO" if risk_decision.status == "APPROVED" else ("WARN" if risk_decision.status == "SKIPPED" else "ERROR")
        events.append(
            make_event(
                "RISK",
                severity,
                f"{risk_decision.action} -> {risk_decision.status}",
                detail=risk_decision.reason,
                symbol=symbol,
            )
        )

        execution_decision = route_execution(run_mode, risk_decision)
        execution_decisions.append(execution_decision)

        exec_severity = "INFO" if execution_decision.status == "QUEUED" else ("WARN" if execution_decision.status == "SKIPPED" else "ERROR")
        events.append(
            make_event(
                "EXECUTION",
                exec_severity,
                f"{execution_decision.action} -> {execution_decision.status}",
                detail=f"Route={execution_decision.route}; Note={execution_decision.note}",
                symbol=symbol,
            )
        )

    final_side, final_qty = risk_engine.current_position(symbol)

    symbol_state = SymbolRunState(
        symbol=symbol,
        bars_processed=len(bars),
        bricks_created=len(bricks),
        features_created=len(features),
        strategy_actions=len(strategy_decisions),
        approved_actions=sum(1 for x in risk_decisions if x.status == "APPROVED"),
        blocked_actions=sum(1 for x in risk_decisions if x.status == "BLOCKED"),
        skipped_actions=sum(1 for x in risk_decisions if x.status == "SKIPPED"),
        queued_actions=sum(1 for x in execution_decisions if x.status == "QUEUED"),
        final_position_side=final_side,
        final_position_qty=final_qty,
        latest_close=bars[-1].close if bars else None,
    )

    events.append(
        make_event(
            "SYMBOL_END",
            "INFO",
            f"Completed symbol run for {symbol}.",
            detail=f"Final position={final_side} x {final_qty}",
            symbol=symbol,
        )
    )

    return {
        "events": events,
        "bars": bars,
        "bricks": bricks,
        "features": features,
        "strategy_decisions": strategy_decisions,
        "risk_decisions": risk_decisions,
        "execution_decisions": execution_decisions,
        "state": symbol_state,
    }


# ============================================================================
# SECTION 13 - RUN AGGREGATION
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# The session needs run-level outputs, not just individual symbol fragments.
# ============================================================================

def flatten_run_events(events: List[RunEvent]) -> List[Dict[str, Any]]:
    """Flatten lifecycle events into CSV-safe dictionaries."""
    return [serialise_for_json(asdict(event)) for event in events]


def flatten_execution_queue(execution_decisions: List[ExecutionDecision]) -> List[Dict[str, Any]]:
    """Flatten queued execution intents for CSV export."""
    rows: List[Dict[str, Any]] = []
    for decision in execution_decisions:
        rows.append(
            {
                "symbol": decision.symbol,
                "confirmed_at": decision.confirmed_at,
                "action": decision.action,
                "side": decision.side,
                "route": decision.route,
                "status": decision.status,
                "quantity": decision.quantity,
                "note": decision.note,
            }
        )
    return rows


def build_dashboard_snapshot(
    config: Dict[str, Any],
    validation_status: str,
    symbol_states: List[SymbolRunState],
    recent_events: List[RunEvent],
) -> Dict[str, Any]:
    """Build a dashboard-facing visibility snapshot for the run."""
    return {
        "build_name": config["build_name"],
        "run_mode": config["environment"]["run_mode"],
        "session_name": config["runtime"]["session_name"],
        "validation_status": validation_status,
        "operator_summary": {
            "symbols_processed": len(symbol_states),
            "approved_actions_total": sum(x.approved_actions for x in symbol_states),
            "blocked_actions_total": sum(x.blocked_actions for x in symbol_states),
            "skipped_actions_total": sum(x.skipped_actions for x in symbol_states),
            "queued_actions_total": sum(x.queued_actions for x in symbol_states),
        },
        "symbol_cards": [serialise_for_json(asdict(x)) for x in symbol_states],
        "recent_events": [serialise_for_json(asdict(x)) for x in recent_events[-10:]],
    }


def build_run_summary(
    config: Dict[str, Any],
    validation_status: str,
    validation_counts: Dict[str, int],
    symbol_states: List[SymbolRunState],
    artifact_checks: List[ArtifactCheck],
) -> Dict[str, Any]:
    """Build the final machine-readable run summary."""
    return {
        "build_name": config["build_name"],
        "generated_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        "run_mode": config["environment"]["run_mode"],
        "session_name": config["runtime"]["session_name"],
        "validation_status": validation_status,
        "validation_counts": validation_counts,
        "symbols_processed": len(symbol_states),
        "bars_processed_total": sum(x.bars_processed for x in symbol_states),
        "bricks_created_total": sum(x.bricks_created for x in symbol_states),
        "features_created_total": sum(x.features_created for x in symbol_states),
        "strategy_actions_total": sum(x.strategy_actions for x in symbol_states),
        "approved_actions_total": sum(x.approved_actions for x in symbol_states),
        "blocked_actions_total": sum(x.blocked_actions for x in symbol_states),
        "skipped_actions_total": sum(x.skipped_actions for x in symbol_states),
        "queued_actions_total": sum(x.queued_actions for x in symbol_states),
        "artifact_checks": [serialise_for_json(asdict(x)) for x in artifact_checks],
        "symbol_states": [serialise_for_json(asdict(x)) for x in symbol_states],
    }


def determine_run_verdict(validation_status: str, artifact_checks: List[ArtifactCheck]) -> str:
    """Determine the final Lesson 4 run verdict."""
    if validation_status == "BLOCKED":
        return "BLOCKED"

    missing_artifacts = any(not check.exists for check in artifact_checks)
    if missing_artifacts:
        return "WARN" if validation_status != "BLOCKED" else "BLOCKED"

    return validation_status


# ============================================================================
# SECTION 14 - OUTPUT WRITING
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# Lesson 4 must leave behind real run evidence.
#
# FILES WRITTEN
# -------------
# - run_summary.json
# - run_events.csv
# - execution_queue.csv
# - final_state.json
# - dashboard_snapshot.json
# - run_report.md
# ============================================================================

def resolve_output_folder(config: Dict[str, Any]) -> Path:
    """Resolve the Lesson 4 output folder inside the session run packet."""
    base = Path(config["paths"]["run_packets_dir"])
    session_name = config["runtime"]["session_name"]
    output_dir = base / session_name / "lesson4_reference_run"
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    """Write a list of dictionaries to CSV, creating an empty file if needed."""
    if not rows:
        path.write_text("", encoding="utf-8")
        return

    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    """Write a JSON payload to disk."""
    path.write_text(json.dumps(serialise_for_json(payload), indent=2), encoding="utf-8")


def write_final_state(path: Path, symbol_states: List[SymbolRunState]) -> None:
    """Write the end-of-run state snapshot."""
    payload = {
        "generated_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        "states": [serialise_for_json(asdict(x)) for x in symbol_states],
    }
    write_json(path, payload)


def write_run_report(
    path: Path,
    config: Dict[str, Any],
    validation_results: List[ValidationResult],
    symbol_states: List[SymbolRunState],
    artifact_checks: List[ArtifactCheck],
    run_verdict: str,
) -> None:
    """Write the human-readable markdown run report."""
    lines = [
        "# Module 10 Lesson 4 - Reference Build Run Report",
        "",
        f"- **Build name:** {config['build_name']}",
        f"- **Run mode:** {config['environment']['run_mode']}",
        f"- **Session name:** {config['runtime']['session_name']}",
        f"- **Run verdict:** {run_verdict}",
        "",
        "## Validation Results",
    ]

    for result in validation_results:
        lines.extend([
            f"- **[{result.status}] {result.item}**",
            f"  - Message: {result.message}",
            f"  - Operational meaning: {result.operational_meaning}",
            f"  - Action: {result.action}",
        ])

    lines.extend([
        "",
        "## Per-Symbol Final State",
    ])

    for state in symbol_states:
        lines.extend([
            f"- **{state.symbol}**",
            f"  - Bars processed: {state.bars_processed}",
            f"  - Bricks created: {state.bricks_created}",
            f"  - Features created: {state.features_created}",
            f"  - Strategy actions: {state.strategy_actions}",
            f"  - Approved actions: {state.approved_actions}",
            f"  - Blocked actions: {state.blocked_actions}",
            f"  - Skipped actions: {state.skipped_actions}",
            f"  - Queued actions: {state.queued_actions}",
            f"  - Final position: {state.final_position_side} x {state.final_position_qty}",
            f"  - Latest close: {state.latest_close}",
        ])

    lines.extend([
        "",
        "## Artifact Verification",
    ])

    for check in artifact_checks:
        lines.append(f"- **[{check.status}] {check.artifact_name}** - {check.message}")

    lines.extend([
        "",
        "## Lesson 4 Outcome",
        "This run demonstrates whether the final reference bot can boot, process its symbol universe, route approved actions into the correct queue, update state, expose dashboard-facing visibility, and leave behind a clean operational trace.",
        "",
    ])

    path.write_text("\n".join(lines), encoding="utf-8")


def verify_artifacts(output_dir: Path) -> List[ArtifactCheck]:
    """Verify that all expected Lesson 4 artifacts were written."""
    expected = {
        "run_summary.json": output_dir / "run_summary.json",
        "run_events.csv": output_dir / "run_events.csv",
        "execution_queue.csv": output_dir / "execution_queue.csv",
        "final_state.json": output_dir / "final_state.json",
        "dashboard_snapshot.json": output_dir / "dashboard_snapshot.json",
        "run_report.md": output_dir / "run_report.md",
    }

    checks: List[ArtifactCheck] = []
    for artifact_name, path in expected.items():
        exists = path.exists()
        checks.append(
            ArtifactCheck(
                artifact_name=artifact_name,
                exists=exists,
                status="PASS" if exists else "WARN",
                message="Artifact exists and can be inspected." if exists else "Expected artifact was not found after the run.",
            )
        )

    return checks


# ============================================================================
# SECTION 15 - CONSOLE SUMMARY
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# A commissioning lesson should tell the learner clearly what just happened.
# ============================================================================

def print_console_summary(
    config: Dict[str, Any],
    validation_results: List[ValidationResult],
    validation_status: str,
    validation_counts: Dict[str, int],
    symbol_states: List[SymbolRunState],
    artifact_checks: List[ArtifactCheck],
    run_verdict: str,
    output_dir: Path,
) -> None:
    """Print the final reference build run summary."""
    print("\n" + "=" * 84)
    print("MODULE 10 - LESSON 4 | RUN THE REFERENCE BUILD")
    print("=" * 84)

    print(f"Build name      : {config['build_name']}")
    print(f"Run mode        : {config['environment']['run_mode']}")
    print(f"Session name    : {config['runtime']['session_name']}")
    print(f"Validation      : {validation_status}")
    print(f"Run verdict     : {run_verdict}")
    print()

    print("VALIDATION COUNTS")
    print("-" * 84)
    print(f"PASS    : {validation_counts['PASS']}")
    print(f"WARN    : {validation_counts['WARN']}")
    print(f"BLOCKED : {validation_counts['BLOCKED']}")
    print()

    print("VALIDATION DETAILS")
    print("-" * 84)
    for result in validation_results:
        print(f"[{result.status}] {result.item} :: {result.message}")
    print()

    print("PER-SYMBOL FINAL STATE")
    print("-" * 84)
    for state in symbol_states:
        print(
            f"{state.symbol:8s} | bars={state.bars_processed:3d} | bricks={state.bricks_created:3d} "
            f"| features={state.features_created:3d} | actions={state.strategy_actions:3d} "
            f"| approved={state.approved_actions:3d} | blocked={state.blocked_actions:3d} "
            f"| skipped={state.skipped_actions:3d} | queued={state.queued_actions:3d} "
            f"| final={state.final_position_side} x {state.final_position_qty}"
        )
    print()

    print("ARTIFACT CHECKS")
    print("-" * 84)
    for check in artifact_checks:
        print(f"[{check.status}] {check.artifact_name} :: {check.message}")
    print()

    print("OUTPUT FOLDER")
    print("-" * 84)
    print(output_dir)

    print("\nINTERPRETATION")
    print("-" * 84)
    if run_verdict == "PASS":
        print("The reference build ran cleanly, created the expected artifacts, and behaved like one coherent machine.")
    elif run_verdict == "WARN":
        print("The reference build ran, but something about the run artifacts or preconditions weakens the final judgement.")
    else:
        print("The reference build should not be treated as a clean benchmark run because blocked conditions remain.")
    print("=" * 84 + "\n")


# ============================================================================
# SECTION 16 - ARGUMENTS
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# The lesson should be easy to demo in dry-run and paper-style modes without
# code edits.
# ============================================================================

def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for the Lesson 4 run."""
    parser = argparse.ArgumentParser(description="Run the final reference build.")
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Optional path to the Lesson 2 resolved_bot_config.json file.",
    )
    parser.add_argument(
        "--mode",
        type=str,
        choices=["dry_run", "paper"],
        default=None,
        help="Optional run mode override.",
    )
    parser.add_argument(
        "--bars-per-symbol",
        type=int,
        default=DEFAULT_BARS_PER_SYMBOL,
        help="Number of reference bars to process per symbol.",
    )
    return parser.parse_args()


# ============================================================================
# SECTION 17 - MAIN
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# This is the commissioning entry point for the reference build.
#
# WHAT HAPPENS HERE
# -----------------
# 1. Load config
# 2. Optionally override run mode
# 3. Validate the run path
# 4. Create Lesson 4 output folder
# 5. If validation is not blocked:
#    - create boot lifecycle events
#    - run each symbol through the reference machine
#    - collect queue records and state snapshots
# 6. Write artifacts
# 7. Verify artifacts
# 8. Produce final run verdict
# 9. Print summary
# ============================================================================

def main() -> None:
    """Run the full Lesson 4 reference build workflow."""
    args = parse_args()
    config = load_config(args.config)

    if args.mode is not None:
        config["environment"]["run_mode"] = args.mode
        config["runtime"]["dry_run"] = (args.mode == "dry_run")
        original_session_name = config["runtime"]["session_name"]
        suffix = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        config["runtime"]["session_name"] = f"{original_session_name}_{args.mode}_{suffix}"

    validation_results = validate_reference_run_path(config, args.mode)
    validation_status, validation_counts = determine_validation_status(validation_results)

    output_dir = resolve_output_folder(config)

    lifecycle_events: List[RunEvent] = [
        make_event("BOOT", "INFO", "Starting Lesson 4 reference build run."),
        make_event("BOOT", "INFO", f"Run mode resolved to {config['environment']['run_mode']}."),
        make_event("BOOT", "INFO", f"Symbol universe contains {len(config['symbols']['symbols'])} symbols."),
    ]

    symbol_states: List[SymbolRunState] = []
    execution_queue_rows: List[Dict[str, Any]] = []

    if validation_status != "BLOCKED":
        risk_engine = FixedFractionalRiskEngine(
            account_equity=DEFAULT_ACCOUNT_EQUITY,
            risk_fraction=DEFAULT_RISK_FRACTION,
        )

        for symbol in config["symbols"]["symbols"]:
            result = run_symbol_reference_build(
                symbol=symbol,
                bars_per_symbol=args.bars_per_symbol,
                run_mode=config["environment"]["run_mode"],
                risk_engine=risk_engine,
            )

            lifecycle_events.extend(result["events"])
            symbol_states.append(result["state"])
            execution_queue_rows.extend(flatten_execution_queue(result["execution_decisions"]))

        lifecycle_events.append(
            make_event(
                "RUN_END",
                "INFO",
                "Reference build run completed.",
                detail="Symbol processing finished and run artifacts are being written.",
            )
        )
    else:
        lifecycle_events.append(
            make_event(
                "RUN_ABORT",
                "ERROR",
                "Reference build run aborted due to blocked validation.",
                detail="The run file refused to treat the session as a valid reference run.",
            )
        )

    run_events_path = output_dir / "run_events.csv"
    execution_queue_path = output_dir / "execution_queue.csv"
    final_state_path = output_dir / "final_state.json"
    dashboard_snapshot_path = output_dir / "dashboard_snapshot.json"
    run_summary_path = output_dir / "run_summary.json"
    run_report_path = output_dir / "run_report.md"

    write_csv(run_events_path, flatten_run_events(lifecycle_events))
    write_csv(execution_queue_path, execution_queue_rows)
    write_final_state(final_state_path, symbol_states)

    dashboard_snapshot = build_dashboard_snapshot(
        config=config,
        validation_status=validation_status,
        symbol_states=symbol_states,
        recent_events=lifecycle_events,
    )
    write_json(dashboard_snapshot_path, dashboard_snapshot)

    artifact_checks = verify_artifacts(output_dir)
    run_verdict = determine_run_verdict(validation_status, artifact_checks)

    run_summary = build_run_summary(
        config=config,
        validation_status=validation_status,
        validation_counts=validation_counts,
        symbol_states=symbol_states,
        artifact_checks=artifact_checks,
    )
    run_summary["run_verdict"] = run_verdict
    write_json(run_summary_path, run_summary)

    write_run_report(
        path=run_report_path,
        config=config,
        validation_results=validation_results,
        symbol_states=symbol_states,
        artifact_checks=artifact_checks,
        run_verdict=run_verdict,
    )

    # Re-check artifacts after writing the final two files.
    artifact_checks = verify_artifacts(output_dir)
    run_verdict = determine_run_verdict(validation_status, artifact_checks)

    print_console_summary(
        config=config,
        validation_results=validation_results,
        validation_status=validation_status,
        validation_counts=validation_counts,
        symbol_states=symbol_states,
        artifact_checks=artifact_checks,
        run_verdict=run_verdict,
        output_dir=output_dir,
    )


if __name__ == "__main__":
    main()