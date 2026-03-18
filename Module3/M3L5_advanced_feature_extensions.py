"""
M3L5_advanced_feature_extensions.py

Lesson purpose
--------------
This file demonstrates how to add OPTIONAL ADVANCED FEATURES without
polluting the core reference build.

Key lesson idea
---------------
The core feature pack remains the declared baseline.

Advanced features:
- are registered separately
- are activated explicitly
- can be compared against the unchanged reference pack
- do NOT silently become part of the default architecture

Teaching note
-------------
This remains ONE runnable lesson file so the lesson flow stays:
- visible
- sequential
- easy to teach on screen
"""

from __future__ import annotations

import numpy as np
import pandas as pd


# =============================================================================
# SECTION 1 - SAMPLE CONFIRMED RENKO-STYLE INPUT
# =============================================================================
def build_sample_confirmed_bricks() -> pd.DataFrame:
    """
    Build a small confirmed Renko-style dataset for the lesson.

    This is the structural input that the feature layer consumes after the
    upstream data and Renko modules have done their jobs.
    """
    data = [
        # timestamp, brick_close, brick_direction, source_high, source_low, source_close
        ("2026-03-06 09:30:00", 100.0,  1, 100.7,  99.8, 100.5),
        ("2026-03-06 09:31:00", 101.0,  1, 101.9, 100.3, 101.4),
        ("2026-03-06 09:32:00", 102.0,  1, 102.8, 101.2, 102.3),
        ("2026-03-06 09:33:00", 103.0,  1, 103.7, 102.1, 103.1),
        ("2026-03-06 09:34:00", 102.0, -1, 103.0, 101.5, 101.9),
        ("2026-03-06 09:35:00", 101.0, -1, 102.2, 100.4, 100.8),
        ("2026-03-06 09:36:00", 100.0, -1, 101.0,  99.2,  99.6),
        ("2026-03-06 09:37:00", 101.0,  1, 101.8, 100.2, 101.2),
        ("2026-03-06 09:38:00", 102.0,  1, 102.9, 101.3, 102.4),
        ("2026-03-06 09:39:00", 103.0,  1, 103.8, 102.2, 103.3),
        ("2026-03-06 09:40:00", 104.0,  1, 104.9, 103.4, 104.5),
        ("2026-03-06 09:41:00", 105.0,  1, 105.8, 104.3, 105.1),
        ("2026-03-06 09:42:00", 104.0, -1, 105.2, 103.5, 103.9),
        ("2026-03-06 09:43:00", 105.0,  1, 105.9, 104.1, 105.2),
        ("2026-03-06 09:44:00", 106.0,  1, 106.8, 105.3, 106.1),
        ("2026-03-06 09:45:00", 107.0,  1, 107.9, 106.2, 107.4),
        ("2026-03-06 09:46:00", 108.0,  1, 108.8, 107.1, 108.3),
        ("2026-03-06 09:47:00", 107.0, -1, 108.1, 106.4, 106.9),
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

    # Create simple structural brick fields for lesson visibility.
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
    Validate required columns for a feature function.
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
    Core feature: derived trend state from moving average outputs.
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

            (assembled_df["stoch_k"] >= 85),
            (assembled_df["stoch_k"] <= 15),
        ],
        [
            "UPWARD_MOMENTUM_BUILDING",
            "DOWNWARD_MOMENTUM_BUILDING",
            "UPWARD_STRETCHED",
            "DOWNWARD_STRETCHED",
        ],
        default="TRANSITIONAL",
    )

    return out


# =============================================================================
# SECTION 4 - OPTIONAL ADVANCED FEATURE FUNCTIONS
# =============================================================================
def compute_rsi_extension(
    assembled_df: pd.DataFrame,
    rsi_window: int,
    **kwargs,
) -> pd.DataFrame:
    """
    Optional extension feature: RSI in Renko space.

    Why this is an extension, not core:
    ----------------------------------
    RSI can be useful, but it is not required for the declared baseline build.
    It belongs in the extension lane where it can be tested and compared.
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


def compute_donchian_extension(
    assembled_df: pd.DataFrame,
    donchian_window: int,
    **kwargs,
) -> pd.DataFrame:
    """
    Optional extension feature: Donchian-style breakout context.

    Why this is useful:
    -------------------
    It adds a channel / breakout perspective that is different from the core
    moving-average and stochastic context.
    """
    require_columns(assembled_df, ["brick_close"], "compute_donchian_extension")

    out = pd.DataFrame(index=assembled_df.index)

    out["donchian_upper"] = assembled_df["brick_close"].rolling(
        window=donchian_window, min_periods=1
    ).max()
    out["donchian_lower"] = assembled_df["brick_close"].rolling(
        window=donchian_window, min_periods=1
    ).min()
    out["donchian_mid"] = (out["donchian_upper"] + out["donchian_lower"]) / 2

    out["donchian_position"] = np.select(
        [
            assembled_df["brick_close"] >= out["donchian_upper"],
            assembled_df["brick_close"] <= out["donchian_lower"],
            assembled_df["brick_close"] > out["donchian_mid"],
            assembled_df["brick_close"] < out["donchian_mid"],
        ],
        [
            "AT_UPPER_BOUNDARY",
            "AT_LOWER_BOUNDARY",
            "ABOVE_CHANNEL_MID",
            "BELOW_CHANNEL_MID",
        ],
        default="AT_CHANNEL_MID",
    )

    return out


def compute_volatility_regime_extension(
    assembled_df: pd.DataFrame,
    regime_window: int,
    **kwargs,
) -> pd.DataFrame:
    """
    Optional extension feature: simple volatility regime classification.

    Dependency:
    -----------
    This extension depends on ATR already existing in the assembled feature set.
    That dependency is declared in the extension registry.
    """
    require_columns(assembled_df, ["atr"], "compute_volatility_regime_extension")

    out = pd.DataFrame(index=assembled_df.index)

    atr_regime_mean = assembled_df["atr"].rolling(window=regime_window, min_periods=1).mean()
    out["atr_regime_mean"] = atr_regime_mean

    out["volatility_regime"] = np.select(
        [
            assembled_df["atr"] < atr_regime_mean * 0.9,
            assembled_df["atr"] > atr_regime_mean * 1.1,
        ],
        [
            "LOWER_VOL_REGIME",
            "HIGHER_VOL_REGIME",
        ],
        default="MID_VOL_REGIME",
    )

    return out


# =============================================================================
# SECTION 5 - REGISTRIES
# =============================================================================
def build_core_feature_registry() -> dict[str, dict]:
    """
    Build the CORE feature registry.

    This registry defines the declared reference build path.
    """
    return {
        "moving_average": {
            "builder": compute_moving_average_features,
            "depends_on": [],
            "description": "Renko-space moving average features",
        },
        "stochastic": {
            "builder": compute_stochastic_features,
            "depends_on": [],
            "description": "Renko-space stochastic features",
        },
        "atr": {
            "builder": compute_atr_features,
            "depends_on": [],
            "description": "ATR-based volatility context",
        },
        "trend": {
            "builder": compute_trend_features,
            "depends_on": ["moving_average"],
            "description": "Derived trend state from moving averages",
        },
        "momentum": {
            "builder": compute_momentum_features,
            "depends_on": ["stochastic"],
            "description": "Derived momentum state from direction + stochastic",
        },
    }


def build_extension_feature_registry() -> dict[str, dict]:
    """
    Build the OPTIONAL extension registry.

    Important:
    ----------
    These features are valid, but they are NOT part of the default reference
    build unless explicitly requested.
    """
    return {
        "rsi_extension": {
            "builder": compute_rsi_extension,
            "depends_on": [],
            "description": "Optional RSI context in Renko space",
        },
        "donchian_extension": {
            "builder": compute_donchian_extension,
            "depends_on": [],
            "description": "Optional Donchian channel / breakout context",
        },
        "volatility_regime_extension": {
            "builder": compute_volatility_regime_extension,
            "depends_on": ["atr"],
            "description": "Optional higher-level volatility regime classification",
        },
    }


# =============================================================================
# SECTION 6 - REGISTRY VALIDATION AND DEPENDENCY RESOLUTION
# =============================================================================
def validate_requested_features(
    requested_features: list[str],
    registry: dict[str, dict],
) -> None:
    """
    Validate that all requested features exist in the selected combined registry.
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

    This ensures required dependencies are built before dependent features.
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


# =============================================================================
# SECTION 7 - ASSEMBLY LOGIC
# =============================================================================
def assemble_feature_pack_from_registry(
    base_df: pd.DataFrame,
    requested_features: list[str],
    combined_registry: dict[str, dict],
    settings: dict[str, int],
) -> tuple[pd.DataFrame, list[str]]:
    """
    Assemble the selected feature pack from the combined registry.

    Important architectural point:
    -----------------------------
    We only combine registries at assembly time.

    That means:
    - the core registry stays conceptually separate
    - the extension registry stays conceptually separate
    - the build only merges them when the user explicitly requests both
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
# SECTION 8 - DISPLAY HELPERS
# =============================================================================
def print_section_header(title: str) -> None:
    """
    Print a readable terminal divider.
    """
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def print_registry_summary(title: str, registry: dict[str, dict]) -> None:
    """
    Print a human-readable summary of a registry.
    """
    print(title + "\n")
    for feature_name, meta in registry.items():
        print(f"- {feature_name}")
        print(f"    description : {meta['description']}")
        print(f"    depends_on  : {meta['depends_on']}")


# =============================================================================
# SECTION 9 - MAIN LESSON DEMO
# =============================================================================
def main() -> None:
    """
    Run the Lesson 5 demonstration.

    We intentionally build TWO versions:
    1. the reference-only baseline build
    2. the reference build plus explicitly requested extensions

    This proves the central lesson idea:
    optional expansion does not need to contaminate the baseline.
    """
    # -------------------------------------------------------------------------
    # Teaching settings
    # -------------------------------------------------------------------------
    settings = {
        "fast_window": 3,
        "slow_window": 5,
        "k_window": 5,
        "d_window": 3,
        "atr_window": 5,
        "run_threshold": 2,
        "rsi_window": 5,
        "donchian_window": 5,
        "regime_window": 5,
    }

    # -------------------------------------------------------------------------
    # Structural input and separated registries
    # -------------------------------------------------------------------------
    base_df = build_sample_confirmed_bricks()
    core_registry = build_core_feature_registry()
    extension_registry = build_extension_feature_registry()

    # Combine both registries only for assembly logic.
    # This does NOT mean the extensions are automatically active.
    combined_registry = {}
    combined_registry.update(core_registry)
    combined_registry.update(extension_registry)

    # Declared baseline reference pack
    reference_feature_pack = [
        "moving_average",
        "stochastic",
        "atr",
        "trend",
        "momentum",
    ]

    # Optional advanced features explicitly requested for comparison
    advanced_extension_pack = [
        "rsi_extension",
        "donchian_extension",
        "volatility_regime_extension",
    ]

    # Build request 1: baseline only
    baseline_request = reference_feature_pack.copy()

    # Build request 2: baseline + explicit extensions
    extended_request = reference_feature_pack + advanced_extension_pack

    print_section_header("STEP 1 - RAW CONFIRMED BRICK INPUT")
    print("This is the structural input that both builds will consume.\n")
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

    print_section_header("STEP 2 - CORE REGISTRY")
    print_registry_summary("Declared reference-build features:", core_registry)

    print_section_header("STEP 3 - EXTENSION REGISTRY")
    print_registry_summary("Optional advanced features:", extension_registry)

    print_section_header("STEP 4 - REQUESTED BUILDS")
    print("Reference-only build request:")
    print(baseline_request)
    print("\nReference + extension build request:")
    print(extended_request)

    # -------------------------------------------------------------------------
    # Baseline build
    # -------------------------------------------------------------------------
    baseline_df, baseline_order = assemble_feature_pack_from_registry(
        base_df=base_df,
        requested_features=baseline_request,
        combined_registry=combined_registry,
        settings=settings,
    )

    print_section_header("STEP 5 - BASELINE BUILD ORDER")
    print("Resolved build order for the unchanged reference pack:")
    print(baseline_order)

    print_section_header("STEP 6 - BASELINE FEATURE LAYER")
    print("This is the unchanged reference build with NO optional extensions added.\n")
    print(
        baseline_df[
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
    # Extended build
    # -------------------------------------------------------------------------
    extended_df, extended_order = assemble_feature_pack_from_registry(
        base_df=base_df,
        requested_features=extended_request,
        combined_registry=combined_registry,
        settings=settings,
    )

    print_section_header("STEP 7 - EXTENDED BUILD ORDER")
    print("Resolved build order for the reference pack plus explicit extensions:")
    print(extended_order)

    print_section_header("STEP 8 - EXTENDED FEATURE LAYER")
    print("This is the reference build plus the OPTIONAL advanced features.\n")
    print(
        extended_df[
            [
                "timestamp",
                "brick_close",
                "trend_bias",
                "momentum_state",
                "volatility_state",
                "rsi",
                "rsi_state",
                "donchian_position",
                "volatility_regime",
            ]
        ]
        .round({"rsi": 2})
        .to_string(index=False)
    )

    # -------------------------------------------------------------------------
    # Comparison summary
    # -------------------------------------------------------------------------
    baseline_feature_columns = [
        "ma_fast",
        "ma_slow",
        "stoch_k",
        "stoch_d",
        "atr",
        "trend_bias",
        "trend_alignment",
        "momentum_state",
        "volatility_state",
    ]

    added_extension_columns = [
        "rsi",
        "rsi_state",
        "donchian_upper",
        "donchian_lower",
        "donchian_mid",
        "donchian_position",
        "atr_regime_mean",
        "volatility_regime",
    ]

    print_section_header("STEP 9 - COMPARISON SUMMARY")
    print("The baseline build still exists cleanly on its own.")
    print("\nBaseline feature columns retained:")
    print(baseline_feature_columns)

    print("\nAdditional extension columns added only in the extended build:")
    print(added_extension_columns)

    print("\nLesson takeaway:")
    print("  - the core reference pack stayed intact")
    print("  - the advanced features were activated explicitly")
    print("  - the extension lane did not silently contaminate the baseline")
    print("  - baseline vs extension comparisons are now possible and clean")


if __name__ == "__main__":
    main()