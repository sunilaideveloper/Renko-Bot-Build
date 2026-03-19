"""
M4L1_strategy_layer_overview.py

Module 4, Lesson 1
What the Strategy Layer Actually Does

Purpose of this lesson file:
- Show the difference between analytical inputs, signal decisions, and execution actions
- Demonstrate "features in, signals out"
- Show why strategy should NOT submit broker orders directly
- Produce visible, structured output students can inspect

This is intentionally a compact architectural demo.
It is NOT the full reusable strategy framework yet.
That comes in Lesson 2.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Optional, Dict, Any, List
from pprint import pprint


# ============================================================
# SECTION 1 — INPUT STRUCTURES (ANALYTICAL CONTEXT ONLY)
# ============================================================
# These dataclasses represent the kind of structured analytical
# context the strategy layer receives from earlier modules.
# Nothing here is an order. Nothing here is an execution action.
# This is just machine-readable market state.


@dataclass
class FeatureSnapshot:
    """
    One feature snapshot produced by the feature layer.

    This is the kind of structured input a strategy consumes.
    It contains market context, not trade actions.
    """
    timestamp: str
    symbol: str
    renko_trend: str             # e.g. 'bullish', 'bearish', 'neutral'
    ma_bias: str                 # e.g. 'bullish', 'bearish', 'neutral'
    stochastic_state: str        # e.g. 'bullish_recovery', 'bearish_rollover', 'neutral'
    volatility_state: str        # e.g. 'normal', 'high', 'low'
    momentum_score: float        # simple demo score
    feature_snapshot_id: str     # useful audit field


# ============================================================
# SECTION 2 — SIGNAL STRUCTURES (DECISION OUTPUT ONLY)
# ============================================================
# These dataclasses represent what the strategy layer should emit.
# A signal is not an order.
# A signal is a structured decision about trade intent.


@dataclass
class SignalDecision:
    """
    Structured strategy output.

    This object is what later layers will inspect.
    It records:
    - what the strategy decided
    - why it decided it
    - what feature state was present at the time
    """
    timestamp: str
    symbol: str
    strategy_name: str
    signal_state: str            # e.g. 'long_signal', 'short_signal', 'hold'
    side: str                    # e.g. 'long', 'short', 'flat'
    trigger_reason: str
    invalidation_reason: Optional[str]
    filters_passed: List[str]
    filters_failed: List[str]
    feature_snapshot: Dict[str, Any]


# ============================================================
# SECTION 3 — OPTIONAL EXECUTION PREVIEW STRUCTURE
# ============================================================
# This section exists only to demonstrate separation of concerns.
# It shows what a later action layer MIGHT produce after receiving
# a signal. We are not placing orders here.
# We are only creating a preview record so students can clearly
# see the difference between signal output and action output.


@dataclass
class ExecutionPreview:
    """
    A mock downstream action record.

    This is deliberately NOT a real broker order.
    It is just a preview that says:
    'If this signal were approved later, this is the kind of
    action object execution might create.'
    """
    symbol: str
    source_signal_state: str
    action_type: str             # e.g. 'prepare_entry', 'no_action'
    notes: str


# ============================================================
# SECTION 4 — STRATEGY SETTINGS
# ============================================================
# In later lessons this will grow into a proper config-driven
# framework. For Lesson 1 we keep it small but deliberate.
# Note that we are NOT blindly passing this whole dict
# everywhere. Functions below accept only what they need.


STRATEGY_NAME = "renko_reference_demo_l1"

ENTRY_RULE_LABELS = {
    "trend_alignment": "Renko trend aligned",
    "ma_alignment": "Moving average bias aligned",
    "stochastic_confirmation": "Stochastic confirms direction",
    "volatility_ok": "Volatility state acceptable",
    "momentum_ok": "Momentum threshold passed",
}


# ============================================================
# SECTION 5 — STRATEGY RULE HELPERS
# ============================================================
# These helper functions evaluate individual decision components.
# This keeps the code readable and reinforces the idea that
# strategies are built from inspectable logic blocks.


def volatility_is_acceptable(volatility_state: str) -> bool:
    """
    Reject very noisy conditions for this simple lesson demo.
    """
    return volatility_state in {"normal", "low"}


def momentum_supports_long(momentum_score: float) -> bool:
    """
    Demo threshold for long-side momentum.
    """
    return momentum_score >= 0.60


def momentum_supports_short(momentum_score: float) -> bool:
    """
    Demo threshold for short-side momentum.
    """
    return momentum_score <= -0.60


def evaluate_long_conditions(snapshot: FeatureSnapshot) -> Dict[str, bool]:
    """
    Evaluate long-side setup logic from the feature snapshot.
    """
    return {
        "trend_alignment": snapshot.renko_trend == "bullish",
        "ma_alignment": snapshot.ma_bias == "bullish",
        "stochastic_confirmation": snapshot.stochastic_state == "bullish_recovery",
        "volatility_ok": volatility_is_acceptable(snapshot.volatility_state),
        "momentum_ok": momentum_supports_long(snapshot.momentum_score),
    }


def evaluate_short_conditions(snapshot: FeatureSnapshot) -> Dict[str, bool]:
    """
    Evaluate short-side setup logic from the feature snapshot.
    """
    return {
        "trend_alignment": snapshot.renko_trend == "bearish",
        "ma_alignment": snapshot.ma_bias == "bearish",
        "stochastic_confirmation": snapshot.stochastic_state == "bearish_rollover",
        "volatility_ok": volatility_is_acceptable(snapshot.volatility_state),
        "momentum_ok": momentum_supports_short(snapshot.momentum_score),
    }


def split_pass_fail(rule_results: Dict[str, bool]) -> tuple[List[str], List[str]]:
    """
    Convert raw booleans into named pass/fail lists that are easier
    to audit later.
    """
    passed = [ENTRY_RULE_LABELS[key] for key, ok in rule_results.items() if ok]
    failed = [ENTRY_RULE_LABELS[key] for key, ok in rule_results.items() if not ok]
    return passed, failed


# ============================================================
# SECTION 6 — CORE STRATEGY DECISION FUNCTION
# ============================================================
# This is the key lesson function.
# It consumes analytical inputs and emits a structured signal.
# It does NOT place orders.
# It does NOT calculate position size.
# It does NOT talk to a broker.


def evaluate_strategy(snapshot: FeatureSnapshot, strategy_name: str) -> SignalDecision:
    """
    Turn feature state into structured trade intent.
    """
    long_results = evaluate_long_conditions(snapshot)
    short_results = evaluate_short_conditions(snapshot)

    long_passed, long_failed = split_pass_fail(long_results)
    short_passed, short_failed = split_pass_fail(short_results)

    # If all long conditions pass, emit a long signal.
    if all(long_results.values()):
        return SignalDecision(
            timestamp=snapshot.timestamp,
            symbol=snapshot.symbol,
            strategy_name=strategy_name,
            signal_state="long_signal",
            side="long",
            trigger_reason="All reference long conditions passed",
            invalidation_reason=None,
            filters_passed=long_passed,
            filters_failed=long_failed,
            feature_snapshot=asdict(snapshot),
        )

    # If all short conditions pass, emit a short signal.
    if all(short_results.values()):
        return SignalDecision(
            timestamp=snapshot.timestamp,
            symbol=snapshot.symbol,
            strategy_name=strategy_name,
            signal_state="short_signal",
            side="short",
            trigger_reason="All reference short conditions passed",
            invalidation_reason=None,
            filters_passed=short_passed,
            filters_failed=short_failed,
            feature_snapshot=asdict(snapshot),
        )

    # Otherwise emit a hold / no-action signal.
    # This is still useful output because later review can see
    # exactly what was and was not aligned.
    best_direction = "long" if len(long_passed) >= len(short_passed) else "short"
    best_passed = long_passed if best_direction == "long" else short_passed
    best_failed = long_failed if best_direction == "long" else short_failed

    return SignalDecision(
        timestamp=snapshot.timestamp,
        symbol=snapshot.symbol,
        strategy_name=strategy_name,
        signal_state="hold",
        side="flat",
        trigger_reason=(
            f"No complete setup. Closest direction was {best_direction}, "
            f"but not all conditions aligned."
        ),
        invalidation_reason="Incomplete signal alignment",
        filters_passed=best_passed,
        filters_failed=best_failed,
        feature_snapshot=asdict(snapshot),
    )


# ============================================================
# SECTION 7 — DOWNSTREAM EXECUTION PREVIEW (SEPARATE ON PURPOSE)
# ============================================================
# This function is here purely for architecture teaching.
# It takes a strategy signal and turns it into a mock action preview.
# Notice the separation:
# - strategy emits decision
# - a later layer interprets whether there is an actionable next step
# Still no broker calls here.


def build_execution_preview(signal: SignalDecision) -> ExecutionPreview:
    """
    Convert a strategy signal into a mock downstream action preview.

    This is NOT execution logic.
    It simply demonstrates that action comes after the signal layer.
    """
    if signal.signal_state == "long_signal":
        return ExecutionPreview(
            symbol=signal.symbol,
            source_signal_state=signal.signal_state,
            action_type="prepare_entry",
            notes="Later risk and execution layers could evaluate a long entry idea.",
        )

    if signal.signal_state == "short_signal":
        return ExecutionPreview(
            symbol=signal.symbol,
            source_signal_state=signal.signal_state,
            action_type="prepare_entry",
            notes="Later risk and execution layers could evaluate a short entry idea.",
        )

    return ExecutionPreview(
        symbol=signal.symbol,
        source_signal_state=signal.signal_state,
        action_type="no_action",
        notes="No tradable intent should be forwarded for execution.",
    )


# ============================================================
# SECTION 8 — DEMO INPUTS
# ============================================================
# These demo snapshots simulate the output of Module 3.
# We use three examples:
# - one long setup
# - one short setup
# - one mixed / hold case


def build_demo_feature_snapshots() -> List[FeatureSnapshot]:
    """
    Create three example feature snapshots for the lesson demo.
    """
    return [
        FeatureSnapshot(
            timestamp="2026-03-18 10:00:00",
            symbol="GC",
            renko_trend="bullish",
            ma_bias="bullish",
            stochastic_state="bullish_recovery",
            volatility_state="normal",
            momentum_score=0.82,
            feature_snapshot_id="fs_long_001",
        ),
        FeatureSnapshot(
            timestamp="2026-03-18 10:05:00",
            symbol="GC",
            renko_trend="bearish",
            ma_bias="bearish",
            stochastic_state="bearish_rollover",
            volatility_state="normal",
            momentum_score=-0.91,
            feature_snapshot_id="fs_short_001",
        ),
        FeatureSnapshot(
            timestamp="2026-03-18 10:10:00",
            symbol="GC",
            renko_trend="bullish",
            ma_bias="bullish",
            stochastic_state="neutral",
            volatility_state="high",
            momentum_score=0.31,
            feature_snapshot_id="fs_hold_001",
        ),
    ]


# ============================================================
# SECTION 9 — OUTPUT HELPERS
# ============================================================
# These functions keep the console output easy to follow in a lesson.
# Clean output helps students understand the architecture visually.


def print_heading(title: str) -> None:
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


def print_feature_snapshot(snapshot: FeatureSnapshot) -> None:
    print_heading(f"FEATURE SNAPSHOT — {snapshot.feature_snapshot_id}")
    pprint(asdict(snapshot))


def print_signal(signal: SignalDecision) -> None:
    print_heading(f"SIGNAL DECISION — {signal.signal_state.upper()}")
    pprint(asdict(signal))


def print_execution_preview(preview: ExecutionPreview) -> None:
    print_heading(f"DOWNSTREAM ACTION PREVIEW — {preview.action_type.upper()}")
    pprint(asdict(preview))


# ============================================================
# SECTION 10 — MAIN DEMO EXECUTION
# ============================================================
# This is the visible lesson run.
# Students should watch the sequence:
# feature snapshot -> strategy decision -> downstream action preview
# That sequence reinforces the architecture of the whole course.


def main() -> None:
    print_heading("MODULE 4 LESSON 1 — STRATEGY LAYER OVERVIEW")
    print("This demo shows the difference between:")
    print("- analytical inputs")
    print("- signal decisions")
    print("- downstream action previews")
    print("\nNo broker orders are submitted in this file.")

    snapshots = build_demo_feature_snapshots()

    for snapshot in snapshots:
        print_feature_snapshot(snapshot)

        signal = evaluate_strategy(
            snapshot=snapshot,
            strategy_name=STRATEGY_NAME,
        )
        print_signal(signal)

        preview = build_execution_preview(signal)
        print_execution_preview(preview)

    print_heading("LESSON SUMMARY")
    print("What this lesson proved:")
    print("- Features are structured analytical inputs")
    print("- Strategy logic converts those inputs into signal decisions")
    print("- Signal decisions can be stored as structured audit records")
    print("- A later layer may create an action preview from the signal")
    print("- Strategy is therefore separate from execution")


if __name__ == "__main__":
    main()