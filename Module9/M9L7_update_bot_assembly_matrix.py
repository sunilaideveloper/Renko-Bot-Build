#!/usr/bin/env python3
"""
MODULE 9 - LESSON 7
Update the Bot Assembly Matrix

WHAT THIS FILE DOES
-------------------
This file records and validates the final Module 9 operations-layer decisions.

It creates:
- one Bot Assembly Matrix object for Module 9
- one validation report
- one JSON export of the matrix
- one JSON export of the validation report
- one human-readable text summary
- one terminal printout

WHY THIS EXISTS
---------------
Module 9 is complete.

That means the operations-layer decisions should no longer live as:
- vague intentions
- scattered notes
- memory
- assumptions
- "we'll sort that out later"

This lesson locks them.

WHAT THIS FILE IS NOT
---------------------
- not a new implementation lesson
- not a recap lesson
- not a deployment engine
- not a logging engine
- not a reporting engine

This is a configuration checkpoint file.

It records what the Module 9 build now officially is.

WHAT THIS PREVENTS
------------------
Without this lock step, the operations layer can drift:
- deployment mode can become ambiguous
- release discipline can become loose
- experiment/stable lanes can get mixed
- later modules can build on the wrong assumptions

This file prevents that by making the chosen build explicit and validated.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List
import json


# ======================================================================================
# SECTION 1 - TIME HELPERS
# ======================================================================================
# This lesson exports machine-readable checkpoint files.
# UTC timestamps keep those exports stable and unambiguous.
# ======================================================================================

UTC = timezone.utc


def utc_now_iso() -> str:
    """
    Return a stable UTC timestamp string.

    WHY THIS EXISTS
    ---------------
    Matrix and validation exports should carry a clear generated-at timestamp.
    """
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ======================================================================================
# SECTION 2 - FILE HELPERS
# ======================================================================================
# Lesson 7 should be boring and explicit.
# The goal is to export the lock object cleanly, not do anything clever.
# ======================================================================================

def ensure_dir(path: Path) -> None:
    """Create a directory if it does not already exist."""
    path.mkdir(parents=True, exist_ok=True)


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    """
    Write a JSON file in readable form.

    WHY THIS EXISTS
    ---------------
    The matrix and validation report should be inspectable by both humans and code.
    """
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def write_text(path: Path, content: str) -> None:
    """Write a plain-text file."""
    path.write_text(content, encoding="utf-8")


# ======================================================================================
# SECTION 3 - DATA SHAPES
# ======================================================================================
# These dataclasses define exactly what is being locked.
# Lesson 7 should make the module decisions explicit, not implied.
# ======================================================================================

@dataclass
class Module9OperationsAssemblyMatrix:
    """
    Locked Module 9 operations-layer decisions.

    WHY THIS EXISTS
    ---------------
    This is the actual Bot Assembly Matrix object for Module 9.
    It records the chosen operational build path.

    IMPORTANT
    ---------
    This is not a generic options object.
    It is the specific chosen build for the course reference bot.
    """
    generated_at_utc: str
    module_name: str
    lesson_name: str
    deployment_mode: str
    deployment_lane: str
    logging_structure: str
    logging_streams: List[str]
    persistent_state_method: str
    persistent_state_files: List[str]
    recovery_process: str
    recovery_verdicts: List[str]
    reporting_process: str
    reporting_outputs: List[str]
    version_control_rules: List[str]
    stable_release_path: str
    experiment_release_path: str
    optional_deployment_upgrades: List[str]
    planned_extension_paths: List[str]
    module_lock_note: str


@dataclass
class ValidationCheck:
    """
    One validation result row.

    STATUS VALUES
    -------------
    PASS
    WARN
    FAIL

    WHY THIS EXISTS
    ---------------
    The matrix should not only store the decisions.
    It should validate that they are sane and internally consistent.
    """
    name: str
    status: str
    reason: str


@dataclass
class ValidationReport:
    """
    Validation summary for the Module 9 matrix.

    WHY THIS EXISTS
    ---------------
    Later modules should be able to see whether the Module 9 lock object passed validation.
    """
    generated_at_utc: str
    module_name: str
    overall_status: str
    pass_count: int
    warn_count: int
    fail_count: int
    checks: List[Dict[str, Any]]


# ======================================================================================
# SECTION 4 - EXPORT PATHS
# ======================================================================================
# The lock file and its validation report should live in a predictable operational home.
# ======================================================================================

SCRIPT_PATH = Path(__file__).resolve()
PROJECT_ROOT = SCRIPT_PATH.parent

EXPORT_ROOT = PROJECT_ROOT / "runtime" / "bot_assembly_matrix"
MATRIX_JSON_PATH = EXPORT_ROOT / "module9_operations_matrix.json"
VALIDATION_JSON_PATH = EXPORT_ROOT / "module9_operations_validation.json"
SUMMARY_TEXT_PATH = EXPORT_ROOT / "module9_operations_summary.txt"

ensure_dir(EXPORT_ROOT)


# ======================================================================================
# SECTION 5 - BUILD THE LOCKED MATRIX OBJECT
# ======================================================================================
# This is the actual chosen Module 9 build path.
# Lesson 7 should record the decisions exactly, not vaguely.
# ======================================================================================

def build_module9_matrix() -> Module9OperationsAssemblyMatrix:
    """
    Build the locked Module 9 Bot Assembly Matrix object.

    WHY THIS EXISTS
    ---------------
    This is the core Lesson 7 output.
    It converts the completed module decisions into one explicit object.
    """
    return Module9OperationsAssemblyMatrix(
        generated_at_utc=utc_now_iso(),
        module_name="Module 9 - Operations Layer",
        lesson_name="Lesson 7 - Update the Bot Assembly Matrix",
        deployment_mode="LOCAL_FIRST_WITH_LOCAL_SCHEDULED_REFERENCE_PATH",
        deployment_lane="REFERENCE_PATH",
        logging_structure="PER_STREAM_JSONL_PLUS_APPEND_ONLY_AUDIT",
        logging_streams=["system", "event", "trade", "error", "audit"],
        persistent_state_method="LOCAL_JSON_STATE_PLUS_CHECKPOINTS",
        persistent_state_files=[
            "runtime_state.json",
            "position_state.json",
            "recovery_checkpoint.json",
            "recovery_verdict.json",
        ],
        recovery_process="PERSIST_STATE_THEN_EVALUATE_EXPLICIT_RECOVERY_VERDICT",
        recovery_verdicts=[
            "SAFE_FRESH_START",
            "SAFE_RESUME",
            "RESUME_WITH_CAUTION",
            "RESUME_BLOCKED",
        ],
        reporting_process="DAILY_JSON_AND_TEXT_REPORT_FROM_PERSISTED_LOGS_AND_STATE",
        reporting_outputs=[
            "daily_report.json",
            "daily_report.txt",
        ],
        version_control_rules=[
            "git_history_required",
            "tagged_release_required",
            "config_snapshot_required",
            "stable_experiment_lane_separation_required",
            "deploy_from_approved_release_only",
        ],
        stable_release_path="stable_registry -> approved_release_bundle -> deployment_target",
        experiment_release_path="experiment_registry -> manual_only_experiment_bundle",
        optional_deployment_upgrades=[
            "remote_monitoring",
            "scheduled_jobs",
            "cloud_deployment",
            "database_upgrade",
            "richer_reporting",
            "production_hardening_enhancements",
        ],
        planned_extension_paths=[
            "remote_monitoring",
            "scheduled_jobs",
            "cloud_deployment",
        ],
        module_lock_note=(
            "Module 9 is locked to the local-first operational reference path. "
            "Remote or richer operational upgrades remain extension-lane only until the "
            "local scheduled baseline is proven stable."
        ),
    )


# ======================================================================================
# SECTION 6 - VALIDATION LOGIC
# ======================================================================================
# Lesson 7 requires more than a saved object.
# It needs validation so the lock file actually protects the architecture.
# ======================================================================================

def validate_module9_matrix(matrix: Module9OperationsAssemblyMatrix) -> ValidationReport:
    """
    Validate the Module 9 matrix.

    WHY THIS EXISTS
    ---------------
    The matrix should prove that:
    - required fields are present
    - required operational controls exist
    - the chosen reference path is internally consistent
    """
    checks: List[ValidationCheck] = []

    # --------------------------------------------------------------------------
    # Required string fields
    # --------------------------------------------------------------------------
    required_string_fields = {
        "module_name": matrix.module_name,
        "lesson_name": matrix.lesson_name,
        "deployment_mode": matrix.deployment_mode,
        "deployment_lane": matrix.deployment_lane,
        "logging_structure": matrix.logging_structure,
        "persistent_state_method": matrix.persistent_state_method,
        "recovery_process": matrix.recovery_process,
        "reporting_process": matrix.reporting_process,
        "stable_release_path": matrix.stable_release_path,
        "experiment_release_path": matrix.experiment_release_path,
        "module_lock_note": matrix.module_lock_note,
    }

    for field_name, field_value in required_string_fields.items():
        if isinstance(field_value, str) and field_value.strip():
            checks.append(
                ValidationCheck(
                    name=f"{field_name}_present",
                    status="PASS",
                    reason=f"{field_name} is populated.",
                )
            )
        else:
            checks.append(
                ValidationCheck(
                    name=f"{field_name}_present",
                    status="FAIL",
                    reason=f"{field_name} is missing or empty.",
                )
            )

    # --------------------------------------------------------------------------
    # Reference deployment path checks
    # --------------------------------------------------------------------------
    deployment_mode_ok = matrix.deployment_mode == "LOCAL_FIRST_WITH_LOCAL_SCHEDULED_REFERENCE_PATH"
    checks.append(
        ValidationCheck(
            name="deployment_mode_reference_path",
            status="PASS" if deployment_mode_ok else "FAIL",
            reason=(
                "Deployment mode matches the chosen Module 9 reference path."
                if deployment_mode_ok
                else "Deployment mode does not match the chosen local-first reference path."
            ),
        )
    )

    deployment_lane_ok = matrix.deployment_lane == "REFERENCE_PATH"
    checks.append(
        ValidationCheck(
            name="deployment_lane_reference_path",
            status="PASS" if deployment_lane_ok else "FAIL",
            reason=(
                "Deployment lane is correctly locked to the reference path."
                if deployment_lane_ok
                else "Deployment lane is not locked to the reference path."
            ),
        )
    )

    # --------------------------------------------------------------------------
    # Logging structure checks
    # --------------------------------------------------------------------------
    required_logging_streams = {"system", "event", "trade", "error", "audit"}
    logging_structure_ok = matrix.logging_structure == "PER_STREAM_JSONL_PLUS_APPEND_ONLY_AUDIT"
    logging_streams_ok = required_logging_streams.issubset(set(matrix.logging_streams))

    checks.append(
        ValidationCheck(
            name="logging_structure_reference",
            status="PASS" if logging_structure_ok else "FAIL",
            reason=(
                "Logging structure matches the chosen per-stream JSONL plus audit design."
                if logging_structure_ok
                else "Logging structure does not match the chosen reference design."
            ),
        )
    )

    checks.append(
        ValidationCheck(
            name="logging_streams_complete",
            status="PASS" if logging_streams_ok else "FAIL",
            reason=(
                "Required logging streams are present."
                if logging_streams_ok
                else "One or more required logging streams are missing."
            ),
        )
    )

    # --------------------------------------------------------------------------
    # Persistent state checks
    # --------------------------------------------------------------------------
    required_state_files = {
        "runtime_state.json",
        "position_state.json",
        "recovery_checkpoint.json",
        "recovery_verdict.json",
    }

    persistent_state_ok = matrix.persistent_state_method == "LOCAL_JSON_STATE_PLUS_CHECKPOINTS"
    state_files_ok = required_state_files.issubset(set(matrix.persistent_state_files))

    checks.append(
        ValidationCheck(
            name="persistent_state_method_reference",
            status="PASS" if persistent_state_ok else "FAIL",
            reason=(
                "Persistent state method matches the chosen local JSON plus checkpoint design."
                if persistent_state_ok
                else "Persistent state method does not match the chosen reference design."
            ),
        )
    )

    checks.append(
        ValidationCheck(
            name="persistent_state_files_complete",
            status="PASS" if state_files_ok else "FAIL",
            reason=(
                "Required persistent-state files are present."
                if state_files_ok
                else "One or more required persistent-state files are missing."
            ),
        )
    )

    # --------------------------------------------------------------------------
    # Recovery checks
    # --------------------------------------------------------------------------
    required_recovery_verdicts = {
        "SAFE_FRESH_START",
        "SAFE_RESUME",
        "RESUME_WITH_CAUTION",
        "RESUME_BLOCKED",
    }

    recovery_process_ok = matrix.recovery_process == "PERSIST_STATE_THEN_EVALUATE_EXPLICIT_RECOVERY_VERDICT"
    recovery_verdicts_ok = required_recovery_verdicts == set(matrix.recovery_verdicts)

    checks.append(
        ValidationCheck(
            name="recovery_process_reference",
            status="PASS" if recovery_process_ok else "FAIL",
            reason=(
                "Recovery process matches the chosen explicit-verdict design."
                if recovery_process_ok
                else "Recovery process does not match the chosen reference design."
            ),
        )
    )

    checks.append(
        ValidationCheck(
            name="recovery_verdicts_complete",
            status="PASS" if recovery_verdicts_ok else "FAIL",
            reason=(
                "Required recovery verdicts are complete."
                if recovery_verdicts_ok
                else "Recovery verdict list is incomplete or inconsistent."
            ),
        )
    )

    # --------------------------------------------------------------------------
    # Reporting checks
    # --------------------------------------------------------------------------
    required_reporting_outputs = {"daily_report.json", "daily_report.txt"}
    reporting_process_ok = matrix.reporting_process == "DAILY_JSON_AND_TEXT_REPORT_FROM_PERSISTED_LOGS_AND_STATE"
    reporting_outputs_ok = required_reporting_outputs.issubset(set(matrix.reporting_outputs))

    checks.append(
        ValidationCheck(
            name="reporting_process_reference",
            status="PASS" if reporting_process_ok else "FAIL",
            reason=(
                "Reporting process matches the chosen daily persisted-evidence design."
                if reporting_process_ok
                else "Reporting process does not match the chosen reference design."
            ),
        )
    )

    checks.append(
        ValidationCheck(
            name="reporting_outputs_complete",
            status="PASS" if reporting_outputs_ok else "FAIL",
            reason=(
                "Required reporting outputs are present."
                if reporting_outputs_ok
                else "One or more required reporting outputs are missing."
            ),
        )
    )

    # --------------------------------------------------------------------------
    # Version control discipline checks
    # --------------------------------------------------------------------------
    required_version_rules = {
        "git_history_required",
        "tagged_release_required",
        "config_snapshot_required",
        "stable_experiment_lane_separation_required",
        "deploy_from_approved_release_only",
    }

    version_rules_ok = required_version_rules.issubset(set(matrix.version_control_rules))
    checks.append(
        ValidationCheck(
            name="version_control_rules_complete",
            status="PASS" if version_rules_ok else "FAIL",
            reason=(
                "Required version-control rules are present."
                if version_rules_ok
                else "One or more required version-control rules are missing."
            ),
        )
    )

    # --------------------------------------------------------------------------
    # Extension-lane separation checks
    # --------------------------------------------------------------------------
    optional_upgrades_ok = len(matrix.optional_deployment_upgrades) > 0
    planned_extensions_ok = len(matrix.planned_extension_paths) > 0
    extensions_subset_ok = set(matrix.planned_extension_paths).issubset(set(matrix.optional_deployment_upgrades))

    checks.append(
        ValidationCheck(
            name="optional_deployment_upgrades_present",
            status="PASS" if optional_upgrades_ok else "FAIL",
            reason=(
                "Optional deployment upgrades are recorded."
                if optional_upgrades_ok
                else "Optional deployment upgrades list is empty."
            ),
        )
    )

    checks.append(
        ValidationCheck(
            name="planned_extension_paths_present",
            status="PASS" if planned_extensions_ok else "WARN",
            reason=(
                "Planned extension paths are recorded."
                if planned_extensions_ok
                else "No extension paths are currently planned."
            ),
        )
    )

    checks.append(
        ValidationCheck(
            name="planned_extensions_are_optional_only",
            status="PASS" if extensions_subset_ok else "FAIL",
            reason=(
                "Planned extension paths are correctly contained within the optional-upgrades lane."
                if extensions_subset_ok
                else "One or more planned extension paths are not defined in the optional-upgrades lane."
            ),
        )
    )

    # --------------------------------------------------------------------------
    # Final status
    # --------------------------------------------------------------------------
    pass_count = sum(1 for c in checks if c.status == "PASS")
    warn_count = sum(1 for c in checks if c.status == "WARN")
    fail_count = sum(1 for c in checks if c.status == "FAIL")

    if fail_count > 0:
        overall_status = "FAIL"
    elif warn_count > 0:
        overall_status = "WARN"
    else:
        overall_status = "PASS"

    return ValidationReport(
        generated_at_utc=utc_now_iso(),
        module_name=matrix.module_name,
        overall_status=overall_status,
        pass_count=pass_count,
        warn_count=warn_count,
        fail_count=fail_count,
        checks=[asdict(c) for c in checks],
    )


# ======================================================================================
# SECTION 7 - TEXT SUMMARY BUILD
# ======================================================================================
# Lesson 7 should export a readable human summary as well as JSON.
# ======================================================================================

def build_text_summary(
    matrix: Module9OperationsAssemblyMatrix,
    validation: ValidationReport,
) -> str:
    """
    Build a human-readable summary.

    WHY THIS EXISTS
    ---------------
    The JSON exports are for machine-readable locking.
    The text summary is for fast operator review.
    """
    lines: List[str] = []

    lines.append("=" * 100)
    lines.append("RENKO BOT BUILD - MODULE 9 BOT ASSEMBLY MATRIX")
    lines.append("=" * 100)
    lines.append(f"Generated at UTC            : {matrix.generated_at_utc}")
    lines.append(f"Module                      : {matrix.module_name}")
    lines.append(f"Lesson                      : {matrix.lesson_name}")
    lines.append("")

    lines.append("LOCKED DECISIONS")
    lines.append("-" * 16)
    lines.append(f"Deployment mode             : {matrix.deployment_mode}")
    lines.append(f"Deployment lane             : {matrix.deployment_lane}")
    lines.append(f"Logging structure           : {matrix.logging_structure}")
    lines.append(f"Logging streams             : {matrix.logging_streams}")
    lines.append(f"Persistent state method     : {matrix.persistent_state_method}")
    lines.append(f"Persistent state files      : {matrix.persistent_state_files}")
    lines.append(f"Recovery process            : {matrix.recovery_process}")
    lines.append(f"Recovery verdicts           : {matrix.recovery_verdicts}")
    lines.append(f"Reporting process           : {matrix.reporting_process}")
    lines.append(f"Reporting outputs           : {matrix.reporting_outputs}")
    lines.append(f"Version control rules       : {matrix.version_control_rules}")
    lines.append(f"Stable release path         : {matrix.stable_release_path}")
    lines.append(f"Experiment release path     : {matrix.experiment_release_path}")
    lines.append(f"Optional deployment upgrades: {matrix.optional_deployment_upgrades}")
    lines.append(f"Planned extension paths     : {matrix.planned_extension_paths}")
    lines.append("")

    lines.append("VALIDATION")
    lines.append("-" * 10)
    lines.append(f"Overall status              : {validation.overall_status}")
    lines.append(f"Pass count                  : {validation.pass_count}")
    lines.append(f"Warn count                  : {validation.warn_count}")
    lines.append(f"Fail count                  : {validation.fail_count}")
    lines.append("")

    lines.append("CHECKS")
    lines.append("-" * 6)
    for row in validation.checks:
        lines.append(f"{row['name']:34s} | {row['status']:4s} | {row['reason']}")

    lines.append("")
    lines.append("LOCK NOTE")
    lines.append("-" * 9)
    lines.append(matrix.module_lock_note)

    return "\n".join(lines)


# ======================================================================================
# SECTION 8 - TERMINAL PRINT
# ======================================================================================
# Lesson 7 should show the lock clearly in the terminal.
# ======================================================================================

def print_terminal_summary(
    matrix: Module9OperationsAssemblyMatrix,
    validation: ValidationReport,
) -> None:
    """
    Print a concise terminal summary.

    WHY THIS EXISTS
    ---------------
    Students should be able to see immediately whether the Module 9 lock passed.
    """
    divider = "=" * 100
    print(divider)
    print("MODULE 9 LESSON 7 - BOT ASSEMBLY MATRIX LOCK")
    print(divider)
    print(f"Module                      : {matrix.module_name}")
    print(f"Deployment mode             : {matrix.deployment_mode}")
    print(f"Logging structure           : {matrix.logging_structure}")
    print(f"Persistent state method     : {matrix.persistent_state_method}")
    print(f"Recovery process            : {matrix.recovery_process}")
    print(f"Reporting process           : {matrix.reporting_process}")
    print(f"Validation status           : {validation.overall_status}")
    print(f"Pass / Warn / Fail          : {validation.pass_count} / {validation.warn_count} / {validation.fail_count}")
    print()
    print("Exported files")
    print("--------------")
    print(f"Matrix JSON                 : {MATRIX_JSON_PATH}")
    print(f"Validation JSON             : {VALIDATION_JSON_PATH}")
    print(f"Text summary                : {SUMMARY_TEXT_PATH}")
    print(divider)


# ======================================================================================
# SECTION 9 - MAIN FLOW
# ======================================================================================
# Lesson 7 should be extremely simple:
# - build the lock object
# - validate it
# - export it
# - print it
# ======================================================================================

def main() -> None:
    """
    Main lesson flow.

    WHY THIS FLOW IS CORRECT
    ------------------------
    Lesson 7 is a lock lesson.
    So it should produce the final matrix, validate it, and export it.
    """
    matrix = build_module9_matrix()
    validation = validate_module9_matrix(matrix)

    write_json(MATRIX_JSON_PATH, asdict(matrix))
    write_json(VALIDATION_JSON_PATH, asdict(validation))
    write_text(SUMMARY_TEXT_PATH, build_text_summary(matrix, validation))

    print_terminal_summary(matrix, validation)


if __name__ == "__main__":
    main()