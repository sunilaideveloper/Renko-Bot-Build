"""
M3L7_feature_layer_matrix_update.py

Lesson purpose
--------------
This file creates the MODULE 3 BOT ASSEMBLY MATRIX RECORD.

Module 3 has already built the feature layer.
This final lesson declares that layer formally so later modules know:

- what the active reference feature pack is
- what the baseline settings are
- what optional extensions exist
- how explainability snapshots are handled
- what Module 4 can safely inherit

Teaching note
-------------
This remains ONE runnable lesson file so the logic stays:
- visible
- sequential
- easy to narrate on screen

Important:
----------
This lesson is not mainly about new analytics.
It is about declaring the completed Module 3 architecture properly.
"""

from __future__ import annotations

import json
import numpy as np
import pandas as pd


# =============================================================================
# SECTION 1 - SAMPLE CONFIRMED RENKO-STYLE INPUT
# =============================================================================
def build_sample_confirmed_bricks() -> pd.DataFrame:
    """
    Build a small confirmed Renko-style dataset for the lesson.

    We still include a feature-enriched view in this lesson so students can see
    the declared build relates to a real analytical layer, not just paperwork.
    """
    data = [
        ("2026-03-08 09:30:00", 100.0,  1, 100.8,  99.9, 100.5),
        ("2026-03-08 09:31:00", 101.0,  1, 101.8, 100.4, 101.3),
        ("2026-03-08 09:32:00", 102.0,  1, 102.7, 101.2, 102.2),
        ("2026-03-08 09:33:00", 103.0,  1, 103.8, 102.2, 103.1),
        ("2026-03-08 09:34:00", 102.0, -1, 103.1, 101.4, 101.8),
        ("2026-03-08 09:35:00", 101.0, -1, 102.2, 100.3, 100.8),
        ("2026-03-08 09:36:00", 100.0, -1, 101.0,  99.1,  99.6),
        ("2026-03-08 09:37:00", 101.0,  1, 101.9, 100.2, 101.4),
        ("2026-03-08 09:38:00", 102.0,  1, 102.8, 101.2, 102.3),
        ("2026-03-08 09:39:00", 103.0,  1, 103.7, 102.1, 103.2),
        ("2026-03-08 09:40:00", 104.0,  1, 104.9, 103.3, 104.5),
        ("2026-03-08 09:41:00", 105.0,  1, 105.8, 104.2, 105.1),
        ("2026-03-08 09:42:00", 104.0, -1, 105.2, 103.4, 103.8),
        ("2026-03-08 09:43:00", 105.0,  1, 105.9, 104.1, 105.2),
        ("2026-03-08 09:44:00", 106.0,  1, 106.7, 105.2, 106.0),
        ("2026-03-08 09:45:00", 107.0,  1, 107.9, 106.3, 107.4),
    ]

    df = pd.DataFrame(
        data,
        columns=[
            "timestamp",
            "brick_close",
            "brick_direction",
            "source_high",
            "source_low",
            "source_close",
        ],
    )

    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["brick_index"] = np.arange(1, len(df) + 1)

    brick_size = 1.0
    brick_open = []

    for i in range(len(df)):
        if i == 0:
            first_open = df.loc[i, "brick_close"] - (df.loc[i, "brick_direction"] * brick_size)
            brick_open.append(first_open)
        else:
            brick_open.append(df.loc[i - 1, "brick_close"])

    df["brick_open"] = brick_open
    df["brick_high"] = df[["brick_open", "brick_close"]].max(axis=1)
    df["brick_low"] = df[["brick_open", "brick_close"]].min(axis=1)
    df["brick_label"] = np.where(df["brick_direction"] == 1, "UP", "DOWN")

    return df[
        [
            "timestamp",
            "brick_index",
            "brick_open",
            "brick_high",
            "brick_low",
            "brick_close",
            "brick_direction",
            "brick_label",
            "source_high",
            "source_low",
            "source_close",
        ]
    ]


# =============================================================================
# SECTION 2 - VALIDATION HELPER
# =============================================================================
def require_columns(df: pd.DataFrame, required_columns: list[str], function_name: str) -> None:
    """
    Validate that required columns exist before running a feature calculation.
    """
    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        raise ValueError(f"{function_name} is missing required columns: {missing}")


# =============================================================================
# SECTION 3 - CORE FEATURE FUNCTIONS
# =============================================================================
def compute_moving_average_features(
    assembled_df: pd.DataFrame,
    fast_window: int,
    slow_window: int,
    **kwargs,
) -> pd.DataFrame:
    """
    Core feature: moving averages in Renko space.
    """
    require_columns(assembled_df, ["brick_close"], "compute_moving_average_features")

    out = pd.DataFrame(index=assembled_df.index)
    out["ma_fast"] = assembled_df["brick_close"].rolling(window=fast_window, min_periods=1).mean()
    out["ma_slow"] = assembled_df["brick_close"].rolling(window=slow_window, min_periods=1).mean()
    out["ma_spread"] = out["ma_fast"] - out["ma_slow"]
    out["ma_fast_slope"] = out["ma_fast"].diff().fillna(0.0)

    return out


def compute_stochastic_features(
    assembled_df: pd.DataFrame,
    k_window: int,
    d_window: int,
    **kwargs,
) -> pd.DataFrame:
    """
    Core feature: stochastic in Renko space.
    """
    require_columns(assembled_df, ["brick_close"], "compute_stochastic_features")

    out = pd.DataFrame(index=assembled_df.index)

    rolling_low = assembled_df["brick_close"].rolling(window=k_window, min_periods=1).min()
    rolling_high = assembled_df["brick_close"].rolling(window=k_window, min_periods=1).max()
    range_width = (rolling_high - rolling_low).replace(0, np.nan)

    out["stoch_k"] = ((assembled_df["brick_close"] - rolling_low) / range_width) * 100
    out["stoch_k"] = out["stoch_k"].fillna(50.0)
    out["stoch_d"] = out["stoch_k"].rolling(window=d_window, min_periods=1).mean()

    return out


def compute_atr_features(
    assembled_df: pd.DataFrame,
    atr_window: int,
    **kwargs,
) -> pd.DataFrame:
    """
    Core feature: ATR-based volatility context.
    """
    require_columns(
        assembled_df,
        ["source_high", "source_low", "source_close"],
        "compute_atr_features",
    )

    out = pd.DataFrame(index=assembled_df.index)

    prev_source_close = assembled_df["source_close"].shift(1)

    tr_1 = assembled_df["source_high"] - assembled_df["source_low"]
    tr_2 = (assembled_df["source_high"] - prev_source_close).abs()
    tr_3 = (assembled_df["source_low"] - prev_source_close).abs()

    out["true_range"] = pd.concat([tr_1, tr_2, tr_3], axis=1).max(axis=1)
    out["atr"] = out["true_range"].rolling(window=atr_window, min_periods=1).mean()

    out["volatility_state"] = np.select(
        [
            out["true_range"] < out["atr"] * 0.9,
            out["true_range"] > out["atr"] * 1.1,
        ],
        [
            "CALM",
            "ELEVATED",
        ],
        default="NORMAL",
    )

    return out


def compute_trend_features(
    assembled_df: pd.DataFrame,
    **kwargs,
) -> pd.DataFrame:
    """
    Core feature: derived trend state.
    """
    require_columns(
        assembled_df,
        ["ma_fast", "ma_slow", "ma_fast_slope"],
        "compute_trend_features",
    )

    out = pd.DataFrame(index=assembled_df.index)

    out["trend_bias"] = np.where(
        assembled_df["ma_fast"] > assembled_df["ma_slow"],
        "BULLISH",
        np.where(assembled_df["ma_fast"] < assembled_df["ma_slow"], "BEARISH", "NEUTRAL"),
    )

    out["ma_slope_state"] = np.where(
        assembled_df["ma_fast_slope"] > 0,
        "RISING",
        np.where(assembled_df["ma_fast_slope"] < 0, "FALLING", "FLAT"),
    )

    out["trend_alignment"] = np.select(
        [
            (out["trend_bias"] == "BULLISH") & (out["ma_slope_state"] == "RISING"),
            (out["trend_bias"] == "BEARISH") & (out["ma_slope_state"] == "FALLING"),
        ],
        [
            "BULLISH_ALIGNED",
            "BEARISH_ALIGNED",
        ],
        default="MIXED_OR_NEUTRAL",
    )

    return out


def calculate_run_length(direction_series: pd.Series) -> pd.Series:
    """
    Count consecutive bricks moving in the same direction.
    """
    run_lengths = []
    current_run = 0
    previous_direction = None

    for direction in direction_series:
        if direction == previous_direction:
            current_run += 1
        else:
            current_run = 1

        run_lengths.append(current_run)
        previous_direction = direction

    return pd.Series(run_lengths, index=direction_series.index)


def compute_momentum_features(
    assembled_df: pd.DataFrame,
    run_threshold: int,
    **kwargs,
) -> pd.DataFrame:
    """
    Core feature: derived momentum context.
    """
    require_columns(
        assembled_df,
        ["brick_direction", "stoch_k", "stoch_d"],
        "compute_momentum_features",
    )

    out = pd.DataFrame(index=assembled_df.index)

    out["direction_run_length"] = calculate_run_length(assembled_df["brick_direction"])

    out["stoch_state"] = np.select(
        [
            assembled_df["stoch_k"] >= 80,
            assembled_df["stoch_k"] <= 20,
        ],
        [
            "HIGH_ZONE",
            "LOW_ZONE",
        ],
        default="MID_ZONE",
    )

    out["momentum_state"] = np.select(
        [
            (assembled_df["brick_direction"] == 1)
            & (out["direction_run_length"] >= run_threshold)
            & (assembled_df["stoch_k"] >= assembled_df["stoch_d"]),

            (assembled_df["brick_direction"] == -1)
            & (out["direction_run_length"] >= run_threshold)
            & (assembled_df["stoch_k"] <= assembled_df["stoch_d"]),
        ],
        [
            "UPWARD_MOMENTUM_BUILDING",
            "DOWNWARD_MOMENTUM_BUILDING",
        ],
        default="TRANSITIONAL",
    )

    return out


# =============================================================================
# SECTION 4 - OPTIONAL EXTENSION FEATURE
# =============================================================================
def compute_rsi_extension(
    assembled_df: pd.DataFrame,
    rsi_window: int,
    **kwargs,
) -> pd.DataFrame:
    """
    Optional extension feature: RSI in Renko space.
    """
    require_columns(assembled_df, ["brick_close"], "compute_rsi_extension")

    out = pd.DataFrame(index=assembled_df.index)

    delta = assembled_df["brick_close"].diff().fillna(0.0)
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)

    avg_gain = gain.rolling(window=rsi_window, min_periods=1).mean()
    avg_loss = loss.rolling(window=rsi_window, min_periods=1).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    out["rsi"] = 100 - (100 / (1 + rs))
    out["rsi"] = out["rsi"].fillna(50.0)

    out["rsi_state"] = np.select(
        [
            out["rsi"] >= 70,
            out["rsi"] <= 30,
        ],
        [
            "RSI_HIGH",
            "RSI_LOW",
        ],
        default="RSI_MID",
    )

    return out


# =============================================================================
# SECTION 5 - REGISTRIES
# =============================================================================
def build_core_feature_registry() -> dict[str, dict]:
    """
    Build the declared core feature registry.
    """
    return {
        "moving_average": {
            "builder": compute_moving_average_features,
            "depends_on": [],
            "snapshot_fields": ["ma_fast", "ma_slow", "ma_spread"],
        },
        "stochastic": {
            "builder": compute_stochastic_features,
            "depends_on": [],
            "snapshot_fields": ["stoch_k", "stoch_d"],
        },
        "atr": {
            "builder": compute_atr_features,
            "depends_on": [],
            "snapshot_fields": ["atr", "volatility_state"],
        },
        "trend": {
            "builder": compute_trend_features,
            "depends_on": ["moving_average"],
            "snapshot_fields": ["trend_bias", "ma_slope_state", "trend_alignment"],
        },
        "momentum": {
            "builder": compute_momentum_features,
            "depends_on": ["stochastic"],
            "snapshot_fields": ["direction_run_length", "stoch_state", "momentum_state"],
        },
    }


def build_extension_feature_registry() -> dict[str, dict]:
    """
    Build the optional extension registry.

    In this lesson we keep it small because the focus is the assembly record,
    not extension experimentation.
    """
    return {
        "rsi_extension": {
            "builder": compute_rsi_extension,
            "depends_on": [],
            "snapshot_fields": ["rsi", "rsi_state"],
        }
    }


# =============================================================================
# SECTION 6 - REGISTRY HELPERS AND ASSEMBLY
# =============================================================================
def validate_requested_features(
    requested_features: list[str],
    registry: dict[str, dict],
) -> None:
    """
    Validate requested features against the registry.
    """
    invalid = [name for name in requested_features if name not in registry]
    if invalid:
        raise ValueError(f"Requested features are not registered: {invalid}")


def resolve_build_order(
    requested_features: list[str],
    registry: dict[str, dict],
) -> list[str]:
    """
    Resolve dependency-aware build order.
    """
    resolved = []
    visited = set()

    def visit(feature_name: str) -> None:
        if feature_name in visited:
            return

        visited.add(feature_name)

        for dependency in registry[feature_name]["depends_on"]:
            visit(dependency)

        if feature_name not in resolved:
            resolved.append(feature_name)

    for feature_name in requested_features:
        visit(feature_name)

    return resolved


def assemble_feature_pack_from_registry(
    base_df: pd.DataFrame,
    requested_features: list[str],
    combined_registry: dict[str, dict],
    settings: dict[str, int],
) -> tuple[pd.DataFrame, list[str]]:
    """
    Assemble the requested feature pack from the registry.
    """
    validate_requested_features(requested_features, combined_registry)
    build_order = resolve_build_order(requested_features, combined_registry)

    assembled_df = base_df.copy()

    for feature_name in build_order:
        builder = combined_registry[feature_name]["builder"]
        feature_block = builder(assembled_df, **settings)
        assembled_df = pd.concat([assembled_df, feature_block], axis=1)

    return assembled_df, build_order


# =============================================================================
# SECTION 7 - MATRIX RECORD BUILDERS
# =============================================================================
def build_snapshot_design_record(
    active_feature_pack: list[str],
    combined_registry: dict[str, dict],
) -> dict:
    """
    Build the snapshot/explainability record for Module 3.

    This records how signal-time analytical context is preserved.
    """
    snapshot_fields = ["brick_index", "brick_close", "brick_label"]

    for feature_name in active_feature_pack:
        snapshot_fields.extend(combined_registry[feature_name]["snapshot_fields"])

    # Remove duplicates while preserving order
    deduped = []
    seen = set()

    for field in snapshot_fields:
        if field not in seen:
            deduped.append(field)
            seen.add(field)

    return {
        "snapshots_enabled": True,
        "capture_timing": "event_time",
        "default_event_types": ["LONG_WATCH", "SHORT_WATCH", "SETUP_VALID"],
        "snapshot_field_count": len(deduped),
        "snapshot_fields": deduped,
        "extension_fields_only_when_active": True,
        "record_shape": {
            "event_timestamp": "ISO timestamp",
            "event_type": "string",
            "brick_index": "integer",
            "snapshot_payload": "dictionary of selected feature fields",
        },
    }


def build_module3_matrix_record(
    active_feature_pack: list[str],
    optional_extensions: dict[str, str],
    settings: dict[str, int],
    build_order: list[str],
    snapshot_design: dict,
) -> dict:
    """
    Build the final Module 3 Bot Assembly Matrix record.

    This is the engineering declaration created by Lesson 7.
    """
    module3_record = {
        "module": "Module 3 - Build the Feature Layer",
        "component_name": "Feature Layer",
        "component_status": "DECLARED_AND_ACTIVE",
        "component_purpose": (
            "Transform confirmed Renko bricks into reusable analytical context "
            "for later strategy, dashboard, audit, and review workflows."
        ),
        "reference_feature_pack": active_feature_pack,
        "reference_feature_settings": {
            "fast_ma_window": settings["fast_window"],
            "slow_ma_window": settings["slow_window"],
            "stochastic_k_window": settings["k_window"],
            "stochastic_d_window": settings["d_window"],
            "atr_window": settings["atr_window"],
            "momentum_run_threshold": settings["run_threshold"],
        },
        "feature_layer_architecture": {
            "function_style": "pure_reusable_functions",
            "registry_style": "dependency_aware_registry_controlled",
            "assembly_style": "registry_driven_feature_pack_assembly",
            "strategy_contract": "strategies_consume_declared_feature_outputs",
            "extension_policy": "optional_extensions_must_remain_explicit",
        },
        "optional_advanced_features": optional_extensions,
        "snapshot_explainability_design": snapshot_design,
        "resolved_build_order_for_current_reference": build_order,
        "module4_inheritance_contract": {
            "feature_ready_dataframe_exists": True,
            "core_trend_fields_expected": [
                "trend_bias",
                "ma_slope_state",
                "trend_alignment",
            ],
            "core_momentum_fields_expected": [
                "direction_run_length",
                "stoch_state",
                "momentum_state",
            ],
            "core_volatility_fields_expected": [
                "atr",
                "volatility_state",
            ],
            "optional_extensions_must_be_explicitly_requested": True,
            "signal_time_snapshot_support_available": True,
        },
        "notes": [
            "Reference pack remains the declared baseline for the default bot build.",
            "Optional advanced features exist but do not contaminate the baseline unless explicitly requested.",
            "Snapshot records preserve signal-time analytical context for later explainability.",
        ],
    }

    return module3_record


# =============================================================================
# SECTION 8 - DISPLAY HELPERS
# =============================================================================
def print_section_header(title: str) -> None:
    """
    Print a readable terminal divider.
    """
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def print_json_record(title: str, record: dict) -> None:
    """
    Print a dictionary as formatted JSON so the matrix record is readable.
    """
    print(title + "\n")
    print(json.dumps(record, indent=2))


# =============================================================================
# SECTION 9 - MAIN LESSON DEMO
# =============================================================================
def main() -> None:
    """
    Run the Lesson 7 demonstration.

    The output shows:
    1. structural input
    2. active feature pack
    3. optional extension visibility
    4. a real feature-enriched view
    5. the Module 3 matrix record
    6. the Module 4 inheritance summary
    """
    # -------------------------------------------------------------------------
    # Reference teaching settings for the declared Module 3 baseline
    # -------------------------------------------------------------------------
    settings = {
        "fast_window": 3,
        "slow_window": 5,
        "k_window": 5,
        "d_window": 3,
        "atr_window": 5,
        "run_threshold": 2,
        "rsi_window": 5,
    }

    base_df = build_sample_confirmed_bricks()

    core_registry = build_core_feature_registry()
    extension_registry = build_extension_feature_registry()

    combined_registry = {}
    combined_registry.update(core_registry)
    combined_registry.update(extension_registry)

    # Declared current reference feature pack for the baseline Module 3 build.
    active_feature_pack = [
        "moving_average",
        "stochastic",
        "atr",
        "trend",
        "momentum",
    ]

    # Optional extension visibility for the matrix.
    optional_extensions = {
        "rsi_extension": "AVAILABLE_BUT_INACTIVE_BY_DEFAULT",
    }

    print_section_header("STEP 1 - RAW CONFIRMED BRICK INPUT")
    print("This is the structural input feeding the declared Module 3 feature layer.\n")
    print(
        base_df[
            [
                "timestamp",
                "brick_index",
                "brick_open",
                "brick_close",
                "brick_label",
                "source_high",
                "source_low",
                "source_close",
            ]
        ].to_string(index=False)
    )

    print_section_header("STEP 2 - ACTIVE REFERENCE FEATURE PACK")
    print("Declared reference feature pack for Module 3:")
    print(active_feature_pack)

    print_section_header("STEP 3 - OPTIONAL EXTENSIONS")
    print("Optional advanced features recorded separately from the baseline:")
    print(optional_extensions)

    # -------------------------------------------------------------------------
    # Assemble the declared reference feature layer so students can see the
    # matrix refers to a real analytical output.
    # -------------------------------------------------------------------------
    feature_df, build_order = assemble_feature_pack_from_registry(
        base_df=base_df,
        requested_features=active_feature_pack,
        combined_registry=combined_registry,
        settings=settings,
    )

    print_section_header("STEP 4 - FEATURE-ENRICHED STRATEGY-FACING VIEW")
    print("This is the declared Module 3 baseline analytical layer.\n")
    print(
        feature_df[
            [
                "timestamp",
                "brick_close",
                "trend_bias",
                "trend_alignment",
                "momentum_state",
                "volatility_state",
                "ma_fast",
                "ma_slow",
                "stoch_k",
                "stoch_d",
                "atr",
            ]
        ]
        .round(
            {
                "ma_fast": 2,
                "ma_slow": 2,
                "stoch_k": 2,
                "stoch_d": 2,
                "atr": 2,
            }
        )
        .to_string(index=False)
    )

    # -------------------------------------------------------------------------
    # Build snapshot design and the final Module 3 matrix record.
    # -------------------------------------------------------------------------
    snapshot_design = build_snapshot_design_record(
        active_feature_pack=active_feature_pack,
        combined_registry=combined_registry,
    )

    module3_record = build_module3_matrix_record(
        active_feature_pack=active_feature_pack,
        optional_extensions=optional_extensions,
        settings=settings,
        build_order=build_order,
        snapshot_design=snapshot_design,
    )

    print_section_header("STEP 5 - MODULE 3 BOT ASSEMBLY MATRIX RECORD")
    print_json_record("Declared Module 3 feature-layer record:", module3_record)

    print_section_header("STEP 6 - MODULE 4 INHERITANCE SUMMARY")
    print("What Module 4 can now safely assume:\n")
    print("- A feature-ready dataframe exists")
    print("- Core trend, momentum, and volatility fields are declared")
    print("- Reference settings are known and reproducible")
    print("- Optional extensions are separate and explicit")
    print("- Signal-time snapshot support exists for explainability")

    print_section_header("STEP 7 - LESSON TAKEAWAY")
    print("Module 3 is now more than completed lesson code.")
    print("It is now a DECLARED system component recorded in the Bot Assembly Matrix.")
    print("\nThat means later modules can build on:")
    print("  - known analytical fields")
    print("  - known reference settings")
    print("  - known architecture rules")
    print("  - known extension policy")
    print("  - known explainability support")


if __name__ == "__main__":
    main()