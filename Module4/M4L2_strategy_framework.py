"""
M4L2_strategy_framework.py

Module 4, Lesson 2
Build the Reusable Strategy Framework

Purpose of this lesson file:
- Define a standard strategy input contract
- Define entry, exit, and signal objects
- Show filter structure as a separate concept
- Show config-driven design
- Show a base strategy framework that can host more than one strategy later
- Demonstrate the framework with two small example strategies

This file is about architecture, not edge.
Lesson 3 will plug the proper reference strategy into this framework.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any
from abc import ABC, abstractmethod
from pprint import pprint


# ============================================================
# SECTION 1 — FEATURE INPUT STRUCTURES
# ============================================================
# These dataclasses represent the structured market context that
# arrives from earlier modules.
#
# In a real build, these objects are fed by:
# - the data layer
# - the Renko engine
# - the feature layer
#
# The strategy framework should consume structured inputs like this,
# rather than random loose dictionaries with unclear meaning.


@dataclass
class FeatureSnapshot:
    """
    The core analytical snapshot produced by earlier layers.
    This contains descriptive market state, not trade actions.
    """
    timestamp: str
    symbol: str
    renko_trend: str
    ma_bias: str
    stochastic_state: str
    volatility_state: str
    momentum_score: float
    feature_snapshot_id: str


@dataclass
class StrategyContext:
    """
    The standard input contract for strategy evaluation.

    This wraps the feature snapshot and allows later expansion
    without rewriting every strategy function signature.
    """
    feature_snapshot: FeatureSnapshot
    current_position: Optional[str] = None   # e.g. None, 'long', 'short'
    context_tags: Dict[str, Any] = field(default_factory=dict)


# ============================================================
# SECTION 2 — FILTER, ENTRY, EXIT, AND SIGNAL OBJECTS
# ============================================================
# This section defines the structured output language of the
# strategy layer.
#
# The framework does NOT return loose booleans alone.
# It returns inspectable objects that later layers can read,
# log, audit, and act upon if approved.


@dataclass
class FilterResult:
    """
    Stores the result of pre-entry / pre-exit gating checks.
    """
    direction: str
    passed: List[str]
    failed: List[str]
    allow_evaluation: bool


@dataclass
class EntryDecision:
    """
    Structured entry output.
    """
    is_entry: bool
    side: str                     # 'long', 'short', or 'flat'
    setup_name: str
    trigger_reason: str
    filters_passed: List[str]
    filters_failed: List[str]


@dataclass
class ExitDecision:
    """
    Structured exit output.
    """
    is_exit: bool
    exit_side: str                # 'exit_long', 'exit_short', or 'none'
    exit_reason: str
    invalidation_reason: Optional[str] = None


@dataclass
class SignalDecision:
    """
    The final signal object emitted by the framework.

    This is the declared output of the strategy layer.
    """
    timestamp: str
    symbol: str
    strategy_name: str
    signal_state: str             # e.g. long_signal, short_signal, hold, exit_long
    side: str                     # long, short, flat
    entry_decision: Dict[str, Any]
    exit_decision: Dict[str, Any]
    notes: str
    feature_snapshot: Dict[str, Any]
    context_tags: Dict[str, Any]


# ============================================================
# SECTION 3 — STRATEGY CONFIG STRUCTURES
# ============================================================
# This section keeps settings deliberate and visible.
# The framework should be config-driven rather than hiding
# thresholds and switches inside random logic blocks.
#
# Notice that we define typed config structures rather than
# one huge free-for-all dictionary.


@dataclass
class StrategyConfig:
    """
    Core configuration used by the framework and strategies.

    We keep this focused and readable for the lesson.
    """
    strategy_name: str
    allow_long: bool = True
    allow_short: bool = True
    require_normal_volatility: bool = True
    long_momentum_threshold: float = 0.60
    short_momentum_threshold: float = -0.60
    debug_mode: bool = True


# ============================================================
# SECTION 4 — FRAMEWORK HELPER FUNCTIONS
# ============================================================
# These are shared helper functions used across strategies.
# The key design idea is that the framework offers reusable
# evaluation support, while individual strategy classes define
# their specific decision rules.


def is_acceptable_volatility(volatility_state: str, require_normal_volatility: bool) -> bool:
    """
    Basic volatility filter used by demo strategies.
    """
    if not require_normal_volatility:
        return True
    return volatility_state == "normal"


def build_long_filter_result(ctx: StrategyContext, config: StrategyConfig) -> FilterResult:
    """
    Build the long-side filter result object.
    """
    passed: List[str] = []
    failed: List[str] = []

    if config.allow_long:
        passed.append("Long direction enabled by config")
    else:
        failed.append("Long direction disabled by config")

    if is_acceptable_volatility(
        ctx.feature_snapshot.volatility_state,
        config.require_normal_volatility,
    ):
        passed.append("Volatility filter passed")
    else:
        failed.append("Volatility filter failed")

    return FilterResult(
        direction="long",
        passed=passed,
        failed=failed,
        allow_evaluation=len(failed) == 0,
    )


def build_short_filter_result(ctx: StrategyContext, config: StrategyConfig) -> FilterResult:
    """
    Build the short-side filter result object.
    """
    passed: List[str] = []
    failed: List[str] = []

    if config.allow_short:
        passed.append("Short direction enabled by config")
    else:
        failed.append("Short direction disabled by config")

    if is_acceptable_volatility(
        ctx.feature_snapshot.volatility_state,
        config.require_normal_volatility,
    ):
        passed.append("Volatility filter passed")
    else:
        failed.append("Volatility filter failed")

    return FilterResult(
        direction="short",
        passed=passed,
        failed=failed,
        allow_evaluation=len(failed) == 0,
    )


def make_hold_signal(
    ctx: StrategyContext,
    config: StrategyConfig,
    notes: str,
    entry_decision: Optional[EntryDecision] = None,
    exit_decision: Optional[ExitDecision] = None,
) -> SignalDecision:
    """
    Helper to create a standard HOLD signal.
    """
    return SignalDecision(
        timestamp=ctx.feature_snapshot.timestamp,
        symbol=ctx.feature_snapshot.symbol,
        strategy_name=config.strategy_name,
        signal_state="hold",
        side="flat",
        entry_decision=asdict(entry_decision) if entry_decision else {},
        exit_decision=asdict(exit_decision) if exit_decision else {},
        notes=notes,
        feature_snapshot=asdict(ctx.feature_snapshot),
        context_tags=ctx.context_tags,
    )


def make_entry_signal(
    ctx: StrategyContext,
    config: StrategyConfig,
    entry_decision: EntryDecision,
) -> SignalDecision:
    """
    Helper to create a standard entry signal object.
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
        notes="Framework assembled entry signal from structured entry decision.",
        feature_snapshot=asdict(ctx.feature_snapshot),
        context_tags=ctx.context_tags,
    )


def make_exit_signal(
    ctx: StrategyContext,
    config: StrategyConfig,
    exit_decision: ExitDecision,
) -> SignalDecision:
    """
    Helper to create a standard exit signal object.
    """
    side = "flat"

    return SignalDecision(
        timestamp=ctx.feature_snapshot.timestamp,
        symbol=ctx.feature_snapshot.symbol,
        strategy_name=config.strategy_name,
        signal_state=exit_decision.exit_side,
        side=side,
        entry_decision={},
        exit_decision=asdict(exit_decision),
        notes="Framework assembled exit signal from structured exit decision.",
        feature_snapshot=asdict(ctx.feature_snapshot),
        context_tags=ctx.context_tags,
    )


# ============================================================
# SECTION 5 — BASE STRATEGY FRAMEWORK
# ============================================================
# This abstract base class defines the common evaluation shape
# that all strategies should follow.
#
# The framework controls:
# - the input contract
# - the evaluation flow
# - the output contract
#
# Each strategy implementation then supplies its own logic for:
# - long entry evaluation
# - short entry evaluation
# - exit evaluation
#
# This is what stops the system collapsing into spaghetti later.


class BaseStrategy(ABC):
    """
    Abstract base class for all strategies that plug into the framework.
    """

    def __init__(self, config: StrategyConfig) -> None:
        self.config = config

    @abstractmethod
    def evaluate_long_entry(
        self,
        ctx: StrategyContext,
        long_filters: FilterResult,
    ) -> EntryDecision:
        """
        Strategy-specific long entry logic.
        """
        raise NotImplementedError

    @abstractmethod
    def evaluate_short_entry(
        self,
        ctx: StrategyContext,
        short_filters: FilterResult,
    ) -> EntryDecision:
        """
        Strategy-specific short entry logic.
        """
        raise NotImplementedError

    @abstractmethod
    def evaluate_exit(
        self,
        ctx: StrategyContext,
    ) -> ExitDecision:
        """
        Strategy-specific exit logic.
        """
        raise NotImplementedError

    def evaluate(self, ctx: StrategyContext) -> SignalDecision:
        """
        Standard framework decision flow.

        This is the shared engine all strategies use:
        1. Build long / short filter results
        2. Evaluate exit first if a position exists
        3. Evaluate long entry
        4. Evaluate short entry
        5. Assemble the final signal object
        """
        long_filters = build_long_filter_result(ctx, self.config)
        short_filters = build_short_filter_result(ctx, self.config)

        # If a position already exists, allow the strategy to suggest an exit.
        if ctx.current_position in {"long", "short"}:
            exit_decision = self.evaluate_exit(ctx)
            if exit_decision.is_exit:
                return make_exit_signal(ctx, self.config, exit_decision)

        # Evaluate new long entry
        long_entry = self.evaluate_long_entry(ctx, long_filters)
        if long_entry.is_entry:
            return make_entry_signal(ctx, self.config, long_entry)

        # Evaluate new short entry
        short_entry = self.evaluate_short_entry(ctx, short_filters)
        if short_entry.is_entry:
            return make_entry_signal(ctx, self.config, short_entry)

        # If nothing triggered, return hold with the "closest" context summary.
        long_strength = len(long_filters.passed) - len(long_filters.failed)
        short_strength = len(short_filters.passed) - len(short_filters.failed)

        best_side = "long" if long_strength >= short_strength else "short"
        best_filters = long_filters if best_side == "long" else short_filters

        hold_entry = EntryDecision(
            is_entry=False,
            side="flat",
            setup_name="no_complete_setup",
            trigger_reason=f"No valid {best_side} setup completed",
            filters_passed=best_filters.passed,
            filters_failed=best_filters.failed,
        )

        hold_exit = ExitDecision(
            is_exit=False,
            exit_side="none",
            exit_reason="No exit required",
            invalidation_reason=None,
        )

        return make_hold_signal(
            ctx=ctx,
            config=self.config,
            notes="Framework returned HOLD because no entry or exit condition completed.",
            entry_decision=hold_entry,
            exit_decision=hold_exit,
        )


# ============================================================
# SECTION 6 — DEMO STRATEGY IMPLEMENTATIONS
# ============================================================
# We deliberately include TWO small strategies here.
#
# Why?
# Because this lesson is about proving the framework can host
# more than one strategy later without the architecture breaking.
#
# These are demo strategies, not the final reference strategy
# for Lesson 3.


class BiasAlignmentStrategy(BaseStrategy):
    """
    Demo Strategy A:
    Enter when Renko trend, MA bias, and momentum all align.
    Exit when the current position is contradicted by the opposite
    Renko trend.
    """

    def evaluate_long_entry(
        self,
        ctx: StrategyContext,
        long_filters: FilterResult,
    ) -> EntryDecision:
        fs = ctx.feature_snapshot

        if not long_filters.allow_evaluation:
            return EntryDecision(
                is_entry=False,
                side="flat",
                setup_name="bias_alignment_long_blocked",
                trigger_reason="Long evaluation blocked by filters",
                filters_passed=long_filters.passed,
                filters_failed=long_filters.failed,
            )

        long_ready = (
            fs.renko_trend == "bullish"
            and fs.ma_bias == "bullish"
            and fs.momentum_score >= self.config.long_momentum_threshold
        )

        return EntryDecision(
            is_entry=long_ready,
            side="long" if long_ready else "flat",
            setup_name="bias_alignment_long",
            trigger_reason=(
                "Trend, MA bias, and momentum aligned for long entry"
                if long_ready
                else "Bias alignment conditions not fully met for long entry"
            ),
            filters_passed=long_filters.passed,
            filters_failed=long_filters.failed,
        )

    def evaluate_short_entry(
        self,
        ctx: StrategyContext,
        short_filters: FilterResult,
    ) -> EntryDecision:
        fs = ctx.feature_snapshot

        if not short_filters.allow_evaluation:
            return EntryDecision(
                is_entry=False,
                side="flat",
                setup_name="bias_alignment_short_blocked",
                trigger_reason="Short evaluation blocked by filters",
                filters_passed=short_filters.passed,
                filters_failed=short_filters.failed,
            )

        short_ready = (
            fs.renko_trend == "bearish"
            and fs.ma_bias == "bearish"
            and fs.momentum_score <= self.config.short_momentum_threshold
        )

        return EntryDecision(
            is_entry=short_ready,
            side="short" if short_ready else "flat",
            setup_name="bias_alignment_short",
            trigger_reason=(
                "Trend, MA bias, and momentum aligned for short entry"
                if short_ready
                else "Bias alignment conditions not fully met for short entry"
            ),
            filters_passed=short_filters.passed,
            filters_failed=short_filters.failed,
        )

    def evaluate_exit(self, ctx: StrategyContext) -> ExitDecision:
        fs = ctx.feature_snapshot

        if ctx.current_position == "long" and fs.renko_trend == "bearish":
            return ExitDecision(
                is_exit=True,
                exit_side="exit_long",
                exit_reason="Renko trend has turned against the long position",
                invalidation_reason="Bullish thesis invalidated by bearish Renko trend",
            )

        if ctx.current_position == "short" and fs.renko_trend == "bullish":
            return ExitDecision(
                is_exit=True,
                exit_side="exit_short",
                exit_reason="Renko trend has turned against the short position",
                invalidation_reason="Bearish thesis invalidated by bullish Renko trend",
            )

        return ExitDecision(
            is_exit=False,
            exit_side="none",
            exit_reason="No exit condition met",
            invalidation_reason=None,
        )


class StochasticRecoveryStrategy(BaseStrategy):
    """
    Demo Strategy B:
    Use stochastic state as the main trigger, while still relying
    on the same framework objects and evaluation flow.
    """

    def evaluate_long_entry(
        self,
        ctx: StrategyContext,
        long_filters: FilterResult,
    ) -> EntryDecision:
        fs = ctx.feature_snapshot

        if not long_filters.allow_evaluation:
            return EntryDecision(
                is_entry=False,
                side="flat",
                setup_name="stoch_recovery_long_blocked",
                trigger_reason="Long evaluation blocked by filters",
                filters_passed=long_filters.passed,
                filters_failed=long_filters.failed,
            )

        long_ready = (
            fs.stochastic_state == "bullish_recovery"
            and fs.renko_trend == "bullish"
        )

        return EntryDecision(
            is_entry=long_ready,
            side="long" if long_ready else "flat",
            setup_name="stoch_recovery_long",
            trigger_reason=(
                "Bullish stochastic recovery aligned with bullish Renko trend"
                if long_ready
                else "Stochastic recovery long setup not fully aligned"
            ),
            filters_passed=long_filters.passed,
            filters_failed=long_filters.failed,
        )

    def evaluate_short_entry(
        self,
        ctx: StrategyContext,
        short_filters: FilterResult,
    ) -> EntryDecision:
        fs = ctx.feature_snapshot

        if not short_filters.allow_evaluation:
            return EntryDecision(
                is_entry=False,
                side="flat",
                setup_name="stoch_recovery_short_blocked",
                trigger_reason="Short evaluation blocked by filters",
                filters_passed=short_filters.passed,
                filters_failed=short_filters.failed,
            )

        short_ready = (
            fs.stochastic_state == "bearish_rollover"
            and fs.renko_trend == "bearish"
        )

        return EntryDecision(
            is_entry=short_ready,
            side="short" if short_ready else "flat",
            setup_name="stoch_recovery_short",
            trigger_reason=(
                "Bearish stochastic rollover aligned with bearish Renko trend"
                if short_ready
                else "Stochastic rollover short setup not fully aligned"
            ),
            filters_passed=short_filters.passed,
            filters_failed=short_filters.failed,
        )

    def evaluate_exit(self, ctx: StrategyContext) -> ExitDecision:
        fs = ctx.feature_snapshot

        if ctx.current_position == "long" and fs.stochastic_state == "bearish_rollover":
            return ExitDecision(
                is_exit=True,
                exit_side="exit_long",
                exit_reason="Stochastic has rolled over against the long position",
                invalidation_reason="Momentum reversal against long position",
            )

        if ctx.current_position == "short" and fs.stochastic_state == "bullish_recovery":
            return ExitDecision(
                is_exit=True,
                exit_side="exit_short",
                exit_reason="Stochastic has recovered against the short position",
                invalidation_reason="Momentum reversal against short position",
            )

        return ExitDecision(
            is_exit=False,
            exit_side="none",
            exit_reason="No exit condition met",
            invalidation_reason=None,
        )


# ============================================================
# SECTION 7 — FRAMEWORK RUNNER
# ============================================================
# This function demonstrates how a standard runner can evaluate
# any strategy that follows the framework contract.
#
# That is the key scalability benefit of the design.


def run_strategy(
    strategy: BaseStrategy,
    ctx: StrategyContext,
) -> SignalDecision:
    """
    Standard runner entry point.
    """
    return strategy.evaluate(ctx)


# ============================================================
# SECTION 8 — DEMO INPUTS
# ============================================================
# We create a few demo contexts to show:
# - a bullish setup
# - a bearish setup
# - an exit case
# - a hold case
#
# This makes the framework output visibly useful on screen.


def build_demo_contexts() -> List[StrategyContext]:
    return [
        StrategyContext(
            feature_snapshot=FeatureSnapshot(
                timestamp="2026-03-18 11:00:00",
                symbol="GC",
                renko_trend="bullish",
                ma_bias="bullish",
                stochastic_state="bullish_recovery",
                volatility_state="normal",
                momentum_score=0.81,
                feature_snapshot_id="ctx_001_long",
            ),
            current_position=None,
            context_tags={"session": "US", "note": "Clean bullish setup"},
        ),
        StrategyContext(
            feature_snapshot=FeatureSnapshot(
                timestamp="2026-03-18 11:05:00",
                symbol="GC",
                renko_trend="bearish",
                ma_bias="bearish",
                stochastic_state="bearish_rollover",
                volatility_state="normal",
                momentum_score=-0.88,
                feature_snapshot_id="ctx_002_short",
            ),
            current_position=None,
            context_tags={"session": "US", "note": "Clean bearish setup"},
        ),
        StrategyContext(
            feature_snapshot=FeatureSnapshot(
                timestamp="2026-03-18 11:10:00",
                symbol="GC",
                renko_trend="bearish",
                ma_bias="bullish",
                stochastic_state="neutral",
                volatility_state="normal",
                momentum_score=0.10,
                feature_snapshot_id="ctx_003_exit_long",
            ),
            current_position="long",
            context_tags={"session": "US", "note": "Long position under pressure"},
        ),
        StrategyContext(
            feature_snapshot=FeatureSnapshot(
                timestamp="2026-03-18 11:15:00",
                symbol="GC",
                renko_trend="bullish",
                ma_bias="bullish",
                stochastic_state="neutral",
                volatility_state="high",
                momentum_score=0.25,
                feature_snapshot_id="ctx_004_hold",
            ),
            current_position=None,
            context_tags={"session": "US", "note": "Mixed / blocked context"},
        ),
    ]


# ============================================================
# SECTION 9 — OUTPUT HELPERS
# ============================================================
# Clear output matters for teaching.
# We print the input context and final signal cleanly so students
# can visually inspect the framework behaviour.


def print_heading(title: str) -> None:
    print("\n" + "=" * 84)
    print(title)
    print("=" * 84)


def print_context(ctx: StrategyContext) -> None:
    print_heading(f"STRATEGY CONTEXT — {ctx.feature_snapshot.feature_snapshot_id}")
    pprint(asdict(ctx))


def print_signal(signal: SignalDecision) -> None:
    print_heading(
        f"SIGNAL — {signal.strategy_name} — {signal.signal_state.upper()}"
    )
    pprint(asdict(signal))


# ============================================================
# SECTION 10 — MAIN DEMO EXECUTION
# ============================================================
# This section proves the framework can host more than one
# strategy implementation while preserving:
# - the same input contract
# - the same output contract
# - the same evaluation flow


def main() -> None:
    print_heading("MODULE 4 LESSON 2 — REUSABLE STRATEGY FRAMEWORK DEMO")
    print("This lesson demonstrates:")
    print("- one standard strategy input contract")
    print("- structured entry, exit, and signal objects")
    print("- config-driven strategy evaluation")
    print("- two strategies using the same framework")

    demo_contexts = build_demo_contexts()

    bias_alignment_config = StrategyConfig(
        strategy_name="bias_alignment_demo",
        allow_long=True,
        allow_short=True,
        require_normal_volatility=True,
        long_momentum_threshold=0.60,
        short_momentum_threshold=-0.60,
        debug_mode=True,
    )

    stochastic_recovery_config = StrategyConfig(
        strategy_name="stoch_recovery_demo",
        allow_long=True,
        allow_short=True,
        require_normal_volatility=True,
        long_momentum_threshold=0.50,   # not heavily used by this strategy
        short_momentum_threshold=-0.50, # not heavily used by this strategy
        debug_mode=True,
    )

    strategies: List[BaseStrategy] = [
        BiasAlignmentStrategy(bias_alignment_config),
        StochasticRecoveryStrategy(stochastic_recovery_config),
    ]

    for ctx in demo_contexts:
        print_context(ctx)

        for strategy in strategies:
            signal = run_strategy(strategy, ctx)
            print_signal(signal)

    print_heading("FRAMEWORK SUMMARY")
    print("What this lesson proved:")
    print("- The strategy layer can use a standard input contract")
    print("- Entry and exit logic can be stored in explicit decision objects")
    print("- A final signal object can be assembled in a consistent format")
    print("- Filters can remain separate from entry triggers")
    print("- Two different strategies can share the same framework cleanly")
    print("- This prepares the system for the full reference strategy in Lesson 3")


if __name__ == "__main__":
    main()