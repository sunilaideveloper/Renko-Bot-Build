"""
M4L6_strategy_templates_and_configs.py

Module 4, Lesson 6
Build Strategy Templates and Configs

Purpose of this lesson file:
- Show how to define strategy templates cleanly
- Protect the reference strategy path
- Create experimental paths without rewriting the engine
- Apply safe overrides to derive a new profile
- Validate templates before using them
- Run the same strategy logic under multiple profiles

This file is intentionally compact enough to teach clearly.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, asdict
from pprint import pprint
from typing import Any, Dict, List, Tuple


# ============================================================
# SECTION 1 — DEMO MARKET CONTEXT
# ============================================================
# This is the simplified market state our lesson strategy will use.
# We keep it familiar and focused so the lesson stays about
# templates/configs rather than becoming a new strategy lecture.


@dataclass
class DemoMarketContext:
    timestamp: str
    symbol: str
    renko_trend: str          # bullish / bearish / neutral
    renko_strength: str       # strong / moderate / weak
    ma_bias: str              # bullish / bearish / neutral
    stochastic_state: str     # bullish_recovery / bearish_rollover / neutral
    volatility_state: str     # normal / high / low
    momentum_score: float
    htf_bias: str             # bullish / bearish / neutral
    quality_score: float
    context_id: str


# ============================================================
# SECTION 2 — TEMPLATE LIBRARY (JSON STRINGS)
# ============================================================
# We use JSON in this runnable lesson because it is easy to load
# with the standard library and keeps the lesson dependable.
#
# We define:
# - one protected reference template
# - two experimental templates


REFERENCE_TEMPLATE_JSON = """
{
  "meta": {
    "template_id": "reference_core_v1",
    "template_name": "Reference Core Strategy V1",
    "path_type": "reference",
    "version": "1.0.0",
    "parent_template_id": null,
    "description": "Protected reference strategy profile."
  },
  "core_rules": {
    "allow_long": true,
    "allow_short": true,
    "require_normal_volatility": true,
    "allow_weak_trend_entries": false,
    "long_momentum_min": 0.30,
    "short_momentum_max": -0.30
  },
  "context_rules": {
    "use_htf_bias": false,
    "use_quality_filter": false,
    "quality_score_min": 0.70
  },
  "documentation": {
    "intended_use": "Main reference strategy path.",
    "differences_from_reference": [],
    "caution_note": "Do not casually edit the protected reference path."
  }
}
"""

EXPERIMENTAL_HTF_JSON = """
{
  "meta": {
    "template_id": "exp_htf_gate_v1",
    "template_name": "Experimental HTF Gate V1",
    "path_type": "experimental",
    "version": "1.0.0",
    "parent_template_id": "reference_core_v1",
    "description": "Reference strategy plus HTF directional gating."
  },
  "core_rules": {
    "allow_long": true,
    "allow_short": true,
    "require_normal_volatility": true,
    "allow_weak_trend_entries": false,
    "long_momentum_min": 0.30,
    "short_momentum_max": -0.30
  },
  "context_rules": {
    "use_htf_bias": true,
    "use_quality_filter": false,
    "quality_score_min": 0.70
  },
  "documentation": {
    "intended_use": "Test whether HTF alignment improves selectivity.",
    "differences_from_reference": [
      "HTF bias gate enabled"
    ],
    "caution_note": "May over-filter valid lower-timeframe setups."
  }
}
"""

EXPERIMENTAL_AGGRESSIVE_JSON = """
{
  "meta": {
    "template_id": "exp_aggressive_v1",
    "template_name": "Experimental Aggressive Entry V1",
    "path_type": "experimental",
    "version": "1.0.0",
    "parent_template_id": "reference_core_v1",
    "description": "Looser thresholds for more active entry behaviour."
  },
  "core_rules": {
    "allow_long": true,
    "allow_short": true,
    "require_normal_volatility": true,
    "allow_weak_trend_entries": true,
    "long_momentum_min": 0.15,
    "short_momentum_max": -0.15
  },
  "context_rules": {
    "use_htf_bias": false,
    "use_quality_filter": false,
    "quality_score_min": 0.70
  },
  "documentation": {
    "intended_use": "Test a more active profile against the reference path.",
    "differences_from_reference": [
      "Weak trend entries allowed",
      "Momentum thresholds loosened"
    ],
    "caution_note": "Higher activity can reduce selectivity."
  }
}
"""


# ============================================================
# SECTION 3 — TEMPLATE DATACLASSES
# ============================================================
# These dataclasses give the loaded template clear structure.
# That makes the template easier to work with than a huge flat dict.


@dataclass
class TemplateMeta:
    template_id: str
    template_name: str
    path_type: str
    version: str
    parent_template_id: str | None
    description: str


@dataclass
class CoreRules:
    allow_long: bool
    allow_short: bool
    require_normal_volatility: bool
    allow_weak_trend_entries: bool
    long_momentum_min: float
    short_momentum_max: float


@dataclass
class ContextRules:
    use_htf_bias: bool
    use_quality_filter: bool
    quality_score_min: float


@dataclass
class Documentation:
    intended_use: str
    differences_from_reference: List[str]
    caution_note: str


@dataclass
class StrategyTemplate:
    meta: TemplateMeta
    core_rules: CoreRules
    context_rules: ContextRules
    documentation: Documentation


# ============================================================
# SECTION 4 — TEMPLATE LOAD + VALIDATION
# ============================================================
# Templates should not just load. They should be checked.
# This keeps bad config from silently changing strategy behaviour.


def parse_template_json(json_text: str) -> Dict[str, Any]:
    return json.loads(json_text)


def validate_template_dict(template_dict: Dict[str, Any]) -> List[str]:
    errors: List[str] = []

    required_sections = {"meta", "core_rules", "context_rules", "documentation"}
    missing = required_sections - set(template_dict.keys())
    if missing:
        errors.append(f"Missing required sections: {sorted(missing)}")

    meta = template_dict.get("meta", {})
    if meta.get("path_type") not in {"reference", "experimental", "archived", "deprecated"}:
        errors.append(f"Invalid path_type: {meta.get('path_type')}")

    core = template_dict.get("core_rules", {})
    long_mom = core.get("long_momentum_min")
    short_mom = core.get("short_momentum_max")

    if not isinstance(long_mom, (int, float)) or not (-1.0 <= long_mom <= 1.0):
        errors.append("long_momentum_min must be numeric and between -1.0 and 1.0")

    if not isinstance(short_mom, (int, float)) or not (-1.0 <= short_mom <= 1.0):
        errors.append("short_momentum_max must be numeric and between -1.0 and 1.0")

    context_rules = template_dict.get("context_rules", {})
    quality = context_rules.get("quality_score_min")
    if not isinstance(quality, (int, float)) or not (0.0 <= quality <= 1.0):
        errors.append("quality_score_min must be numeric and between 0.0 and 1.0")

    return errors


def build_template_object(template_dict: Dict[str, Any]) -> StrategyTemplate:
    return StrategyTemplate(
        meta=TemplateMeta(**template_dict["meta"]),
        core_rules=CoreRules(**template_dict["core_rules"]),
        context_rules=ContextRules(**template_dict["context_rules"]),
        documentation=Documentation(**template_dict["documentation"])
    )


def load_template(json_text: str) -> StrategyTemplate:
    raw = parse_template_json(json_text)
    errors = validate_template_dict(raw)
    if errors:
        joined = "\n".join(f"- {err}" for err in errors)
        raise ValueError(f"Template validation failed:\n{joined}")
    return build_template_object(raw)


# ============================================================
# SECTION 5 — SAFE OVERRIDE LOGIC
# ============================================================
# This section shows how to derive a new profile from a parent
# template without editing the reference path directly.


ALLOWED_OVERRIDE_PATHS = {
    "meta.template_id",
    "meta.template_name",
    "meta.version",
    "meta.parent_template_id",
    "meta.description",
    "core_rules.allow_weak_trend_entries",
    "core_rules.long_momentum_min",
    "core_rules.short_momentum_max",
    "context_rules.use_htf_bias",
    "context_rules.use_quality_filter",
    "context_rules.quality_score_min",
    "documentation.intended_use",
    "documentation.differences_from_reference",
    "documentation.caution_note"
}


def template_to_dict(template: StrategyTemplate) -> Dict[str, Any]:
    return asdict(template)


def apply_override(target: Dict[str, Any], path: str, value: Any) -> None:
    if path not in ALLOWED_OVERRIDE_PATHS:
        raise ValueError(f"Override path not allowed: {path}")

    keys = path.split(".")
    cursor = target
    for key in keys[:-1]:
        cursor = cursor[key]
    cursor[keys[-1]] = value


def derive_template(parent: StrategyTemplate, overrides: Dict[str, Any]) -> StrategyTemplate:
    derived = template_to_dict(parent)

    for path, value in overrides.items():
        apply_override(derived, path, value)

    errors = validate_template_dict(derived)
    if errors:
        joined = "\n".join(f"- {err}" for err in errors)
        raise ValueError(f"Derived template validation failed:\n{joined}")

    return build_template_object(derived)


# ============================================================
# SECTION 6 — TEMPLATE-DRIVEN STRATEGY ENGINE
# ============================================================
# This is a compact strategy evaluator.
# The point is not to rebuild the full strategy stack here.
# The point is to show that the SAME engine can be driven by
# different loaded templates cleanly.


def long_core_ready(ctx: DemoMarketContext, core: CoreRules) -> bool:
    trend_ok = ctx.renko_trend == "bullish"
    strength_ok = core.allow_weak_trend_entries or ctx.renko_strength in {"strong", "moderate"}
    ma_ok = ctx.ma_bias == "bullish"
    stoch_ok = ctx.stochastic_state == "bullish_recovery"
    vol_ok = (ctx.volatility_state == "normal") if core.require_normal_volatility else True
    mom_ok = ctx.momentum_score >= core.long_momentum_min

    return (
        core.allow_long
        and trend_ok
        and strength_ok
        and ma_ok
        and stoch_ok
        and vol_ok
        and mom_ok
    )


def short_core_ready(ctx: DemoMarketContext, core: CoreRules) -> bool:
    trend_ok = ctx.renko_trend == "bearish"
    strength_ok = core.allow_weak_trend_entries or ctx.renko_strength in {"strong", "moderate"}
    ma_ok = ctx.ma_bias == "bearish"
    stoch_ok = ctx.stochastic_state == "bearish_rollover"
    vol_ok = (ctx.volatility_state == "normal") if core.require_normal_volatility else True
    mom_ok = ctx.momentum_score <= core.short_momentum_max

    return (
        core.allow_short
        and trend_ok
        and strength_ok
        and ma_ok
        and stoch_ok
        and vol_ok
        and mom_ok
    )


def long_context_ready(ctx: DemoMarketContext, context_rules: ContextRules) -> Tuple[bool, List[str], List[str]]:
    passed: List[str] = []
    failed: List[str] = []

    if context_rules.use_htf_bias:
        if ctx.htf_bias == "bullish":
            passed.append("HTF bias aligned bullish")
        else:
            failed.append("HTF bias blocked long entry")
    else:
        passed.append("HTF bias module disabled")

    if context_rules.use_quality_filter:
        if ctx.quality_score >= context_rules.quality_score_min:
            passed.append("Quality filter passed")
        else:
            failed.append("Quality filter blocked long entry")
    else:
        passed.append("Quality filter disabled")

    return len(failed) == 0, passed, failed


def short_context_ready(ctx: DemoMarketContext, context_rules: ContextRules) -> Tuple[bool, List[str], List[str]]:
    passed: List[str] = []
    failed: List[str] = []

    if context_rules.use_htf_bias:
        if ctx.htf_bias == "bearish":
            passed.append("HTF bias aligned bearish")
        else:
            failed.append("HTF bias blocked short entry")
    else:
        passed.append("HTF bias module disabled")

    if context_rules.use_quality_filter:
        if ctx.quality_score >= context_rules.quality_score_min:
            passed.append("Quality filter passed")
        else:
            failed.append("Quality filter blocked short entry")
    else:
        passed.append("Quality filter disabled")

    return len(failed) == 0, passed, failed


def evaluate_signal(template: StrategyTemplate, ctx: DemoMarketContext) -> Dict[str, Any]:
    if long_core_ready(ctx, template.core_rules):
        context_ok, passed, failed = long_context_ready(ctx, template.context_rules)
        if context_ok:
            return {
                "template_id": template.meta.template_id,
                "template_name": template.meta.template_name,
                "path_type": template.meta.path_type,
                "signal_state": "long_signal",
                "side": "long",
                "reason": "Core long setup aligned and template context rules allowed entry",
                "context_passed": passed,
                "context_failed": failed
            }

    if short_core_ready(ctx, template.core_rules):
        context_ok, passed, failed = short_context_ready(ctx, template.context_rules)
        if context_ok:
            return {
                "template_id": template.meta.template_id,
                "template_name": template.meta.template_name,
                "path_type": template.meta.path_type,
                "signal_state": "short_signal",
                "side": "short",
                "reason": "Core short setup aligned and template context rules allowed entry",
                "context_passed": passed,
                "context_failed": failed
            }

    return {
        "template_id": template.meta.template_id,
        "template_name": template.meta.template_name,
        "path_type": template.meta.path_type,
        "signal_state": "hold_flat",
        "side": "flat",
        "reason": "No entry emitted under this template profile"
    }


# ============================================================
# SECTION 7 — DEMO MARKET CASES
# ============================================================
# These cases let students see how different templates change
# strategy behaviour without changing the engine code.


def build_demo_contexts() -> List[DemoMarketContext]:
    return [
        DemoMarketContext(
            timestamp="2026-03-19 14:00:00",
            symbol="GC",
            renko_trend="bullish",
            renko_strength="strong",
            ma_bias="bullish",
            stochastic_state="bullish_recovery",
            volatility_state="normal",
            momentum_score=0.82,
            htf_bias="bullish",
            quality_score=0.88,
            context_id="ctx_clean_bullish"
        ),
        DemoMarketContext(
            timestamp="2026-03-19 14:05:00",
            symbol="GC",
            renko_trend="bullish",
            renko_strength="strong",
            ma_bias="bullish",
            stochastic_state="bullish_recovery",
            volatility_state="normal",
            momentum_score=0.79,
            htf_bias="bearish",
            quality_score=0.84,
            context_id="ctx_bullish_htf_conflict"
        ),
        DemoMarketContext(
            timestamp="2026-03-19 14:10:00",
            symbol="GC",
            renko_trend="bullish",
            renko_strength="weak",
            ma_bias="bullish",
            stochastic_state="bullish_recovery",
            volatility_state="normal",
            momentum_score=0.18,
            htf_bias="bullish",
            quality_score=0.78,
            context_id="ctx_weak_bullish"
        ),
        DemoMarketContext(
            timestamp="2026-03-19 14:15:00",
            symbol="GC",
            renko_trend="bearish",
            renko_strength="strong",
            ma_bias="bearish",
            stochastic_state="bearish_rollover",
            volatility_state="normal",
            momentum_score=-0.81,
            htf_bias="bearish",
            quality_score=0.90,
            context_id="ctx_clean_bearish"
        )
    ]


# ============================================================
# SECTION 8 — OUTPUT HELPERS
# ============================================================
# Clean console output helps students follow the lesson clearly.


def print_heading(title: str) -> None:
    print("\n" + "=" * 88)
    print(title)
    print("=" * 88)


def print_template_summary(template: StrategyTemplate) -> None:
    pprint({
        "template_id": template.meta.template_id,
        "template_name": template.meta.template_name,
        "path_type": template.meta.path_type,
        "parent_template_id": template.meta.parent_template_id,
        "description": template.meta.description,
        "differences_from_reference": template.documentation.differences_from_reference
    })


def print_context(ctx: DemoMarketContext) -> None:
    print_heading(f"MARKET CONTEXT — {ctx.context_id}")
    pprint(asdict(ctx))


def print_result(result: Dict[str, Any]) -> None:
    print_heading(f"SIGNAL — {result['template_id']} — {result['signal_state'].upper()}")
    pprint(result)


# ============================================================
# SECTION 9 — MAIN DEMO EXECUTION
# ============================================================
# This is the visible lesson run.
# Students should watch the sequence:
# - load reference
# - load experiments
# - derive custom profile
# - run all profiles on the same contexts


def main() -> None:
    print_heading("MODULE 4 LESSON 6 — STRATEGY TEMPLATES AND CONFIGS DEMO")
    print("This lesson demonstrates:")
    print("- protected reference strategy template")
    print("- experimental strategy templates")
    print("- safe profile derivation via controlled override")
    print("- template validation before use")
    print("- same engine, different declared profiles")

    # Load reference and experiments
    reference_template = load_template(REFERENCE_TEMPLATE_JSON)
    htf_template = load_template(EXPERIMENTAL_HTF_JSON)
    aggressive_template = load_template(EXPERIMENTAL_AGGRESSIVE_JSON)

    print_heading("REFERENCE TEMPLATE")
    print_template_summary(reference_template)

    print_heading("EXPERIMENTAL TEMPLATES")
    print_template_summary(htf_template)
    print_template_summary(aggressive_template)

    # Safe derived profile from reference
    overrides = {
        "meta.template_id": "derived_reference_quality_v1",
        "meta.template_name": "Derived Reference + Quality Filter V1",
        "meta.version": "1.0.1",
        "meta.parent_template_id": "reference_core_v1",
        "meta.description": "Derived profile using safe override from the protected reference path.",
        "context_rules.use_quality_filter": True,
        "context_rules.quality_score_min": 0.80,
        "documentation.intended_use": "Derived profile to test quality gating against the reference path.",
        "documentation.differences_from_reference": ["Quality filter enabled at 0.80"],
        "documentation.caution_note": "Derived profile. Do not confuse this with the protected reference path."
    }

    derived_template = derive_template(reference_template, overrides)

    print_heading("DERIVED TEMPLATE FROM SAFE OVERRIDE")
    print_template_summary(derived_template)

    templates = [
        reference_template,
        htf_template,
        aggressive_template,
        derived_template
    ]

    contexts = build_demo_contexts()

    for template in templates:
        print_heading(f"RUNNING PROFILE — {template.meta.template_id}")
        for ctx in contexts:
            print_context(ctx)
            result = evaluate_signal(template, ctx)
            print_result(result)

    print_heading("LESSON SUMMARY")
    print("What this lesson proved:")
    print("- Strategy paths can be declared as templates instead of hidden in code")
    print("- The reference path can remain protected and identifiable")
    print("- Experimental profiles can be compared cleanly")
    print("- Safe overrides can derive new profiles without editing the reference directly")
    print("- Validation helps stop bad config from reaching runtime")
    print("- The same engine can run multiple profiles cleanly")


if __name__ == "__main__":
    main()