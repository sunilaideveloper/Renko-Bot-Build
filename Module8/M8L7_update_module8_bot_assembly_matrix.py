from dataclasses import dataclass, asdict
from typing import List
import json


# ============================================================
# MODULE 8 - LESSON 7
# UPDATE THE BOT ASSEMBLY MATRIX
# ------------------------------------------------------------
# PURPOSE
# This teaching file captures the actual dashboard decisions
# chosen in Module 8 and records them in a structured format.
#
# This is NOT a new dashboard app.
# It is a configuration / build-lock lesson.
#
# The job here is to:
# 1. record the Module 8 dashboard decisions clearly
# 2. validate that required fields are present
# 3. print a readable summary for the learner
# 4. export the matrix entry to JSON for later modules
#
# This helps prevent build drift and gives Module 9 a clean
# dashboard-layer specification to build operations around.
# ============================================================


# ============================================================
# DATA OBJECTS
# ============================================================

@dataclass
class Module8DashboardAssemblyMatrix:
    """
    Structured Bot Assembly Matrix entry for Module 8.

    Every field here corresponds to a decision the learner
    should now have made by the end of Module 8.

    IMPORTANT:
    These fields should describe the ACTUAL chosen build,
    not vague intentions.
    """
    dashboard_framework: str
    core_dashboard_views: str
    explainability_views: str
    safe_controls: str
    logging_visibility: str
    replay_and_audit_views: str
    optional_advanced_views: str
    planned_extension_path: str


@dataclass
class MatrixValidationResult:
    """
    Result of validating the Module 8 matrix entry.
    """
    valid: bool
    missing_fields: List[str]
    notes: List[str]
    summary: str


# ============================================================
# VALIDATION LOGIC
# ------------------------------------------------------------
# This lesson is about making sure the build is properly locked.
# So the validation here checks that the learner has not left
# key fields blank or vague.
# ============================================================

def validate_module8_matrix(matrix: Module8DashboardAssemblyMatrix) -> MatrixValidationResult:
    """
    Validate that the required Module 8 matrix fields are filled in.

    We check:
    - field is not blank
    - field is not just whitespace
    - field is not a placeholder-style value
    """
    missing_fields: List[str] = []
    notes: List[str] = []

    data = asdict(matrix)

    weak_values = {
        "",
        "tbd",
        "todo",
        "na",
        "n/a",
        "unknown",
        "not decided",
        "not sure"
    }

    for field_name, value in data.items():
        value_clean = value.strip().lower()

        if value_clean in weak_values:
            missing_fields.append(field_name)

    # --------------------------------------------------------
    # Add quality notes where the field is present but may
    # still be too vague to be useful.
    # --------------------------------------------------------
    if "streamlit" in matrix.dashboard_framework.lower() and "read-first" not in matrix.dashboard_framework.lower():
        notes.append(
            "dashboard_framework is present, but may be stronger if it explicitly states the read-first operating style."
        )

    if "signal" in matrix.core_dashboard_views.lower() and "risk" not in matrix.core_dashboard_views.lower():
        notes.append(
            "core_dashboard_views may be incomplete. The main dashboard should usually include both signal and risk visibility."
        )

    if "explain" in matrix.explainability_views.lower() and "risk verdict" not in matrix.explainability_views.lower():
        notes.append(
            "explainability_views may be clearer if they explicitly include signal explanation, feature snapshots, context, and risk verdicts."
        )

    if "controls" in matrix.safe_controls.lower() and "pause" not in matrix.safe_controls.lower():
        notes.append(
            "safe_controls may be too vague. Consider stating the actual safe controls that were exposed."
        )

    if "logging" in matrix.logging_visibility.lower() and "event" not in matrix.logging_visibility.lower():
        notes.append(
            "logging_visibility may be clearer if it explicitly states event visibility, severity alerts, and linkable event inspection."
        )

    if "replay" in matrix.replay_and_audit_views.lower() and "trade audit" not in matrix.replay_and_audit_views.lower():
        notes.append(
            "replay_and_audit_views may be incomplete. Consider listing signal replay, event review, trade audit, and debugging views explicitly."
        )

    valid = len(missing_fields) == 0

    if valid:
        summary = "Module 8 Bot Assembly Matrix entry is complete enough to lock the dashboard layer."
    else:
        summary = (
            "Module 8 Bot Assembly Matrix entry is incomplete. "
            f"Missing or weak fields: {', '.join(missing_fields)}"
        )

    return MatrixValidationResult(
        valid=valid,
        missing_fields=missing_fields,
        notes=notes,
        summary=summary
    )


# ============================================================
# DISPLAY HELPERS
# ------------------------------------------------------------
# These print the matrix in a way that is useful for both
# console review and lesson walkthrough.
# ============================================================

def print_separator(title: str) -> None:
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def print_module8_matrix(matrix: Module8DashboardAssemblyMatrix) -> None:
    """
    Print the Module 8 matrix entry in a clean readable format.
    """
    print("MODULE 8 BOT ASSEMBLY MATRIX ENTRY")
    print(f"dashboard_framework: {matrix.dashboard_framework}")
    print(f"core_dashboard_views: {matrix.core_dashboard_views}")
    print(f"explainability_views: {matrix.explainability_views}")
    print(f"safe_controls: {matrix.safe_controls}")
    print(f"logging_visibility: {matrix.logging_visibility}")
    print(f"replay_and_audit_views: {matrix.replay_and_audit_views}")
    print(f"optional_advanced_views: {matrix.optional_advanced_views}")
    print(f"planned_extension_path: {matrix.planned_extension_path}")


def print_validation_result(result: MatrixValidationResult) -> None:
    """
    Print the validation result clearly.
    """
    print("\nVALIDATION RESULT")
    print(f"valid: {result.valid}")
    print(f"summary: {result.summary}")

    print("\nMISSING FIELDS")
    if result.missing_fields:
        for field_name in result.missing_fields:
            print(f"- {field_name}")
    else:
        print("- None")

    print("\nNOTES")
    if result.notes:
        for note in result.notes:
            print(f"- {note}")
    else:
        print("- None")


# ============================================================
# EXPORT HELPER
# ------------------------------------------------------------
# This writes the matrix entry to JSON so the build can use it
# later or so the learner has a structured record.
# ============================================================

def export_module8_matrix_to_json(
    matrix: Module8DashboardAssemblyMatrix,
    output_path: str = "module8_bot_assembly_matrix.json"
) -> None:
    """
    Export the matrix entry to JSON.
    """
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(asdict(matrix), f, indent=4)

    print(f"\nJSON EXPORT COMPLETE")
    print(f"Saved to: {output_path}")


# ============================================================
# EXAMPLE BUILD
# ------------------------------------------------------------
# This is a clean example based on the reference build path
# taught across Module 8.
#
# The learner can replace these values with their own actual
# chosen Module 8 configuration.
# ============================================================

def build_reference_module8_matrix() -> Module8DashboardAssemblyMatrix:
    """
    Build a reference Module 8 matrix entry.

    This reflects the clean standard path of Module 8:
    - read-first dashboard
    - core operational views
    - explainability views
    - safe controls
    - logging and event visibility
    - optional replay / audit and advanced views
    """
    return Module8DashboardAssemblyMatrix(
        dashboard_framework=(
            "Streamlit read-first dashboard framework built as the visual control surface of the bot. "
            "Primary design rule is operational clarity before cosmetic polish."
        ),
        core_dashboard_views=(
            "Core main dashboard includes system status, Renko / brick view, signal feed, position view, "
            "P&L view, risk meter, and trade log visibility."
        ),
        explainability_views=(
            "Decision explainability includes signal explanation, feature snapshots, context visibility, "
            "risk verdicts, and plain-English 'why this happened' summaries."
        ),
        safe_controls=(
            "Safe controls include pause trading, flatten positions with explicit confirmation, "
            "bounded strategy mode toggles, and bounded predefined risk-profile controls."
        ),
        logging_visibility=(
            "Dashboard shows logging visibility through recent event views, severity-based alerting, "
            "and linkable event inspection for deeper review."
        ),
        replay_and_audit_views=(
            "Optional replay and audit layer includes signal replay, historical event review, trade audit, "
            "and debugging views kept outside the main operational dashboard."
        ),
        optional_advanced_views=(
            "Optional advanced views may include richer portfolio views, notifications and event highlighting, "
            "premium UI polish, and other controlled usability upgrades. These remain extension-lane items."
        ),
        planned_extension_path=(
            "Later extension path may include richer portfolio analytics, more advanced event navigation, "
            "additional notification layers, and deeper dashboard refinement once the baseline dashboard remains clear and stable."
        )
    )


# ============================================================
# MAIN
# ------------------------------------------------------------
# This runs the lesson flow:
# 1. build example matrix
# 2. print it
# 3. validate it
# 4. export it
# ============================================================

def main() -> None:
    print_separator("MODULE 8 - LESSON 7 - BOT ASSEMBLY MATRIX UPDATE")

    # Build a clean reference matrix entry
    matrix = build_reference_module8_matrix()

    # Print the chosen Module 8 decisions
    print_module8_matrix(matrix)

    # Validate that the matrix is complete enough to be useful
    validation = validate_module8_matrix(matrix)
    print_validation_result(validation)

    # Export the matrix to JSON for later use
    export_module8_matrix_to_json(matrix)


if __name__ == "__main__":
    main()