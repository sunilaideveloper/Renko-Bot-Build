# module10_lesson1_finalize_bot_assembly_matrix.py

"""
MODULE 10 - LESSON 1
Finalise the Bot Assembly Matrix

PURPOSE
-------
This file turns the Bot Assembly Matrix from a worksheet into a validated build blueprint.

By the time students reach Module 10, they have already built:
- data tools
- Renko logic
- feature logic
- strategy logic
- validation tools
- risk logic
- execution logic
- dashboard logic
- operations controls

The problem now is NOT "how do I build another component?"
The problem is:

"Which exact combination of components am I locking into one final reference bot,
and is that combination structurally valid?"

That is what this file solves.

WHAT THIS FILE DOES
-------------------
1. Defines the major architecture layers in the final bot.
2. Defines valid options inside each layer.
3. Defines a reference RENGA Lite build path.
4. Defines an intentionally broken custom build for teaching/demo purposes.
5. Validates:
   - missing layer decisions
   - unknown option selections
   - hard dependencies
   - operational compatibility warnings
6. Produces:
   - console summary
   - machine-readable JSON blueprint
   - markdown assembly report

WHY THIS FILE EXISTS
--------------------
Without this step, students often jump into final assembly by memory.
That usually leads to:
- incompatible combinations
- silent architecture drift
- random module swapping
- a final bot that "looks complete" but is not coherent

This file prevents that by forcing the learner to lock the build properly.

INPUTS
------
This script expects a build selection dictionary covering all major layers.

By default, it runs the reference build:
    reference_renga_lite

Optionally, it can run another build from BUILD_LIBRARY using:
    python module10_lesson1_finalize_bot_assembly_matrix.py --build broken_custom_variant

OUTPUTS
-------
The script creates:
- a console summary
- a JSON blueprint file
- a markdown report file

Those outputs act as the first handoff documents for the capstone build.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple


# ============================================================================
# SECTION 1 - CORE LAYER ORDER
# ----------------------------------------------------------------------------
# This is the final top-down architecture path for the reference bot.
# The order matters because it mirrors the machine:
#
# data -> bricks -> features -> strategy -> validation -> risk -> execution
#      -> dashboard -> operations
#
# Keeping this order fixed prevents the assembly matrix becoming a random list.
# ============================================================================

LAYER_ORDER = [
    "data_layer",
    "renko_engine",
    "feature_pack",
    "strategy",
    "validation_path",
    "risk_logic",
    "execution_mode",
    "dashboard",
    "operations_setup",
]


# ============================================================================
# SECTION 2 - OPTION CATALOG
# ----------------------------------------------------------------------------
# This catalog defines the known options for each layer.
# Each option includes:
# - label: human-readable name
# - purpose: what the option is for
# - output_role: what it contributes to the final bot
#
# This matters because the matrix is not just "a code key".
# The learner needs to understand what each choice means operationally.
# ============================================================================

CATALOG: Dict[str, Dict[str, Dict[str, str]]] = {
    "data_layer": {
        "databento_futures": {
            "label": "Databento Futures Intraday",
            "purpose": "Intraday futures data feed suitable for serious research and supervised paper workflows.",
            "output_role": "Provides structured futures market data with timing suitable for building and monitoring a live-style reference path.",
        },
        "alpaca_equities": {
            "label": "Alpaca Equities Intraday",
            "purpose": "Intraday equity data feed for stock-focused research or paper workflows.",
            "output_role": "Provides equity bars for a stock-oriented variant of the framework.",
        },
        "csv_research_only": {
            "label": "CSV Research Dataset",
            "purpose": "Static research dataset for offline testing and diagnostics.",
            "output_role": "Useful for research, but not suitable as the main feed for a live-style supervised paper path.",
        },
    },
    "renko_engine": {
        "renga_close_only": {
            "label": "RENGA Close-Only Confirmed",
            "purpose": "Builds Renko bricks from confirmed close information in a stable, explicit way.",
            "output_role": "Creates the reference brick stream used by the feature and strategy layers.",
        },
        "renga_tv_confirmed": {
            "label": "RENGA TV-Confirmed Path",
            "purpose": "Simulates a TradingView-style confirmed path using ordered OHLC assumptions.",
            "output_role": "Creates a more specialised Renko path for parity-style or variant work.",
        },
    },
    "feature_pack": {
        "trend_stoch_confirmed": {
            "label": "Trend + Stochastic Confirmed-Brick Pack",
            "purpose": "Measures trend state and stochastic behaviour only on confirmed bricks.",
            "output_role": "Feeds the reference strategy with clean trend and K/D information.",
        },
        "orb_breakout_pack": {
            "label": "ORB Breakout Feature Pack",
            "purpose": "Builds opening-range breakout style features for session-led strategies.",
            "output_role": "Supports breakout logic rather than trend/stochastic cross logic.",
        },
        "mean_reversion_pack": {
            "label": "Mean Reversion Feature Pack",
            "purpose": "Measures stretch, pullback, and reversal-style conditions.",
            "output_role": "Supports a reversal-led strategy path rather than the reference trend path.",
        },
    },
    "strategy": {
        "kd_cross_trend_long_short": {
            "label": "K/D Cross Trend Long-Short",
            "purpose": "Trades K/D cross signals in the direction of the chosen trend filter.",
            "output_role": "This is the reference decision engine for the RENGA Lite path.",
        },
        "orb_breakout_strategy": {
            "label": "Opening Range Breakout Strategy",
            "purpose": "Trades range expansion or breakout behaviour.",
            "output_role": "Requires a breakout-style feature pack and an intraday-aware operating context.",
        },
        "mean_reversion_strategy": {
            "label": "Mean Reversion Strategy",
            "purpose": "Looks for reversal or snap-back conditions after stretch.",
            "output_role": "Requires a mean-reversion feature pack, not the reference trend/stoch pack.",
        },
    },
    "validation_path": {
        "backtest_only": {
            "label": "Backtest Only",
            "purpose": "Runs historical validation without a forward paper step.",
            "output_role": "Gives a quick historical read, but is weaker than the reference validation path.",
        },
        "backtest_plus_walkforward": {
            "label": "Backtest + Walk-Forward Review",
            "purpose": "Combines historical testing with a more disciplined review path.",
            "output_role": "This is the reference validation path for the capstone build.",
        },
        "paper_forward_validation": {
            "label": "Paper Forward Validation",
            "purpose": "Validates the build in a live-style paper workflow.",
            "output_role": "Requires a paper-capable execution path, not research-only execution.",
        },
    },
    "risk_logic": {
        "fixed_fractional": {
            "label": "Fixed Fractional Risk",
            "purpose": "Risks a defined fraction of capital per trade.",
            "output_role": "Keeps the reference bot simple, transparent, and operationally understandable.",
        },
        "vol_scaled_risk": {
            "label": "Volatility-Scaled Risk",
            "purpose": "Adjusts size using volatility-related behaviour.",
            "output_role": "Adds extra sophistication, but also extra interpretation complexity.",
        },
        "capped_notional": {
            "label": "Capped Notional Exposure",
            "purpose": "Caps total notional size rather than using a simple fractional rule alone.",
            "output_role": "Useful where the learner wants hard gross-exposure control.",
        },
    },
    "execution_mode": {
        "research_only": {
            "label": "Research Only",
            "purpose": "Produces research outputs without operational paper routing.",
            "output_role": "Suitable for testing workflows, but not enough for a supervised paper reference run.",
        },
        "paper_alert_router": {
            "label": "Paper Alert Router",
            "purpose": "Routes paper-style trade intent or alerts into an operational review path.",
            "output_role": "This is the reference execution mode for the capstone build.",
        },
        "broker_paper_executor": {
            "label": "Broker Paper Executor",
            "purpose": "Pushes validated paper actions into a broker-style paper execution workflow.",
            "output_role": "More operational, but requires tighter supervision and stronger visibility.",
        },
    },
    "dashboard": {
        "streamlit_operator_dashboard": {
            "label": "Streamlit Operator Dashboard",
            "purpose": "Provides visibility into state, outputs, decisions, and operations.",
            "output_role": "Gives the operator eyes on the machine during supervised runs.",
        },
        "report_only": {
            "label": "Report-Only Output",
            "purpose": "Relies on generated files and logs instead of an operator surface.",
            "output_role": "Lower visibility during active workflows.",
        },
    },
    "operations_setup": {
        "local_manual_review": {
            "label": "Local Manual Review",
            "purpose": "Human-led local review of the build outputs and events.",
            "output_role": "Suitable for controlled research and inspection workflows.",
        },
        "scheduled_batch": {
            "label": "Scheduled Batch Operation",
            "purpose": "Runs on a schedule with less direct real-time supervision.",
            "output_role": "Useful for batch research or repeated routines, but weaker for live-style observation.",
        },
        "live_supervised_session": {
            "label": "Live Supervised Session",
            "purpose": "Run the machine under active operator supervision with visibility and review.",
            "output_role": "This is the reference operations path for the capstone build.",
        },
    },
}


# ============================================================================
# SECTION 3 - BUILD LIBRARY
# ----------------------------------------------------------------------------
# These are example matrix selections.
#
# reference_renga_lite:
#     the default capstone build students should assemble first
#
# broken_custom_variant:
#     an intentionally bad combination used for teaching what "BLOCKED" looks like
# ============================================================================

BUILD_LIBRARY: Dict[str, Dict[str, str]] = {
    "reference_renga_lite": {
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
    "broken_custom_variant": {
        "data_layer": "csv_research_only",
        "renko_engine": "renga_tv_confirmed",
        "feature_pack": "trend_stoch_confirmed",
        "strategy": "orb_breakout_strategy",
        "validation_path": "paper_forward_validation",
        "risk_logic": "vol_scaled_risk",
        "execution_mode": "research_only",
        "dashboard": "report_only",
        "operations_setup": "scheduled_batch",
    },
}


# ============================================================================
# SECTION 4 - RESULT OBJECT
# ----------------------------------------------------------------------------
# Each rule check returns a structured result rather than a loose string.
# This prevents vague output and makes the report easier to explain in trading
# terms as well as engineering terms.
# ============================================================================

@dataclass
class CheckResult:
    category: str
    rule_id: str
    status: str
    message: str
    trading_meaning: str
    action: str


def make_result(
    category: str,
    rule_id: str,
    status: str,
    message: str,
    trading_meaning: str,
    action: str,
) -> CheckResult:
    """Create a structured check result."""
    return CheckResult(
        category=category,
        rule_id=rule_id,
        status=status,
        message=message,
        trading_meaning=trading_meaning,
        action=action,
    )


# ============================================================================
# SECTION 5 - BASIC VALIDATION
# ----------------------------------------------------------------------------
# These checks stop simple but destructive mistakes:
# - missing layers
# - unknown option names
#
# This protects the student from carrying incomplete or misspelled matrix rows
# forward into later assembly lessons.
# ============================================================================

def validate_required_layers(selections: Dict[str, str]) -> List[CheckResult]:
    """Ensure every major architecture layer has one chosen option."""
    results: List[CheckResult] = []

    for layer in LAYER_ORDER:
        if layer not in selections or not selections[layer]:
            results.append(
                make_result(
                    category="structure",
                    rule_id=f"required_{layer}",
                    status="BLOCKED",
                    message=f"Layer '{layer}' has no selected option.",
                    trading_meaning="The bot is not fully specified, so final assembly would rely on guesswork.",
                    action="Choose exactly one option for this layer before moving into config and runner work.",
                )
            )
        else:
            results.append(
                make_result(
                    category="structure",
                    rule_id=f"required_{layer}",
                    status="PASS",
                    message=f"Layer '{layer}' has a selected option.",
                    trading_meaning="This part of the machine is explicitly defined rather than left loose.",
                    action="No action required.",
                )
            )

    return results


def validate_known_options(selections: Dict[str, str]) -> List[CheckResult]:
    """Ensure each selected option actually exists in the known catalog."""
    results: List[CheckResult] = []

    for layer, selected_option in selections.items():
        if layer not in CATALOG:
            results.append(
                make_result(
                    category="structure",
                    rule_id=f"known_layer_{layer}",
                    status="BLOCKED",
                    message=f"Layer '{layer}' is not recognised by the catalog.",
                    trading_meaning="The build contains an undefined architecture layer, so the machine cannot be validated cleanly.",
                    action="Remove or rename the layer so it matches the known architecture.",
                )
            )
            continue

        if selected_option not in CATALOG[layer]:
            results.append(
                make_result(
                    category="structure",
                    rule_id=f"known_option_{layer}",
                    status="BLOCKED",
                    message=f"Option '{selected_option}' is not recognised in layer '{layer}'.",
                    trading_meaning="The learner has selected a path the validator cannot map to a known interface or operating assumption.",
                    action="Replace it with a valid catalog option or add it properly to the architecture first.",
                )
            )
        else:
            results.append(
                make_result(
                    category="structure",
                    rule_id=f"known_option_{layer}",
                    status="PASS",
                    message=f"Option '{selected_option}' is valid for layer '{layer}'.",
                    trading_meaning="This layer uses a known component path with a defined role in the machine.",
                    action="No action required.",
                )
            )

    return results


# ============================================================================
# SECTION 6 - HARD DEPENDENCY RULES
# ----------------------------------------------------------------------------
# These are not preferences.
# If these fail, the matrix is structurally wrong and must not be locked.
#
# Examples:
# - strategy/feature mismatch
# - validation requiring paper-capable execution
# - execution style being impossible with research-only CSV data
# ============================================================================

def validate_dependencies(selections: Dict[str, str]) -> List[CheckResult]:
    """Check hard structural rules that must pass for a build to be lockable."""
    results: List[CheckResult] = []

    strategy = selections.get("strategy")
    feature_pack = selections.get("feature_pack")
    validation_path = selections.get("validation_path")
    execution_mode = selections.get("execution_mode")
    data_layer = selections.get("data_layer")
    operations_setup = selections.get("operations_setup")

    strategy_feature_requirements = {
        "kd_cross_trend_long_short": "trend_stoch_confirmed",
        "orb_breakout_strategy": "orb_breakout_pack",
        "mean_reversion_strategy": "mean_reversion_pack",
    }

    required_feature = strategy_feature_requirements.get(strategy)
    if required_feature is not None:
        if feature_pack == required_feature:
            results.append(
                make_result(
                    category="dependency",
                    rule_id="strategy_feature_alignment",
                    status="PASS",
                    message=f"Strategy '{strategy}' is correctly paired with feature pack '{feature_pack}'.",
                    trading_meaning="The decision engine is receiving the kind of information it was built to interpret.",
                    action="No action required.",
                )
            )
        else:
            results.append(
                make_result(
                    category="dependency",
                    rule_id="strategy_feature_alignment",
                    status="BLOCKED",
                    message=f"Strategy '{strategy}' requires feature pack '{required_feature}', but the matrix selected '{feature_pack}'.",
                    trading_meaning="Signals would be based on the wrong analytical inputs, so the strategy path is structurally broken.",
                    action="Select the correct feature pack or change the strategy.",
                )
            )

    if validation_path == "paper_forward_validation":
        if execution_mode in {"paper_alert_router", "broker_paper_executor"}:
            results.append(
                make_result(
                    category="dependency",
                    rule_id="paper_validation_execution",
                    status="PASS",
                    message="Paper forward validation is paired with a paper-capable execution mode.",
                    trading_meaning="The build can actually push trade intent through a live-style paper workflow.",
                    action="No action required.",
                )
            )
        else:
            results.append(
                make_result(
                    category="dependency",
                    rule_id="paper_validation_execution",
                    status="BLOCKED",
                    message="Paper forward validation requires a paper-capable execution mode, but the build is still research-only.",
                    trading_meaning="The learner is claiming to validate forward in paper, but the machine has no paper path to carry the signal into operation.",
                    action="Switch execution_mode to 'paper_alert_router' or 'broker_paper_executor', or lower the validation path.",
                )
            )

    if execution_mode in {"paper_alert_router", "broker_paper_executor"}:
        if data_layer in {"databento_futures", "alpaca_equities"}:
            results.append(
                make_result(
                    category="dependency",
                    rule_id="execution_data_feed",
                    status="PASS",
                    message="The selected paper execution path is backed by an intraday data feed.",
                    trading_meaning="The machine has a feed capable of supporting a live-style monitored workflow.",
                    action="No action required.",
                )
            )
        else:
            results.append(
                make_result(
                    category="dependency",
                    rule_id="execution_data_feed",
                    status="BLOCKED",
                    message="Paper-capable execution cannot be built on a research-only CSV feed.",
                    trading_meaning="A static offline dataset cannot act as the main market feed for a supervised paper workflow.",
                    action="Use Databento or Alpaca for the data layer, or downgrade execution to research-only.",
                )
            )

    if execution_mode == "broker_paper_executor":
        if operations_setup == "live_supervised_session":
            results.append(
                make_result(
                    category="dependency",
                    rule_id="broker_execution_supervision",
                    status="PASS",
                    message="Broker-style paper execution is correctly paired with live supervised operations.",
                    trading_meaning="The most operational path in the matrix is being run with the strongest supervision path.",
                    action="No action required.",
                )
            )
        else:
            results.append(
                make_result(
                    category="dependency",
                    rule_id="broker_execution_supervision",
                    status="BLOCKED",
                    message="Broker-style paper execution requires live supervised operations.",
                    trading_meaning="This execution path is too operational to be left in a loose or delayed supervision model.",
                    action="Set operations_setup to 'live_supervised_session' or reduce execution_mode.",
                )
            )

    return results


# ============================================================================
# SECTION 7 - COMPATIBILITY WARNINGS
# ----------------------------------------------------------------------------
# These checks do NOT always stop the build.
# They highlight combinations that are technically possible but operationally weak,
# harder to supervise, or less suitable for the capstone reference path.
#
# This is what separates "can run" from "is a good build decision".
# ============================================================================

def validate_compatibility(selections: Dict[str, str]) -> List[CheckResult]:
    """Check softer compatibility conditions and operator-quality warnings."""
    results: List[CheckResult] = []

    execution_mode = selections.get("execution_mode")
    dashboard = selections.get("dashboard")
    operations_setup = selections.get("operations_setup")
    validation_path = selections.get("validation_path")
    renko_engine = selections.get("renko_engine")
    strategy = selections.get("strategy")
    risk_logic = selections.get("risk_logic")

    if execution_mode == "research_only" and operations_setup == "live_supervised_session":
        results.append(
            make_result(
                category="compatibility",
                rule_id="research_only_live_supervision",
                status="WARN",
                message="Research-only execution paired with live supervised operations may be overbuilt for the task.",
                trading_meaning="The operator is giving real-time attention to a workflow that is not actually routing paper actions.",
                action="Either accept the heavier supervision model consciously or simplify the operations setup.",
            )
        )
    else:
        results.append(
            make_result(
                category="compatibility",
                rule_id="research_only_live_supervision",
                status="PASS",
                message="Execution mode and supervision level are not in obvious tension.",
                trading_meaning="The operating style is broadly aligned with the machine's level of action.",
                action="No action required.",
            )
        )

    if execution_mode in {"paper_alert_router", "broker_paper_executor"} and dashboard == "report_only":
        results.append(
            make_result(
                category="compatibility",
                rule_id="paper_execution_visibility",
                status="WARN",
                message="A paper execution path with report-only visibility reduces operator awareness during active workflow.",
                trading_meaning="The bot may be capable of paper actions, but the operator has weak real-time visibility into state and events.",
                action="Prefer 'streamlit_operator_dashboard' for the capstone reference path.",
            )
        )
    else:
        results.append(
            make_result(
                category="compatibility",
                rule_id="paper_execution_visibility",
                status="PASS",
                message="Visibility level is acceptable for the selected execution path.",
                trading_meaning="The operator has a sensible level of monitoring for this machine style.",
                action="No action required.",
            )
        )

    if validation_path == "backtest_only" and execution_mode in {"paper_alert_router", "broker_paper_executor"}:
        results.append(
            make_result(
                category="compatibility",
                rule_id="thin_validation_for_operational_path",
                status="WARN",
                message="A more operational execution path is paired with only backtest-level validation.",
                trading_meaning="The machine is being prepared for supervised paper action without the stronger confidence of walk-forward or forward paper validation.",
                action="Prefer 'backtest_plus_walkforward' or 'paper_forward_validation'.",
            )
        )
    else:
        results.append(
            make_result(
                category="compatibility",
                rule_id="thin_validation_for_operational_path",
                status="PASS",
                message="Validation depth is reasonable relative to the execution path.",
                trading_meaning="The confidence-building process is proportionate to the way the machine will be used.",
                action="No action required.",
            )
        )

    if renko_engine == "renga_tv_confirmed" and strategy == "orb_breakout_strategy":
        results.append(
            make_result(
                category="compatibility",
                rule_id="tv_confirmed_orb_complexity",
                status="WARN",
                message="TV-confirmed Renko paired with ORB breakout adds extra interpretation complexity.",
                trading_meaning="This does not automatically break the system, but it makes the breakout path less clean and less ideal for the reference build.",
                action="Use the reference close-only Renko path unless there is a strong documented reason not to.",
            )
        )
    else:
        results.append(
            make_result(
                category="compatibility",
                rule_id="tv_confirmed_orb_complexity",
                status="PASS",
                message="Renko construction path is not creating obvious extra complexity for the chosen strategy.",
                trading_meaning="The price-representation logic is broadly aligned with the trading logic.",
                action="No action required.",
            )
        )

    if risk_logic == "vol_scaled_risk" and operations_setup == "scheduled_batch":
        results.append(
            make_result(
                category="compatibility",
                rule_id="vol_risk_batch_review",
                status="WARN",
                message="Volatility-scaled risk inside a scheduled batch workflow can be harder to interpret and supervise.",
                trading_meaning="The sizing logic is more adaptive, but the operator may have weaker visibility into how and why size changed.",
                action="Use stronger visibility and review discipline, or choose simpler fixed fractional risk for the reference path.",
            )
        )
    else:
        results.append(
            make_result(
                category="compatibility",
                rule_id="vol_risk_batch_review",
                status="PASS",
                message="Risk logic and operations style are reasonably aligned.",
                trading_meaning="The way the machine sizes positions fits the way the operator plans to supervise it.",
                action="No action required.",
            )
        )

    return results


# ============================================================================
# SECTION 8 - BUILD ROWS FOR REPORTING
# ----------------------------------------------------------------------------
# This turns the selections into an ordered matrix table with human-readable
# descriptions. That matters because the learner needs an actual blueprint,
# not just a dictionary dump.
# ============================================================================

def build_matrix_rows(selections: Dict[str, str]) -> List[Dict[str, str]]:
    """Create ordered human-readable matrix rows for reporting."""
    rows: List[Dict[str, str]] = []

    for layer in LAYER_ORDER:
        option_key = selections.get(layer, "")
        option_info = CATALOG.get(layer, {}).get(option_key, {})

        rows.append(
            {
                "layer": layer,
                "selected_option": option_key,
                "label": option_info.get("label", "UNKNOWN"),
                "purpose": option_info.get("purpose", "Unknown purpose."),
                "output_role": option_info.get("output_role", "Unknown output role."),
            }
        )

    return rows


# ============================================================================
# SECTION 9 - OVERALL BUILD STATUS
# ----------------------------------------------------------------------------
# The matrix needs a final judgement:
# - PASS      -> safe to lock
# - WARN      -> usable, but provisional
# - BLOCKED   -> do not carry forward
#
# We also assign a lock state because this lesson is specifically about
# finalising the matrix rather than merely inspecting it.
# ============================================================================

def determine_overall_status(checks: List[CheckResult]) -> Tuple[str, str, Dict[str, int]]:
    """Calculate final build status and lock state from the rule results."""
    counts = {"PASS": 0, "WARN": 0, "BLOCKED": 0}

    for check in checks:
        counts[check.status] = counts.get(check.status, 0) + 1

    if counts["BLOCKED"] > 0:
        return "BLOCKED", "NOT_LOCKED", counts

    if counts["WARN"] > 0:
        return "WARN", "PROVISIONAL", counts

    return "PASS", "LOCKED", counts


# ============================================================================
# SECTION 10 - BLUEPRINT ASSEMBLY
# ----------------------------------------------------------------------------
# This is the final structured object that later lessons can inherit from.
# It includes:
# - the selected matrix rows
# - rule outputs
# - final status
# - timestamped metadata
#
# This becomes the first capstone handoff document.
# ============================================================================

def assemble_blueprint(build_name: str, selections: Dict[str, str]) -> Dict[str, object]:
    """Validate the matrix and assemble the final blueprint object."""
    structure_checks = validate_required_layers(selections) + validate_known_options(selections)
    dependency_checks = validate_dependencies(selections)
    compatibility_checks = validate_compatibility(selections)

    all_checks = structure_checks + dependency_checks + compatibility_checks
    final_status, lock_status, counts = determine_overall_status(all_checks)

    blueprint = {
        "blueprint_name": build_name,
        "generated_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        "architecture_order": LAYER_ORDER,
        "selections": selections,
        "matrix_rows": build_matrix_rows(selections),
        "structure_checks": [asdict(x) for x in structure_checks],
        "dependency_checks": [asdict(x) for x in dependency_checks],
        "compatibility_checks": [asdict(x) for x in compatibility_checks],
        "final_status": final_status,
        "lock_status": lock_status,
        "status_counts": counts,
    }

    return blueprint


# ============================================================================
# SECTION 11 - MARKDOWN REPORT GENERATION
# ----------------------------------------------------------------------------
# The markdown report exists so the learner has a clean human-readable handoff
# document rather than just console text.
#
# This is important for:
# - capstone reporting
# - PDF export
# - review before moving into Lesson 2
# ============================================================================

def format_check_markdown(checks: List[Dict[str, str]]) -> str:
    """Render a markdown table for a list of checks."""
    lines = [
        "| Category | Rule ID | Status | Message | Trading Meaning | Action |",
        "|---|---|---|---|---|---|",
    ]

    for item in checks:
        lines.append(
            f"| {item['category']} | {item['rule_id']} | {item['status']} | "
            f"{item['message']} | {item['trading_meaning']} | {item['action']} |"
        )

    return "\n".join(lines)


def generate_markdown_report(blueprint: Dict[str, object]) -> str:
    """Create a human-readable markdown report from the blueprint."""
    rows = blueprint["matrix_rows"]
    structure_checks = blueprint["structure_checks"]
    dependency_checks = blueprint["dependency_checks"]
    compatibility_checks = blueprint["compatibility_checks"]

    matrix_lines = [
        "| Layer | Selected Option | Label | Purpose | Output Role |",
        "|---|---|---|---|---|",
    ]
    for row in rows:
        matrix_lines.append(
            f"| {row['layer']} | {row['selected_option']} | {row['label']} | "
            f"{row['purpose']} | {row['output_role']} |"
        )

    report = f"""# Module 10 Lesson 1 - Final Bot Assembly Matrix Report

## Build Summary
- **Blueprint name:** {blueprint['blueprint_name']}
- **Generated at:** {blueprint['generated_at']}
- **Final status:** {blueprint['final_status']}
- **Lock status:** {blueprint['lock_status']}
- **PASS count:** {blueprint['status_counts']['PASS']}
- **WARN count:** {blueprint['status_counts']['WARN']}
- **BLOCKED count:** {blueprint['status_counts']['BLOCKED']}

## Final Matrix
{chr(10).join(matrix_lines)}

## Structure Checks
{format_check_markdown(structure_checks)}

## Dependency Checks
{format_check_markdown(dependency_checks)}

## Compatibility Checks
{format_check_markdown(compatibility_checks)}

## Operational Interpretation
- **PASS + LOCKED** means the build is coherent enough to move into config and runner assembly.
- **WARN + PROVISIONAL** means the build may still run, but it contains a weakness, complexity, or visibility issue that should be explained before continuing.
- **BLOCKED + NOT_LOCKED** means the build should not move into final assembly yet.

## Lesson 1 Decision Outcome
This report is the first capstone handoff document. It freezes the selected architecture path and records whether the machine is ready to move into Module 10 Lesson 2.
"""
    return report


# ============================================================================
# SECTION 12 - OUTPUT SAVING
# ----------------------------------------------------------------------------
# Files are saved to a timestamped output folder so the learner has a real
# artefact from the lesson rather than only terminal text.
# ============================================================================

def save_outputs(blueprint: Dict[str, object]) -> Path:
    """Save JSON blueprint and markdown report to a timestamped folder."""
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    safe_name = blueprint["blueprint_name"].replace(" ", "_")
    output_dir = Path("outputs") / "module10_lesson1" / f"{timestamp}_{safe_name}"
    output_dir.mkdir(parents=True, exist_ok=True)

    json_path = output_dir / "final_bot_blueprint.json"
    md_path = output_dir / "assembly_matrix_report.md"

    json_path.write_text(json.dumps(blueprint, indent=2), encoding="utf-8")
    md_path.write_text(generate_markdown_report(blueprint), encoding="utf-8")

    return output_dir


# ============================================================================
# SECTION 13 - CONSOLE OUTPUT
# ----------------------------------------------------------------------------
# The console view gives an immediate commissioning-style summary.
# This is designed to be easy to explain on camera:
# - what was selected
# - what passed
# - what warned
# - what blocked
# - whether the matrix is actually locked
# ============================================================================

def print_console_summary(blueprint: Dict[str, object], output_dir: Path) -> None:
    """Print a clean summary of the assembly result."""
    print("\n" + "=" * 78)
    print("MODULE 10 - LESSON 1 | FINAL BOT ASSEMBLY MATRIX")
    print("=" * 78)

    print(f"Blueprint name : {blueprint['blueprint_name']}")
    print(f"Generated at   : {blueprint['generated_at']}")
    print(f"Final status   : {blueprint['final_status']}")
    print(f"Lock status    : {blueprint['lock_status']}")
    print()

    print("SELECTED MATRIX")
    print("-" * 78)
    for row in blueprint["matrix_rows"]:
        print(f"{row['layer']:18s} -> {row['selected_option']} ({row['label']})")
    print()

    print("STATUS COUNTS")
    print("-" * 78)
    counts = blueprint["status_counts"]
    print(f"PASS    : {counts['PASS']}")
    print(f"WARN    : {counts['WARN']}")
    print(f"BLOCKED : {counts['BLOCKED']}")
    print()

    print("CHECK DETAILS")
    print("-" * 78)
    for section_name in ["structure_checks", "dependency_checks", "compatibility_checks"]:
        print(f"\n{section_name.upper()}")
        for check in blueprint[section_name]:
            print(
                f"[{check['status']}] {check['rule_id']} :: {check['message']}"
            )

    print("\nOUTPUT FILES")
    print("-" * 78)
    print(f"Saved to: {output_dir.resolve()}")
    print(f"- {output_dir / 'final_bot_blueprint.json'}")
    print(f"- {output_dir / 'assembly_matrix_report.md'}")

    print("\nINTERPRETATION")
    print("-" * 78)
    if blueprint["final_status"] == "PASS":
        print("The matrix is clean. This build can move into Lesson 2 config and runner assembly.")
    elif blueprint["final_status"] == "WARN":
        print("The build is provisionally usable, but some choices weaken clarity, supervision, or fit.")
    else:
        print("The build is blocked. Do not move into assembly until the blocked rules are resolved.")

    print("=" * 78 + "\n")


# ============================================================================
# SECTION 14 - ARGUMENTS
# ----------------------------------------------------------------------------
# The default behaviour is simple:
#     python module10_lesson1_finalize_bot_assembly_matrix.py
#
# Optional:
#     python module10_lesson1_finalize_bot_assembly_matrix.py --build broken_custom_variant
#
# This gives the instructor a clean reference run and a clean failure demo.
# ============================================================================

def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Validate and finalise the Bot Assembly Matrix."
    )
    parser.add_argument(
        "--build",
        default="reference_renga_lite",
        choices=sorted(BUILD_LIBRARY.keys()),
        help="Which build selection to validate.",
    )
    return parser.parse_args()


# ============================================================================
# SECTION 15 - MAIN
# ----------------------------------------------------------------------------
# This is the commissioning entry point for the lesson.
# It:
# - selects a build
# - validates the matrix
# - saves the handoff outputs
# - prints the final summary
# ============================================================================

def main() -> None:
    """Run the final matrix validation workflow."""
    args = parse_args()

    build_name = args.build
    selections = BUILD_LIBRARY[build_name]

    blueprint = assemble_blueprint(build_name=build_name, selections=selections)
    output_dir = save_outputs(blueprint)
    print_console_summary(blueprint, output_dir)


if __name__ == "__main__":
    main()