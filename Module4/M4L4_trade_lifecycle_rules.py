"""
M4L4_trade_lifecycle_rules.py

Module 4, Lesson 4
Add Trade Lifecycle Rules

Purpose of this lesson file:
- Extend the reference strategy from "entry logic only" into a full
  trade lifecycle policy
- Add exit signals
- Add trailing logic
- Add invalidation logic
- Add strategy-level stop and target concepts
- Keep strategy separate from later risk and execution layers

This file is deliberately self-contained so students can run one file
and follow the lifecycle logic top to bottom.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any
from pprint import pprint


# ============================================================
# SECTION 1 — INPUT STRUCTURES (FEATURE STATE + POSITION STATE)
# ============================================================
# The lifecycle-aware strategy now needs two kinds of information:
# 1. feature state from the earlier modules
# 2. position state for any trade currently being managed
#
# This is what allows the strategy to behave differently when:
# - flat
# - long
# - short
#
# We are still not touching broker objects here.
# This is strategy state, not execution state.


@dataclass
class FeatureSnapshot:
    """
    Structured analytical state coming in from the feature layer.
    """
    timestamp: str
    symbol: str
    current_price: float
    renko_block_size: float
    atr_value: float
    renko_trend: str                  # bullish / bearish / neutral
    renko_strength: str               # strong / moderate / weak
    ma_fast: float
    ma_slow: float
    ma_bias: str                      # bullish / bearish / neutral
    stochastic_k: float
    stochastic_d: float
    stochastic_state: str             # bullish_recovery / bearish_rollover / neutral
    volatility_state: str             # normal / high / low
    momentum_score: float
    feature_snapshot_id: str


@dataclass
class PositionState:
    """
    Strategy-level position state for lifecycle management.

    This is not a broker position object.
    It is the strategy's view of the current trade structure.
    """
    side: str                         # long / short
    entry_price: float
    current_stop_reference: float
    current_target_reference: float
    highest_price_seen: float
    lowest_price_seen: float
    bars_in_trade: int
    status: str = "open"


@dataclass
class StrategyContext:
    """
    Standard strategy input contract for the lifecycle-aware strategy.
    """
    feature_snapshot: FeatureSnapshot
    current_position: Optional[PositionState] = None
    context_tags: Dict[str, Any] = field(default_factory=dict)


# ============================================================
# SECTION 2 — DECISION OBJECTS
# ============================================================
# These are the structured lifecycle outputs emitted by the strategy.
#
# The strategy should now be able to express:
# - new entry ideas
# - active trade management decisions
# - exit decisions
# - hold states
#
# Each object exists to keep the lifecycle auditable and readable.


@dataclass
class FilterResult:
    """
    Pre-entry filter status for one direction.
    """
    direction: str
    passed: List[str]
    failed: List[str]
    allow_evaluation: bool


@dataclass
class EntryDecision:
    """
    Structured new-entry decision.
    """
    is_entry: bool
    side: str                         # long / short / flat
    setup_name: str
    trigger_reason: str
    filters_passed: List[str]
    filters_failed: List[str]
    suggested_stop_reference: Optional[float]
    suggested_target_reference: Optional[float]


@dataclass
class ManagementDecision:
    """
    Structured in-trade management decision.

    This is used when the strategy is already in a position and wants to:
    - keep holding
    - suggest a tighter stop
    - keep target structure unchanged
    """
    action_state: str                 # hold_position / trail_stop
    position_side: str
    lifecycle_note: str
    suggested_stop_reference: Optional[float]
    suggested_target_reference: Optional[float]
    trailing_reason: Optional[str]


@dataclass
class ExitDecision:
    """
    Structured exit decision.
    """
    is_exit: bool
    exit_side: str                    # exit_long / exit_short / none
    exit_reason: str
    invalidation_reason: Optional[str]


@dataclass
class LifecycleSignal:
    """
    Final lifecycle-aware signal emitted by the strategy layer.
    """
    timestamp: str
    symbol: str
    strategy_name: str
    signal_state: str                 # long_signal / short_signal / manage_long / manage_short / exit_long / exit_short / hold_flat
    side: str                         # long / short / flat
    lifecycle_stage: str              # entry / management / exit / flat
    entry_decision: Dict[str, Any]
    management_decision: Dict[str, Any]
    exit_decision: Dict[str, Any]
    notes: str
    feature_snapshot: Dict[str, Any]
    position_snapshot: Dict[str, Any]
    context_tags: Dict[str, Any]


# ============================================================
# SECTION 3 — LIFECYCLE CONFIG
# ============================================================
# This is the strategy-level config for lifecycle handling.
# It includes:
# - entry requirements
# - stop / target concepts
# - trailing behaviour
# - target-touch behaviour
#
# These settings are structural. They are NOT broker instructions.


@dataclass
class ReferenceLifecycleConfig:
    """
    Config for the reference lifecycle-aware strategy.
    """
    strategy_name: str = "renko_reference_lifecycle_strategy"

    # Entry permissions
    allow_long: bool = True
    allow_short: bool = True
    require_normal_volatility: bool = True
    allow_weak_trend_entries: bool = False

    # Entry thresholds
    long_stochastic_min: float = 55.0
    short_stochastic_max: float = 45.0
    require_kd_alignment: bool = True
    long_momentum_min: float = 0.30
    short_momentum_max: float = -0.30

    # Initial stop / target concepts
    initial_stop_bricks: float = 2.0
    initial_atr_multiple: float = 1.50
    target_rr_multiple: float = 2.00

    # Trailing logic
    trailing_atr_multiple: float = 1.00
    min_trail_improvement: float = 0.10

    # Lifecycle behaviour
    exit_on_target_touch: bool = True


# ============================================================
# SECTION 4 — ENTRY HELPERS
# ============================================================
# These helper functions preserve the reference entry logic from
# Lesson 3, while preparing that logic to attach initial stop
# and target concepts to the signal.
#
# This keeps the file readable and makes the strategy easier to
# explain in sequence.


def acceptable_volatility(volatility_state: str, require_normal_volatility: bool) -> bool:
    """
    For the reference strategy, we prefer normal volatility conditions.
    """
    if not require_normal_volatility:
        return True
    return volatility_state == "normal"


def bullish_trend_ready(fs: FeatureSnapshot, config: ReferenceLifecycleConfig) -> bool:
    """
    Confirm acceptable bullish Renko trend structure.
    """
    if fs.renko_trend != "bullish":
        return False

    if config.allow_weak_trend_entries:
        return fs.renko_strength in {"strong", "moderate", "weak"}

    return fs.renko_strength in {"strong", "moderate"}


def bearish_trend_ready(fs: FeatureSnapshot, config: ReferenceLifecycleConfig) -> bool:
    """
    Confirm acceptable bearish Renko trend structure.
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


def bullish_stochastic_ready(fs: FeatureSnapshot, config: ReferenceLifecycleConfig) -> bool:
    """
    Confirm bullish stochastic state for long entry.
    """
    if fs.stochastic_state != "bullish_recovery":
        return False

    if fs.stochastic_k < config.long_stochastic_min:
        return False

    if config.require_kd_alignment and fs.stochastic_k < fs.stochastic_d:
        return False

    return True


def bearish_stochastic_ready(fs: FeatureSnapshot, config: ReferenceLifecycleConfig) -> bool:
    """
    Confirm bearish stochastic state for short entry.
    """
    if fs.stochastic_state != "bearish_rollover":
        return False

    if fs.stochastic_k > config.short_stochastic_max:
        return False

    if config.require_kd_alignment and fs.stochastic_k > fs.stochastic_d:
        return False

    return True


def bullish_momentum_ready(fs: FeatureSnapshot, config: ReferenceLifecycleConfig) -> bool:
    """
    Long-side momentum threshold.
    """
    return fs.momentum_score >= config.long_momentum_min


def bearish_momentum_ready(fs: FeatureSnapshot, config: ReferenceLifecycleConfig) -> bool:
    """
    Short-side momentum threshold.
    """
    return fs.momentum_score <= config.short_momentum_max


def build_long_filters(ctx: StrategyContext, config: ReferenceLifecycleConfig) -> FilterResult:
    """
    Build long-side filter state.
    """
    passed: List[str] = []
    failed: List[str] = []
    fs = ctx.feature_snapshot

    if config.allow_long:
        passed.append("Long direction enabled by config")
    else:
        failed.append("Long direction disabled by config")

    if acceptable_volatility(fs.volatility_state, config.require_normal_volatility):
        passed.append("Volatility state acceptable")
    else:
        failed.append("Volatility filter blocked long evaluation")

    if ctx.current_position is None:
        passed.append("Flat state allows fresh long evaluation")
    else:
        failed.append("Existing position blocks fresh long entry evaluation")

    return FilterResult(
        direction="long",
        passed=passed,
        failed=failed,
        allow_evaluation=len(failed) == 0,
    )


def build_short_filters(ctx: StrategyContext, config: ReferenceLifecycleConfig) -> FilterResult:
    """
    Build short-side filter state.
    """
    passed: List[str] = []
    failed: List[str] = []
    fs = ctx.feature_snapshot

    if config.allow_short:
        passed.append("Short direction enabled by config")
    else:
        failed.append("Short direction disabled by config")

    if acceptable_volatility(fs.volatility_state, config.require_normal_volatility):
        passed.append("Volatility state acceptable")
    else:
        failed.append("Volatility filter blocked short evaluation")

    if ctx.current_position is None:
        passed.append("Flat state allows fresh short evaluation")
    else:
        failed.append("Existing position blocks fresh short entry evaluation")

    return FilterResult(
        direction="short",
        passed=passed,
        failed=failed,
        allow_evaluation=len(failed) == 0,
    )


# ============================================================
# SECTION 5 — STOP / TARGET CONCEPT HELPERS
# ============================================================
# These helper functions define strategic trade structure.
#
# They do NOT place orders.
# They simply answer:
# - what stop reference concept fits this entry?
# - what target reference concept fits this entry?
# - how should a trailing stop concept improve as the trade moves?
#
# These outputs will later be consumed by research, risk, and
# execution in their own layers.


def reference_stop_distance(fs: FeatureSnapshot, config: ReferenceLifecycleConfig) -> float:
    """
    Build a simple structural stop distance using both:
    - Renko block size
    - ATR context

    This avoids relying on one dimension alone.
    """
    brick_distance = fs.renko_block_size * config.initial_stop_bricks
    atr_distance = fs.atr_value * config.initial_atr_multiple
    return max(brick_distance, atr_distance)


def initial_long_stop_target(
    entry_price: float,
    fs: FeatureSnapshot,
    config: ReferenceLifecycleConfig,
) -> tuple[float, float]:
    """
    Suggest initial long stop and target references.
    """
    stop_distance = reference_stop_distance(fs, config)
    stop_reference = round(entry_price - stop_distance, 2)
    target_reference = round(entry_price + (stop_distance * config.target_rr_multiple), 2)
    return stop_reference, target_reference


def initial_short_stop_target(
    entry_price: float,
    fs: FeatureSnapshot,
    config: ReferenceLifecycleConfig,
) -> tuple[float, float]:
    """
    Suggest initial short stop and target references.
    """
    stop_distance = reference_stop_distance(fs, config)
    stop_reference = round(entry_price + stop_distance, 2)
    target_reference = round(entry_price - (stop_distance * config.target_rr_multiple), 2)
    return stop_reference, target_reference


def next_long_trailing_stop(
    position: PositionState,
    fs: FeatureSnapshot,
    config: ReferenceLifecycleConfig,
) -> float:
    """
    Suggest the next long trailing stop reference.

    We ratchet the stop upward using current price and ATR context,
    but never loosen the stop.
    """
    trail_distance = max(fs.atr_value * config.trailing_atr_multiple, fs.renko_block_size)
    candidate_stop = round(fs.current_price - trail_distance, 2)
    return max(position.current_stop_reference, candidate_stop)


def next_short_trailing_stop(
    position: PositionState,
    fs: FeatureSnapshot,
    config: ReferenceLifecycleConfig,
) -> float:
    """
    Suggest the next short trailing stop reference.

    We ratchet the stop downward for a short trade,
    but never loosen the stop.
    """
    trail_distance = max(fs.atr_value * config.trailing_atr_multiple, fs.renko_block_size)
    candidate_stop = round(fs.current_price + trail_distance, 2)
    return min(position.current_stop_reference, candidate_stop)


def long_stop_breached(position: PositionState, current_price: float) -> bool:
    """
    Strategy-level protective stop concept for a long.
    """
    return current_price <= position.current_stop_reference


def short_stop_breached(position: PositionState, current_price: float) -> bool:
    """
    Strategy-level protective stop concept for a short.
    """
    return current_price >= position.current_stop_reference


def long_target_reached(position: PositionState, current_price: float) -> bool:
    """
    Strategy-level target concept for a long.
    """
    return current_price >= position.current_target_reference


def short_target_reached(position: PositionState, current_price: float) -> bool:
    """
    Strategy-level target concept for a short.
    """
    return current_price <= position.current_target_reference


# ============================================================
# SECTION 6 — INVALIDATION HELPERS
# ============================================================
# Invalidation is the point where the strategy declares that the
# original trade thesis is no longer structurally sound.
#
# This is separate from trailing logic.
# Trailing assumes the thesis still holds.
# Invalidation means the thesis is breaking.


def long_invalidation_reason(fs: FeatureSnapshot) -> Optional[str]:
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


def short_invalidation_reason(fs: FeatureSnapshot) -> Optional[str]:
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


# ============================================================
# SECTION 7 — SIGNAL BUILDERS
# ============================================================
# These functions standardise the output structure of the
# lifecycle-aware strategy.
#
# The strategy should always emit one clean lifecycle signal
# rather than a jumble of partial outputs.


def make_entry_signal(
    ctx: StrategyContext,
    config: ReferenceLifecycleConfig,
    entry_decision: EntryDecision,
) -> LifecycleSignal:
    """
    Build an entry-stage lifecycle signal.
    """
    signal_state = "long_signal" if entry_decision.side == "long" else "short_signal"

    return LifecycleSignal(
        timestamp=ctx.feature_snapshot.timestamp,
        symbol=ctx.feature_snapshot.symbol,
        strategy_name=config.strategy_name,
        signal_state=signal_state,
        side=entry_decision.side,
        lifecycle_stage="entry",
        entry_decision=asdict(entry_decision),
        management_decision={},
        exit_decision={},
        notes="Lifecycle-aware strategy emitted a fresh entry signal with initial stop/target concepts.",
        feature_snapshot=asdict(ctx.feature_snapshot),
        position_snapshot={},
        context_tags=ctx.context_tags,
    )


def make_management_signal(
    ctx: StrategyContext,
    config: ReferenceLifecycleConfig,
    management_decision: ManagementDecision,
) -> LifecycleSignal:
    """
    Build a management-stage lifecycle signal.
    """
    signal_state = "manage_long" if management_decision.position_side == "long" else "manage_short"

    return LifecycleSignal(
        timestamp=ctx.feature_snapshot.timestamp,
        symbol=ctx.feature_snapshot.symbol,
        strategy_name=config.strategy_name,
        signal_state=signal_state,
        side=management_decision.position_side,
        lifecycle_stage="management",
        entry_decision={},
        management_decision=asdict(management_decision),
        exit_decision={},
        notes="Lifecycle-aware strategy emitted an in-trade management decision.",
        feature_snapshot=asdict(ctx.feature_snapshot),
        position_snapshot=asdict(ctx.current_position) if ctx.current_position else {},
        context_tags=ctx.context_tags,
    )


def make_exit_signal(
    ctx: StrategyContext,
    config: ReferenceLifecycleConfig,
    exit_decision: ExitDecision,
) -> LifecycleSignal:
    """
    Build an exit-stage lifecycle signal.
    """
    return LifecycleSignal(
        timestamp=ctx.feature_snapshot.timestamp,
        symbol=ctx.feature_snapshot.symbol,
        strategy_name=config.strategy_name,
        signal_state=exit_decision.exit_side,
        side="flat",
        lifecycle_stage="exit",
        entry_decision={},
        management_decision={},
        exit_decision=asdict(exit_decision),
        notes="Lifecycle-aware strategy emitted an exit decision.",
        feature_snapshot=asdict(ctx.feature_snapshot),
        position_snapshot=asdict(ctx.current_position) if ctx.current_position else {},
        context_tags=ctx.context_tags,
    )


def make_hold_flat_signal(
    ctx: StrategyContext,
    config: ReferenceLifecycleConfig,
    entry_decision: EntryDecision,
) -> LifecycleSignal:
    """
    Build a flat-state hold signal when no entry completes.
    """
    return LifecycleSignal(
        timestamp=ctx.feature_snapshot.timestamp,
        symbol=ctx.feature_snapshot.symbol,
        strategy_name=config.strategy_name,
        signal_state="hold_flat",
        side="flat",
        lifecycle_stage="flat",
        entry_decision=asdict(entry_decision),
        management_decision={},
        exit_decision={},
        notes="Lifecycle-aware strategy remained flat because no complete setup aligned.",
        feature_snapshot=asdict(ctx.feature_snapshot),
        position_snapshot={},
        context_tags=ctx.context_tags,
    )


# ============================================================
# SECTION 8 — LIFECYCLE-AWARE REFERENCE STRATEGY
# ============================================================
# This class extends the Lesson 3 reference strategy into a full
# lifecycle policy.
#
# It now handles:
# - new entries
# - active long management
# - active short management
# - invalidation-driven exits
# - stop / target touch exits
# - trailing stop updates
#
# It still does NOT:
# - size positions
# - place orders
# - talk to a broker
# - override risk


class ReferenceLifecycleStrategy:
    """
    Lifecycle-aware version of the course reference strategy.
    """

    def __init__(self, config: ReferenceLifecycleConfig) -> None:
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
        Evaluate long-side entry logic and attach initial stop/target concepts.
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
                suggested_stop_reference=None,
                suggested_target_reference=None,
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

        if long_ready:
            stop_ref, target_ref = initial_long_stop_target(
                entry_price=fs.current_price,
                fs=fs,
                config=self.config,
            )
        else:
            stop_ref, target_ref = None, None

        return EntryDecision(
            is_entry=long_ready,
            side="long" if long_ready else "flat",
            setup_name="reference_trend_alignment_long",
            trigger_reason=(
                "Bullish Renko trend, bullish MA bias, bullish stochastic confirmation, and momentum aligned"
                if long_ready
                else "Reference long setup not fully aligned"
            ),
            filters_passed=reasons_passed,
            filters_failed=reasons_failed,
            suggested_stop_reference=stop_ref,
            suggested_target_reference=target_ref,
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
        Evaluate short-side entry logic and attach initial stop/target concepts.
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
                suggested_stop_reference=None,
                suggested_target_reference=None,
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

        if short_ready:
            stop_ref, target_ref = initial_short_stop_target(
                entry_price=fs.current_price,
                fs=fs,
                config=self.config,
            )
        else:
            stop_ref, target_ref = None, None

        return EntryDecision(
            is_entry=short_ready,
            side="short" if short_ready else "flat",
            setup_name="reference_trend_alignment_short",
            trigger_reason=(
                "Bearish Renko trend, bearish MA bias, bearish stochastic confirmation, and momentum aligned"
                if short_ready
                else "Reference short setup not fully aligned"
            ),
            filters_passed=reasons_passed,
            filters_failed=reasons_failed,
            suggested_stop_reference=stop_ref,
            suggested_target_reference=target_ref,
        )

    # --------------------------------------------------------
    # FLAT-STATE EVALUATION
    # --------------------------------------------------------
    def evaluate_flat_state(self, ctx: StrategyContext) -> LifecycleSignal:
        """
        Evaluate fresh entries when the strategy is flat.
        """
        long_filters = build_long_filters(ctx, self.config)
        short_filters = build_short_filters(ctx, self.config)

        long_entry = self.evaluate_long_entry(ctx, long_filters)
        if long_entry.is_entry:
            return make_entry_signal(ctx, self.config, long_entry)

        short_entry = self.evaluate_short_entry(ctx, short_filters)
        if short_entry.is_entry:
            return make_entry_signal(ctx, self.config, short_entry)

        # If no entry completed, return the closest candidate.
        long_score = len(long_entry.filters_passed) - len(long_entry.filters_failed)
        short_score = len(short_entry.filters_passed) - len(short_entry.filters_failed)
        best_entry = long_entry if long_score >= short_score else short_entry

        return make_hold_flat_signal(ctx, self.config, best_entry)

    # --------------------------------------------------------
    # LONG-POSITION MANAGEMENT
    # --------------------------------------------------------
    def evaluate_long_position(self, ctx: StrategyContext) -> LifecycleSignal:
        """
        Manage an open long position.
        """
        fs = ctx.feature_snapshot
        position = ctx.current_position
        assert position is not None

        # 1. Thesis invalidation comes first.
        invalidation = long_invalidation_reason(fs)
        if invalidation:
            return make_exit_signal(
                ctx,
                self.config,
                ExitDecision(
                    is_exit=True,
                    exit_side="exit_long",
                    exit_reason="Long position should be exited because the trade thesis has broken",
                    invalidation_reason=invalidation,
                ),
            )

        # 2. Protective stop concept breached.
        if long_stop_breached(position, fs.current_price):
            return make_exit_signal(
                ctx,
                self.config,
                ExitDecision(
                    is_exit=True,
                    exit_side="exit_long",
                    exit_reason="Long position should be exited because the strategy stop reference was breached",
                    invalidation_reason="Protective stop concept breached",
                ),
            )

        # 3. Target concept reached.
        if self.config.exit_on_target_touch and long_target_reached(position, fs.current_price):
            return make_exit_signal(
                ctx,
                self.config,
                ExitDecision(
                    is_exit=True,
                    exit_side="exit_long",
                    exit_reason="Long position should be exited because the strategy target reference was reached",
                    invalidation_reason=None,
                ),
            )

        # 4. Trailing improvement opportunity.
        new_stop = next_long_trailing_stop(position, fs, self.config)
        if new_stop > (position.current_stop_reference + self.config.min_trail_improvement):
            return make_management_signal(
                ctx,
                self.config,
                ManagementDecision(
                    action_state="trail_stop",
                    position_side="long",
                    lifecycle_note="Long thesis remains valid and the protective stop concept can now be tightened",
                    suggested_stop_reference=round(new_stop, 2),
                    suggested_target_reference=position.current_target_reference,
                    trailing_reason="Price has moved favourably enough to ratchet the long stop reference higher",
                ),
            )

        # 5. Otherwise keep holding.
        return make_management_signal(
            ctx,
            self.config,
            ManagementDecision(
                action_state="hold_position",
                position_side="long",
                lifecycle_note="Long thesis remains valid and no lifecycle adjustment is required",
                suggested_stop_reference=position.current_stop_reference,
                suggested_target_reference=position.current_target_reference,
                trailing_reason=None,
            ),
        )

    # --------------------------------------------------------
    # SHORT-POSITION MANAGEMENT
    # --------------------------------------------------------
    def evaluate_short_position(self, ctx: StrategyContext) -> LifecycleSignal:
        """
        Manage an open short position.
        """
        fs = ctx.feature_snapshot
        position = ctx.current_position
        assert position is not None

        # 1. Thesis invalidation comes first.
        invalidation = short_invalidation_reason(fs)
        if invalidation:
            return make_exit_signal(
                ctx,
                self.config,
                ExitDecision(
                    is_exit=True,
                    exit_side="exit_short",
                    exit_reason="Short position should be exited because the trade thesis has broken",
                    invalidation_reason=invalidation,
                ),
            )

        # 2. Protective stop concept breached.
        if short_stop_breached(position, fs.current_price):
            return make_exit_signal(
                ctx,
                self.config,
                ExitDecision(
                    is_exit=True,
                    exit_side="exit_short",
                    exit_reason="Short position should be exited because the strategy stop reference was breached",
                    invalidation_reason="Protective stop concept breached",
                ),
            )

        # 3. Target concept reached.
        if self.config.exit_on_target_touch and short_target_reached(position, fs.current_price):
            return make_exit_signal(
                ctx,
                self.config,
                ExitDecision(
                    is_exit=True,
                    exit_side="exit_short",
                    exit_reason="Short position should be exited because the strategy target reference was reached",
                    invalidation_reason=None,
                ),
            )

        # 4. Trailing improvement opportunity.
        new_stop = next_short_trailing_stop(position, fs, self.config)
        if new_stop < (position.current_stop_reference - self.config.min_trail_improvement):
            return make_management_signal(
                ctx,
                self.config,
                ManagementDecision(
                    action_state="trail_stop",
                    position_side="short",
                    lifecycle_note="Short thesis remains valid and the protective stop concept can now be tightened",
                    suggested_stop_reference=round(new_stop, 2),
                    suggested_target_reference=position.current_target_reference,
                    trailing_reason="Price has moved favourably enough to ratchet the short stop reference lower",
                ),
            )

        # 5. Otherwise keep holding.
        return make_management_signal(
            ctx,
            self.config,
            ManagementDecision(
                action_state="hold_position",
                position_side="short",
                lifecycle_note="Short thesis remains valid and no lifecycle adjustment is required",
                suggested_stop_reference=position.current_stop_reference,
                suggested_target_reference=position.current_target_reference,
                trailing_reason=None,
            ),
        )

    # --------------------------------------------------------
    # MAIN LIFECYCLE EVALUATION
    # --------------------------------------------------------
    def evaluate(self, ctx: StrategyContext) -> LifecycleSignal:
        """
        Dispatch evaluation based on lifecycle state.
        """
        if ctx.current_position is None:
            return self.evaluate_flat_state(ctx)

        if ctx.current_position.side == "long":
            return self.evaluate_long_position(ctx)

        if ctx.current_position.side == "short":
            return self.evaluate_short_position(ctx)

        raise ValueError(f"Unsupported position side: {ctx.current_position.side}")


# ============================================================
# SECTION 9 — DEMO CONTEXTS
# ============================================================
# These demo cases show the full lifecycle range:
# - fresh long entry
# - fresh short entry
# - long trailing update
# - long target exit
# - short invalidation exit
# - short hold state
#
# That lets students see that the strategy is now reasoning beyond
# the entry signal.


def build_demo_contexts() -> List[StrategyContext]:
    return [
        # 1. Fresh long entry
        StrategyContext(
            feature_snapshot=FeatureSnapshot(
                timestamp="2026-03-19 12:00:00",
                symbol="GC",
                current_price=3058.0,
                renko_block_size=3.0,
                atr_value=4.0,
                renko_trend="bullish",
                renko_strength="strong",
                ma_fast=3056.0,
                ma_slow=3049.0,
                ma_bias="bullish",
                stochastic_k=72.0,
                stochastic_d=64.0,
                stochastic_state="bullish_recovery",
                volatility_state="normal",
                momentum_score=0.82,
                feature_snapshot_id="case_entry_long_001",
            ),
            current_position=None,
            context_tags={"case": "Fresh long entry"},
        ),
        # 2. Fresh short entry
        StrategyContext(
            feature_snapshot=FeatureSnapshot(
                timestamp="2026-03-19 12:05:00",
                symbol="GC",
                current_price=3042.0,
                renko_block_size=3.0,
                atr_value=4.0,
                renko_trend="bearish",
                renko_strength="strong",
                ma_fast=3044.0,
                ma_slow=3051.0,
                ma_bias="bearish",
                stochastic_k=29.0,
                stochastic_d=38.0,
                stochastic_state="bearish_rollover",
                volatility_state="normal",
                momentum_score=-0.79,
                feature_snapshot_id="case_entry_short_001",
            ),
            current_position=None,
            context_tags={"case": "Fresh short entry"},
        ),
        # 3. Open long, trailing stop can tighten
        StrategyContext(
            feature_snapshot=FeatureSnapshot(
                timestamp="2026-03-19 12:10:00",
                symbol="GC",
                current_price=3068.0,
                renko_block_size=3.0,
                atr_value=3.5,
                renko_trend="bullish",
                renko_strength="strong",
                ma_fast=3065.0,
                ma_slow=3057.0,
                ma_bias="bullish",
                stochastic_k=76.0,
                stochastic_d=69.0,
                stochastic_state="bullish_recovery",
                volatility_state="normal",
                momentum_score=0.88,
                feature_snapshot_id="case_manage_long_trail_001",
            ),
            current_position=PositionState(
                side="long",
                entry_price=3058.0,
                current_stop_reference=3050.0,
                current_target_reference=3074.0,
                highest_price_seen=3068.0,
                lowest_price_seen=3057.0,
                bars_in_trade=4,
            ),
            context_tags={"case": "Long trailing update"},
        ),
        # 4. Open long, target reached
        StrategyContext(
            feature_snapshot=FeatureSnapshot(
                timestamp="2026-03-19 12:15:00",
                symbol="GC",
                current_price=3076.0,
                renko_block_size=3.0,
                atr_value=3.5,
                renko_trend="bullish",
                renko_strength="strong",
                ma_fast=3070.0,
                ma_slow=3061.0,
                ma_bias="bullish",
                stochastic_k=80.0,
                stochastic_d=74.0,
                stochastic_state="bullish_recovery",
                volatility_state="normal",
                momentum_score=0.91,
                feature_snapshot_id="case_exit_long_target_001",
            ),
            current_position=PositionState(
                side="long",
                entry_price=3058.0,
                current_stop_reference=3059.0,
                current_target_reference=3074.0,
                highest_price_seen=3076.0,
                lowest_price_seen=3057.0,
                bars_in_trade=6,
            ),
            context_tags={"case": "Long target exit"},
        ),
        # 5. Open short, thesis invalidated
        StrategyContext(
            feature_snapshot=FeatureSnapshot(
                timestamp="2026-03-19 12:20:00",
                symbol="GC",
                current_price=3053.0,
                renko_block_size=3.0,
                atr_value=4.2,
                renko_trend="bullish",
                renko_strength="moderate",
                ma_fast=3051.0,
                ma_slow=3048.0,
                ma_bias="bullish",
                stochastic_k=65.0,
                stochastic_d=56.0,
                stochastic_state="bullish_recovery",
                volatility_state="normal",
                momentum_score=0.34,
                feature_snapshot_id="case_exit_short_invalidation_001",
            ),
            current_position=PositionState(
                side="short",
                entry_price=3042.0,
                current_stop_reference=3056.0,
                current_target_reference=3026.0,
                highest_price_seen=3043.0,
                lowest_price_seen=3037.0,
                bars_in_trade=5,
            ),
            context_tags={"case": "Short thesis invalidated"},
        ),
        # 6. Open short, hold state
        StrategyContext(
            feature_snapshot=FeatureSnapshot(
                timestamp="2026-03-19 12:25:00",
                symbol="GC",
                current_price=3037.0,
                renko_block_size=3.0,
                atr_value=4.0,
                renko_trend="bearish",
                renko_strength="moderate",
                ma_fast=3040.0,
                ma_slow=3048.0,
                ma_bias="bearish",
                stochastic_k=32.0,
                stochastic_d=36.0,
                stochastic_state="bearish_rollover",
                volatility_state="normal",
                momentum_score=-0.41,
                feature_snapshot_id="case_manage_short_hold_001",
            ),
            current_position=PositionState(
                side="short",
                entry_price=3042.0,
                current_stop_reference=3042.0,
                current_target_reference=3026.0,
                highest_price_seen=3043.0,
                lowest_price_seen=3035.0,
                bars_in_trade=3,
            ),
            context_tags={"case": "Short hold state"},
        ),
    ]


# ============================================================
# SECTION 10 — OUTPUT HELPERS
# ============================================================
# Clean output matters in a lesson like this because students need
# to see the lifecycle state clearly:
# - context
# - lifecycle signal
# - notes
#
# That makes the trade-state policy easy to inspect.


def print_heading(title: str) -> None:
    print("\n" + "=" * 92)
    print(title)
    print("=" * 92)


def print_context(ctx: StrategyContext) -> None:
    print_heading(f"STRATEGY CONTEXT — {ctx.feature_snapshot.feature_snapshot_id}")
    pprint(asdict(ctx))


def print_signal(signal: LifecycleSignal) -> None:
    print_heading(f"LIFECYCLE SIGNAL — {signal.signal_state.upper()}")
    pprint(asdict(signal))


# ============================================================
# SECTION 11 — MAIN DEMO EXECUTION
# ============================================================
# This is the visible lesson run.
#
# Students should watch the sequence:
# - context
# - lifecycle-aware evaluation
# - structured lifecycle signal
#
# That shows the strategy moving beyond simple entries into
# management and exit decisions.


def main() -> None:
    print_heading("MODULE 4 LESSON 4 — TRADE LIFECYCLE RULES DEMO")
    print("This lesson demonstrates:")
    print("- lifecycle-aware strategy logic")
    print("- exit signals")
    print("- trailing logic")
    print("- invalidation logic")
    print("- strategy-level stop and target concepts")
    print("- clean separation from later risk and execution layers")

    config = ReferenceLifecycleConfig()
    strategy = ReferenceLifecycleStrategy(config)

    print_heading("REFERENCE LIFECYCLE CONFIG")
    pprint(asdict(config))

    demo_contexts = build_demo_contexts()

    for ctx in demo_contexts:
        print_context(ctx)
        signal = strategy.evaluate(ctx)
        print_signal(signal)

    print_heading("LESSON SUMMARY")
    print("What this lesson proved:")
    print("- The reference strategy can now reason about open trades, not just entries")
    print("- Initial entry signals can include structural stop and target references")
    print("- Invalidation can drive explicit exit signals")
    print("- Trailing logic can tighten protection without pretending to be execution")
    print("- HOLD and MANAGE states are valid lifecycle outputs")
    print("- The strategy remains separate from later risk and order-routing logic")


if __name__ == "__main__":
    main()