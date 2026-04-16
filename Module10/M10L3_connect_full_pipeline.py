# module10_lesson3_connect_full_pipeline.py

"""
MODULE 10 - LESSON 3
Connect the Full Pipeline

PURPOSE
-------
This file is the first end-to-end integration file for the final reference bot.

Lesson 1 locked the Bot Assembly Matrix.
Lesson 2 built the config and runner structure.
Lesson 3 now connects the full reference path from:

    data -> Renko -> features -> strategy -> risk -> execution -> state -> reports

WHY THIS FILE EXISTS
--------------------
A bot is not finished just because:
- the modules exist
- the config exists
- the runner exists

A bot becomes coherent when each layer hands forward the correct structure
to the next layer.

That is what this file proves.

IMPORTANT COURSE WORKFLOW
-------------------------
Run Lesson 2 first:

    python module10_lesson2_build_config_and_runner_structure.py

Then run this lesson from the same folder:

    python module10_lesson3_connect_full_pipeline.py

This file will automatically look for the Lesson 2 config at:

    renga_lite_reference_bot/config/resolved_bot_config.json

Students do NOT need to manually type a path.

WHAT THIS FILE DOES
-------------------
1. Loads the resolved BotConfig from Lesson 2 if it exists locally.
2. Falls back to an internal reference config if needed.
3. Validates that the selected component path is supported by this lesson.
4. Generates a controlled reference data flow for each configured symbol.
5. Converts bars into confirmed close-only Renko bricks.
6. Builds trend + stochastic features on confirmed bricks.
7. Runs a K/D cross trend strategy.
8. Applies fixed fractional risk decisions.
9. Routes approved actions into a dry-run or paper-style execution intent.
10. Builds final state snapshots and output artifacts:
    - pipeline_summary.json
    - decisions.csv
    - final_state.json
    - pipeline_report.md

IMPORTANT SCOPE NOTE
--------------------
This lesson connects the machine.
It does NOT attempt to be a real live brokerage file.
That comes later in the capstone.

RUN EXAMPLES
------------
Default:

    python module10_lesson3_connect_full_pipeline.py

Longer sample:

    python module10_lesson3_connect_full_pipeline.py --bars-per-symbol 180

Optional explicit config, only if needed:

    python module10_lesson3_connect_full_pipeline.py --config renga_lite_reference_bot\\config\\resolved_bot_config.json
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
# The lesson should still run even if the student has not yet run Lesson 2.
#
# WHAT THIS REPRESENTS
# --------------------
# A clean reference BotConfig-style dictionary for the RENGA Lite path.
# This gives the lesson a known-good starting point for demonstration.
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
        "symbols_file": str(
            (Path.cwd() / "renga_lite_reference_bot" / "config" / "symbols_reference.txt").resolve()
        ),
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
# Several pipeline stages need shared reference values:
# - brick size
# - point value
# - account assumptions
#
# These should be centralised, not buried in deeper logic.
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


# ============================================================================
# SECTION 3 - DATA MODELS
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# This lesson is about clean handoffs.
# Each stage should produce a clearly named structure rather than a vague
# nested dictionary.
# ============================================================================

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
class SymbolState:
    symbol: str
    bars_processed: int
    bricks_created: int
    features_created: int
    strategy_actions: int
    approved_actions: int
    blocked_actions: int
    queued_actions: int
    final_position_side: str
    final_position_qty: int
    latest_close: Optional[float]


@dataclass
class ValidationResult:
    item: str
    status: str
    message: str
    operational_meaning: str
    action: str


# ============================================================================
# SECTION 4 - GENERAL HELPERS
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# These helpers keep the rest of the file cleaner:
# - load config
# - convert values for JSON
# - create validation records
# ============================================================================

def get_local_lesson2_config_path() -> Path:
    """
    Return the expected local Lesson 2 config path.

    WHY THIS EXISTS
    ---------------
    Students should be able to run Lesson 2 and then Lesson 3 from the same
    folder without manually searching for the config file.
    """
    return Path.cwd() / "renga_lite_reference_bot" / "config" / "resolved_bot_config.json"


def load_config(config_path: Optional[str]) -> Dict[str, Any]:
    """
    Load the Lesson 2 resolved config automatically.

    Priority order:
    1. If the user provides --config and it exists, use it.
    2. If --config is provided but missing, try the local Lesson 2 config instead.
    3. If no --config is provided, automatically look for:
       renga_lite_reference_bot/config/resolved_bot_config.json
    4. If no local config exists, fall back to the internal reference config.

    WHY THIS EXISTS
    ---------------
    Students should not have to manually hunt for config files.
    Lesson 2 creates the local config.
    Lesson 3 should automatically pick it up when run from the same folder.
    """

    local_config = get_local_lesson2_config_path()

    # 1. Explicit config path supplied by user.
    if config_path is not None:
        supplied_path = Path(config_path)

        if supplied_path.exists():
            print(f"[CONFIG] Loaded explicit config: {supplied_path.resolve()}")
            return json.loads(supplied_path.read_text(encoding="utf-8"))

        # Do not immediately crash. This protects students from placeholder
        # paths such as path/to/resolved_bot_config.json.
        print(f"[CONFIG WARNING] Explicit config path was not found: {supplied_path}")
        print("[CONFIG WARNING] Trying local Lesson 2 config instead...")

        if local_config.exists():
            print(f"[CONFIG] Loaded local Lesson 2 config: {local_config.resolve()}")
            return json.loads(local_config.read_text(encoding="utf-8"))

        print("[CONFIG WARNING] Local Lesson 2 config was not found either.")
        print("[CONFIG WARNING] Falling back to internal reference config.")
        return INTERNAL_FALLBACK_CONFIG

    # 2. No explicit config provided. Auto-discover local Lesson 2 config.
    if local_config.exists():
        print(f"[CONFIG] Loaded local Lesson 2 config: {local_config.resolve()}")
        return json.loads(local_config.read_text(encoding="utf-8"))

    # 3. Fallback so the lesson still runs standalone.
    print("[CONFIG WARNING] Local Lesson 2 config was not found.")
    print("[CONFIG WARNING] Falling back to internal reference config.")
    return INTERNAL_FALLBACK_CONFIG


def serialise_for_json(value: Any) -> Any:
    """Convert Path-style values and nested objects into JSON-safe structures."""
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


# ============================================================================
# SECTION 5 - SUPPORT CHECKS FOR THIS LESSON
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# This lesson connects the reference build path only.
# It should explicitly say whether the incoming config matches the supported
# capstone reference path.
#
# IMPORTANT
# ---------
# This is not a general validator for every custom variant.
# It is a lesson-scoped support check for the clean reference pipeline.
# ============================================================================

def validate_supported_reference_path(config: Dict[str, Any]) -> List[ValidationResult]:
    """Validate whether the selected config matches the supported reference integration path."""
    results: List[ValidationResult] = []

    blueprint = config["blueprint"]
    selections = blueprint["selections"]

    if blueprint["final_status"] == "BLOCKED":
        results.append(
            make_validation(
                "blueprint_status",
                "BLOCKED",
                "The incoming blueprint is blocked.",
                "The machine design itself was not approved, so full pipeline connection should not continue.",
                "Fix the earlier blueprint before running this lesson.",
            )
        )
    else:
        results.append(
            make_validation(
                "blueprint_status",
                "PASS",
                f"Blueprint status is {blueprint['final_status']}.",
                "The design is at least structurally acceptable for pipeline connection work.",
                "No action required.",
            )
        )

    if blueprint["lock_status"] != "LOCKED":
        results.append(
            make_validation(
                "blueprint_lock",
                "WARN" if blueprint["lock_status"] == "PROVISIONAL" else "BLOCKED",
                f"Blueprint lock status is {blueprint['lock_status']}.",
                "The machine may not be fully frozen yet, which weakens the authority of the integration run.",
                "Prefer a LOCKED blueprint before treating this as the final reference pipeline.",
            )
        )
    else:
        results.append(
            make_validation(
                "blueprint_lock",
                "PASS",
                "Blueprint is locked.",
                "The integration run is inheriting from a formally frozen reference build.",
                "No action required.",
            )
        )

    expected = {
        "renko_engine": "renga_close_only",
        "feature_pack": "trend_stoch_confirmed",
        "strategy": "kd_cross_trend_long_short",
        "risk_logic": "fixed_fractional",
    }

    for key, expected_value in expected.items():
        actual_value = selections.get(key)
        if actual_value == expected_value:
            results.append(
                make_validation(
                    key,
                    "PASS",
                    f"{key} matches the supported reference value '{expected_value}'.",
                    "This layer is compatible with the lesson's end-to-end reference pipeline.",
                    "No action required.",
                )
            )
        else:
            results.append(
                make_validation(
                    key,
                    "BLOCKED",
                    f"{key} is '{actual_value}', but this lesson supports '{expected_value}'.",
                    "The chosen component path does not match the pipeline this lesson knows how to wire cleanly.",
                    "Use the reference build or rewrite the lesson for that custom variant.",
                )
            )

    symbols = config["symbols"]["symbols"]
    if len(symbols) == 0:
        results.append(
            make_validation(
                "symbol_universe",
                "BLOCKED",
                "No symbols were resolved in the config.",
                "The pipeline has no instruments to process end to end.",
                "Add at least one valid symbol to the session universe.",
            )
        )
    else:
        results.append(
            make_validation(
                "symbol_universe",
                "PASS",
                f"Resolved {len(symbols)} symbols for pipeline connection.",
                "The machine has a real symbol universe to push through the integrated path.",
                "No action required.",
            )
        )

    return results


def determine_validation_status(results: List[ValidationResult]) -> Tuple[str, Dict[str, int]]:
    """Collapse validation results into one overall lesson status."""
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
# The first stage in the pipeline is the data layer.
# For teaching clarity, this lesson uses a controlled reference bar generator.
#
# IMPORTANT
# ---------
# This generator is not pretending to be the real provider client.
# It is producing consistent structured bars so the pipeline handoffs can be
# taught and tested end to end.
# ============================================================================

def symbol_price_seed(symbol: str) -> float:
    """Return a stable base price for the symbol."""
    if symbol == "ES.c.0":
        return 5300.0
    if symbol == "NQ.c.0":
        return 18400.0
    if symbol == "GC.c.0":
        return 2360.0
    return 100.0 + float(sum(ord(ch) for ch in symbol) % 200)


def generate_reference_bars(symbol: str, bars_per_symbol: int) -> List[Bar]:
    """
    Create a deterministic intraday-style bar sequence for the lesson.

    WHY THIS EXISTS
    ---------------
    A connection lesson needs structured input that reliably produces:
    - multiple bricks
    - several feature calculations
    - at least some strategy actions

    HOW IT WORKS
    ------------
    The sequence combines:
    - a small drift
    - a smooth cycle
    - symbol-specific scaling

    so the final pipeline has something meaningful to process.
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
# The next handoff is from raw bars into confirmed close-only Renko bricks.
#
# REFERENCE PATH
# --------------
# This lesson uses the reference close-only confirmed build.
#
# IMPORTANT
# ---------
# The engine below is intentionally clear rather than hyper-optimised.
# This is an instructional integration file.
# ============================================================================

def build_close_only_renko(symbol: str, bars: List[Bar]) -> List[Brick]:
    """
    Convert bars into confirmed close-only bricks.

    LOGIC
    -----
    - Start from the first close rounded to the nearest brick size.
    - At each bar close, print as many full bricks as the move allows.
    - Each brick is confirmed at the timestamp of the bar that triggered it.

    WHAT THIS HANDS FORWARD
    -----------------------
    A list of Brick records that the feature layer can read cleanly.
    """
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
# The feature pack translates bricks into measurable market state.
#
# REFERENCE FEATURE PATH
# ----------------------
# Trend + stochastic on confirmed bricks.
#
# WHAT THIS HANDS FORWARD
# -----------------------
# FeatureRow records that the strategy layer can interpret.
# ============================================================================

def rolling_mean(values: List[float]) -> Optional[float]:
    """Return the mean of the input values, or None if the list is empty."""
    if not values:
        return None
    return sum(values) / len(values)


def build_trend_stoch_features(bricks: List[Brick]) -> List[FeatureRow]:
    """
    Build the reference trend + stochastic feature pack.

    FEATURE OUTPUTS
    ---------------
    - SMA-based trend classification
    - stochastic K
    - stochastic D
    - bullish / bearish cross flags

    IMPORTANT
    ---------
    The strategy layer should not need to recalculate these.
    The feature layer should hand them forward already prepared.
    """
    features: List[FeatureRow] = []
    close_history: List[float] = []
    k_history: List[float] = []

    for brick in bricks:
        close_history.append(brick.close)

        # --- Trend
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

        # --- Stochastic K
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

        # --- Stochastic D
        if k_value is not None:
            k_history.append(k_value)

        recent_k = k_history[-DEFAULT_D_LENGTH:]
        d_value = rolling_mean(recent_k) if len(recent_k) == DEFAULT_D_LENGTH else None

        # --- Cross logic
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
# The strategy layer translates feature state into trade intent.
#
# REFERENCE STRATEGY
# ------------------
# K/D cross with trend filter.
#
# IMPORTANT
# ---------
# The strategy should NOT size trades.
# It should produce intent, not permission.
# Risk handles permission later.
# ============================================================================

def run_kd_cross_trend_strategy(features: List[FeatureRow]) -> List[StrategyDecision]:
    """
    Convert feature rows into reference strategy decisions.

    ACTIONS POSSIBLE
    ----------------
    - LONG_ENTRY
    - SHORT_ENTRY
    - LONG_EXIT
    - SHORT_EXIT

    SIMPLE POSITION MODEL
    ---------------------
    This strategy tracks its own directional state so it can generate entries
    and exits in a coherent sequence.
    """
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
# Strategy produces intent.
# Risk decides whether the machine is allowed to carry that intent forward and
# in what size.
#
# REFERENCE RISK LOGIC
# --------------------
# Fixed fractional risk.
#
# IMPORTANT
# ---------
# This lesson explicitly shows:
# - approved entries
# - blocked entries
# - exits that are only valid if a tracked position exists
# ============================================================================

class FixedFractionalRiskEngine:
    """
    Fixed fractional risk engine with simple position registry.

    WHY THIS EXISTS
    ---------------
    Exits need to know whether there is an open position to exit.
    The risk layer is therefore tracking approved position size per symbol.
    """

    def __init__(self, account_equity: float, risk_fraction: float) -> None:
        self.account_equity = account_equity
        self.risk_fraction = risk_fraction
        self.position_registry: Dict[str, Dict[str, Any]] = {}

    def evaluate(self, decision: StrategyDecision) -> RiskDecision:
        """Evaluate one strategy decision and return a risk-layer decision."""
        symbol = decision.symbol
        brick_size = BRICK_SIZE_BY_SYMBOL.get(symbol, 1.0)
        point_value = POINT_VALUE_BY_SYMBOL.get(symbol, 1.0)

        risk_amount = self.account_equity * self.risk_fraction
        stop_distance_points = brick_size * DEFAULT_STOP_BRICKS
        per_contract_risk = stop_distance_points * point_value

        # --- Entry logic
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

        # --- Exit logic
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
        """Return the current tracked position for the symbol."""
        held = self.position_registry.get(symbol, {"side": "FLAT", "qty": 0})
        return held["side"], int(held["qty"])


# ============================================================================
# SECTION 11 - EXECUTION LAYER
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# Risk approval is still not execution.
# The execution layer decides how approved actions are routed.
#
# REFERENCE EXECUTION BEHAVIOUR
# -----------------------------
# - dry_run mode  -> DRY_RUN_ALERT
# - paper mode    -> PAPER_ALERT
#
# IMPORTANT
# ---------
# This lesson does not send real broker orders.
# It creates execution intent records that the operator can inspect.
# ============================================================================

def route_execution(run_mode: str, risk_decision: RiskDecision) -> ExecutionDecision:
    """Convert a risk decision into a routed execution intent."""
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
# SECTION 12 - PIPELINE PER SYMBOL
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# This section is where the actual end-to-end machine is demonstrated.
#
# WHAT HAPPENS HERE
# -----------------
# For one symbol:
# 1. Generate bars
# 2. Build bricks
# 3. Build features
# 4. Run strategy
# 5. Run risk
# 6. Run execution routing
# 7. Build final symbol state
# ============================================================================

def connect_symbol_pipeline(
    symbol: str,
    bars_per_symbol: int,
    run_mode: str,
    risk_engine: FixedFractionalRiskEngine,
) -> Dict[str, Any]:
    """Run the full reference pipeline for one symbol."""
    bars = generate_reference_bars(symbol, bars_per_symbol)
    bricks = build_close_only_renko(symbol, bars)
    features = build_trend_stoch_features(bricks)
    strategy_decisions = run_kd_cross_trend_strategy(features)

    risk_decisions: List[RiskDecision] = []
    execution_decisions: List[ExecutionDecision] = []

    for strategy_decision in strategy_decisions:
        risk_decision = risk_engine.evaluate(strategy_decision)
        execution_decision = route_execution(run_mode, risk_decision)

        risk_decisions.append(risk_decision)
        execution_decisions.append(execution_decision)

    final_side, final_qty = risk_engine.current_position(symbol)

    symbol_state = SymbolState(
        symbol=symbol,
        bars_processed=len(bars),
        bricks_created=len(bricks),
        features_created=len(features),
        strategy_actions=len(strategy_decisions),
        approved_actions=sum(1 for x in risk_decisions if x.status == "APPROVED"),
        blocked_actions=sum(1 for x in risk_decisions if x.status == "BLOCKED"),
        queued_actions=sum(1 for x in execution_decisions if x.status == "QUEUED"),
        final_position_side=final_side,
        final_position_qty=final_qty,
        latest_close=bars[-1].close if bars else None,
    )

    return {
        "bars": bars,
        "bricks": bricks,
        "features": features,
        "strategy_decisions": strategy_decisions,
        "risk_decisions": risk_decisions,
        "execution_decisions": execution_decisions,
        "state": symbol_state,
    }


# ============================================================================
# SECTION 13 - AGGREGATION
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# The capstone bot needs an overall run-level view, not just separate symbol
# fragments.
# ============================================================================

def flatten_decision_rows(
    strategy_decisions: List[StrategyDecision],
    risk_decisions: List[RiskDecision],
    execution_decisions: List[ExecutionDecision],
) -> List[Dict[str, Any]]:
    """Flatten aligned decision layers into CSV-ready rows."""
    rows: List[Dict[str, Any]] = []

    for strategy_decision, risk_decision, execution_decision in zip(
        strategy_decisions,
        risk_decisions,
        execution_decisions,
    ):
        rows.append(
            {
                "symbol": strategy_decision.symbol,
                "confirmed_at": strategy_decision.confirmed_at,
                "brick_index": strategy_decision.brick_index,
                "strategy_action": strategy_decision.action,
                "strategy_side": strategy_decision.side,
                "strategy_reason": strategy_decision.reason,
                "signal_close": strategy_decision.close,
                "risk_status": risk_decision.status,
                "risk_approved": risk_decision.approved,
                "risk_quantity": risk_decision.quantity,
                "risk_amount": risk_decision.risk_amount,
                "stop_distance_points": risk_decision.stop_distance_points,
                "per_contract_risk": risk_decision.per_contract_risk,
                "risk_reason": risk_decision.reason,
                "execution_route": execution_decision.route,
                "execution_status": execution_decision.status,
                "execution_quantity": execution_decision.quantity,
                "execution_note": execution_decision.note,
            }
        )

    return rows


def build_run_summary(
    build_name: str,
    run_mode: str,
    validation_status: str,
    validation_counts: Dict[str, int],
    all_symbol_states: List[SymbolState],
) -> Dict[str, Any]:
    """Build a full run summary for the connected pipeline."""
    return {
        "build_name": build_name,
        "generated_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        "run_mode": run_mode,
        "validation_status": validation_status,
        "validation_counts": validation_counts,
        "symbols_processed": len(all_symbol_states),
        "bars_processed_total": sum(x.bars_processed for x in all_symbol_states),
        "bricks_created_total": sum(x.bricks_created for x in all_symbol_states),
        "features_created_total": sum(x.features_created for x in all_symbol_states),
        "strategy_actions_total": sum(x.strategy_actions for x in all_symbol_states),
        "approved_actions_total": sum(x.approved_actions for x in all_symbol_states),
        "blocked_actions_total": sum(x.blocked_actions for x in all_symbol_states),
        "queued_actions_total": sum(x.queued_actions for x in all_symbol_states),
        "symbol_states": [serialise_for_json(asdict(x)) for x in all_symbol_states],
    }


# ============================================================================
# SECTION 14 - OUTPUT WRITING
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# Lesson 3 should leave behind real end-to-end artifacts, not just terminal text.
#
# FILES WRITTEN
# -------------
# - pipeline_summary.json
# - decisions.csv
# - final_state.json
# - pipeline_report.md
# ============================================================================

def resolve_output_folder(config: Dict[str, Any]) -> Path:
    """
    Resolve the lesson-specific output folder inside the run packet structure.

    WHY THIS EXISTS
    ---------------
    Lesson 3 should write outputs inside the same local project structure that
    Lesson 2 created.

    If the config is internal fallback, this still creates the same expected
    local folder structure.
    """
    run_packets_dir = Path(config["paths"]["run_packets_dir"])
    session_name = config["runtime"]["session_name"]

    output_dir = run_packets_dir / session_name / "lesson3_pipeline_connection"
    output_dir.mkdir(parents=True, exist_ok=True)

    return output_dir


def write_pipeline_summary(output_dir: Path, summary: Dict[str, Any]) -> Path:
    """Write the pipeline summary JSON."""
    path = output_dir / "pipeline_summary.json"
    path.write_text(json.dumps(serialise_for_json(summary), indent=2), encoding="utf-8")
    return path


def write_decisions_csv(output_dir: Path, rows: List[Dict[str, Any]]) -> Path:
    """Write the flattened decisions CSV."""
    path = output_dir / "decisions.csv"

    if not rows:
        path.write_text("", encoding="utf-8")
        return path

    fieldnames = list(rows[0].keys())

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return path


def write_final_state(output_dir: Path, symbol_states: List[SymbolState]) -> Path:
    """Write the final state JSON."""
    path = output_dir / "final_state.json"

    payload = {
        "generated_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        "states": [serialise_for_json(asdict(x)) for x in symbol_states],
    }

    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def write_pipeline_report(
    output_dir: Path,
    config: Dict[str, Any],
    validation_results: List[ValidationResult],
    summary: Dict[str, Any],
) -> Path:
    """Write a human-readable markdown report for the integrated pipeline run."""
    path = output_dir / "pipeline_report.md"

    lines = [
        "# Module 10 Lesson 3 - Pipeline Connection Report",
        "",
        f"- **Build name:** {config['build_name']}",
        f"- **Run mode:** {config['environment']['run_mode']}",
        f"- **Session name:** {config['runtime']['session_name']}",
        f"- **Generated at:** {summary['generated_at']}",
        f"- **Validation status:** {summary['validation_status']}",
        "",
        "## Selected Component Path",
    ]

    for key, value in config["blueprint"]["selections"].items():
        lines.append(f"- **{key}:** {value}")

    lines.extend(
        [
            "",
            "## Validation Results",
        ]
    )

    for result in validation_results:
        lines.extend(
            [
                f"- **[{result.status}] {result.item}**",
                f"  - Message: {result.message}",
                f"  - Operational meaning: {result.operational_meaning}",
                f"  - Action: {result.action}",
            ]
        )

    lines.extend(
        [
            "",
            "## Run Totals",
            f"- **Symbols processed:** {summary['symbols_processed']}",
            f"- **Bars processed:** {summary['bars_processed_total']}",
            f"- **Bricks created:** {summary['bricks_created_total']}",
            f"- **Features created:** {summary['features_created_total']}",
            f"- **Strategy actions:** {summary['strategy_actions_total']}",
            f"- **Approved actions:** {summary['approved_actions_total']}",
            f"- **Blocked actions:** {summary['blocked_actions_total']}",
            f"- **Queued actions:** {summary['queued_actions_total']}",
            "",
            "## Per-Symbol Final State",
        ]
    )

    for state in summary["symbol_states"]:
        lines.extend(
            [
                f"- **{state['symbol']}**",
                f"  - Bars processed: {state['bars_processed']}",
                f"  - Bricks created: {state['bricks_created']}",
                f"  - Features created: {state['features_created']}",
                f"  - Strategy actions: {state['strategy_actions']}",
                f"  - Approved actions: {state['approved_actions']}",
                f"  - Blocked actions: {state['blocked_actions']}",
                f"  - Queued actions: {state['queued_actions']}",
                f"  - Final position: {state['final_position_side']} x {state['final_position_qty']}",
                f"  - Latest close: {state['latest_close']}",
            ]
        )

    lines.extend(
        [
            "",
            "## Lesson 3 Outcome",
            "This run proves that the reference capstone bot can hand forward cleanly from raw bars into Renko bricks, from bricks into features, from features into trade decisions, from decisions into risk-controlled action, and from action into execution intent, state, and reporting artifacts.",
            "",
        ]
    )

    path.write_text("\n".join(lines), encoding="utf-8")
    return path


# ============================================================================
# SECTION 15 - CONSOLE SUMMARY
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# The learner needs an immediate commissioning-style readout.
# This tells them whether the full machine path connected cleanly.
# ============================================================================

def print_console_summary(
    config: Dict[str, Any],
    validation_results: List[ValidationResult],
    validation_status: str,
    validation_counts: Dict[str, int],
    symbol_states: List[SymbolState],
    output_paths: Dict[str, Path],
) -> None:
    """Print a clean summary of the full pipeline connection run."""
    print("\n" + "=" * 82)
    print("MODULE 10 - LESSON 3 | FULL PIPELINE CONNECTION")
    print("=" * 82)

    print(f"Build name       : {config['build_name']}")
    print(f"Run mode         : {config['environment']['run_mode']}")
    print(f"Session name     : {config['runtime']['session_name']}")
    print(f"Validation status: {validation_status}")
    print()

    print("VALIDATION COUNTS")
    print("-" * 82)
    print(f"PASS    : {validation_counts['PASS']}")
    print(f"WARN    : {validation_counts['WARN']}")
    print(f"BLOCKED : {validation_counts['BLOCKED']}")
    print()

    print("VALIDATION DETAILS")
    print("-" * 82)
    for result in validation_results:
        print(f"[{result.status}] {result.item} :: {result.message}")
    print()

    print("PER-SYMBOL PIPELINE STATE")
    print("-" * 82)
    for state in symbol_states:
        print(
            f"{state.symbol:8s} | bars={state.bars_processed:3d} | bricks={state.bricks_created:3d} "
            f"| features={state.features_created:3d} | actions={state.strategy_actions:3d} "
            f"| approved={state.approved_actions:3d} | blocked={state.blocked_actions:3d} "
            f"| queued={state.queued_actions:3d} | final={state.final_position_side} x {state.final_position_qty}"
        )
    print()

    print("OUTPUT FILES")
    print("-" * 82)
    for name, path in output_paths.items():
        print(f"{name:18s} -> {path}")

    print("\nINTERPRETATION")
    print("-" * 82)
    if validation_status == "PASS":
        print("The full reference pipeline connected cleanly and produced end-to-end artifacts.")
    elif validation_status == "WARN":
        print("The pipeline connected, but some configuration or design weakness remains visible.")
    else:
        print("The pipeline should not be treated as a clean reference connection because blocked conditions remain.")

    print("=" * 82 + "\n")


# ============================================================================
# SECTION 16 - ARGUMENTS
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# The lesson should be easy to run in default and extended demo modes without
# editing the code directly.
# ============================================================================

def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Connect the final reference bot pipeline.")

    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help=(
            "Optional path to the Lesson 2 resolved_bot_config.json file. "
            "Normally not needed because the lesson auto-detects "
            "renga_lite_reference_bot/config/resolved_bot_config.json."
        ),
    )

    parser.add_argument(
        "--bars-per-symbol",
        type=int,
        default=120,
        help="Number of reference bars to generate per symbol.",
    )

    return parser.parse_args()


# ============================================================================
# SECTION 17 - MAIN
# ----------------------------------------------------------------------------
# WHY THIS EXISTS
# ---------------
# This is the main capstone connection workflow.
#
# WHAT HAPPENS HERE
# -----------------
# 1. Load config
# 2. Validate that the config matches the supported reference path
# 3. If blocked, still write reporting artifacts but do not pretend the pipeline
#    is cleanly supported
# 4. Connect each symbol through the full pipeline
# 5. Aggregate results
# 6. Write output artifacts
# 7. Print console summary
# ============================================================================

def main() -> None:
    """Run the end-to-end reference pipeline connection lesson."""
    args = parse_args()

    config = load_config(args.config)

    validation_results = validate_supported_reference_path(config)
    validation_status, validation_counts = determine_validation_status(validation_results)

    output_dir = resolve_output_folder(config)

    symbol_states: List[SymbolState] = []
    all_decision_rows: List[Dict[str, Any]] = []

    if validation_status != "BLOCKED":
        risk_engine = FixedFractionalRiskEngine(
            account_equity=DEFAULT_ACCOUNT_EQUITY,
            risk_fraction=DEFAULT_RISK_FRACTION,
        )

        for symbol in config["symbols"]["symbols"]:
            pipeline = connect_symbol_pipeline(
                symbol=symbol,
                bars_per_symbol=args.bars_per_symbol,
                run_mode=config["environment"]["run_mode"],
                risk_engine=risk_engine,
            )

            symbol_states.append(pipeline["state"])

            all_decision_rows.extend(
                flatten_decision_rows(
                    pipeline["strategy_decisions"],
                    pipeline["risk_decisions"],
                    pipeline["execution_decisions"],
                )
            )

    summary = build_run_summary(
        build_name=config["build_name"],
        run_mode=config["environment"]["run_mode"],
        validation_status=validation_status,
        validation_counts=validation_counts,
        all_symbol_states=symbol_states,
    )

    pipeline_summary_path = write_pipeline_summary(output_dir, summary)
    decisions_csv_path = write_decisions_csv(output_dir, all_decision_rows)
    final_state_path = write_final_state(output_dir, symbol_states)
    pipeline_report_path = write_pipeline_report(output_dir, config, validation_results, summary)

    output_paths = {
        "pipeline_summary": pipeline_summary_path,
        "decisions_csv": decisions_csv_path,
        "final_state": final_state_path,
        "pipeline_report": pipeline_report_path,
    }

    print_console_summary(
        config=config,
        validation_results=validation_results,
        validation_status=validation_status,
        validation_counts=validation_counts,
        symbol_states=symbol_states,
        output_paths=output_paths,
    )


if __name__ == "__main__":
    main()