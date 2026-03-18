"""
M3L4_feature_registry.py

Lesson purpose
--------------
This file adds a FEATURE REGISTRY on top of the pure feature functions
built in Lesson 3.

The registry gives the feature layer a control system so we can:
- register available features
- declare dependencies
- validate selected feature names
- assemble a requested feature pack cleanly
- keep the reference build visible and reproducible

Teaching note
-------------
This stays as ONE runnable lesson file on purpose.

In the real project, parts of this would likely be separated into:
- feature library
- registry/config module
- validation helpers

But for the course, one file keeps the lesson:
- easier to follow
- easier to run
- easier to demonstrate
"""

from __future__ import annotations

import inspect
import numpy as np
import pandas as pd


# =============================================================================
# SECTION 1 - SAMPLE CONFIRMED RENKO-STYLE INPUT
# =============================================================================
def build_sample_confirmed_bricks() -> pd.DataFrame:
    """
    Build a small confirmed Renko-style dataset for the lesson.

    This represents the kind of structural input the feature layer receives
    after the upstream data and Renko modules have done their work.
    """
    data = [
        # timestamp, brick_close, brick_direction, source_high, source_low, source_close
        ("2026-03-05 09:30:00", 100.0,  1, 100.8,  99.9, 100.5),
        ("2026-03-05 09:31:00", 101.0,  1, 101.7, 100.4, 101.2),
        ("2026-03-05 09:32:00", 102.0,  1, 102.9, 101.3, 102.4),
        ("2026-03-05 09:33:00", 103.0,  1, 103.6, 102.2, 103.0),
        ("2026-03-05 09:34:00", 102.0, -1, 103.1, 101.5, 101.8),
        ("2026-03-05 09:35:00", 101.0, -1, 102.3, 100.2, 100.7),
        ("2026-03-05 09:36:00", 100.0, -1, 101.0,  99.1,  99.5),
        ("2026-03-05 09:37:00", 101.0,  1, 101.8, 100.2, 101.3),
        ("2026-03-05 09:38:00", 102.0,  1, 102.7, 101.4, 102.2),
        ("2026-03-05 09:39:00", 103.0,  1, 103.8, 102.1, 103.3),
        ("2026-03-05 09:40:00", 104.0,  1, 104.9, 103.2, 104.5),
        ("2026-03-05 09:41:00", 103.0, -1, 104.4, 102.4, 102.9),
        ("2026-03-05 09:42:00", 104.0,  1, 104.9, 103.0, 104.1),
        ("2026-03-05 09:43:00", 105.0,  1, 105.8, 104.1, 105.3),
        ("2026-03-05 09:44:00", 106.0,  1, 106.7, 105.2, 106.0),
        ("2026-03-05 09:45:00", 107.0,  1, 107.9, 106.3, 107.5),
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
# SECTION 2 - VALIDATION HELPERS
# =============================================================================
def require_columns(df: pd.DataFrame, required_columns: list[str], function_name: str) -> None:
    """
    Validate that a dataframe contains the columns a function depends on.
    """
    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        raise ValueError(f"{function_name} is missing required columns: {missing}")


def get_builder_kwargs(builder, settings: dict[str, int]) -> dict[str, int]:
    """
    Return only the settings that the builder actually accepts.

    Why this exists
    ---------------
    The registry keeps one shared settings dictionary for the lesson.
    But not every feature builder uses every setting.

    Example:
    - moving average builder needs fast_window and slow_window
    - stochastic builder needs k_window and d_window
    - ATR builder needs atr_window

    So before calling a builder, we inspect its signature and pass only the
    matching settings keys. This keeps feature functions explicit and avoids
    unexpected keyword argument errors.
    """
    signature = inspect.signature(builder)

    accepted_kwargs = {}
    for name in signature.parameters:
        if name == "assembled_df":
            continue
        if name in settings:
            accepted_kwargs[name] = settings[name]

    return accepted_kwargs


# =============================================================================
# SECTION 3 - PURE FEATURE FUNCTIONS
# =============================================================================
def compute_moving_average_features(
    assembled_df: pd.DataFrame,
    fast_window: int,
    slow_window: int,
) -> pd.DataFrame:
    """
    Compute moving average features in Renko space.

    Returns only MA-related outputs.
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
) -> pd.DataFrame:
    """
    Compute stochastic features in Renko space.

    Returns only stochastic-related outputs.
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
) -> pd.DataFrame:
    """
    Compute ATR-based volatility context aligned to the confirmed brick stream.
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
) -> pd.DataFrame:
    """
    Compute derived trend features.

    Important:
    ----------
    This function depends on fields already created by the moving_average feature.
    That dependency is declared in the registry instead of being left implicit.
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
) -> pd.DataFrame:
    """
    Compute momentum features.

    Important:
    ----------
    This function depends on:
    - structural brick direction
    - stochastic outputs

    Those dependencies are visible in the registry.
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
# SECTION 4 - FEATURE REGISTRY
# =============================================================================
def build_feature_registry() -> dict[str, dict]:
    """
    Build the feature registry.

    Each entry contains:
    - builder: the function that creates the feature block
    - depends_on: other feature names that must already exist
    - description: simple readable description for teaching clarity

    Why use a registry?
    -------------------
    Because it gives the feature layer a controlled lookup and assembly system.
    """
    registry = {
        "moving_average": {
            "builder": compute_moving_average_features,
            "depends_on": [],
            "description": "Renko-space moving average features",
        },
        "stochastic": {
            "builder": compute_stochastic_features,
            "depends_on": [],
            "description": "Renko-space stochastic momentum features",
        },
        "atr": {
            "builder": compute_atr_features,
            "depends_on": [],
            "description": "ATR-based volatility context",
        },
        "trend": {
            "builder": compute_trend_features,
            "depends_on": ["moving_average"],
            "description": "Derived trend state from MA outputs",
        },
        "momentum": {
            "builder": compute_momentum_features,
            "depends_on": ["stochastic"],
            "description": "Derived momentum state from stochastic + direction",
        },
    }

    return registry


# =============================================================================
# SECTION 5 - REGISTRY VALIDATION AND DEPENDENCY RESOLUTION
# =============================================================================
def validate_requested_features(
    requested_features: list[str],
    registry: dict[str, dict],
) -> None:
    """
    Validate that every requested feature exists in the registry.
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

    This ensures that if a requested feature depends on another feature,
    the dependency is built first.

    Example:
    --------
    If the requested pack is:
        ['trend', 'momentum']

    The resolved order becomes:
        ['moving_average', 'stochastic', 'trend', 'momentum']

    That is the kind of discipline the registry gives us.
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
# SECTION 6 - REGISTRY-DRIVEN ASSEMBLY
# =============================================================================
def assemble_feature_pack_from_registry(
    base_df: pd.DataFrame,
    requested_features: list[str],
    registry: dict[str, dict],
    settings: dict[str, int],
) -> tuple[pd.DataFrame, list[str]]:
    """
    Assemble the requested feature pack from the registry.

    Process:
    --------
    1. Validate requested feature names
    2. Resolve dependency-aware build order
    3. Build features in the correct order
    4. Append each feature block to the assembled dataframe

    Important teaching point:
    -------------------------
    The registry controls WHAT gets built and IN WHAT ORDER.
    The underlying feature functions still do the actual calculations.
    """
    validate_requested_features(requested_features, registry)
    build_order = resolve_build_order(requested_features, registry)

    assembled_df = base_df.copy()

    for feature_name in build_order:
        builder = registry[feature_name]["builder"]

        # Only pass the settings this specific builder actually accepts.
        # That keeps the feature functions explicit and avoids unexpected
        # keyword argument errors.
        builder_kwargs = get_builder_kwargs(builder, settings)

        feature_block = builder(assembled_df, **builder_kwargs)

        # Concatenate only the newly returned feature block.
        # This keeps the assembly step visible and controlled.
        assembled_df = pd.concat([assembled_df, feature_block], axis=1)

    return assembled_df, build_order


# =============================================================================
# SECTION 7 - DISPLAY HELPERS
# =============================================================================
def print_section_header(title: str) -> None:
    """
    Print a readable terminal divider.
    """
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def print_registry_summary(registry: dict[str, dict]) -> None:
    """
    Print the registered features and their dependency rules.
    """
    print("Registered features:\n")
    for feature_name, meta in registry.items():
        print(f"- {feature_name}")
        print(f"    description : {meta['description']}")
        print(f"    depends_on  : {meta['depends_on']}")


# =============================================================================
# SECTION 8 - MAIN LESSON DEMO
# =============================================================================
def main() -> None:
    """
    Run the Lesson 4 feature registry demonstration.

    The output is shown in stages so students can see:
    - the raw structural input
    - the registry entries
    - the requested reference pack
    - the resolved build order
    - the final feature-enriched output
    """
    # -------------------------------------------------------------------------
    # Reference settings for the teaching build
    # -------------------------------------------------------------------------
    settings = {
        "fast_window": 3,
        "slow_window": 5,
        "k_window": 5,
        "d_window": 3,
        "atr_window": 5,
        "run_threshold": 2,
    }

    # -------------------------------------------------------------------------
    # Build structural input and registry
    # -------------------------------------------------------------------------
    base_df = build_sample_confirmed_bricks()
    registry = build_feature_registry()

    # This is the declared reference feature pack for the course build.
    reference_feature_pack = [
        "moving_average",
        "stochastic",
        "atr",
        "trend",
        "momentum",
    ]

    print_section_header("STEP 1 - RAW CONFIRMED BRICK INPUT")
    print("This is the structural input going into the registry-driven feature layer.\n")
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

    print_section_header("STEP 2 - FEATURE REGISTRY")
    print_registry_summary(registry)

    print_section_header("STEP 3 - REQUESTED REFERENCE FEATURE PACK")
    print("Requested features:")
    print(reference_feature_pack)

    # -------------------------------------------------------------------------
    # Resolve the dependency-aware build order before assembly
    # -------------------------------------------------------------------------
    resolved_build_order = resolve_build_order(reference_feature_pack, registry)

    print_section_header("STEP 4 - RESOLVED BUILD ORDER")
    print("Dependency-aware build order:")
    print(resolved_build_order)

    # -------------------------------------------------------------------------
    # Assemble the selected feature pack from the registry
    # -------------------------------------------------------------------------
    assembled_df, build_order = assemble_feature_pack_from_registry(
        base_df=base_df,
        requested_features=reference_feature_pack,
        registry=registry,
        settings=settings,
    )

    print_section_header("STEP 5 - FINAL ASSEMBLED FEATURE LAYER")
    print("This output was assembled through the registry rather than hard-coded by hand.\n")
    print(
        assembled_df[
            [
                "timestamp",
                "brick_close",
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

    print_section_header("STEP 6 - STRATEGY-FACING VIEW")
    print("This is the kind of clean analytical view a strategy can consume later.\n")
    print(
        assembled_df[
            [
                "timestamp",
                "brick_close",
                "trend_bias",
                "trend_alignment",
                "momentum_state",
                "volatility_state",
            ]
        ].to_string(index=False)
    )

    print_section_header("STEP 7 - REGISTRY TAKEAWAY")
    print("Active requested feature pack:")
    print(reference_feature_pack)
    print("\nActual build order after dependency resolution:")
    print(build_order)
    print("\nThe registry has made the feature layer:")
    print("  - configurable")
    print("  - dependency-aware")
    print("  - easier to validate")
    print("  - easier to document")
    print("  - easier to hand forward into the strategy layer")


if __name__ == "__main__":
    main()