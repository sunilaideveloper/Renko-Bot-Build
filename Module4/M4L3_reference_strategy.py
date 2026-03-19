"""
M4L3_reference_strategy.py

Module 4, Lesson 3
Build the Reference Strategy

Purpose of this lesson file:
- Define one dominant reference strategy inside a clean framework
- Use Renko trend direction as structural direction
- Use moving average bias as directional alignment
- Use stochastic as timing / momentum confirmation
- Define explicit entry rules
- Define explicit exit rules
- Define explicit invalidation conditions
- Emit structured, auditable signal decisions

This file is intentionally self-contained so students can run it
as one lesson file and follow the logic top to bottom.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any
from pprint import pprint


# ============================================================
# SECTION 1 — FEATURE INPUT STRUCTURES
# ============================================================
# This section defines the structured market context that arrives
# from earlier modules.
#
# In the real bot build, the strategy layer is consuming the
# output of:
# - the data layer
# - the Renko engine
# - the feature layer
#
# The strategy should consume structured feature state rather than
# rebuilding feature logic privately.


@dataclass
class FeatureSnapshot:
    """
    Structured analytical state produced by the feature layer.
    """
    timestamp: str
    symbol: str
    renko_trend: str                  # 'bullish', 'bearish', 'neutral'
    renko_strength: str               # 'strong', 'moderate', 'weak'
    ma_fast: float
    ma_slow: float
    ma_bias: str                      # 'bullish', 'bearish', 'neutral'
    stochastic_k: float
    stochastic_d: float
    stochastic_state: str             # 'bullish_recovery', 'bearish_rollover', 'neutral'
    volatility_state: str             # 'normal', 'high', 'low'
    momentum_score: float
    feature_snapshot_id: str


@dataclass
class StrategyContext:
    """
    Standard strategy input contract.

    The framework receives:
    - the feature snapshot
    - current position state if relevant
    - optional context tags for audit / teaching visibility
    """
    feature_snapshot: FeatureSnapshot
    current_position: Optional[str] = None   # None, 'long', 'short'
    context_tags: Dict[str, Any] = field(default_factory=dict)


# ============================================================
# SECTION 2 — DECISION OBJECTS
# ============================================================
# This section defines the structured output language used by the
# reference strategy.
#
# We do NOT want the strategy returning loose booleans or messy
# fragments. We want clean, inspectable decision objects.


@dataclass
class FilterResult:
    """
    Pre-entry filter state for one side.
    """
    direction: str
    passed: List[str]
    failed: List[str]
    allow_evaluation: bool


@dataclass
class EntryDecision:
    """
    Structured entry decision.
    """
    is_entry: bool
    side: str                         # 'long', 'short', or 'flat'
    setup_name: str
    trigger_reason: str
    filters_passed: List[str]
    filters_failed: List[str]


@dataclass
class ExitDecision:
    """
    Structured exit decision.
    """
    is_exit: bool
    exit_side: str                    # 'exit_long', 'exit_short', or 'none'
    exit_reason: str
    invalidation_reason: Optional[str]


@dataclass
class SignalDecision:
    """
    Final strategy output emitted by the strategy layer.
    """
    timestamp: str
    symbol: str
    strategy_name: str
    signal_state: str                 # long_signal, short_signal, hold, exit_long, exit_short
    side: str                         # long, short, flat
    entry_decision: Dict[str, Any]
    exit_decision: Dict[str, Any]
    notes: str
    feature_snapshot: Dict[str, Any]
    context_tags: Dict[str, Any]


# ============================================================
# SECTION 3 — REFERENCE STRATEGY CONFIG
# ============================================================
# The reference strategy should be config-driven, even in a lesson.
# This keeps the file deliberate and prepares students for later
# JSON / YAML configuration work.
#
# We keep the config focused on the reference path rather than
# dumping in every fantasy option under the sun.


@dataclass
class ReferenceStrategyConfig:
    """
    Config for the course reference strategy.
    """
    strategy_name: str = "renko_reference_strategy"
    allow_long: bool = True
    allow_short: bool = True
    require_normal_volatility: bool = True

    # Trend requirements
    allow_weak_trend_entries: bool = False

    # Stochastic confirmation requirements
    long_stochastic_min: float = 55.0
    short_stochastic_max: float = 45.0
    require_kd_alignment: bool = True

    # Simple momentum thresholds
    long_momentum_min: float = 0.30
    short_momentum_max: float = -0.30


# ============================================================
# SECTION 4 — FILTER AND RULE HELPERS
# ============================================================
# These helper functions keep the reference strategy readable.
# The idea is not to hide the logic. The idea is to separate
# clean building blocks from the main strategy flow.


def acceptable_volatility(volatility_state: str, require_normal_volatility: bool) -> bool:
    """
    For the reference strategy, we prefer normal volatility conditions.
    """
    if not require_normal_volatility:
        return True
    return volatility_state == "normal"


def bullish_trend_ready(fs: FeatureSnapshot, config: ReferenceStrategyConfig) -> bool:
    """
    Check whether bullish trend structure is acceptable.
    """
    if fs.renko_trend != "bullish":
        return False

    if config.allow_weak_trend_entries:
        return fs.renko_strength in {"strong", "moderate", "weak"}

    return fs.renko_strength in {"strong", "moderate"}


def bearish_trend_ready(fs: FeatureSnapshot, config: ReferenceStrategyConfig) -> bool:
    """
    Check whether bearish trend structure is acceptable.
    """
    if fs.renko_trend != "bearish":
        return False

    if config.allow_weak_trend_entries:
        return fs.renko_strength in {"strong", "moderate", "weak"}

    return fs.renko_strength in {"strong", "moderate"}


def bullish_ma_bias_ready(fs: FeatureSnapshot) -> bool:
    """
    Confirm bullish moving-average alignment.
    """
    return fs.ma_bias == "bullish" and fs.ma_fast > fs.ma_slow


def bearish_ma_bias_ready(fs: FeatureSnapshot) -> bool:
    """
    Confirm bearish moving-average alignment.
    """
    return fs.ma_bias == "bearish" and fs.ma_fast < fs.ma_slow


def bullish_stochastic_ready(fs: FeatureSnapshot, config: ReferenceStrategyConfig) -> bool:
    """
    Confirm bullish stochastic state for long entries.
    """
    if fs.stochastic_state != "bullish_recovery":
        return False

    if fs.stochastic_k < config.long_stochastic_min:
        return False

    if config.require_kd_alignment and fs.stochastic_k < fs.stochastic_d:
        return False

    return True


def bearish_stochastic_ready(fs: FeatureSnapshot, config: ReferenceStrategyConfig) -> bool:
    """
    Confirm bearish stochastic state for short entries.
    """
    if fs.stochastic_state != "bearish_rollover":
        return False

    if fs.stochastic_k > config.short_stochastic_max:
        return False

    if config.require_kd_alignment and fs.stochastic_k > fs.stochastic_d:
        return False

    return True


def bullish_momentum_ready(fs: FeatureSnapshot, config: ReferenceStrategyConfig) -> bool:
    """
    Simple momentum check for long entries.
    """
    return fs.momentum_score >= config.long_momentum_min


def bearish_momentum_ready(fs: FeatureSnapshot, config: ReferenceStrategyConfig) -> bool:
    """
    Simple momentum check for short entries.
    """
    return fs.momentum_score <= config.short_momentum_max


def build_long_filters(ctx: StrategyContext, config: ReferenceStrategyConfig) -> FilterResult:
    """
    Build long-side filter state.
    """
    passed: List[str] = []
    failed: List[str] = []

    if config.allow_long:
        passed.append("Long direction enabled by config")
    else:
        failed.append("Long direction disabled by config")

    if acceptable_volatility(fs := ctx.feature_snapshot, require_normal_volatility=config.require_normal_volatility):
        passed.append("Volatility state acceptable")
    else:
        failed.append("Volatility filter blocked long evaluation")

    if ctx.current_position is None:
        passed.append("No open position blocks new long evaluation")
    else:
        failed.append("Existing position blocks fresh long entry evaluation")

    return FilterResult(
        direction="long",
        passed=passed,
        failed=failed,
        allow_evaluation=len(failed) == 0,
    )


def build_short_filters(ctx: StrategyContext, config: ReferenceStrategyConfig) -> FilterResult:
    """
    Build short-side filter state.
    """
    passed: List[str] = []
    failed: List[str] = []

    if config.allow_short:
        passed.append("Short direction enabled by config")
    else:
        failed.append("Short direction disabled by config")

    if acceptable_volatility(fs := ctx.feature_snapshot, require_normal_volatility=config.require_normal_volatility):
        passed.append("Volatility state acceptable")
    else:
        failed.append("Volatility filter blocked short evaluation")

    if ctx.current_position is None:
        passed.append("No open position blocks new short evaluation")
    else:
        failed.append("Existing position blocks fresh short entry evaluation")

    return FilterResult(
        direction="short",
        passed=passed,
        failed=failed,
        allow_evaluation=len(failed) == 0,
    )


def make_entry_signal(
    ctx: StrategyContext,
    config: ReferenceStrategyConfig,
    entry_decision: EntryDecision,
) -> SignalDecision:
    """
    Standardise entry signal assembly.
    """
    signal_state = "long_signal" if entry_decision.side == "long" else "short_signal"

    return SignalDecision(
        timestamp=ctx.feature_snapshot.timestamp,
        symbol=ctx.feature_snapshot.symbol,
        strategy_name=config.strategy_name,
        signal_state=signal_state,
        side=entry_decision.side,
        entry_decision=asdict(entry_decision),
        exit_decision={},
        notes="Reference strategy emitted a structured entry signal.",
        feature_snapshot=asdict(ctx.feature_snapshot),
        context_tags=ctx.context_tags,
    )


def make_exit_signal(
    ctx: StrategyContext,
    config: ReferenceStrategyConfig,
    exit_decision: ExitDecision,
) -> SignalDecision:
    """
    Standardise exit signal assembly.
    """
    return SignalDecision(
        timestamp=ctx.feature_snapshot.timestamp,
        symbol=ctx.feature_snapshot.symbol,
        strategy_name=config.strategy_name,
        signal_state=exit_decision.exit_side,
        side="flat",
        entry_decision={},
        exit_decision=asdict(exit_decision),
        notes="Reference strategy emitted a structured exit signal.",
        feature_snapshot=asdict(ctx.feature_snapshot),
        context_tags=ctx.context_tags,
    )


def make_hold_signal(
    ctx: StrategyContext,
    config: ReferenceStrategyConfig,
    notes: str,
    entry_decision: EntryDecision,
    exit_decision: ExitDecision,
) -> SignalDecision:
    """
    Standardise hold signal assembly.
    """
    return SignalDecision(
        timestamp=ctx.feature_snapshot.timestamp,
        symbol=ctx.feature_snapshot.symbol,
        strategy_name=config.strategy_name,
        signal_state="hold",
        side="flat",
        entry_decision=asdict(entry_decision),
        exit_decision=asdict(exit_decision),
        notes=notes,
        feature_snapshot=asdict(ctx.feature_snapshot),
        context_tags=ctx.context_tags,
    )


# ============================================================
# SECTION 5 — REFERENCE STRATEGY CLASS
# ============================================================
# This is the actual course reference strategy.
#
# It is intentionally dominant and clear:
# - trend direction in Renko space
# - moving average bias
# - stochastic confirmation
# - explicit entry rules
# - explicit exit / invalidation rules
#
# It is not trying to be exotic.
# It is trying to be strong, explainable, and testable.


class ReferenceRenkoStrategy:
    """
    The course reference strategy.
    """

    def __init__(self, config: ReferenceStrategyConfig) -> None:
        self.config = config

    # --------------------------------------------------------
    # LONG ENTRY EVALUATION
    # --------------------------------------------------------
    def evaluate_long_entry(
        self,
        ctx: StrategyContext,
        long_filters: FilterResult,
    ) -> EntryDecision:
        """
        Evaluate long-side entry logic.
        """
        fs = ctx.feature_snapshot

        if not long_filters.allow_evaluation:
            return EntryDecision(
                is_entry=False,
                side="flat",
                setup_name="reference_long_blocked",
                trigger_reason="Long evaluation blocked by filters",
                filters_passed=long_filters.passed,
                filters_failed=long_filters.failed,
            )

        trend_ok = bullish_trend_ready(fs, self.config)
        ma_ok = bullish_ma_bias_ready(fs)
        stoch_ok = bullish_stochastic_ready(fs, self.config)
        momentum_ok = bullish_momentum_ready(fs, self.config)

        reasons_passed: List[str] = list(long_filters.passed)
        reasons_failed: List[str] = list(long_filters.failed)

        if trend_ok:
            reasons_passed.append("Renko trend supports long direction")
        else:
            reasons_failed.append("Renko trend does not support long direction")

        if ma_ok:
            reasons_passed.append("Moving average bias supports long direction")
        else:
            reasons_failed.append("Moving average bias does not support long direction")

        if stoch_ok:
            reasons_passed.append("Stochastic confirms bullish timing")
        else:
            reasons_failed.append("Stochastic does not confirm bullish timing")

        if momentum_ok:
            reasons_passed.append("Momentum threshold passed for long")
        else:
            reasons_failed.append("Momentum threshold failed for long")

        long_ready = trend_ok and ma_ok and stoch_ok and momentum_ok

        return EntryDecision(
            is_entry=long_ready,
            side="long" if long_ready else "flat",
            setup_name="reference_trend_alignment_long",
            trigger_reason=(
                "Bullish Renko trend, bullish MA bias, and bullish stochastic confirmation aligned"
                if long_ready
                else "Reference long setup not fully aligned"
            ),
            filters_passed=reasons_passed,
            filters_failed=reasons_failed,
        )

    # --------------------------------------------------------
    # SHORT ENTRY EVALUATION
    # --------------------------------------------------------
    def evaluate_short_entry(
        self,
        ctx: StrategyContext,
        short_filters: FilterResult,
    ) -> EntryDecision:
        """
        Evaluate short-side entry logic.
        """
        fs = ctx.feature_snapshot

        if not short_filters.allow_evaluation:
            return EntryDecision(
                is_entry=False,
                side="flat",
                setup_name="reference_short_blocked",
                trigger_reason="Short evaluation blocked by filters",
                filters_passed=short_filters.passed,
                filters_failed=short_filters.failed,
            )

        trend_ok = bearish_trend_ready(fs, self.config)
        ma_ok = bearish_ma_bias_ready(fs)
        stoch_ok = bearish_stochastic_ready(fs, self.config)
        momentum_ok = bearish_momentum_ready(fs, self.config)

        reasons_passed: List[str] = list(short_filters.passed)
        reasons_failed: List[str] = list(short_filters.failed)

        if trend_ok:
            reasons_passed.append("Renko trend supports short direction")
        else:
            reasons_failed.append("Renko trend does not support short direction")

        if ma_ok:
            reasons_passed.append("Moving average bias supports short direction")
        else:
            reasons_failed.append("Moving average bias does not support short direction")

        if stoch_ok:
            reasons_passed.append("Stochastic confirms bearish timing")
        else:
            reasons_failed.append("Stochastic does not confirm bearish timing")

        if momentum_ok:
            reasons_passed.append("Momentum threshold passed for short")
        else:
            reasons_failed.append("Momentum threshold failed for short")

        short_ready = trend_ok and ma_ok and stoch_ok and momentum_ok

        return EntryDecision(
            is_entry=short_ready,
            side="short" if short_ready else "flat",
            setup_name="reference_trend_alignment_short",
            trigger_reason=(
                "Bearish Renko trend, bearish MA bias, and bearish stochastic confirmation aligned"
                if short_ready
                else "Reference short setup not fully aligned"
            ),
            filters_passed=reasons_passed,
            filters_failed=reasons_failed,
        )

    # --------------------------------------------------------
    # INVALIDATION RULES
    # --------------------------------------------------------
    def evaluate_long_invalidation(self, fs: FeatureSnapshot) -> Optional[str]:
        """
        Define what breaks the long thesis.
        """
        if fs.renko_trend == "bearish":
            return "Long thesis invalidated: Renko trend reversed bearish"

        if fs.ma_bias == "bearish" and fs.ma_fast < fs.ma_slow:
            return "Long thesis invalidated: moving average bias flipped bearish"

        if fs.stochastic_state == "bearish_rollover" and fs.stochastic_k < fs.stochastic_d:
            return "Long thesis invalidated: stochastic rolled over against the long"

        return None

    def evaluate_short_invalidation(self, fs: FeatureSnapshot) -> Optional[str]:
        """
        Define what breaks the short thesis.
        """
        if fs.renko_trend == "bullish":
            return "Short thesis invalidated: Renko trend reversed bullish"

        if fs.ma_bias == "bullish" and fs.ma_fast > fs.ma_slow:
            return "Short thesis invalidated: moving average bias flipped bullish"

        if fs.stochastic_state == "bullish_recovery" and fs.stochastic_k > fs.stochastic_d:
            return "Short thesis invalidated: stochastic recovered against the short"

        return None

    # --------------------------------------------------------
    # EXIT EVALUATION
    # --------------------------------------------------------
    def evaluate_exit(self, ctx: StrategyContext) -> ExitDecision:
        """
        Evaluate exit logic for an open position.

        In Lesson 3 we keep this intentionally simple:
        if the thesis is invalidated, the strategy emits an exit signal.
        """
        fs = ctx.feature_snapshot

        if ctx.current_position == "long":
            invalidation_reason = self.evaluate_long_invalidation(fs)
            if invalidation_reason:
                return ExitDecision(
                    is_exit=True,
                    exit_side="exit_long",
                    exit_reason="Reference long position should be exited",
                    invalidation_reason=invalidation_reason,
                )

        if ctx.current_position == "short":
            invalidation_reason = self.evaluate_short_invalidation(fs)
            if invalidation_reason:
                return ExitDecision(
                    is_exit=True,
                    exit_side="exit_short",
                    exit_reason="Reference short position should be exited",
                    invalidation_reason=invalidation_reason,
                )

        return ExitDecision(
            is_exit=False,
            exit_side="none",
            exit_reason="No exit condition met",
            invalidation_reason=None,
        )

    # --------------------------------------------------------
    # MAIN STRATEGY EVALUATION
    # --------------------------------------------------------
    def evaluate(self, ctx: StrategyContext) -> SignalDecision:
        """
        Standard evaluation flow for the reference strategy.

        Flow:
        1. Build long and short filters
        2. If a position exists, evaluate exit / invalidation first
        3. If flat, evaluate long entry
        4. If no long entry, evaluate short entry
        5. If neither side completes, return HOLD
        """
        long_filters = build_long_filters(ctx, self.config)
        short_filters = build_short_filters(ctx, self.config)

        # Existing position? Check whether the thesis has broken.
        if ctx.current_position in {"long", "short"}:
            exit_decision = self.evaluate_exit(ctx)
            if exit_decision.is_exit:
                return make_exit_signal(ctx, self.config, exit_decision)

        # No open position? Evaluate fresh entries.
        if ctx.current_position is None:
            long_entry = self.evaluate_long_entry(ctx, long_filters)
            if long_entry.is_entry:
                return make_entry_signal(ctx, self.config, long_entry)

            short_entry = self.evaluate_short_entry(ctx, short_filters)
            if short_entry.is_entry:
                return make_entry_signal(ctx, self.config, short_entry)

            # No entry completed: return HOLD with whichever side was closest.
            long_score = len(long_entry.filters_passed) - len(long_entry.filters_failed)
            short_score = len(short_entry.filters_passed) - len(short_entry.filters_failed)

            best_entry = long_entry if long_score >= short_score else short_entry

            return make_hold_signal(
                ctx=ctx,
                config=self.config,
                notes="Reference strategy returned HOLD because no complete long or short setup aligned.",
                entry_decision=best_entry,
                exit_decision=ExitDecision(
                    is_exit=False,
                    exit_side="none",
                    exit_reason="No exit evaluation required while flat",
                    invalidation_reason=None,
                ),
            )

        # Position exists but invalidation has not triggered.
        return make_hold_signal(
            ctx=ctx,
            config=self.config,
            notes="Reference strategy kept existing position because no invalidation condition triggered.",
            entry_decision=EntryDecision(
                is_entry=False,
                side="flat",
                setup_name="existing_position_hold",
                trigger_reason="Strategy is already in a position and no new entry is evaluated",
                filters_passed=[],
                filters_failed=[],
            ),
            exit_decision=ExitDecision(
                is_exit=False,
                exit_side="none",
                exit_reason="Open position remains valid",
                invalidation_reason=None,
            ),
        )


# ============================================================
# SECTION 6 — DEMO STRATEGY CONTEXTS
# ============================================================
# These contexts create visible examples for the lesson:
# - a clean long signal
# - a clean short signal
# - an exit long case
# - an exit short case
# - a mixed hold case
#
# This lets students see how the reference strategy behaves
# across the main decision states.


def build_demo_contexts() -> List[StrategyContext]:
    return [
        StrategyContext(
            feature_snapshot=FeatureSnapshot(
                timestamp="2026-03-19 10:00:00",
                symbol="GC",
                renko_trend="bullish",
                renko_strength="strong",
                ma_fast=3055.0,
                ma_slow=3048.0,
                ma_bias="bullish",
                stochastic_k=72.0,
                stochastic_d=63.0,
                stochastic_state="bullish_recovery",
                volatility_state="normal",
                momentum_score=0.78,
                feature_snapshot_id="ref_long_001",
            ),
            current_position=None,
            context_tags={"session": "US", "case": "Clean long setup"},
        ),
        StrategyContext(
            feature_snapshot=FeatureSnapshot(
                timestamp="2026-03-19 10:05:00",
                symbol="GC",
                renko_trend="bearish",
                renko_strength="strong",
                ma_fast=3038.0,
                ma_slow=3046.0,
                ma_bias="bearish",
                stochastic_k=28.0,
                stochastic_d=37.0,
                stochastic_state="bearish_rollover",
                volatility_state="normal",
                momentum_score=-0.71,
                feature_snapshot_id="ref_short_001",
            ),
            current_position=None,
            context_tags={"session": "US", "case": "Clean short setup"},
        ),
        StrategyContext(
            feature_snapshot=FeatureSnapshot(
                timestamp="2026-03-19 10:10:00",
                symbol="GC",
                renko_trend="bearish",
                renko_strength="moderate",
                ma_fast=3044.0,
                ma_slow=3047.0,
                ma_bias="bearish",
                stochastic_k=34.0,
                stochastic_d=41.0,
                stochastic_state="bearish_rollover",
                volatility_state="normal",
                momentum_score=-0.25,
                feature_snapshot_id="exit_long_001",
            ),
            current_position="long",
            context_tags={"session": "US", "case": "Long thesis broken"},
        ),
        StrategyContext(
            feature_snapshot=FeatureSnapshot(
                timestamp="2026-03-19 10:15:00",
                symbol="GC",
                renko_trend="bullish",
                renko_strength="moderate",
                ma_fast=3051.0,
                ma_slow=3046.0,
                ma_bias="bullish",
                stochastic_k=66.0,
                stochastic_d=58.0,
                stochastic_state="bullish_recovery",
                volatility_state="normal",
                momentum_score=0.22,
                feature_snapshot_id="exit_short_001",
            ),
            current_position="short",
            context_tags={"session": "US", "case": "Short thesis broken"},
        ),
        StrategyContext(
            feature_snapshot=FeatureSnapshot(
                timestamp="2026-03-19 10:20:00",
                symbol="GC",
                renko_trend="bullish",
                renko_strength="weak",
                ma_fast=3050.0,
                ma_slow=3049.5,
                ma_bias="bullish",
                stochastic_k=49.0,
                stochastic_d=51.0,
                stochastic_state="neutral",
                volatility_state="high",
                momentum_score=0.12,
                feature_snapshot_id="hold_001",
            ),
            current_position=None,
            context_tags={"session": "US", "case": "Mixed / blocked hold case"},
        ),
    ]


# ============================================================
# SECTION 7 — OUTPUT HELPERS
# ============================================================
# These functions keep the lesson output readable so students can
# inspect the strategy behaviour clearly in the terminal.


def print_heading(title: str) -> None:
    print("\n" + "=" * 88)
    print(title)
    print("=" * 88)


def print_context(ctx: StrategyContext) -> None:
    print_heading(f"STRATEGY CONTEXT — {ctx.feature_snapshot.feature_snapshot_id}")
    pprint(asdict(ctx))


def print_signal(signal: SignalDecision) -> None:
    print_heading(
        f"REFERENCE STRATEGY SIGNAL — {signal.signal_state.upper()}"
    )
    pprint(asdict(signal))


# ============================================================
# SECTION 8 — MAIN DEMO EXECUTION
# ============================================================
# This is the visible lesson run.
#
# Students should watch this sequence:
# - strategy context
# - reference strategy evaluation
# - final structured signal
#
# That sequence makes the strategy logic easy to follow.


def main() -> None:
    print_heading("MODULE 4 LESSON 3 — REFERENCE STRATEGY DEMO")
    print("This lesson demonstrates:")
    print("- one dominant reference strategy")
    print("- Renko trend direction as structural direction")
    print("- moving average bias as directional alignment")
    print("- stochastic as timing confirmation")
    print("- explicit entry rules")
    print("- explicit exit and invalidation logic")
    print("- structured, auditable signal output")

    config = ReferenceStrategyConfig()
    strategy = ReferenceRenkoStrategy(config)

    print_heading("REFERENCE STRATEGY CONFIG")
    pprint(asdict(config))

    demo_contexts = build_demo_contexts()

    for ctx in demo_contexts:
        print_context(ctx)
        signal = strategy.evaluate(ctx)
        print_signal(signal)

    print_heading("LESSON SUMMARY")
    print("What this lesson proved:")
    print("- The reference strategy now has a declared decision policy")
    print("- Long and short entries require full alignment, not random fragments")
    print("- Exit signals are driven by thesis invalidation")
    print("- HOLD is a valid structured outcome when the case is incomplete")
    print("- The strategy emits auditable signal objects ready for later testing")


if __name__ == "__main__":
    main()