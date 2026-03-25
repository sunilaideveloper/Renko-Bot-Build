from dataclasses import dataclass, asdict
from typing import List
import json


# ============================================================
# MODULE 7 - LESSON 7
# UPDATE THE BOT ASSEMBLY MATRIX
# ------------------------------------------------------------
# PURPOSE
# This teaching file captures the actual execution decisions
# chosen in Module 7 and records them in a structured format.
#
# This is NOT a new execution engine.
# It is a configuration / build-lock lesson.
#
# The job here is to:
# 1. record the Module 7 execution-layer decisions clearly
# 2. validate that required fields are present
# 3. print a readable summary for the learner
# 4. export the matrix entry to JSON for later modules
#
# This helps prevent build drift and gives Module 8 a clean
# execution-layer specification to reflect in the dashboard.
# ============================================================


# ============================================================
# DATA OBJECTS
# ============================================================

@dataclass
class Module7ExecutionAssemblyMatrix:
    """
    Structured Bot Assembly Matrix entry for Module 7.

    Every field here corresponds to a decision the learner
    should now have made by the end of Module 7.

    IMPORTANT:
    These fields should describe the ACTUAL chosen build,
    not vague intentions.
    """
    execution_mode: str
    papersim_settings: str
    order_lifecycle_structure: str
    fill_assumptions: str
    state_update_rules: str
    safety_controls: str
    optional_broker_adapter_path: str
    messaging_path: str
    planned_extension_path: str


@dataclass
class MatrixValidationResult:
    """
    Result of validating the Module 7 matrix entry.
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

def validate_module7_matrix(matrix: Module7ExecutionAssemblyMatrix) -> MatrixValidationResult:
    """
    Validate that the required Module 7 matrix fields are filled in.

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
    if "paper" in matrix.execution_mode.lower() and "reference" not in matrix.execution_mode.lower():
        notes.append(
            "execution_mode is present, but may be stronger if it explicitly states that PaperSim is the reference build path."
        )

    if "fill" in matrix.fill_assumptions.lower() and "price" not in matrix.fill_assumptions.lower():
        notes.append(
            "fill_assumptions may be clearer if it explicitly states how fill price is determined."
        )

    if "state" in matrix.order_lifecycle_structure.lower() and "submitted" not in matrix.order_lifecycle_structure.lower():
        notes.append(
            "order_lifecycle_structure may be incomplete. Consider listing the actual lifecycle states explicitly."
        )

    if "safety" in matrix.safety_controls.lower() and "pause" not in matrix.safety_controls.lower():
        notes.append(
            "safety_controls may be too vague. Consider stating the actual pause / kill conditions."
        )

    if "adapter" in matrix.optional_broker_adapter_path.lower() and "optional" not in matrix.optional_broker_adapter_path.lower():
        notes.append(
            "optional_broker_adapter_path should make it clear whether this is an extension path rather than part of the default build."
        )

    valid = len(missing_fields) == 0

    if valid:
        summary = "Module 7 Bot Assembly Matrix entry is complete enough to lock the execution layer."
    else:
        summary = (
            "Module 7 Bot Assembly Matrix entry is incomplete. "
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


def print_module7_matrix(matrix: Module7ExecutionAssemblyMatrix) -> None:
    """
    Print the Module 7 matrix entry in a clean readable format.
    """
    print("MODULE 7 BOT ASSEMBLY MATRIX ENTRY")
    print(f"execution_mode: {matrix.execution_mode}")
    print(f"papersim_settings: {matrix.papersim_settings}")
    print(f"order_lifecycle_structure: {matrix.order_lifecycle_structure}")
    print(f"fill_assumptions: {matrix.fill_assumptions}")
    print(f"state_update_rules: {matrix.state_update_rules}")
    print(f"safety_controls: {matrix.safety_controls}")
    print(f"optional_broker_adapter_path: {matrix.optional_broker_adapter_path}")
    print(f"messaging_path: {matrix.messaging_path}")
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

def export_module7_matrix_to_json(
    matrix: Module7ExecutionAssemblyMatrix,
    output_path: str = "module7_bot_assembly_matrix.json"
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
# taught across Module 7.
#
# The learner can replace these values with their own actual
# chosen Module 7 configuration.
# ============================================================

def build_reference_module7_matrix() -> Module7ExecutionAssemblyMatrix:
    """
    Build a reference Module 7 matrix entry.

    This reflects the clean standard path of Module 7:
    - PaperSim-first execution
    - explicit lifecycle state
    - defined fill assumptions
    - state updates on execution events
    - execution safety controls
    - optional messaging and broker extensions
    """
    return Module7ExecutionAssemblyMatrix(
        execution_mode=(
            "PaperSim-first reference execution path. "
            "Approved decisions are converted into internal orders through the shared execution interface before any optional live extension work."
        ),
        papersim_settings=(
            "Reference teaching path uses PaperSim with deterministic internal order handling, explicit lifecycle transitions, "
            "and simple fill behaviour suitable for study, testing, and controlled execution walkthrough."
        ),
        order_lifecycle_structure=(
            "Lifecycle states = SUBMITTED / ACKNOWLEDGED / PARTIALLY_FILLED / FILLED / REJECTED / CANCELLED / RECONCILED. "
            "All state transitions are explicit and event-visible."
        ),
        fill_assumptions=(
            "Reference path uses simple defined fill assumptions for teaching clarity. "
            "Default path assumes paper fills occur according to the internal execution model rather than external broker slippage reality."
        ),
        state_update_rules=(
            "Each execution transition updates internal order state, position state, fill records, realised and/or simulated P&L state, "
            "and execution events for downstream logs, dashboard, and operational visibility."
        ),
        safety_controls=(
            "Execution safety includes disconnect pause logic, stale-feed / feed-failure pause logic, manual execution pause states, "
            "and daily loss kill-switch behaviour that blocks new action when execution conditions are unsafe."
        ),
        optional_broker_adapter_path=(
            "Optional only: broker adapter templates and broker-shaped order translation path for later extension. "
            "Not part of the default reference execution route."
        ),
        messaging_path=(
            "Optional event-driven messaging path may include dashboard alerts, email alerts, and SMS alerts, "
            "with routing based on execution event severity and operational importance."
        ),
        planned_extension_path=(
            "Later extension path may include dry-run broker translation, multi-broker support, richer OMS behaviour, "
            "retry logic, and controlled live-routing work once the baseline execution layer is stable."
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
    print_separator("MODULE 7 - LESSON 7 - BOT ASSEMBLY MATRIX UPDATE")

    # Build a clean reference matrix entry
    matrix = build_reference_module7_matrix()

    # Print the chosen Module 7 decisions
    print_module7_matrix(matrix)

    # Validate that the matrix is complete enough to be useful
    validation = validate_module7_matrix(matrix)
    print_validation_result(validation)

    # Export the matrix to JSON for later use
    export_module7_matrix_to_json(matrix)


if __name__ == "__main__":
    main()