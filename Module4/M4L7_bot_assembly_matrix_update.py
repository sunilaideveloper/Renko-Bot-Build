"""
M4L7_bot_assembly_matrix_update.py

Module 4, Lesson 7
Update the Bot Assembly Matrix

Purpose of this lesson file:
- Record the actual strategy decisions chosen in Module 4
- Build a clean Bot Assembly Matrix record for the strategy layer
- Separate active reference-path choices from planned extension paths
- Produce a readable worksheet-style summary
- Export a structured JSON-style matrix record

This file is intentionally focused on declaration and handoff.
It is NOT a new strategy lesson.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict, field
from pprint import pprint
from typing import List, Dict, Any


# ============================================================
# SECTION 1 — MATRIX SCHEMA
# ============================================================
# This section defines the Bot Assembly Matrix structure for the
# Module 4 strategy layer.
#
# The goal is to capture the chosen architecture clearly enough
# that later modules do not have to guess what was selected.


@dataclass
class MatrixMeta:
    """
    Top-level worksheet metadata.
    """
    module_name: str
    module_number: int
    worksheet_name: str
    update_purpose: str


@dataclass
class StrategyFrameworkRecord:
    """
    Record the chosen strategy framework.
    """
    framework_name: str
    framework_type: str
    signal_object_style: str
    entry_exit_structure: str
    audit_style: str


@dataclass
class ReferenceStrategyRecord:
    """
    Record the chosen reference strategy path.
    """
    strategy_name: str
    strategy_style: str
    core_logic_summary: List[str]
    long_entry_summary: List[str]
    short_entry_summary: List[str]


@dataclass
class LifecycleRecord:
    """
    Record lifecycle choices made in Module 4.
    """
    exit_rules: List[str]
    invalidation_logic: List[str]
    lifecycle_management_summary: List[str]


@dataclass
class ContextRecord:
    """
    Record optional context choices.
    """
    active_reference_context_filters: List[str]
    inactive_but_available_context_filters: List[str]
    context_architecture_note: str


@dataclass
class SignalSchemaRecord:
    """
    Record the strategy signal structure.
    """
    signal_states: List[str]
    required_signal_fields: List[str]
    schema_note: str


@dataclass
class ConfigRecord:
    """
    Record template/config choices.
    """
    official_reference_template: str
    template_style: str
    reference_path_note: str
    experimental_path_note: str


@dataclass
class ExtensionPathRecord:
    """
    Record the planned extension lane.
    """
    planned_extensions: List[str]
    extension_control_note: str


@dataclass
class Module4BotAssemblyMatrix:
    """
    Full Module 4 Bot Assembly Matrix structure.
    """
    meta: MatrixMeta
    strategy_framework: StrategyFrameworkRecord
    reference_strategy: ReferenceStrategyRecord
    lifecycle_rules: LifecycleRecord
    optional_context: ContextRecord
    signal_schema: SignalSchemaRecord
    config_template: ConfigRecord
    extension_path: ExtensionPathRecord
    handoff_note: str


# ============================================================
# SECTION 2 — CHOSEN MODULE 4 DECISIONS
# ============================================================
# This section records the actual decisions made across Module 4.
#
# This is the strategy-layer record we want the student to leave
# the module with.
#
# In a bigger project these values might be loaded from saved
# templates or project state. In this lesson we declare them
# clearly so the worksheet stays readable.


def build_module4_matrix() -> Module4BotAssemblyMatrix:
    """
    Build the final Module 4 Bot Assembly Matrix record.
    """
    return Module4BotAssemblyMatrix(
        meta=MatrixMeta(
            module_name="Build the Signal and Strategy Layer",
            module_number=4,
            worksheet_name="Module 4 Bot Assembly Matrix Update",
            update_purpose="Record the chosen strategy-layer architecture before handoff into research, risk, and execution.",
        ),
        strategy_framework=StrategyFrameworkRecord(
            framework_name="Reusable signal and strategy framework",
            framework_type="Config-driven structured decision framework",
            signal_object_style="Structured signal objects rather than loose booleans",
            entry_exit_structure="Separated entry, lifecycle, exit, and invalidation handling",
            audit_style="Auditable decision path with explicit reasons and structured fields",
        ),
        reference_strategy=ReferenceStrategyRecord(
            strategy_name="Reference Renko Trend Alignment Strategy",
            strategy_style="Directional Renko-native trend-following reference model",
            core_logic_summary=[
                "Renko trend direction provides structural bias",
                "Moving average bias provides directional alignment",
                "Stochastic state provides timing confirmation",
                "Momentum threshold helps block weaker setups",
            ],
            long_entry_summary=[
                "Bullish Renko trend required",
                "Bullish MA bias required",
                "Bullish stochastic recovery required",
                "Long momentum threshold must pass",
            ],
            short_entry_summary=[
                "Bearish Renko trend required",
                "Bearish MA bias required",
                "Bearish stochastic rollover required",
                "Short momentum threshold must pass",
            ],
        ),
        lifecycle_rules=LifecycleRecord(
            exit_rules=[
                "Exit when thesis invalidates",
                "Exit when strategic stop concept is breached",
                "Exit when strategic target concept is reached if target-touch exit is active",
            ],
            invalidation_logic=[
                "Long invalidation: bearish Renko reversal, bearish MA flip, or bearish stochastic rollover",
                "Short invalidation: bullish Renko reversal, bullish MA flip, or bullish stochastic recovery",
            ],
            lifecycle_management_summary=[
                "Lifecycle-aware strategy distinguishes entry, hold, trail, and exit states",
                "Trailing logic tightens protection without pretending to be broker execution",
                "Strategy-level stop and target references are structural outputs, not broker orders",
            ],
        ),
        optional_context=ContextRecord(
            active_reference_context_filters=[],
            inactive_but_available_context_filters=[
                "Higher-timeframe bias filter",
                "Second Renko stream context filter",
                "Additional confirmation quality filter",
            ],
            context_architecture_note=(
                "Optional context layers are modular and config-controlled. "
                "They are available as controlled extensions and can gate entries "
                "without being welded permanently into the core reference path."
            ),
        ),
        signal_schema=SignalSchemaRecord(
            signal_states=[
                "long_signal",
                "short_signal",
                "hold_flat",
                "manage_long",
                "manage_short",
                "exit_long",
                "exit_short",
            ],
            required_signal_fields=[
                "timestamp",
                "symbol",
                "strategy_name",
                "signal_state",
                "side",
                "entry_decision",
                "management_decision",
                "exit_decision",
                "notes",
                "feature_snapshot",
                "context_snapshot",
            ],
            schema_note=(
                "Signal output is structured, auditable, and suitable for handoff "
                "into research, risk, and later execution work."
            ),
        ),
        config_template=ConfigRecord(
            official_reference_template="reference_core_v1",
            template_style="Declared strategy template / config profile",
            reference_path_note=(
                "The protected reference path uses the official reference template "
                "and should remain the anchor profile for later comparison."
            ),
            experimental_path_note=(
                "Experimental profiles may be derived safely from the reference path "
                "using controlled overrides and clear documentation."
            ),
        ),
        extension_path=ExtensionPathRecord(
            planned_extensions=[
                "HTF bias-gated reference variant",
                "Second Renko context variant",
                "Aggressive threshold entry variant",
                "Alternative future strategy models such as mean reversion",
            ],
            extension_control_note=(
                "Extensions remain outside the protected main road until tested "
                "and promoted deliberately."
            ),
        ),
        handoff_note=(
            "Module 4 strategy decisions are now declared clearly enough for Module 5 "
            "research/backtest work, Module 6 risk approval logic, and later execution handling."
        ),
    )


# ============================================================
# SECTION 3 — WORKSHEET RENDERING HELPERS
# ============================================================
# These helper functions turn the matrix into readable lesson output.
# The goal is to make the worksheet visible and easy to inspect.


def print_heading(title: str) -> None:
    print("\n" + "=" * 92)
    print(title)
    print("=" * 92)


def print_bullets(title: str, items: List[str]) -> None:
    print(f"\n{title}")
    for item in items:
        print(f"- {item}")


def print_matrix_worksheet(matrix: Module4BotAssemblyMatrix) -> None:
    """
    Print a worksheet-style view of the matrix.
    """
    print_heading("MODULE 4 BOT ASSEMBLY MATRIX — WORKSHEET VIEW")

    print(f"Module: {matrix.meta.module_number} — {matrix.meta.module_name}")
    print(f"Worksheet: {matrix.meta.worksheet_name}")
    print(f"Purpose: {matrix.meta.update_purpose}")

    print_heading("SELECTED STRATEGY FRAMEWORK")
    print(f"Framework Name: {matrix.strategy_framework.framework_name}")
    print(f"Framework Type: {matrix.strategy_framework.framework_type}")
    print(f"Signal Object Style: {matrix.strategy_framework.signal_object_style}")
    print(f"Entry/Exit Structure: {matrix.strategy_framework.entry_exit_structure}")
    print(f"Audit Style: {matrix.strategy_framework.audit_style}")

    print_heading("SELECTED REFERENCE STRATEGY")
    print(f"Strategy Name: {matrix.reference_strategy.strategy_name}")
    print(f"Strategy Style: {matrix.reference_strategy.strategy_style}")
    print_bullets("Core Logic Summary", matrix.reference_strategy.core_logic_summary)
    print_bullets("Long Entry Summary", matrix.reference_strategy.long_entry_summary)
    print_bullets("Short Entry Summary", matrix.reference_strategy.short_entry_summary)

    print_heading("EXIT RULES / INVALIDATION / LIFECYCLE")
    print_bullets("Exit Rules", matrix.lifecycle_rules.exit_rules)
    print_bullets("Invalidation Logic", matrix.lifecycle_rules.invalidation_logic)
    print_bullets("Lifecycle Management Summary", matrix.lifecycle_rules.lifecycle_management_summary)

    print_heading("OPTIONAL CONTEXT FILTERS")
    print_bullets(
        "Active Reference Context Filters",
        matrix.optional_context.active_reference_context_filters or ["None active in the protected reference path"],
    )
    print_bullets(
        "Inactive but Available Context Filters",
        matrix.optional_context.inactive_but_available_context_filters,
    )
    print(f"\nContext Architecture Note: {matrix.optional_context.context_architecture_note}")

    print_heading("SIGNAL SCHEMA")
    print_bullets("Signal States", matrix.signal_schema.signal_states)
    print_bullets("Required Signal Fields", matrix.signal_schema.required_signal_fields)
    print(f"\nSchema Note: {matrix.signal_schema.schema_note}")

    print_heading("CONFIGURATION TEMPLATE")
    print(f"Official Reference Template: {matrix.config_template.official_reference_template}")
    print(f"Template Style: {matrix.config_template.template_style}")
    print(f"Reference Path Note: {matrix.config_template.reference_path_note}")
    print(f"Experimental Path Note: {matrix.config_template.experimental_path_note}")

    print_heading("PLANNED EXTENSION PATH")
    print_bullets("Planned Extensions", matrix.extension_path.planned_extensions)
    print(f"\nExtension Control Note: {matrix.extension_path.extension_control_note}")

    print_heading("HANDOFF NOTE")
    print(matrix.handoff_note)


def export_matrix_json(matrix: Module4BotAssemblyMatrix) -> str:
    """
    Export the matrix as a readable JSON string.
    """
    return json.dumps(asdict(matrix), indent=2)


# ============================================================
# SECTION 4 — MAIN DEMO EXECUTION
# ============================================================
# This is the visible lesson run.
#
# Students should see:
# - the declared Module 4 strategy-layer record
# - a worksheet-style summary
# - a structured export preview
# - the handoff into later modules


def main() -> None:
    print_heading("MODULE 4 LESSON 7 — BOT ASSEMBLY MATRIX UPDATE")
    print("This lesson demonstrates:")
    print("- recording the chosen Module 4 strategy decisions")
    print("- separating active reference choices from extension paths")
    print("- producing a worksheet-style Bot Assembly Matrix record")
    print("- exporting a structured strategy-layer summary")
    print("- creating a clean handoff into later modules")

    matrix = build_module4_matrix()

    print_heading("MODULE 4 STRATEGY-LAYER SUMMARY")
    pprint(asdict(matrix.meta))
    pprint(asdict(matrix.strategy_framework))
    pprint(asdict(matrix.reference_strategy))

    print_matrix_worksheet(matrix)

    print_heading("EXPORTED MATRIX JSON PREVIEW")
    print(export_matrix_json(matrix))

    print_heading("FINAL HANDOFF SUMMARY")
    print("Module 4 is now formally declared.")
    print("The strategy framework, reference strategy, entry/exit logic, invalidation rules,")
    print("optional context policy, signal schema, and official config path are now visible")
    print("in one architecture record that later modules can consume cleanly.")


if __name__ == "__main__":
    main()