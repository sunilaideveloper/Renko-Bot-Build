# M10L5_assemble_and_run_custom_variant.py

"""
MODULE 10 - LESSON 5
Assemble and Run a Custom Variant

This lesson teaches controlled variation of the reference RENGA Lite build.
It does not teach random module swapping. The point is to start from the
reference machine, apply a limited and justified change, validate compatibility,
run the variant, and leave behind a proper evidence pack.

Course workflow:
    python M10L2_build_config_and_runner_structure.py
    python M10L5_assemble_and_run_custom_variant.py

Optional demos:
    python M10L5_assemble_and_run_custom_variant.py --variant equities_trend_variant
    python M10L5_assemble_and_run_custom_variant.py --variant futures_mean_reversion_variant
    python M10L5_assemble_and_run_custom_variant.py --variant futures_mean_reversion_variant --bars-per-symbol 180

The file automatically looks for the Lesson 2 config at:
    renga_lite_reference_bot/config/resolved_bot_config.json
"""

from __future__ import annotations

import argparse
import copy
import csv
import json
import math
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def utc_text() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


# =============================================================================
# SECTION 1 - INTERNAL REFERENCE CONFIG
# =============================================================================

INTERNAL_REFERENCE_CONFIG: Dict[str, Any] = {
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
    "environment": {"run_mode": "dry_run", "timezone": "America/New_York"},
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
        "session_name": f"reference_renga_lite_dry_run_{utc_stamp()}",
        "max_positions": 3,
        "session_filter": "US_RTH",
        "open_lockout_minutes": 5,
        "burst_skip_threshold": 3,
        "dry_run": True,
    },
    "runner_boot_order": [],
}


# =============================================================================
# SECTION 2 - SUPPORTED VARIANTS
# =============================================================================

SUPPORTED_VARIANTS: Dict[str, Dict[str, Any]] = {
    "equities_trend_variant": {
        "variant_name": "equities_trend_variant",
        "description": "Switch the market/data path from futures-style to equities-style while preserving the reference trend workflow.",
        "why": "Demonstrates how to adapt the same core decision shell to a different instrument universe without changing the internal strategy language.",
        "layer_overrides": {"data_layer": "alpaca_equities"},
        "symbol_override": ["SPY", "QQQ", "AAPL"],
        "notes": [
            "Feature pack remains trend_stoch_confirmed.",
            "Strategy remains kd_cross_trend_long_short.",
            "Risk and execution shell remain unchanged.",
        ],
    },
    "futures_mean_reversion_variant": {
        "variant_name": "futures_mean_reversion_variant",
        "description": "Keep the futures data path but swap the analytical path from trend/stochastic to mean reversion.",
        "why": "Demonstrates controlled logic variation by changing the feature pack and strategy together as a paired change.",
        "layer_overrides": {
            "feature_pack": "mean_reversion_pack",
            "strategy": "mean_reversion_strategy",
        },
        "symbol_override": ["ES.c.0", "NQ.c.0", "GC.c.0"],
        "notes": [
            "Data layer remains databento_futures.",
            "Renko engine remains renga_close_only.",
            "Risk and execution shell remain unchanged.",
        ],
    },
}


# =============================================================================
# SECTION 3 - CONSTANTS
# =============================================================================

BRICK_SIZE_BY_SYMBOL = {
    "ES.c.0": 10.0,
    "NQ.c.0": 20.0,
    "GC.c.0": 5.0,
    "SPY": 1.0,
    "QQQ": 1.5,
    "AAPL": 1.0,
}

POINT_VALUE_BY_SYMBOL = {
    "ES.c.0": 50.0,
    "NQ.c.0": 20.0,
    "GC.c.0": 100.0,
    "SPY": 100.0,
    "QQQ": 100.0,
    "AAPL": 100.0,
}

DEFAULT_ACCOUNT_EQUITY = 100_000.0
DEFAULT_RISK_FRACTION = 0.01
DEFAULT_STOP_BRICKS = 2
DEFAULT_SMA_LENGTH = 5
DEFAULT_STOCH_LENGTH = 5
DEFAULT_D_LENGTH = 3
DEFAULT_MEANREV_LENGTH = 5
DEFAULT_MEANREV_Z_THRESHOLD = 1.2
DEFAULT_BARS_PER_SYMBOL = 120


# =============================================================================
# SECTION 4 - DATA MODELS
# =============================================================================

@dataclass
class ValidationResult:
    item: str
    status: str
    message: str
    operational_meaning: str
    action: str


@dataclass
class ChangeLogEntry:
    layer: str
    previous_value: str
    new_value: str
    reason: str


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
    feature_pack: str
    trend: str
    sma: Optional[float]
    k_value: Optional[float]
    d_value: Optional[float]
    bullish_cross: bool
    bearish_cross: bool
    mean_value: Optional[float]
    deviation: Optional[float]
    zscore: Optional[float]
    stretch_long: bool
    stretch_short: bool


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
class SymbolVariantState:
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


# =============================================================================
# SECTION 5 - HELPERS / CONFIG LOADING
# =============================================================================

def get_local_lesson2_config_path() -> Path:
    return Path.cwd() / "renga_lite_reference_bot" / "config" / "resolved_bot_config.json"


def load_reference_config(config_path: Optional[str]) -> Dict[str, Any]:
    """
    Loads the reference config.

    Priority:
    1. Explicit --config path
    2. Local Lesson 2 config
    3. Internal fallback config
    """
    local_config = get_local_lesson2_config_path()

    if config_path is not None:
        supplied_path = Path(config_path)

        if supplied_path.exists():
            print(f"[CONFIG] Loaded explicit config: {supplied_path.resolve()}")
            return json.loads(supplied_path.read_text(encoding="utf-8"))

        print(f"[CONFIG WARNING] Explicit config path was not found: {supplied_path}")
        print("[CONFIG WARNING] Trying local Lesson 2 config instead...")

    if local_config.exists():
        print(f"[CONFIG] Loaded local Lesson 2 config: {local_config.resolve()}")
        return json.loads(local_config.read_text(encoding="utf-8"))

    print("[CONFIG WARNING] Local Lesson 2 config was not found.")
    print("[CONFIG WARNING] Falling back to internal reference config.")
    return copy.deepcopy(INTERNAL_REFERENCE_CONFIG)


def serialise_for_json(value: Any) -> Any:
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
    return ValidationResult(
        item=item,
        status=status,
        message=message,
        operational_meaning=operational_meaning,
        action=action,
    )


# =============================================================================
# SECTION 6 - VARIANT APPLICATION
# =============================================================================

def apply_variant(
    reference_config: Dict[str, Any],
    variant_name: str,
) -> Tuple[Dict[str, Any], Dict[str, Any], List[ChangeLogEntry]]:
    if variant_name not in SUPPORTED_VARIANTS:
        raise ValueError(
            f"Unsupported variant '{variant_name}'. Supported variants: {', '.join(sorted(SUPPORTED_VARIANTS))}"
        )

    variant_spec = SUPPORTED_VARIANTS[variant_name]
    config = copy.deepcopy(reference_config)
    selections = config["blueprint"]["selections"]
    change_log: List[ChangeLogEntry] = []

    for layer, new_value in variant_spec["layer_overrides"].items():
        previous_value = selections.get(layer, "")

        if previous_value != new_value:
            selections[layer] = new_value
            change_log.append(
                ChangeLogEntry(
                    layer=layer,
                    previous_value=previous_value,
                    new_value=new_value,
                    reason=variant_spec["why"],
                )
            )

    previous_symbols = list(config["symbols"]["symbols"])
    new_symbols = list(variant_spec["symbol_override"])

    if previous_symbols != new_symbols:
        config["symbols"]["symbols"] = new_symbols
        config["symbols"]["universe_name"] = f"{variant_name}_universe"
        change_log.append(
            ChangeLogEntry(
                layer="symbol_universe",
                previous_value=", ".join(previous_symbols),
                new_value=", ".join(new_symbols),
                reason=variant_spec["why"],
            )
        )

    config["build_name"] = variant_spec["variant_name"]
    config["blueprint"]["blueprint_name"] = variant_spec["variant_name"]
    config["runtime"]["session_name"] = (
        f"{variant_spec['variant_name']}_{config['environment']['run_mode']}_{utc_stamp()}"
    )

    return config, variant_spec, change_log


# =============================================================================
# SECTION 7 - VARIANT VALIDATION
# =============================================================================

def validate_custom_variant(
    reference_config: Dict[str, Any],
    variant_config: Dict[str, Any],
    variant_spec: Dict[str, Any],
    change_log: List[ChangeLogEntry],
) -> List[ValidationResult]:
    results: List[ValidationResult] = []

    reference_lock = reference_config["blueprint"].get("lock_status", "UNKNOWN")

    if reference_lock == "LOCKED":
        results.append(
            make_validation(
                "reference_lock_status",
                "PASS",
                "Reference build is locked.",
                "The custom branch is being created from a proper benchmark machine.",
                "No action required.",
            )
        )
    else:
        results.append(
            make_validation(
                "reference_lock_status",
                "WARN" if reference_lock == "PROVISIONAL" else "BLOCKED",
                f"Reference build lock status is {reference_lock}.",
                "A custom variant should ideally branch from a locked reference machine.",
                "Use the official locked benchmark config.",
            )
        )

    results.append(
        make_validation(
            "supported_variant",
            "PASS",
            f"Variant '{variant_spec['variant_name']}' is a supported controlled variant.",
            "The lesson knows how to apply and validate this change path.",
            "No action required.",
        )
    )

    if len(change_log) > 3:
        results.append(
            make_validation(
                "change_count",
                "WARN",
                f"The variant introduced {len(change_log)} changes.",
                "This is moving beyond small controlled variation.",
                "Keep early custom variants tight and limited.",
            )
        )
    else:
        results.append(
            make_validation(
                "change_count",
                "PASS",
                f"The variant introduced {len(change_log)} controlled changes.",
                "The customisation remains explainable and benchmarkable.",
                "No action required.",
            )
        )

    selections = variant_config["blueprint"]["selections"]
    feature_pack = selections["feature_pack"]
    strategy = selections["strategy"]
    data_layer = selections["data_layer"]
    symbols = variant_config["symbols"]["symbols"]
    renko_engine = selections["renko_engine"]
    risk_logic = selections["risk_logic"]

    if strategy == "kd_cross_trend_long_short" and feature_pack != "trend_stoch_confirmed":
        results.append(
            make_validation(
                "strategy_feature_pairing",
                "BLOCKED",
                "K/D trend strategy is no longer paired with trend_stoch_confirmed.",
                "The strategy would receive the wrong feature state.",
                "Keep the K/D strategy paired with trend_stoch_confirmed.",
            )
        )

    elif strategy == "mean_reversion_strategy" and feature_pack != "mean_reversion_pack":
        results.append(
            make_validation(
                "strategy_feature_pairing",
                "BLOCKED",
                "Mean reversion strategy is not paired with mean_reversion_pack.",
                "The strategy would not receive the stretch/reversion state it expects.",
                "Keep mean_reversion_strategy paired with mean_reversion_pack.",
            )
        )

    else:
        results.append(
            make_validation(
                "strategy_feature_pairing",
                "PASS",
                f"Feature pack '{feature_pack}' and strategy '{strategy}' remain coherent.",
                "The strategy receives the market state it was built to interpret.",
                "No action required.",
            )
        )

    # Corrected block: no stray closing parentheses.
    if data_layer == "alpaca_equities":
        if all(symbol.isalpha() for symbol in symbols):
            results.append(
                make_validation(
                    "data_layer_symbol_fit",
                    "PASS",
                    "Equities-style symbols match the equities data path.",
                    "The instrument naming and market path are aligned.",
                    "No action required.",
                )
            )
        else:
            results.append(
                make_validation(
                    "data_layer_symbol_fit",
                    "BLOCKED",
                    "Equities path selected, but the symbols do not look equities-style.",
                    "The market/data adaptation is inconsistent.",
                    "Use symbols that fit the selected data layer.",
                )
            )

    elif data_layer == "databento_futures":
        if all(".c." in symbol for symbol in symbols):
            results.append(
                make_validation(
                    "data_layer_symbol_fit",
                    "PASS",
                    "Futures-style symbols match the futures data path.",
                    "The market path and symbol universe remain aligned.",
                    "No action required.",
                )
            )
        else:
            results.append(
                make_validation(
                    "data_layer_symbol_fit",
                    "WARN",
                    "Futures path selected, but not all symbols look futures-style.",
                    "The run may work, but naming conventions are weaker than the reference path.",
                    "Review the symbol format.",
                )
            )

    else:
        results.append(
            make_validation(
                "data_layer_symbol_fit",
                "WARN",
                f"Data layer '{data_layer}' is outside expected lesson paths.",
                "The lesson can continue, but the market path is outside controlled assumptions.",
                "Review before treating the variant as clean.",
            )
        )

    if renko_engine == "renga_close_only":
        results.append(
            make_validation(
                "renko_engine",
                "PASS",
                "Renko engine remains the reference close-only path.",
                "The internal price-representation language remains stable.",
                "No action required.",
            )
        )
    else:
        results.append(
            make_validation(
                "renko_engine",
                "BLOCKED",
                f"Renko engine changed to '{renko_engine}'.",
                "This lesson does not treat Renko construction as a casual variant layer.",
                "Keep the reference close-only engine.",
            )
        )

    if risk_logic == "fixed_fractional":
        results.append(
            make_validation(
                "risk_logic",
                "PASS",
                "Risk logic remains fixed_fractional.",
                "The permission shell stays stable while behaviour is varied.",
                "No action required.",
            )
        )
    else:
        results.append(
            make_validation(
                "risk_logic",
                "BLOCKED",
                f"Risk logic changed to '{risk_logic}'.",
                "This lesson does not allow custom variants to alter the permission model as well.",
                "Keep the risk shell fixed.",
            )
        )

    return results


def determine_validation_status(results: List[ValidationResult]) -> Tuple[str, Dict[str, int]]:
    counts = {"PASS": 0, "WARN": 0, "BLOCKED": 0}

    for result in results:
        counts[result.status] += 1

    if counts["BLOCKED"] > 0:
        return "BLOCKED", counts

    if counts["WARN"] > 0:
        return "WARN", counts

    return "PASS", counts


# =============================================================================
# SECTION 8 - DATA LAYER
# =============================================================================

def symbol_price_seed(symbol: str) -> float:
    return {
        "ES.c.0": 5300.0,
        "NQ.c.0": 18400.0,
        "GC.c.0": 2360.0,
        "SPY": 520.0,
        "QQQ": 445.0,
        "AAPL": 205.0,
    }.get(symbol, 100.0)


def generate_reference_bars(
    symbol: str,
    data_layer: str,
    bars_per_symbol: int,
) -> List[Bar]:
    """
    Generate deterministic bars so the variant run is stable and repeatable.
    """
    base_price = symbol_price_seed(symbol)
    start = datetime(2026, 4, 6, 14, 30)

    if data_layer == "alpaca_equities":
        volatility_scale = {
            "SPY": 0.9,
            "QQQ": 1.4,
            "AAPL": 1.1,
        }.get(symbol, 0.8)
        drift_rate = 0.08

    else:
        volatility_scale = {
            "ES.c.0": 6.0,
            "NQ.c.0": 12.0,
            "GC.c.0": 4.0,
        }.get(symbol, 3.0)
        drift_rate = 0.25 if symbol != "GC.c.0" else 0.12

    bars: List[Bar] = []
    previous_close = base_price

    for i in range(bars_per_symbol):
        timestamp = (start + timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S")

        cycle = math.sin(i / 4.0) * volatility_scale
        drift = i * drift_rate
        pullback = math.cos(i / 7.0) * (volatility_scale / 2.0)

        close = base_price + drift + cycle + pullback
        high = max(previous_close, close) + (volatility_scale * 0.20)
        low = min(previous_close, close) - (volatility_scale * 0.20)

        bars.append(
            Bar(
                symbol=symbol,
                timestamp=timestamp,
                open=round(previous_close, 2),
                high=round(high, 2),
                low=round(low, 2),
                close=round(close, 2),
                volume=1000 + (i * 15),
            )
        )

        previous_close = close

    return bars


# =============================================================================
# SECTION 9 - RENKO ENGINE
# =============================================================================

def build_close_only_renko(symbol: str, bars: List[Bar]) -> List[Brick]:
    """
    Convert bars into confirmed close-only Renko bricks.
    """
    brick_size = BRICK_SIZE_BY_SYMBOL.get(symbol, 1.0)

    if not bars:
        return []

    last_brick_close = round(bars[0].close / brick_size) * brick_size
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


# =============================================================================
# SECTION 10 - FEATURE PACKS
# =============================================================================

def rolling_mean(values: List[float]) -> Optional[float]:
    return None if not values else sum(values) / len(values)


def rolling_std(values: List[float]) -> Optional[float]:
    if len(values) < 2:
        return None

    mean_val = sum(values) / len(values)
    return math.sqrt(sum((x - mean_val) ** 2 for x in values) / len(values))


def build_trend_stoch_features(bricks: List[Brick]) -> List[FeatureRow]:
    features: List[FeatureRow] = []
    close_history: List[float] = []
    k_history: List[float] = []

    for brick in bricks:
        close_history.append(brick.close)

        sma_values = close_history[-DEFAULT_SMA_LENGTH:]
        sma = rolling_mean(sma_values) if len(sma_values) == DEFAULT_SMA_LENGTH else None

        if sma is None:
            trend = "NEUTRAL"
        elif brick.close > sma:
            trend = "BULL"
        elif brick.close < sma:
            trend = "BEAR"
        else:
            trend = "NEUTRAL"

        stoch_values = close_history[-DEFAULT_STOCH_LENGTH:]

        if len(stoch_values) == DEFAULT_STOCH_LENGTH:
            low = min(stoch_values)
            high = max(stoch_values)

            if high == low:
                k_value = 50.0
            else:
                k_value = ((brick.close - low) / (high - low)) * 100.0

            k_history.append(k_value)

        else:
            k_value = None

        d_values = k_history[-DEFAULT_D_LENGTH:]
        d_value = rolling_mean(d_values) if len(d_values) == DEFAULT_D_LENGTH else None

        bullish_cross = False
        bearish_cross = False

        if (
            features
            and features[-1].k_value is not None
            and features[-1].d_value is not None
            and k_value is not None
            and d_value is not None
        ):
            bullish_cross = features[-1].k_value <= features[-1].d_value and k_value > d_value
            bearish_cross = features[-1].k_value >= features[-1].d_value and k_value < d_value

        features.append(
            FeatureRow(
                symbol=brick.symbol,
                confirmed_at=brick.confirmed_at,
                brick_index=brick.brick_index,
                close=brick.close,
                feature_pack="trend_stoch_confirmed",
                trend=trend,
                sma=round(sma, 4) if sma is not None else None,
                k_value=round(k_value, 4) if k_value is not None else None,
                d_value=round(d_value, 4) if d_value is not None else None,
                bullish_cross=bullish_cross,
                bearish_cross=bearish_cross,
                mean_value=None,
                deviation=None,
                zscore=None,
                stretch_long=False,
                stretch_short=False,
            )
        )

    return features


def build_mean_reversion_features(bricks: List[Brick]) -> List[FeatureRow]:
    features: List[FeatureRow] = []
    close_history: List[float] = []

    for brick in bricks:
        close_history.append(brick.close)

        recent = close_history[-DEFAULT_MEANREV_LENGTH:]

        mean_value = rolling_mean(recent) if len(recent) == DEFAULT_MEANREV_LENGTH else None
        std_value = rolling_std(recent) if len(recent) == DEFAULT_MEANREV_LENGTH else None

        deviation = brick.close - mean_value if mean_value is not None else None

        if deviation is not None and std_value not in (None, 0):
            zscore = deviation / std_value
        else:
            zscore = None

        stretch_long = zscore is not None and zscore <= -DEFAULT_MEANREV_Z_THRESHOLD
        stretch_short = zscore is not None and zscore >= DEFAULT_MEANREV_Z_THRESHOLD

        features.append(
            FeatureRow(
                symbol=brick.symbol,
                confirmed_at=brick.confirmed_at,
                brick_index=brick.brick_index,
                close=brick.close,
                feature_pack="mean_reversion_pack",
                trend="NEUTRAL",
                sma=None,
                k_value=None,
                d_value=None,
                bullish_cross=False,
                bearish_cross=False,
                mean_value=round(mean_value, 4) if mean_value is not None else None,
                deviation=round(deviation, 4) if deviation is not None else None,
                zscore=round(zscore, 4) if zscore is not None else None,
                stretch_long=stretch_long,
                stretch_short=stretch_short,
            )
        )

    return features


def build_feature_pack(bricks: List[Brick], feature_pack_name: str) -> List[FeatureRow]:
    if feature_pack_name == "trend_stoch_confirmed":
        return build_trend_stoch_features(bricks)

    if feature_pack_name == "mean_reversion_pack":
        return build_mean_reversion_features(bricks)

    raise ValueError(f"Unsupported feature pack for this lesson: {feature_pack_name}")


# =============================================================================
# SECTION 11 - STRATEGY LAYERS
# =============================================================================

def run_kd_cross_trend_strategy(features: List[FeatureRow]) -> List[StrategyDecision]:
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


def run_mean_reversion_strategy(features: List[FeatureRow]) -> List[StrategyDecision]:
    decisions: List[StrategyDecision] = []
    current_position = "FLAT"

    for row in features:
        if current_position == "FLAT":
            if row.stretch_long:
                decisions.append(
                    StrategyDecision(
                        symbol=row.symbol,
                        confirmed_at=row.confirmed_at,
                        brick_index=row.brick_index,
                        action="LONG_ENTRY",
                        side="BUY",
                        reason="Price is stretched below rolling mean; mean reversion long setup.",
                        close=row.close,
                    )
                )
                current_position = "LONG"

            elif row.stretch_short:
                decisions.append(
                    StrategyDecision(
                        symbol=row.symbol,
                        confirmed_at=row.confirmed_at,
                        brick_index=row.brick_index,
                        action="SHORT_ENTRY",
                        side="SELL_SHORT",
                        reason="Price is stretched above rolling mean; mean reversion short setup.",
                        close=row.close,
                    )
                )
                current_position = "SHORT"

        elif current_position == "LONG" and row.zscore is not None and row.zscore >= -0.20:
            decisions.append(
                StrategyDecision(
                    symbol=row.symbol,
                    confirmed_at=row.confirmed_at,
                    brick_index=row.brick_index,
                    action="LONG_EXIT",
                    side="SELL",
                    reason="Long mean reversion has reverted back toward its rolling mean.",
                    close=row.close,
                )
            )
            current_position = "FLAT"

        elif current_position == "SHORT" and row.zscore is not None and row.zscore <= 0.20:
            decisions.append(
                StrategyDecision(
                    symbol=row.symbol,
                    confirmed_at=row.confirmed_at,
                    brick_index=row.brick_index,
                    action="SHORT_EXIT",
                    side="BUY_TO_COVER",
                    reason="Short mean reversion has reverted back toward its rolling mean.",
                    close=row.close,
                )
            )
            current_position = "FLAT"

    return decisions


def run_strategy(features: List[FeatureRow], strategy_name: str) -> List[StrategyDecision]:
    if strategy_name == "kd_cross_trend_long_short":
        return run_kd_cross_trend_strategy(features)

    if strategy_name == "mean_reversion_strategy":
        return run_mean_reversion_strategy(features)

    raise ValueError(f"Unsupported strategy for this lesson: {strategy_name}")


# =============================================================================
# SECTION 12 - RISK AND EXECUTION SHELL
# =============================================================================

class FixedFractionalRiskEngine:
    def __init__(self, account_equity: float, risk_fraction: float) -> None:
        self.account_equity = account_equity
        self.risk_fraction = risk_fraction
        self.position_registry: Dict[str, Dict[str, Any]] = {}

    def evaluate(self, decision: StrategyDecision) -> RiskDecision:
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
                    reason="Fixed fractional sizing produced zero tradable units.",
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
                    reason="Exit signal arrived but there was no recorded open position.",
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
        held = self.position_registry.get(symbol, {"side": "FLAT", "qty": 0})
        return held["side"], int(held["qty"])


def route_execution(run_mode: str, risk_decision: RiskDecision) -> ExecutionDecision:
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


# =============================================================================
# SECTION 13 - CUSTOM VARIANT RUN
# =============================================================================

def run_variant_for_symbol(
    symbol: str,
    config: Dict[str, Any],
    risk_engine: FixedFractionalRiskEngine,
    bars_per_symbol: int,
) -> Dict[str, Any]:
    selections = config["blueprint"]["selections"]

    data_layer = selections["data_layer"]
    feature_pack = selections["feature_pack"]
    strategy = selections["strategy"]

    bars = generate_reference_bars(symbol, data_layer, bars_per_symbol)
    bricks = build_close_only_renko(symbol, bars)
    features = build_feature_pack(bricks, feature_pack)
    strategy_decisions = run_strategy(features, strategy)

    risk_decisions: List[RiskDecision] = []
    execution_decisions: List[ExecutionDecision] = []

    for strategy_decision in strategy_decisions:
        risk_decision = risk_engine.evaluate(strategy_decision)
        execution_decision = route_execution(config["environment"]["run_mode"], risk_decision)

        risk_decisions.append(risk_decision)
        execution_decisions.append(execution_decision)

    final_side, final_qty = risk_engine.current_position(symbol)

    state = SymbolVariantState(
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

    return {
        "strategy_decisions": strategy_decisions,
        "risk_decisions": risk_decisions,
        "execution_decisions": execution_decisions,
        "state": state,
    }


def flatten_decisions(
    strategy_decisions: List[StrategyDecision],
    risk_decisions: List[RiskDecision],
    execution_decisions: List[ExecutionDecision],
    feature_pack: str,
    strategy_name: str,
) -> List[Dict[str, Any]]:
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
                "feature_pack": feature_pack,
                "strategy_name": strategy_name,
                "strategy_action": strategy_decision.action,
                "strategy_side": strategy_decision.side,
                "strategy_reason": strategy_decision.reason,
                "signal_close": strategy_decision.close,
                "risk_status": risk_decision.status,
                "risk_approved": risk_decision.approved,
                "risk_quantity": risk_decision.quantity,
                "risk_amount": risk_decision.risk_amount,
                "per_contract_risk": risk_decision.per_contract_risk,
                "risk_reason": risk_decision.reason,
                "execution_route": execution_decision.route,
                "execution_status": execution_decision.status,
                "execution_quantity": execution_decision.quantity,
                "execution_note": execution_decision.note,
            }
        )

    return rows


# =============================================================================
# SECTION 14 - OUTPUT WRITING
# =============================================================================

def resolve_output_folder(config: Dict[str, Any]) -> Path:
    output_dir = (
        Path(config["paths"]["run_packets_dir"])
        / config["runtime"]["session_name"]
        / "lesson5_custom_variant"
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.write_text(json.dumps(serialise_for_json(payload), indent=2), encoding="utf-8")


def write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def build_dashboard_snapshot(
    config: Dict[str, Any],
    variant_spec: Dict[str, Any],
    symbol_states: List[SymbolVariantState],
    validation_status: str,
) -> Dict[str, Any]:
    return {
        "build_name": config["build_name"],
        "reference_build": "reference_renga_lite",
        "variant_name": variant_spec["variant_name"],
        "validation_status": validation_status,
        "run_mode": config["environment"]["run_mode"],
        "session_name": config["runtime"]["session_name"],
        "operator_summary": {
            "symbols_processed": len(symbol_states),
            "approved_actions_total": sum(x.approved_actions for x in symbol_states),
            "blocked_actions_total": sum(x.blocked_actions for x in symbol_states),
            "skipped_actions_total": sum(x.skipped_actions for x in symbol_states),
            "queued_actions_total": sum(x.queued_actions for x in symbol_states),
        },
        "symbol_cards": [serialise_for_json(asdict(x)) for x in symbol_states],
        "variant_notes": variant_spec["notes"],
    }


def build_run_summary(
    config: Dict[str, Any],
    variant_spec: Dict[str, Any],
    change_log: List[ChangeLogEntry],
    validation_status: str,
    validation_counts: Dict[str, int],
    symbol_states: List[SymbolVariantState],
    run_verdict: str,
) -> Dict[str, Any]:
    return {
        "build_name": config["build_name"],
        "reference_build_name": "reference_renga_lite",
        "variant_name": variant_spec["variant_name"],
        "variant_description": variant_spec["description"],
        "generated_at": utc_text(),
        "run_mode": config["environment"]["run_mode"],
        "session_name": config["runtime"]["session_name"],
        "validation_status": validation_status,
        "validation_counts": validation_counts,
        "run_verdict": run_verdict,
        "change_log_count": len(change_log),
        "symbols_processed": len(symbol_states),
        "bars_processed_total": sum(x.bars_processed for x in symbol_states),
        "bricks_created_total": sum(x.bricks_created for x in symbol_states),
        "features_created_total": sum(x.features_created for x in symbol_states),
        "strategy_actions_total": sum(x.strategy_actions for x in symbol_states),
        "approved_actions_total": sum(x.approved_actions for x in symbol_states),
        "blocked_actions_total": sum(x.blocked_actions for x in symbol_states),
        "skipped_actions_total": sum(x.skipped_actions for x in symbol_states),
        "queued_actions_total": sum(x.queued_actions for x in symbol_states),
        "symbol_states": [serialise_for_json(asdict(x)) for x in symbol_states],
    }


def write_variant_report(
    path: Path,
    variant_spec: Dict[str, Any],
    change_log: List[ChangeLogEntry],
    validation_results: List[ValidationResult],
    symbol_states: List[SymbolVariantState],
    run_verdict: str,
) -> None:
    lines = [
        "# Module 10 Lesson 5 - Custom Variant Report",
        "",
        "- **Reference build:** reference_renga_lite",
        f"- **Variant name:** {variant_spec['variant_name']}",
        f"- **Description:** {variant_spec['description']}",
        f"- **Why this variant exists:** {variant_spec['why']}",
        f"- **Run verdict:** {run_verdict}",
        "",
        "## Change Log",
    ]

    for entry in change_log:
        lines.append(
            f"- **{entry.layer}**: `{entry.previous_value}` -> `{entry.new_value}` | Reason: {entry.reason}"
        )

    lines.extend(["", "## Validation Results"])

    for result in validation_results:
        lines.extend(
            [
                f"- **[{result.status}] {result.item}**",
                f"  - Message: {result.message}",
                f"  - Operational meaning: {result.operational_meaning}",
                f"  - Action: {result.action}",
            ]
        )

    lines.extend(["", "## Per-Symbol Final State"])

    for state in symbol_states:
        lines.extend(
            [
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
            ]
        )

    lines.extend(
        [
            "",
            "## Lesson 5 Outcome",
            "This run shows whether the learner changed the machine in a controlled way or whether the customisation damaged the architecture. A good custom variant remains explainable, compatible, and comparable to the reference build.",
            "",
        ]
    )

    path.write_text("\n".join(lines), encoding="utf-8")


# =============================================================================
# SECTION 15 - CONSOLE SUMMARY
# =============================================================================

def print_console_summary(
    config: Dict[str, Any],
    variant_spec: Dict[str, Any],
    change_log: List[ChangeLogEntry],
    validation_results: List[ValidationResult],
    validation_status: str,
    validation_counts: Dict[str, int],
    symbol_states: List[SymbolVariantState],
    run_verdict: str,
    output_dir: Path,
) -> None:
    print("\n" + "=" * 86)
    print("MODULE 10 - LESSON 5 | ASSEMBLE AND RUN A CUSTOM VARIANT")
    print("=" * 86)

    print("Reference build : reference_renga_lite")
    print(f"Variant name    : {variant_spec['variant_name']}")
    print(f"Run mode        : {config['environment']['run_mode']}")
    print(f"Session name    : {config['runtime']['session_name']}")
    print(f"Validation      : {validation_status}")
    print(f"Run verdict     : {run_verdict}\n")

    print("CHANGE LOG")
    print("-" * 86)

    for entry in change_log:
        print(f"{entry.layer:18s} | {entry.previous_value} -> {entry.new_value}")

    print("\nVALIDATION COUNTS")
    print("-" * 86)
    print(f"PASS    : {validation_counts['PASS']}")
    print(f"WARN    : {validation_counts['WARN']}")
    print(f"BLOCKED : {validation_counts['BLOCKED']}")

    print("\nVALIDATION DETAILS")
    print("-" * 86)

    for result in validation_results:
        print(f"[{result.status}] {result.item} :: {result.message}")

    print("\nPER-SYMBOL FINAL STATE")
    print("-" * 86)

    for state in symbol_states:
        print(
            f"{state.symbol:8s} | bars={state.bars_processed:3d} | bricks={state.bricks_created:3d} "
            f"| features={state.features_created:3d} | actions={state.strategy_actions:3d} "
            f"| approved={state.approved_actions:3d} | blocked={state.blocked_actions:3d} "
            f"| skipped={state.skipped_actions:3d} | queued={state.queued_actions:3d} "
            f"| final={state.final_position_side} x {state.final_position_qty}"
        )

    print("\nOUTPUT FOLDER")
    print("-" * 86)
    print(output_dir)

    print("\nINTERPRETATION")
    print("-" * 86)

    if run_verdict == "PASS":
        print("The custom variant remains a disciplined, compatible branch of the reference machine.")

    elif run_verdict == "WARN":
        print("The custom variant ran, but something about the customisation weakens the final judgement.")

    else:
        print("The custom variant should not be treated as a clean architectural branch of the reference machine.")

    print("=" * 86 + "\n")


# =============================================================================
# SECTION 16 - ARGUMENTS
# =============================================================================

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Assemble and run a controlled custom variant.")

    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Optional path to the Lesson 2 resolved_bot_config.json file. Normally not needed.",
    )

    parser.add_argument(
        "--variant",
        type=str,
        choices=sorted(SUPPORTED_VARIANTS.keys()),
        default="equities_trend_variant",
        help="Which supported custom variant to apply.",
    )

    parser.add_argument(
        "--bars-per-symbol",
        type=int,
        default=DEFAULT_BARS_PER_SYMBOL,
        help="How many bars to generate per symbol.",
    )

    return parser.parse_args()


# =============================================================================
# SECTION 17 - MAIN
# =============================================================================

def main() -> None:
    args = parse_args()

    reference_config = load_reference_config(args.config)
    variant_config, variant_spec, change_log = apply_variant(reference_config, args.variant)

    validation_results = validate_custom_variant(
        reference_config=reference_config,
        variant_config=variant_config,
        variant_spec=variant_spec,
        change_log=change_log,
    )

    validation_status, validation_counts = determine_validation_status(validation_results)
    run_verdict = validation_status

    output_dir = resolve_output_folder(variant_config)

    symbol_states: List[SymbolVariantState] = []
    all_decision_rows: List[Dict[str, Any]] = []

    if validation_status != "BLOCKED":
        risk_engine = FixedFractionalRiskEngine(
            account_equity=DEFAULT_ACCOUNT_EQUITY,
            risk_fraction=DEFAULT_RISK_FRACTION,
        )

        for symbol in variant_config["symbols"]["symbols"]:
            result = run_variant_for_symbol(
                symbol=symbol,
                config=variant_config,
                risk_engine=risk_engine,
                bars_per_symbol=args.bars_per_symbol,
            )

            symbol_states.append(result["state"])

            all_decision_rows.extend(
                flatten_decisions(
                    strategy_decisions=result["strategy_decisions"],
                    risk_decisions=result["risk_decisions"],
                    execution_decisions=result["execution_decisions"],
                    feature_pack=variant_config["blueprint"]["selections"]["feature_pack"],
                    strategy_name=variant_config["blueprint"]["selections"]["strategy"],
                )
            )

    write_json(output_dir / "variant_config.json", variant_config)

    write_json(
        output_dir / "variant_change_log.json",
        {
            "reference_build": "reference_renga_lite",
            "variant_name": variant_spec["variant_name"],
            "description": variant_spec["description"],
            "why": variant_spec["why"],
            "changes": [serialise_for_json(asdict(x)) for x in change_log],
        },
    )

    write_csv(output_dir / "variant_decisions.csv", all_decision_rows)

    write_json(
        output_dir / "variant_final_state.json",
        {
            "generated_at": utc_text(),
            "states": [serialise_for_json(asdict(x)) for x in symbol_states],
        },
    )

    write_json(
        output_dir / "variant_dashboard_snapshot.json",
        build_dashboard_snapshot(
            config=variant_config,
            variant_spec=variant_spec,
            symbol_states=symbol_states,
            validation_status=validation_status,
        ),
    )

    write_json(
        output_dir / "variant_run_summary.json",
        build_run_summary(
            config=variant_config,
            variant_spec=variant_spec,
            change_log=change_log,
            validation_status=validation_status,
            validation_counts=validation_counts,
            symbol_states=symbol_states,
            run_verdict=run_verdict,
        ),
    )

    write_variant_report(
        path=output_dir / "variant_report.md",
        variant_spec=variant_spec,
        change_log=change_log,
        validation_results=validation_results,
        symbol_states=symbol_states,
        run_verdict=run_verdict,
    )

    print_console_summary(
        config=variant_config,
        variant_spec=variant_spec,
        change_log=change_log,
        validation_results=validation_results,
        validation_status=validation_status,
        validation_counts=validation_counts,
        symbol_states=symbol_states,
        run_verdict=run_verdict,
        output_dir=output_dir,
    )


if __name__ == "__main__":
    main()