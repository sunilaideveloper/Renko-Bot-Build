from __future__ import annotations

"""
M5L7_update_bot_assembly_matrix.py

Lesson purpose:
- Formalise the Module 5 research and backtest layer in the Bot Assembly Matrix
- Record the actual choices the learner has made
- Standardise the worksheet structure for later module handoff
- Produce a matrix summary row, readable summary, and readiness checkpoint

This lesson does NOT build another backtest engine.
It records the research decisions already chosen in Module 5.
"""

from dataclasses import dataclass, asdict, field
from typing import List, Dict, Any
import json
import pandas as pd


# ============================================================
# SECTION 1 — DEFINE THE MODULE 5 WORKSHEET SCHEMA
# ============================================================

@dataclass
class Module5AssemblyRecord:
    """
    Formal record for the Module 5 research layer.

    This is the worksheet structure the learner should complete
    once the research layer has actually been built and reviewed.
    """

    module_name: str
    layer_name: str

    # Core research path choices
    fast_backtest_path: str
    event_driven_validation_path: str

    # Review and measurement choices
    metrics_tracked: List[str] = field(default_factory=list)
    trade_log_format: str = ""
    result_view_format: str = ""

    # Optional extensions
    optional_robustness_tools: List[str] = field(default_factory=list)
    optional_distribution_tools: List[str] = field(default_factory=list)

    # Forward planning
    planned_extension_path: List[str] = field(default_factory=list)

    # Layer maturity notes
    reference_status: str = ""
    comments: str = ""


def build_module5_schema_table() -> pd.DataFrame:
    """
    Create a human-readable worksheet schema table.

    This is not the chosen record yet.
    It is the field map that explains what the Module 5 worksheet contains.
    """
    rows = [
        {"field_name": "module_name", "purpose": "The module identifier for this layer."},
        {"field_name": "layer_name", "purpose": "The architectural name of the layer."},
        {"field_name": "fast_backtest_path", "purpose": "The selected fast research backtest path."},
        {"field_name": "event_driven_validation_path", "purpose": "The selected event-driven validation path."},
        {"field_name": "metrics_tracked", "purpose": "The core metrics used to judge research output."},
        {"field_name": "trade_log_format", "purpose": "The chosen trade-log structure used by the review layer."},
        {"field_name": "result_view_format", "purpose": "The chosen result-view / review-output structure."},
        {"field_name": "optional_robustness_tools", "purpose": "Any optional robustness extensions chosen."},
        {"field_name": "optional_distribution_tools", "purpose": "Any optional distribution-thinking tools chosen."},
        {"field_name": "planned_extension_path", "purpose": "Any next-step extension ideas planned for later."},
        {"field_name": "reference_status", "purpose": "Whether the current research path is reference, optional, or mixed."},
        {"field_name": "comments", "purpose": "Extra implementation notes or handoff notes."},
    ]
    return pd.DataFrame(rows)


# ============================================================
# SECTION 2 — BUILD THE SELECTED MODULE 5 RESEARCH RECORD
# ============================================================

def build_reference_module5_record() -> Module5AssemblyRecord:
    """
    Build the reference Module 5 worksheet entry.

    These values match the reference teaching path established in Module 5:
    - fast backtest path
    - event-driven validation path
    - practical metrics
    - clean logs and result views
    - optional robustness and distribution extensions
    """
    return Module5AssemblyRecord(
        module_name="Module 5",
        layer_name="Research and Backtest Layer",
        fast_backtest_path=(
            "Transparent in-house fast research backtest using vectorised signal construction, "
            "explicit trade extraction, practical metrics, and rapid parameter testing."
        ),
        event_driven_validation_path=(
            "Transparent in-house event-driven validation path using state-based simulation, "
            "signal-to-risk-to-order-to-fill sequencing, delayed fills, and lifecycle-aware logging."
        ),
        metrics_tracked=[
            "total_trades",
            "wins",
            "losses",
            "win_rate_pct",
            "gross_profit",
            "gross_loss",
            "net_pnl_points",
            "average_trade",
            "average_winner",
            "average_loser",
            "profit_factor",
            "expectancy",
            "best_trade",
            "worst_trade",
            "max_drawdown",
            "max_drawdown_duration",
            "average_holding_period",
            "longest_losing_streak",
        ],
        trade_log_format=(
            "Structured trade log including trade_id, path_type, direction, entry_time, exit_time, "
            "entry_price, exit_price, holding_period, gross_pnl, net_pnl, entry_reason, exit_reason, and notes."
        ),
        result_view_format=(
            "Clean result-review layer including summary metrics, equity curve, drawdown view, grouped trade summary, "
            "event log review, and readable operator verdict."
        ),
        optional_robustness_tools=[
            "walk_forward_testing",
            "parameter_stability_review",
            "neighbourhood_support_check",
            "regime_sensitivity_review",
            "overfitting_warning_scan",
        ],
        optional_distribution_tools=[
            "shuffled_path_simulations",
            "bootstrap_resampled_paths",
            "terminal_outcome_percentiles",
            "drawdown_percentiles",
            "losing_streak_percentiles",
            "distribution_verdict_summary",
        ],
        planned_extension_path=[
            "portfolio_simulation",
            "strategy_blending",
            "rebalancing_logic",
            "deeper robustness scans using broader data",
        ],
        reference_status="REFERENCE_CORE_PLUS_OPTIONAL_EXTENSIONS",
        comments=(
            "Module 5 reference path is complete. Optional robustness and distribution tools are available "
            "but are not required for the minimum viable research layer."
        ),
    )


# ============================================================
# SECTION 3 — STANDARDISE CATALOG TABLES FROM THE RECORD
# ============================================================

def build_metrics_catalog(record: Module5AssemblyRecord) -> pd.DataFrame:
    """
    Convert the selected metric list into a clean catalog table.
    """
    rows = [{"metric_name": metric, "selected_for_module_5": True} for metric in record.metrics_tracked]
    return pd.DataFrame(rows)


def build_log_and_view_table(record: Module5AssemblyRecord) -> pd.DataFrame:
    """
    Create a clean summary of the selected log and result-view structure.
    """
    rows = [
        {
            "component_type": "trade_log_format",
            "selection": record.trade_log_format,
        },
        {
            "component_type": "result_view_format",
            "selection": record.result_view_format,
        },
    ]
    return pd.DataFrame(rows)


def build_optional_tools_table(record: Module5AssemblyRecord) -> pd.DataFrame:
    """
    Standardise optional robustness and distribution choices.
    """
    rows: List[Dict[str, Any]] = []

    for tool in record.optional_robustness_tools:
        rows.append(
            {
                "extension_group": "optional_robustness_tools",
                "tool_name": tool,
                "selected": True,
            }
        )

    for tool in record.optional_distribution_tools:
        rows.append(
            {
                "extension_group": "optional_distribution_tools",
                "tool_name": tool,
                "selected": True,
            }
        )

    return pd.DataFrame(rows)


def build_planned_extension_table(record: Module5AssemblyRecord) -> pd.DataFrame:
    """
    Standardise future planned extension ideas.
    """
    rows = [{"planned_extension": item, "planned": True} for item in record.planned_extension_path]
    return pd.DataFrame(rows)


# ============================================================
# SECTION 4 — BUILD THE MATRIX SUMMARY ROW
# ============================================================

def build_matrix_summary_row(record: Module5AssemblyRecord) -> pd.DataFrame:
    """
    Produce a one-row Bot Assembly Matrix summary entry.

    This is the compact version of the Module 5 worksheet that later modules
    can reference quickly.
    """
    summary_row = {
        "module_name": record.module_name,
        "layer_name": record.layer_name,
        "fast_backtest_path_selected": "YES",
        "event_driven_validation_selected": "YES",
        "metrics_catalog_selected": "YES",
        "trade_log_format_declared": "YES",
        "result_view_format_declared": "YES",
        "optional_robustness_tools_count": len(record.optional_robustness_tools),
        "optional_distribution_tools_count": len(record.optional_distribution_tools),
        "planned_extension_count": len(record.planned_extension_path),
        "reference_status": record.reference_status,
    }
    return pd.DataFrame([summary_row])


# ============================================================
# SECTION 5 — BUILD A READABLE RESEARCH SUMMARY
# ============================================================

def build_readable_research_summary(record: Module5AssemblyRecord) -> pd.DataFrame:
    """
    Turn the raw worksheet record into a readable summary.

    This is designed for a human operator or for later module handoff.
    """
    rows = [
        {
            "summary_area": "FAST_PATH",
            "summary_text": f"Selected fast backtest path: {record.fast_backtest_path}",
        },
        {
            "summary_area": "EVENT_DRIVEN_PATH",
            "summary_text": f"Selected event-driven validation path: {record.event_driven_validation_path}",
        },
        {
            "summary_area": "METRICS",
            "summary_text": f"Core tracked metrics: {', '.join(record.metrics_tracked)}",
        },
        {
            "summary_area": "TRADE_LOG",
            "summary_text": f"Trade log structure: {record.trade_log_format}",
        },
        {
            "summary_area": "RESULT_VIEW",
            "summary_text": f"Result view structure: {record.result_view_format}",
        },
        {
            "summary_area": "OPTIONAL_TOOLS",
            "summary_text": (
                f"Robustness tools: {', '.join(record.optional_robustness_tools)} | "
                f"Distribution tools: {', '.join(record.optional_distribution_tools)}"
            ),
        },
        {
            "summary_area": "EXTENSIONS",
            "summary_text": f"Planned extension path: {', '.join(record.planned_extension_path)}",
        },
        {
            "summary_area": "COMMENTS",
            "summary_text": record.comments,
        },
    ]
    return pd.DataFrame(rows)


# ============================================================
# SECTION 6 — BUILD A RESEARCH READINESS CHECKPOINT
# ============================================================

def build_research_readiness_checkpoint(record: Module5AssemblyRecord) -> pd.DataFrame:
    """
    Produce a simple module-level readiness checkpoint.

    This is NOT the full Module 6 risk engine.
    It is a handoff check that asks whether the Module 5 research layer
    is declared clearly enough to move toward formal risk control.
    """
    checks = [
        {
            "checkpoint_item": "fast_backtest_path_declared",
            "passed": bool(record.fast_backtest_path.strip()),
            "reason": "Fast research path has been explicitly selected.",
        },
        {
            "checkpoint_item": "event_driven_path_declared",
            "passed": bool(record.event_driven_validation_path.strip()),
            "reason": "Event-driven validation path has been explicitly selected.",
        },
        {
            "checkpoint_item": "metrics_declared",
            "passed": len(record.metrics_tracked) > 0,
            "reason": "The research layer has an explicit tracked metrics catalog.",
        },
        {
            "checkpoint_item": "trade_log_declared",
            "passed": bool(record.trade_log_format.strip()),
            "reason": "Trade log structure has been declared.",
        },
        {
            "checkpoint_item": "result_view_declared",
            "passed": bool(record.result_view_format.strip()),
            "reason": "Result review format has been declared.",
        },
        {
            "checkpoint_item": "reference_status_declared",
            "passed": bool(record.reference_status.strip()),
            "reason": "Reference status has been declared.",
        },
    ]

    checkpoint_df = pd.DataFrame(checks)
    all_passed = bool(checkpoint_df["passed"].all())

    overall_row = pd.DataFrame(
        [
            {
                "checkpoint_item": "overall_module_5_research_readiness",
                "passed": all_passed,
                "reason": (
                    "Module 5 research layer is declared clearly enough to move toward formal risk control."
                    if all_passed
                    else "Module 5 research layer is still too vague and needs clearer declaration before handoff."
                ),
            }
        ]
    )

    return pd.concat([checkpoint_df, overall_row], ignore_index=True)


# ============================================================
# SECTION 7 — BUILD EXPORT-READY WORKSHEET TABLES
# ============================================================

def build_export_ready_tables(record: Module5AssemblyRecord) -> Dict[str, pd.DataFrame]:
    """
    Create all major worksheet outputs in one place.

    This gives the learner a clean export-ready bundle.
    """
    return {
        "module5_schema_table": build_module5_schema_table(),
        "module5_selected_record_table": pd.DataFrame([asdict(record)]),
        "module5_metrics_catalog": build_metrics_catalog(record),
        "module5_log_and_view_table": build_log_and_view_table(record),
        "module5_optional_tools_table": build_optional_tools_table(record),
        "module5_planned_extension_table": build_planned_extension_table(record),
        "module5_matrix_summary_row": build_matrix_summary_row(record),
        "module5_readable_summary": build_readable_research_summary(record),
        "module5_readiness_checkpoint": build_research_readiness_checkpoint(record),
    }


def print_table(title: str, df: pd.DataFrame) -> None:
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)
    print(df.to_string(index=False))


# ============================================================
# SECTION 8 — PRESENT THE LESSON OUTPUT CLEANLY
# ============================================================

def main() -> None:
    record = build_reference_module5_record()
    export_tables = build_export_ready_tables(record)

    print("\n" + "=" * 100)
    print("MODULE 5 LESSON 7 — UPDATE THE BOT ASSEMBLY MATRIX")
    print("=" * 100)
    print("This lesson formalises the research and backtest layer inside the Bot Assembly Matrix.")
    print("It does not build more backtest logic.")
    print("It records the research decisions that have already been chosen.")

    print_table("MODULE 5 WORKSHEET SCHEMA", export_tables["module5_schema_table"])
    print_table("SELECTED MODULE 5 RESEARCH RECORD", export_tables["module5_selected_record_table"])
    print_table("METRICS CATALOG", export_tables["module5_metrics_catalog"])
    print_table("LOG AND RESULT-VIEW DECLARATIONS", export_tables["module5_log_and_view_table"])
    print_table("OPTIONAL EXTENSION DECLARATIONS", export_tables["module5_optional_tools_table"])
    print_table("PLANNED EXTENSION PATH", export_tables["module5_planned_extension_table"])
    print_table("BOT ASSEMBLY MATRIX SUMMARY ROW", export_tables["module5_matrix_summary_row"])
    print_table("READABLE RESEARCH SUMMARY", export_tables["module5_readable_summary"])
    print_table("RESEARCH READINESS CHECKPOINT", export_tables["module5_readiness_checkpoint"])

    print("\n" + "=" * 100)
    print("JSON PREVIEW OF SELECTED RECORD")
    print("=" * 100)
    print(json.dumps(asdict(record), indent=2))

    print("\n" + "=" * 100)
    print("LESSON 7 CONCLUSION")
    print("=" * 100)
    print("The Module 5 research layer is now formally declared.")
    print("The fast path, event-driven path, metrics, logs, result views, and optional extensions are all recorded explicitly.")
    print("That gives the next module a clean handoff instead of a pile of implied assumptions.")
    print("This is what turns Module 5 from a set of lessons into a declared architectural layer.")


if __name__ == "__main__":
    main()