"""
M4L5_context_bias_layers.py

Module 4, Lesson 5
Add Optional Context and Bias Layers

Purpose of this lesson file:
- Keep the reference strategy as the core decision engine
- Add optional higher-timeframe bias
- Add optional second Renko stream context
- Add optional additional confirmation layers
- Keep all context modules modular and config-driven
- Show how context can gate entries without becoming welded into the core strategy

This file is self-contained so students can run one file and see:
- no-context behaviour
- HTF-bias-only behaviour
- secondary-Renko-only behaviour
- full-context behaviour
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any
from pprint import pprint


# ============================================================
# SECTION 1 — CORE INPUT STRUCTURES
# ============================================================
# This section defines:
# - the core feature state used by the reference strategy
# - optional higher-timeframe bias context
# - optional second Renko stream context
# - optional additional confirmation context
#
# The important architectural rule:
# the core strategy should still make sense without these extras.
# These are optional modules wrapped around the core decision path.


@dataclass
class CoreFeatureSnapshot:
    """
    Core lower-timeframe feature state used by the reference strategy.
    """
    timestamp: str
    symbol: str
    current_price: float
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
class HTFBiasContext:
    """
    Higher-timeframe directional context.
    """
    timeframe: str
    bias: str                         # bullish / bearish / neutral
    strength: str                     # strong / moderate / weak
    note: str


@dataclass
class SecondaryRenkoContext:
    """
    Slower / broader Renko context stream.
    """
    block_size: float
    trend: str                        # bullish / bearish / neutral
    strength: str                     # strong / moderate / weak
    bias_note: str


@dataclass
class AdditionalConfirmationContext:
    """
    Optional additional confirmation layer.

    This is intentionally simple for teaching purposes.
    It acts like a small quality gate rather than an indicator zoo.
    """
    quality_score: float
    session_alignment: bool
    regime_ok: bool
    note: str


@dataclass
class StrategyContext:
    """
    Standard strategy input contract with optional context modules.
    """
    core_snapshot: CoreFeatureSnapshot
    htf_bias: Optional[HTFBiasContext] = None
    secondary_renko: Optional[SecondaryRenkoContext] = None
    additional_confirmation: Optional[AdditionalConfirmationContext] = None
    current_position: Optional[str] = None     # None / long / short
    context_tags: Dict[str, Any] = field(default_factory=dict)


# ============================================================
# SECTION 2 — DECISION OBJECTS
# ============================================================
# These dataclasses keep the signal path clear and auditable.
#
# We separate:
# - the core entry evaluation
# - the optional context module results
# - the final signal output
#
# This is what stops the lesson collapsing into hidden logic.


@dataclass
class ContextModuleResult:
    """
    Result of one optional context module.
    """
    module_name: str
    enabled: bool
    passed: bool
    reason: str


@dataclass
class ContextGateResult:
    """
    Combined result of all active optional context modules.
    """
    active_modules: List[str]
    passed_modules: List[str]
    failed_modules: List[str]
    module_results: List[Dict[str, Any]]
    allow_entry: bool


@dataclass
class EntryDecision:
    """
    Structured entry decision produced by:
    - core reference setup evaluation
    - optional context gate evaluation
    """
    is_entry: bool
    side: str                         # long / short / flat
    setup_name: str
    trigger_reason: str
    core_passed: List[str]
    core_failed: List[str]
    context_summary: Dict[str, Any]


@dataclass
class SignalDecision:
    """
    Final strategy output for this lesson.
    """
    timestamp: str
    symbol: str
    strategy_name: str
    signal_state: str                 # long_signal / short_signal / hold_flat / manage_existing
    side: str                         # long / short / flat
    lifecycle_stage: str              # entry / flat / management
    entry_decision: Dict[str, Any]
    notes: str
    core_snapshot: Dict[str, Any]
    context_snapshot: Dict[str, Any]
    context_tags: Dict[str, Any]


# ============================================================
# SECTION 3 — CONTEXT LAYER CONFIG
# ============================================================
# This config controls which optional context modules are active.
#
# The key point:
# context modules are turned on and off here,
# not hard-wired permanently into the core strategy.


@dataclass
class ContextLayerConfig:
    """
    Config for the context-aware reference strategy.
    """
    strategy_name: str = "reference_strategy_no_context"

    # Core reference strategy controls
    allow_long: bool = True
    allow_short: bool = True
    require_normal_volatility: bool = True
    allow_weak_trend_entries: bool = False
    long_stochastic_min: float = 55.0
    short_stochastic_max: float = 45.0
    require_kd_alignment: bool = True
    long_momentum_min: float = 0.30
    short_momentum_max: float = -0.30

    # Optional context switches
    use_htf_bias: bool = False
    use_secondary_renko: bool = False
    use_additional_confirmation: bool = False

    # Optional context requirements
    require_htf_strong_or_moderate: bool = True
    require_secondary_strong_or_moderate: bool = True
    confirmation_quality_min: float = 0.70


# ============================================================
# SECTION 4 — CORE REFERENCE STRATEGY HELPERS
# ============================================================
# This section preserves the core reference setup logic.
#
# That is deliberate.
# The lesson is not about replacing the reference strategy.
# It is about wrapping optional context around it cleanly.


def acceptable_volatility(volatility_state: str, require_normal_volatility: bool) -> bool:
    """
    Reference strategy prefers normal volatility unless configured otherwise.
    """
    if not require_normal_volatility:
        return True
    return volatility_state == "normal"


def bullish_trend_ready(fs: CoreFeatureSnapshot, config: ContextLayerConfig) -> bool:
    """
    Check bullish Renko trend structure.
    """
    if fs.renko_trend != "bullish":
        return False

    if config.allow_weak_trend_entries:
        return fs.renko_strength in {"strong", "moderate", "weak"}

    return fs.renko_strength in {"strong", "moderate"}


def bearish_trend_ready(fs: CoreFeatureSnapshot, config: ContextLayerConfig) -> bool:
    """
    Check bearish Renko trend structure.
    """
    if fs.renko_trend != "bearish":
        return False

    if config.allow_weak_trend_entries:
        return fs.renko_strength in {"strong", "moderate", "weak"}

    return fs.renko_strength in {"strong", "moderate"}


def bullish_ma_bias_ready(fs: CoreFeatureSnapshot) -> bool:
    """
    Check bullish MA alignment.
    """
    return fs.ma_bias == "bullish" and fs.ma_fast > fs.ma_slow


def bearish_ma_bias_ready(fs: CoreFeatureSnapshot) -> bool:
    """
    Check bearish MA alignment.
    """
    return fs.ma_bias == "bearish" and fs.ma_fast < fs.ma_slow


def bullish_stochastic_ready(fs: CoreFeatureSnapshot, config: ContextLayerConfig) -> bool:
    """
    Check bullish stochastic confirmation.
    """
    if fs.stochastic_state != "bullish_recovery":
        return False
    if fs.stochastic_k < config.long_stochastic_min:
        return False
    if config.require_kd_alignment and fs.stochastic_k < fs.stochastic_d:
        return False
    return True


def bearish_stochastic_ready(fs: CoreFeatureSnapshot, config: ContextLayerConfig) -> bool:
    """
    Check bearish stochastic confirmation.
    """
    if fs.stochastic_state != "bearish_rollover":
        return False
    if fs.stochastic_k > config.short_stochastic_max:
        return False
    if config.require_kd_alignment and fs.stochastic_k > fs.stochastic_d:
        return False
    return True


def bullish_momentum_ready(fs: CoreFeatureSnapshot, config: ContextLayerConfig) -> bool:
    """
    Check long-side momentum threshold.
    """
    return fs.momentum_score >= config.long_momentum_min


def bearish_momentum_ready(fs: CoreFeatureSnapshot, config: ContextLayerConfig) -> bool:
    """
    Check short-side momentum threshold.
    """
    return fs.momentum_score <= config.short_momentum_max


def evaluate_core_long_setup(
    ctx: StrategyContext,
    config: ContextLayerConfig,
) -> tuple[bool, List[str], List[str]]:
    """
    Evaluate the core reference long setup WITHOUT optional context.
    """
    fs = ctx.core_snapshot
    passed: List[str] = []
    failed: List[str] = []

    if config.allow_long:
        passed.append("Long direction enabled by config")
    else:
        failed.append("Long direction disabled by config")

    if acceptable_volatility(fs.volatility_state, config.require_normal_volatility):
        passed.append("Volatility state acceptable")
    else:
        failed.append("Volatility state blocked long setup")

    trend_ok = bullish_trend_ready(fs, config)
    ma_ok = bullish_ma_bias_ready(fs)
    stoch_ok = bullish_stochastic_ready(fs, config)
    momentum_ok = bullish_momentum_ready(fs, config)

    if trend_ok:
        passed.append("Renko trend supports long direction")
    else:
        failed.append("Renko trend does not support long direction")

    if ma_ok:
        passed.append("Moving average bias supports long direction")
    else:
        failed.append("Moving average bias does not support long direction")

    if stoch_ok:
        passed.append("Stochastic confirms bullish timing")
    else:
        failed.append("Stochastic does not confirm bullish timing")

    if momentum_ok:
        passed.append("Momentum threshold passed for long")
    else:
        failed.append("Momentum threshold failed for long")

    core_ready = (
        config.allow_long
        and acceptable_volatility(fs.volatility_state, config.require_normal_volatility)
        and trend_ok
        and ma_ok
        and stoch_ok
        and momentum_ok
    )

    return core_ready, passed, failed


def evaluate_core_short_setup(
    ctx: StrategyContext,
    config: ContextLayerConfig,
) -> tuple[bool, List[str], List[str]]:
    """
    Evaluate the core reference short setup WITHOUT optional context.
    """
    fs = ctx.core_snapshot
    passed: List[str] = []
    failed: List[str] = []

    if config.allow_short:
        passed.append("Short direction enabled by config")
    else:
        failed.append("Short direction disabled by config")

    if acceptable_volatility(fs.volatility_state, config.require_normal_volatility):
        passed.append("Volatility state acceptable")
    else:
        failed.append("Volatility state blocked short setup")

    trend_ok = bearish_trend_ready(fs, config)
    ma_ok = bearish_ma_bias_ready(fs)
    stoch_ok = bearish_stochastic_ready(fs, config)
    momentum_ok = bearish_momentum_ready(fs, config)

    if trend_ok:
        passed.append("Renko trend supports short direction")
    else:
        failed.append("Renko trend does not support short direction")

    if ma_ok:
        passed.append("Moving average bias supports short direction")
    else:
        failed.append("Moving average bias does not support short direction")

    if stoch_ok:
        passed.append("Stochastic confirms bearish timing")
    else:
        failed.append("Stochastic does not confirm bearish timing")

    if momentum_ok:
        passed.append("Momentum threshold passed for short")
    else:
        failed.append("Momentum threshold failed for short")

    core_ready = (
        config.allow_short
        and acceptable_volatility(fs.volatility_state, config.require_normal_volatility)
        and trend_ok
        and ma_ok
        and stoch_ok
        and momentum_ok
    )

    return core_ready, passed, failed


# ============================================================
# SECTION 5 — OPTIONAL CONTEXT MODULE EVALUATORS
# ============================================================
# This is the key section for the lesson.
#
# Each context module:
# - is evaluated separately
# - has its own explicit pass/fail reason
# - can be enabled or disabled by config
#
# This is what keeps context modular rather than welded into the
# core reference strategy.


def evaluate_htf_bias(
    side: str,
    ctx: StrategyContext,
    config: ContextLayerConfig,
) -> ContextModuleResult:
    """
    Evaluate higher-timeframe bias as an optional context gate.
    """
    if not config.use_htf_bias:
        return ContextModuleResult(
            module_name="higher_timeframe_bias",
            enabled=False,
            passed=True,
            reason="Higher-timeframe bias module disabled by config",
        )

    if ctx.htf_bias is None:
        return ContextModuleResult(
            module_name="higher_timeframe_bias",
            enabled=True,
            passed=False,
            reason="Higher-timeframe bias module enabled but no HTF context was supplied",
        )

    expected_bias = "bullish" if side == "long" else "bearish"
    strength_ok = True

    if config.require_htf_strong_or_moderate:
        strength_ok = ctx.htf_bias.strength in {"strong", "moderate"}

    if ctx.htf_bias.bias == expected_bias and strength_ok:
        return ContextModuleResult(
            module_name="higher_timeframe_bias",
            enabled=True,
            passed=True,
            reason=f"HTF bias aligned {expected_bias} on {ctx.htf_bias.timeframe}",
        )

    return ContextModuleResult(
        module_name="higher_timeframe_bias",
        enabled=True,
        passed=False,
        reason=(
            f"HTF bias blocked entry: expected {expected_bias}, "
            f"got {ctx.htf_bias.bias} with strength {ctx.htf_bias.strength}"
        ),
    )


def evaluate_secondary_renko(
    side: str,
    ctx: StrategyContext,
    config: ContextLayerConfig,
) -> ContextModuleResult:
    """
    Evaluate a second Renko stream as an optional structural context gate.
    """
    if not config.use_secondary_renko:
        return ContextModuleResult(
            module_name="secondary_renko_context",
            enabled=False,
            passed=True,
            reason="Secondary Renko module disabled by config",
        )

    if ctx.secondary_renko is None:
        return ContextModuleResult(
            module_name="secondary_renko_context",
            enabled=True,
            passed=False,
            reason="Secondary Renko module enabled but no secondary Renko context was supplied",
        )

    expected_trend = "bullish" if side == "long" else "bearish"
    strength_ok = True

    if config.require_secondary_strong_or_moderate:
        strength_ok = ctx.secondary_renko.strength in {"strong", "moderate"}

    if ctx.secondary_renko.trend == expected_trend and strength_ok:
        return ContextModuleResult(
            module_name="secondary_renko_context",
            enabled=True,
            passed=True,
            reason=(
                f"Secondary Renko trend aligned {expected_trend} "
                f"with block size {ctx.secondary_renko.block_size}"
            ),
        )

    return ContextModuleResult(
        module_name="secondary_renko_context",
        enabled=True,
        passed=False,
        reason=(
            f"Secondary Renko blocked entry: expected {expected_trend}, "
            f"got {ctx.secondary_renko.trend} with strength {ctx.secondary_renko.strength}"
        ),
    )


def evaluate_additional_confirmation(
    side: str,
    ctx: StrategyContext,
    config: ContextLayerConfig,
) -> ContextModuleResult:
    """
    Evaluate a simple additional confirmation layer.

    This is intentionally compact:
    - quality score threshold
    - session alignment
    - regime suitability
    """
    if not config.use_additional_confirmation:
        return ContextModuleResult(
            module_name="additional_confirmation",
            enabled=False,
            passed=True,
            reason="Additional confirmation module disabled by config",
        )

    if ctx.additional_confirmation is None:
        return ContextModuleResult(
            module_name="additional_confirmation",
            enabled=True,
            passed=False,
            reason="Additional confirmation module enabled but no confirmation context was supplied",
        )

    c = ctx.additional_confirmation

    if not c.session_alignment:
        return ContextModuleResult(
            module_name="additional_confirmation",
            enabled=True,
            passed=False,
            reason=f"Additional confirmation blocked {side}: session alignment failed",
        )

    if not c.regime_ok:
        return ContextModuleResult(
            module_name="additional_confirmation",
            enabled=True,
            passed=False,
            reason=f"Additional confirmation blocked {side}: regime check failed",
        )

    if c.quality_score < config.confirmation_quality_min:
        return ContextModuleResult(
            module_name="additional_confirmation",
            enabled=True,
            passed=False,
            reason=(
                f"Additional confirmation blocked {side}: "
                f"quality score {c.quality_score:.2f} below threshold {config.confirmation_quality_min:.2f}"
            ),
        )

    return ContextModuleResult(
        module_name="additional_confirmation",
        enabled=True,
        passed=True,
        reason=(
            f"Additional confirmation passed for {side}: "
            f"quality score {c.quality_score:.2f}, session aligned, regime acceptable"
        ),
    )


def evaluate_optional_context_gate(
    side: str,
    ctx: StrategyContext,
    config: ContextLayerConfig,
) -> ContextGateResult:
    """
    Run all optional context modules for the requested side.

    Architectural rule:
    these modules are only gating layers around the core strategy.
    They are not the core strategy itself.
    """
    module_results = [
        evaluate_htf_bias(side, ctx, config),
        evaluate_secondary_renko(side, ctx, config),
        evaluate_additional_confirmation(side, ctx, config),
    ]

    active_modules = [m.module_name for m in module_results if m.enabled]
    passed_modules = [m.module_name for m in module_results if m.enabled and m.passed]
    failed_modules = [m.module_name for m in module_results if m.enabled and not m.passed]

    return ContextGateResult(
        active_modules=active_modules,
        passed_modules=passed_modules,
        failed_modules=failed_modules,
        module_results=[asdict(m) for m in module_results],
        allow_entry=len(failed_modules) == 0,
    )


# ============================================================
# SECTION 6 — CONTEXT-AWARE REFERENCE STRATEGY
# ============================================================
# This class keeps the core strategy intact, then optionally
# applies context gating afterwards.
#
# That order matters:
# 1. core setup first
# 2. optional context second
# 3. final signal decision last
#
# This is the cleanest way to add context without contaminating
# the strategy identity.


class ContextAwareReferenceStrategy:
    """
    Reference strategy with optional context filters wrapped around it.
    """

    def __init__(self, config: ContextLayerConfig) -> None:
        self.config = config

    def build_context_snapshot(self, ctx: StrategyContext) -> Dict[str, Any]:
        """
        Collect optional context into one visible snapshot for audit output.
        """
        return {
            "htf_bias": asdict(ctx.htf_bias) if ctx.htf_bias else {},
            "secondary_renko": asdict(ctx.secondary_renko) if ctx.secondary_renko else {},
            "additional_confirmation": (
                asdict(ctx.additional_confirmation) if ctx.additional_confirmation else {}
            ),
        }

    def make_entry_signal(self, ctx: StrategyContext, entry: EntryDecision) -> SignalDecision:
        """
        Standardise entry signal assembly.
        """
        signal_state = "long_signal" if entry.side == "long" else "short_signal"

        return SignalDecision(
            timestamp=ctx.core_snapshot.timestamp,
            symbol=ctx.core_snapshot.symbol,
            strategy_name=self.config.strategy_name,
            signal_state=signal_state,
            side=entry.side,
            lifecycle_stage="entry",
            entry_decision=asdict(entry),
            notes="Core reference setup aligned and optional context gate allowed entry.",
            core_snapshot=asdict(ctx.core_snapshot),
            context_snapshot=self.build_context_snapshot(ctx),
            context_tags=ctx.context_tags,
        )

    def make_hold_flat_signal(self, ctx: StrategyContext, entry: EntryDecision, note: str) -> SignalDecision:
        """
        Standardise flat-state hold signal assembly.
        """
        return SignalDecision(
            timestamp=ctx.core_snapshot.timestamp,
            symbol=ctx.core_snapshot.symbol,
            strategy_name=self.config.strategy_name,
            signal_state="hold_flat",
            side="flat",
            lifecycle_stage="flat",
            entry_decision=asdict(entry),
            notes=note,
            core_snapshot=asdict(ctx.core_snapshot),
            context_snapshot=self.build_context_snapshot(ctx),
            context_tags=ctx.context_tags,
        )

    def make_management_passthrough_signal(self, ctx: StrategyContext) -> SignalDecision:
        """
        Show that optional context filters are primarily entry gates.

        Existing position management remains the job of the lifecycle logic
        built in Lesson 4 unless the user deliberately designs otherwise.
        """
        entry = EntryDecision(
            is_entry=False,
            side="flat",
            setup_name="existing_position_passthrough",
            trigger_reason="Optional context layers are not forcing a new decision on an already-open position",
            core_passed=[],
            core_failed=[],
            context_summary={
                "message": "Existing positions remain under the core lifecycle policy by default"
            },
        )

        return SignalDecision(
            timestamp=ctx.core_snapshot.timestamp,
            symbol=ctx.core_snapshot.symbol,
            strategy_name=self.config.strategy_name,
            signal_state="manage_existing",
            side=ctx.current_position if ctx.current_position else "flat",
            lifecycle_stage="management",
            entry_decision=asdict(entry),
            notes=(
                "Optional context layers are treated as entry-quality gates by default, "
                "not as automatic overrides of existing lifecycle policy."
            ),
            core_snapshot=asdict(ctx.core_snapshot),
            context_snapshot=self.build_context_snapshot(ctx),
            context_tags=ctx.context_tags,
        )

    def evaluate_long_candidate(self, ctx: StrategyContext) -> EntryDecision:
        """
        Evaluate long-side core setup, then apply optional context gating.
        """
        core_ready, core_passed, core_failed = evaluate_core_long_setup(ctx, self.config)

        if not core_ready:
            return EntryDecision(
                is_entry=False,
                side="flat",
                setup_name="reference_long_incomplete",
                trigger_reason="Core long setup did not complete",
                core_passed=core_passed,
                core_failed=core_failed,
                context_summary={
                    "active_modules": [],
                    "passed_modules": [],
                    "failed_modules": [],
                    "module_results": [],
                    "allow_entry": False,
                    "message": "Optional context was not evaluated because the core setup was incomplete",
                },
            )

        context_gate = evaluate_optional_context_gate("long", ctx, self.config)

        if context_gate.allow_entry:
            return EntryDecision(
                is_entry=True,
                side="long",
                setup_name="reference_long_with_optional_context",
                trigger_reason="Core long setup aligned and active optional context modules passed",
                core_passed=core_passed,
                core_failed=core_failed,
                context_summary=asdict(context_gate),
            )

        return EntryDecision(
            is_entry=False,
            side="flat",
            setup_name="reference_long_blocked_by_context",
            trigger_reason="Core long setup existed but optional context modules blocked entry",
            core_passed=core_passed,
            core_failed=core_failed,
            context_summary=asdict(context_gate),
        )

    def evaluate_short_candidate(self, ctx: StrategyContext) -> EntryDecision:
        """
        Evaluate short-side core setup, then apply optional context gating.
        """
        core_ready, core_passed, core_failed = evaluate_core_short_setup(ctx, self.config)

        if not core_ready:
            return EntryDecision(
                is_entry=False,
                side="flat",
                setup_name="reference_short_incomplete",
                trigger_reason="Core short setup did not complete",
                core_passed=core_passed,
                core_failed=core_failed,
                context_summary={
                    "active_modules": [],
                    "passed_modules": [],
                    "failed_modules": [],
                    "module_results": [],
                    "allow_entry": False,
                    "message": "Optional context was not evaluated because the core setup was incomplete",
                },
            )

        context_gate = evaluate_optional_context_gate("short", ctx, self.config)

        if context_gate.allow_entry:
            return EntryDecision(
                is_entry=True,
                side="short",
                setup_name="reference_short_with_optional_context",
                trigger_reason="Core short setup aligned and active optional context modules passed",
                core_passed=core_passed,
                core_failed=core_failed,
                context_summary=asdict(context_gate),
            )

        return EntryDecision(
            is_entry=False,
            side="flat",
            setup_name="reference_short_blocked_by_context",
            trigger_reason="Core short setup existed but optional context modules blocked entry",
            core_passed=core_passed,
            core_failed=core_failed,
            context_summary=asdict(context_gate),
        )

    def evaluate(self, ctx: StrategyContext) -> SignalDecision:
        """
        Main evaluation flow.

        Flow:
        1. If there is already an open position, do not let optional context
           hijack the lifecycle by default.
        2. If flat, evaluate long candidate.
        3. If no long entry, evaluate short candidate.
        4. If neither side completes, return HOLD.
        """
        if ctx.current_position is not None:
            return self.make_management_passthrough_signal(ctx)

        long_entry = self.evaluate_long_candidate(ctx)
        if long_entry.is_entry:
            return self.make_entry_signal(ctx, long_entry)

        short_entry = self.evaluate_short_candidate(ctx)
        if short_entry.is_entry:
            return self.make_entry_signal(ctx, short_entry)

        # If neither side completed, choose the candidate that was closest.
        long_score = len(long_entry.core_passed) - len(long_entry.core_failed)
        short_score = len(short_entry.core_passed) - len(short_entry.core_failed)
        best_entry = long_entry if long_score >= short_score else short_entry

        return self.make_hold_flat_signal(
            ctx,
            best_entry,
            note=(
                "No entry was emitted. Either the core setup was incomplete, "
                "or active optional context modules blocked the otherwise-valid setup."
            ),
        )


# ============================================================
# SECTION 7 — DEMO CONFIG PROFILES
# ============================================================
# These profiles let students see how the SAME core strategy behaves
# under different optional context settings.
#
# That is one of the strongest teaching points in the lesson.


def build_config_profiles() -> List[ContextLayerConfig]:
    """
    Create four demo profiles:
    - no context
    - HTF only
    - secondary Renko only
    - full context
    """
    return [
        ContextLayerConfig(
            strategy_name="reference_no_context",
            use_htf_bias=False,
            use_secondary_renko=False,
            use_additional_confirmation=False,
        ),
        ContextLayerConfig(
            strategy_name="reference_htf_bias_only",
            use_htf_bias=True,
            use_secondary_renko=False,
            use_additional_confirmation=False,
        ),
        ContextLayerConfig(
            strategy_name="reference_secondary_renko_only",
            use_htf_bias=False,
            use_secondary_renko=True,
            use_additional_confirmation=False,
        ),
        ContextLayerConfig(
            strategy_name="reference_full_context_stack",
            use_htf_bias=True,
            use_secondary_renko=True,
            use_additional_confirmation=True,
        ),
    ]


# ============================================================
# SECTION 8 — DEMO STRATEGY CONTEXTS
# ============================================================
# These cases are chosen specifically to show how different context
# modules can allow or block the same core setup.
#
# Cases:
# 1. Clean bullish case with all context aligned
# 2. Bullish core setup but HTF bias conflict
# 3. Bearish core setup but secondary Renko conflict
# 4. Bullish core setup but confirmation layer fails
# 5. Existing long position (context should not hijack lifecycle)


def build_demo_contexts() -> List[StrategyContext]:
    """
    Create lesson demo contexts.
    """
    return [
        StrategyContext(
            core_snapshot=CoreFeatureSnapshot(
                timestamp="2026-03-19 13:00:00",
                symbol="GC",
                current_price=3060.0,
                renko_trend="bullish",
                renko_strength="strong",
                ma_fast=3058.0,
                ma_slow=3051.0,
                ma_bias="bullish",
                stochastic_k=74.0,
                stochastic_d=66.0,
                stochastic_state="bullish_recovery",
                volatility_state="normal",
                momentum_score=0.84,
                feature_snapshot_id="ctx_clean_bullish_all_supportive",
            ),
            htf_bias=HTFBiasContext(
                timeframe="15m",
                bias="bullish",
                strength="strong",
                note="Broader trend aligned up",
            ),
            secondary_renko=SecondaryRenkoContext(
                block_size=6.0,
                trend="bullish",
                strength="strong",
                bias_note="Slower Renko structure aligned long",
            ),
            additional_confirmation=AdditionalConfirmationContext(
                quality_score=0.88,
                session_alignment=True,
                regime_ok=True,
                note="High-quality aligned setup",
            ),
            current_position=None,
            context_tags={"case": "Clean bullish with all context aligned"},
        ),
        StrategyContext(
            core_snapshot=CoreFeatureSnapshot(
                timestamp="2026-03-19 13:05:00",
                symbol="GC",
                current_price=3057.0,
                renko_trend="bullish",
                renko_strength="strong",
                ma_fast=3055.0,
                ma_slow=3049.0,
                ma_bias="bullish",
                stochastic_k=71.0,
                stochastic_d=62.0,
                stochastic_state="bullish_recovery",
                volatility_state="normal",
                momentum_score=0.79,
                feature_snapshot_id="ctx_bullish_core_htf_conflict",
            ),
            htf_bias=HTFBiasContext(
                timeframe="15m",
                bias="bearish",
                strength="strong",
                note="HTF still pushing down",
            ),
            secondary_renko=SecondaryRenkoContext(
                block_size=6.0,
                trend="bullish",
                strength="moderate",
                bias_note="Secondary Renko still supportive",
            ),
            additional_confirmation=AdditionalConfirmationContext(
                quality_score=0.82,
                session_alignment=True,
                regime_ok=True,
                note="Quality fine, HTF is the problem",
            ),
            current_position=None,
            context_tags={"case": "Bullish core setup, HTF conflict"},
        ),
        StrategyContext(
            core_snapshot=CoreFeatureSnapshot(
                timestamp="2026-03-19 13:10:00",
                symbol="GC",
                current_price=3042.0,
                renko_trend="bearish",
                renko_strength="strong",
                ma_fast=3044.0,
                ma_slow=3050.0,
                ma_bias="bearish",
                stochastic_k=27.0,
                stochastic_d=36.0,
                stochastic_state="bearish_rollover",
                volatility_state="normal",
                momentum_score=-0.77,
                feature_snapshot_id="ctx_bearish_core_secondary_conflict",
            ),
            htf_bias=HTFBiasContext(
                timeframe="15m",
                bias="bearish",
                strength="strong",
                note="HTF aligned down",
            ),
            secondary_renko=SecondaryRenkoContext(
                block_size=6.0,
                trend="bullish",
                strength="moderate",
                bias_note="Slower Renko not yet aligned short",
            ),
            additional_confirmation=AdditionalConfirmationContext(
                quality_score=0.80,
                session_alignment=True,
                regime_ok=True,
                note="Quality fine, secondary Renko is the problem",
            ),
            current_position=None,
            context_tags={"case": "Bearish core setup, secondary Renko conflict"},
        ),
        StrategyContext(
            core_snapshot=CoreFeatureSnapshot(
                timestamp="2026-03-19 13:15:00",
                symbol="GC",
                current_price=3062.0,
                renko_trend="bullish",
                renko_strength="moderate",
                ma_fast=3059.0,
                ma_slow=3054.0,
                ma_bias="bullish",
                stochastic_k=68.0,
                stochastic_d=61.0,
                stochastic_state="bullish_recovery",
                volatility_state="normal",
                momentum_score=0.61,
                feature_snapshot_id="ctx_bullish_core_confirmation_fail",
            ),
            htf_bias=HTFBiasContext(
                timeframe="15m",
                bias="bullish",
                strength="moderate",
                note="HTF aligned up",
            ),
            secondary_renko=SecondaryRenkoContext(
                block_size=6.0,
                trend="bullish",
                strength="moderate",
                bias_note="Secondary Renko aligned long",
            ),
            additional_confirmation=AdditionalConfirmationContext(
                quality_score=0.42,
                session_alignment=False,
                regime_ok=True,
                note="Extra quality filter says this is not good enough",
            ),
            current_position=None,
            context_tags={"case": "Bullish core setup, confirmation layer fails"},
        ),
        StrategyContext(
            core_snapshot=CoreFeatureSnapshot(
                timestamp="2026-03-19 13:20:00",
                symbol="GC",
                current_price=3066.0,
                renko_trend="bullish",
                renko_strength="strong",
                ma_fast=3064.0,
                ma_slow=3057.0,
                ma_bias="bullish",
                stochastic_k=75.0,
                stochastic_d=69.0,
                stochastic_state="bullish_recovery",
                volatility_state="normal",
                momentum_score=0.86,
                feature_snapshot_id="ctx_existing_long_passthrough",
            ),
            htf_bias=HTFBiasContext(
                timeframe="15m",
                bias="bearish",
                strength="weak",
                note="Context mixed, but an existing trade should not be auto-hijacked here",
            ),
            secondary_renko=SecondaryRenkoContext(
                block_size=6.0,
                trend="bullish",
                strength="strong",
                bias_note="Secondary Renko still aligned",
            ),
            additional_confirmation=AdditionalConfirmationContext(
                quality_score=0.78,
                session_alignment=True,
                regime_ok=True,
                note="Existing trade case",
            ),
            current_position="long",
            context_tags={"case": "Existing long position passthrough"},
        ),
    ]


# ============================================================
# SECTION 9 — OUTPUT HELPERS
# ============================================================
# Clean output matters here because the whole point of the lesson
# is comparison:
# - same core strategy
# - different optional context stacks
# - visibly different outcomes


def print_heading(title: str) -> None:
    print("\n" + "=" * 96)
    print(title)
    print("=" * 96)


def print_context(ctx: StrategyContext) -> None:
    print_heading(f"STRATEGY CONTEXT — {ctx.core_snapshot.feature_snapshot_id}")
    pprint(asdict(ctx))


def print_signal(signal: SignalDecision) -> None:
    print_heading(f"SIGNAL — {signal.strategy_name} — {signal.signal_state.upper()}")
    pprint(asdict(signal))


# ============================================================
# SECTION 10 — MAIN DEMO EXECUTION
# ============================================================
# This is the visible lesson run.
#
# Students should watch the pattern:
# - choose a config profile
# - inspect the same strategy context
# - observe how active optional context modules change the result
#
# That makes the modular design obvious.


def main() -> None:
    print_heading("MODULE 4 LESSON 5 — OPTIONAL CONTEXT AND BIAS LAYERS DEMO")
    print("This lesson demonstrates:")
    print("- a stable core reference strategy")
    print("- optional higher-timeframe bias")
    print("- optional second Renko stream context")
    print("- optional additional confirmation layers")
    print("- modular context gating without welding context into the core strategy")

    configs = build_config_profiles()
    demo_contexts = build_demo_contexts()

    for config in configs:
        print_heading(f"ACTIVE CONFIG PROFILE — {config.strategy_name}")
        pprint(asdict(config))

        strategy = ContextAwareReferenceStrategy(config)

        for ctx in demo_contexts:
            print_context(ctx)
            signal = strategy.evaluate(ctx)
            print_signal(signal)

    print_heading("LESSON SUMMARY")
    print("What this lesson proved:")
    print("- The reference strategy can remain stable while context modules are switched on and off")
    print("- Higher-timeframe bias can gate lower-timeframe entries")
    print("- A second Renko stream can act as a separate structural filter")
    print("- Additional confirmation can improve selectivity without becoming an indicator dumping ground")
    print("- Existing positions do not have to be auto-hijacked by optional entry context")
    print("- Context can remain modular, configurable, and auditable")


if __name__ == "__main__":
    main()