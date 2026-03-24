from dataclasses import dataclass, asdict
from typing import List, Optional
import json


# ============================================================
# MODULE 6 - LESSON 7
# UPDATE THE BOT ASSEMBLY MATRIX
# ------------------------------------------------------------
# PURPOSE
# This teaching file captures the actual risk decisions chosen
# in Module 6 and records them in a structured format.
#
# This is NOT a new risk engine.
# It is a configuration / build-lock lesson.
#
# The job here is to:
# 1. record the Module 6 risk-layer decisions clearly
# 2. validate that required fields are present
# 3. print a readable summary for the learner
# 4. export the matrix entry to JSON for later modules
#
# This helps prevent build drift and gives Module 7 a clean
# risk-layer specification to consume.
# ============================================================


# ============================================================
# DATA OBJECTS
# ============================================================

@dataclass
class Module6RiskAssemblyMatrix:
    """
    Structured Bot Assembly Matrix entry for Module 6.

    Every field here corresponds to a decision the learner
    should now have made by the end of Module 6.

    IMPORTANT:
    These fields should describe the ACTUAL chosen build,
    not vague intentions.
    """
    risk_per_trade_method: str
    stop_linked_sizing_method: str
    daily_loss_rules: str
    drawdown_rules: str
    exposure_rules: str
    veto_logic: str
    optional_advanced_risk_tools: str
    risk_verdict_output_structure: str
    planned_extension_path: str


@dataclass
class MatrixValidationResult:
    """
    Result of validating the Module 6 matrix entry.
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

def validate_module6_matrix(matrix: Module6RiskAssemblyMatrix) -> MatrixValidationResult:
    """
    Validate that the required Module 6 matrix fields are filled in.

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
    if "fixed risk" in matrix.risk_per_trade_method.lower() and "%" not in matrix.risk_per_trade_method:
        notes.append(
            "risk_per_trade_method is present, but may be too vague. Consider stating the exact basis more clearly."
        )

    if "stop" in matrix.stop_linked_sizing_method.lower() and "money risk" not in matrix.stop_linked_sizing_method.lower():
        notes.append(
            "stop_linked_sizing_method may be clearer if it explicitly states that size comes from entry-to-stop money risk."
        )

    if "approved" in matrix.risk_verdict_output_structure.lower() and "blocked" not in matrix.risk_verdict_output_structure.lower():
        notes.append(
            "risk_verdict_output_structure may be incomplete. Include all final verdict states, not just approval."
        )

    valid = len(missing_fields) == 0

    if valid:
        summary = "Module 6 Bot Assembly Matrix entry is complete enough to lock the risk layer."
    else:
        summary = (
            "Module 6 Bot Assembly Matrix entry is incomplete. "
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


def print_module6_matrix(matrix: Module6RiskAssemblyMatrix) -> None:
    """
    Print the Module 6 matrix entry in a clean readable format.
    """
    print("MODULE 6 BOT ASSEMBLY MATRIX ENTRY")
    print(f"risk_per_trade_method: {matrix.risk_per_trade_method}")
    print(f"stop_linked_sizing_method: {matrix.stop_linked_sizing_method}")
    print(f"daily_loss_rules: {matrix.daily_loss_rules}")
    print(f"drawdown_rules: {matrix.drawdown_rules}")
    print(f"exposure_rules: {matrix.exposure_rules}")
    print(f"veto_logic: {matrix.veto_logic}")
    print(f"optional_advanced_risk_tools: {matrix.optional_advanced_risk_tools}")
    print(f"risk_verdict_output_structure: {matrix.risk_verdict_output_structure}")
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

def export_module6_matrix_to_json(
    matrix: Module6RiskAssemblyMatrix,
    output_path: str = "module6_bot_assembly_matrix.json"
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
# taught across Module 6.
#
# The learner can replace these values with their own actual
# chosen Module 6 configuration.
# ============================================================

def build_reference_module6_matrix() -> Module6RiskAssemblyMatrix:
    """
    Build a reference Module 6 matrix entry.

    This reflects the clean standard path of Module 6:
    - fixed risk
    - stop-linked sizing
    - veto checks
    - daily loss / drawdown / exposure limits
    - explicit risk verdict output
    """
    return Module6RiskAssemblyMatrix(
        risk_per_trade_method=(
            "Fixed percentage of account equity per trade. "
            "Reference build uses a base fixed risk fraction before any optional advanced modifiers."
        ),
        stop_linked_sizing_method=(
            "Position size derived from entry-to-stop money risk per unit / contract. "
            "Where stop and invalidation differ, effective sizing may use the more conservative structural distance."
        ),
        daily_loss_rules=(
            "Block new trades once realised daily loss breaches the configured daily loss threshold."
        ),
        drawdown_rules=(
            "Block new trades once peak-to-current account drawdown breaches the configured drawdown threshold."
        ),
        exposure_rules=(
            "Enforce max total open stop-based risk, max symbol concentration, and max concurrent position load."
        ),
        veto_logic=(
            "Apply structural rejection first, then account-level limit blocks, then exposure blocks, "
            "then reduced-size logic, then full approval."
        ),
        optional_advanced_risk_tools=(
            "Optional only: volatility-aware scaling, Kelly haircut / cap, regime-based aggression control, "
            "portfolio remaining-risk budget. Not part of the default reference path."
        ),
        risk_verdict_output_structure=(
            "Final risk verdict states = APPROVED / REJECTED / REDUCED_SIZE / BLOCKED_BY_LIMIT / BLOCKED_BY_EXPOSURE. "
            "Verdict object includes reasons, notes, requested size, final size, requested risk, final risk, "
            "risk budget, and execution permission."
        ),
        planned_extension_path=(
            "Later extension path may include instrument-specific sizing rules, dynamic aggression controls, "
            "and deeper portfolio-aware allocation logic once the baseline risk layer is stable."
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
    print_separator("MODULE 6 - LESSON 7 - BOT ASSEMBLY MATRIX UPDATE")

    # Build a clean reference matrix entry
    matrix = build_reference_module6_matrix()

    # Print the chosen Module 6 decisions
    print_module6_matrix(matrix)

    # Validate that the matrix is complete enough to be useful
    validation = validate_module6_matrix(matrix)
    print_validation_result(validation)

    # Export the matrix to JSON for later use
    export_module6_matrix_to_json(matrix)


if __name__ == "__main__":
    main()