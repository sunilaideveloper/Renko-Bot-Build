# M2L7_bot_assembly_matrix.py

from __future__ import annotations

from dataclasses import dataclass, asdict
import json
from typing import Optional


# =========================================================
# OPTIONAL MODULE 1 IMPORT
# =========================================================

# We try to import the Module 1 assembly record so this lesson can show
# cross-module continuity. If that file is missing or named differently,
# the lesson will still run and simply skip the continuity preview.
try:
    from M1L7_bot_assembly_matrix import MODULE_1_RENKO_RECORD, print_module_record
    MODULE_1_RECORD_AVAILABLE = True
except Exception:
    MODULE_1_RENKO_RECORD = None
    print_module_record = None
    MODULE_1_RECORD_AVAILABLE = False


# =========================================================
# PRINT HELPERS
# =========================================================

def print_section_title(title: str) -> None:
    """
    Print a clear divider so the lesson output is easy to read.
    """
    print("=" * 100)
    print(title)
    print("=" * 100)


def print_subtitle(title: str) -> None:
    """
    Smaller divider for sub-sections.
    """
    print(title)
    print("-" * len(title))


# =========================================================
# DATA STRUCTURE FOR MODULE 2 ASSEMBLY RECORD
# =========================================================

@dataclass
class DataLayerAssemblyRecord:
    """
    This dataclass represents the Module 2 Bot Assembly Matrix record.

    Why this exists:
    - Module 2 is no longer just a collection of useful lesson files.
    - It is now a declared system component.
    - This record captures the actual design decisions chosen for the data layer.

    These are the kinds of decisions later modules need to rely on:
    - what source path we chose
    - what data type now feeds the bot
    - what timeframe and session treatment are in force
    - what schema the rest of the system should expect
    - what validation rules protect the handoff
    - what extension paths remain optional
    """
    module_name: str
    component_name: str
    status: str

    primary_data_source: str
    data_type: str
    operating_mode: str
    timeframe: str

    session_treatment: str
    timezone_convention: str

    normalised_schema_summary: list[str]
    validation_rules_summary: list[str]

    extension_path: str
    notes: str


# =========================================================
# BUILD THE MODULE 2 RECORD
# =========================================================

def build_module_2_data_layer_record() -> DataLayerAssemblyRecord:
    """
    Build the actual Module 2 assembly record.

    Why this is a function rather than a hard-coded blob:
    - It makes the lesson easier to read
    - It shows students that the assembly record is intentionally constructed
    - It gives one obvious place to edit the record later if the build evolves
    """
    return DataLayerAssemblyRecord(
        module_name="Module 2",
        component_name="Data Layer",
        status="COMPLETE",

        primary_data_source="one-primary-historical-source-first",
        data_type="standardised-ohlcv-bars",
        operating_mode="historical-reference-build-first",
        timeframe="1-minute",

        session_treatment=(
            "Reference default: stock / ETF lane uses declared session filtering, "
            "with UTC internal timestamps and market-local session evaluation where needed"
        ),
        timezone_convention=(
            "UTC as internal processing standard; session logic evaluated in declared market timezone"
        ),

        normalised_schema_summary=[
            "Timestamp (timezone-aware DatetimeIndex)",
            "Open",
            "High",
            "Low",
            "Close",
            "Volume",
            "Symbol",
            "Timeframe",
            "Provider",
            "SourceSymbol",
        ],
        validation_rules_summary=[
            "require standard schema before Renko handoff",
            "timestamps must be timezone-aware",
            "timestamps must be sorted ascending",
            "duplicate timestamps must not survive",
            "OHLC values must be present and numeric",
            "time gaps / missing rows should be reported",
            "staleness checks may be enabled where workflow requires freshness",
        ],

        extension_path=(
            "Additional historical providers, live polling / streaming, backup sources, "
            "and controlled failover may be added later as declared extensions, "
            "not silent replacements for the reference build."
        ),
        notes=(
            "Module 2 establishes the clean standardised input path that feeds "
            "the Module 1 Renko engine."
        ),
    )


# =========================================================
# READABLE PRINT FUNCTIONS
# =========================================================

def print_list_block(title: str, items: list[str]) -> None:
    """
    Print a list field in a cleaner format than a raw Python list.
    """
    print(f"{title}:")
    for item in items:
        print(f"  - {item}")


def print_data_layer_record(record: DataLayerAssemblyRecord) -> None:
    """
    Print the Module 2 record in a human-readable lesson format.

    This is important because students should be able to SEE what the
    Bot Assembly Matrix is actually recording, not just look at JSON.
    """
    print_subtitle("BOT ASSEMBLY MATRIX — MODULE 2 RECORD")

    print(f"module_name: {record.module_name}")
    print(f"component_name: {record.component_name}")
    print(f"status: {record.status}")
    print()

    print(f"primary_data_source: {record.primary_data_source}")
    print(f"data_type: {record.data_type}")
    print(f"operating_mode: {record.operating_mode}")
    print(f"timeframe: {record.timeframe}")
    print()

    print(f"session_treatment: {record.session_treatment}")
    print(f"timezone_convention: {record.timezone_convention}")
    print()

    print_list_block("normalised_schema_summary", record.normalised_schema_summary)
    print()

    print_list_block("validation_rules_summary", record.validation_rules_summary)
    print()

    print(f"extension_path: {record.extension_path}")
    print(f"notes: {record.notes}")
    print()


# =========================================================
# EXPORT FUNCTION
# =========================================================

def export_data_layer_record_json(record: DataLayerAssemblyRecord) -> str:
    """
    Export the Module 2 assembly record as formatted JSON.

    Why this exists:
    - The record should not only be readable on screen
    - it should also be portable for later config, docs, or system notes
    """
    return json.dumps(asdict(record), indent=2)


# =========================================================
# CROSS-MODULE CONTINUITY VIEW
# =========================================================

def print_cross_module_summary(module_2_record: DataLayerAssemblyRecord) -> None:
    """
    Print a simple continuity check between Module 1 and Module 2.

    Why this exists:
    - It shows that the Bot Assembly Matrix is becoming a wider build record,
      not just a one-off worksheet.
    - Module 1 defined the Renko engine.
    - Module 2 now defines the data layer feeding that engine.
    """
    print_subtitle("CROSS-MODULE CONTINUITY CHECK")

    if not MODULE_1_RECORD_AVAILABLE or MODULE_1_RENKO_RECORD is None:
        print(
            "Module 1 assembly record was not available for import in this environment.\n"
            "That is not fatal for the lesson, but the cross-module continuity preview is skipped."
        )
        print()
        return

    print("Module 1 component:", MODULE_1_RENKO_RECORD.component_name)
    print("Module 1 source timeframe:", MODULE_1_RENKO_RECORD.source_timeframe)
    print("Module 1 confirmation rule:", MODULE_1_RENKO_RECORD.confirmation_rule)
    print()

    print("Module 2 component:", module_2_record.component_name)
    print("Module 2 primary data source:", module_2_record.primary_data_source)
    print("Module 2 operating mode:", module_2_record.operating_mode)
    print("Module 2 timeframe:", module_2_record.timeframe)
    print()

    print("Integration meaning:")
    print(
        "Module 2 now declares the standardised input path that feeds "
        "the Module 1 Renko engine cleanly."
    )
    print()


# =========================================================
# LESSON SUMMARY HELPER
# =========================================================

def print_lesson_conclusion(record: DataLayerAssemblyRecord) -> None:
    """
    Print a closing summary at the end of the lesson run.

    Why this exists:
    - The lesson should finish with a clear takeaway
    - not just a dump of fields and JSON
    """
    print_subtitle("LESSON CONCLUSION")

    print(
        "Module 2 is now recorded as a declared system component.\n"
        "The build now has a documented data-layer record covering source path,\n"
        "data type, operating mode, timeframe, session logic, timezone treatment,\n"
        "schema, validation rules, and extension boundary."
    )
    print()
    print("This means later modules can safely assume:")
    print("  - what data they are receiving")
    print("  - how that data has been standardised")
    print("  - what validation protections were applied")
    print("  - which extension paths remain optional rather than core")
    print()
    print(f"Recorded component: {record.component_name}")
    print(f"Recorded status: {record.status}")
    print()


# =========================================================
# MAIN LESSON DEMO
# =========================================================

def run_lesson_7_demo() -> None:
    """
    Main runnable lesson function.

    Teaching flow:
    1. explain what this lesson is doing
    2. build the Module 2 record
    3. print the human-readable record
    4. print the JSON export
    5. show Module 1 -> Module 2 continuity if available
    6. finish with a clear lesson conclusion
    """
    print_section_title("LESSON 7 — BOT ASSEMBLY MATRIX UPDATE")

    print(
        "This lesson closes Module 2 properly.\n"
        "We are not building more connector logic here.\n"
        "We are taking the actual data-layer decisions from Module 2 and locking them\n"
        "into the Bot Assembly Matrix so the rest of the bot can depend on them cleanly."
    )
    print()

    # -----------------------------------------------------
    # STEP 1: BUILD THE MODULE 2 RECORD
    # -----------------------------------------------------
    module_2_record = build_module_2_data_layer_record()

    # -----------------------------------------------------
    # STEP 2: PRINT THE HUMAN-READABLE VERSION
    # -----------------------------------------------------
    print_section_title("MODULE 2 RECORD — HUMAN-READABLE VIEW")
    print_data_layer_record(module_2_record)

    # -----------------------------------------------------
    # STEP 3: PRINT THE JSON EXPORT
    # -----------------------------------------------------
    print_section_title("MODULE 2 RECORD — JSON EXPORT")
    print(export_data_layer_record_json(module_2_record))
    print()

    # -----------------------------------------------------
    # STEP 4: OPTIONAL CROSS-MODULE CONTINUITY CHECK
    # -----------------------------------------------------
    print_section_title("MODULE 1 TO MODULE 2 CONTINUITY")
    if MODULE_1_RECORD_AVAILABLE and MODULE_1_RENKO_RECORD is not None and print_module_record is not None:
        print_subtitle("MODULE 1 — EXISTING RECORD")
        print_module_record(MODULE_1_RENKO_RECORD)
        print()
    else:
        print("Module 1 record was not available for direct import in this environment.\n")

    print_cross_module_summary(module_2_record)

    # -----------------------------------------------------
    # STEP 5: LESSON CONCLUSION
    # -----------------------------------------------------
    print_section_title("FINAL TAKEAWAY")
    print_lesson_conclusion(module_2_record)


# =========================================================
# SCRIPT ENTRY POINT
# =========================================================

if __name__ == "__main__":
    run_lesson_7_demo()