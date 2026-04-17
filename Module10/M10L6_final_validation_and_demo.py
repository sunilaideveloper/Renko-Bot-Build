# M10L6_final_validation_and_demo.py

"""
MODULE 10 - LESSON 6
Final Validation and Demo

PURPOSE
-------
This file is the final capstone handoff file for Module 10.

Lessons 1 to 5 have built, configured, connected, run, and customised the
reference RENGA Lite machine.

Lesson 6 now does the final professional job:

it validates the evidence trail and builds a clean capstone demo pack.

WHY THIS FILE EXISTS
--------------------
A bot is not fully complete just because:
- it was selected properly
- it was configured properly
- it connected cleanly
- it ran once
- it even supported a custom variant

A bot becomes presentation-ready when:
- the expected artifacts exist
- the machine can be explained clearly
- the outputs can be reviewed cleanly
- the demo flow is structured
- the validation outcome is honest

That is what this file does.

COURSE WORKFLOW
---------------
Run Lesson 4 first:

    python M10L4_run_reference_build.py

Run Lesson 5 after that:

    python M10L5_assemble_and_run_custom_variant.py

Then run Lesson 6:

    python M10L6_final_validation_and_demo.py

The file will automatically search inside:

    renga_lite_reference_bot/run_packets

for the latest:
    lesson4_reference_run
    lesson5_custom_variant

folders.

OPTIONAL EXPLICIT RUNS
----------------------
Use a specific project root:

    python M10L6_final_validation_and_demo.py --project-root renga_lite_reference_bot

Use a specific Lesson 4 reference run folder:

    python M10L6_final_validation_and_demo.py --reference-run-dir path/to/lesson4_reference_run

Use both a specific reference run and a specific variant run:

    python M10L6_final_validation_and_demo.py --reference-run-dir path/to/lesson4_reference_run --variant-run-dir path/to/lesson5_custom_variant

IMPORTANT SCOPE NOTE
--------------------
This lesson is validating and packaging the bot.

It is not pretending to produce audited economic performance metrics.

In this lesson, "performance summary" means operational run performance:
- symbols processed
- actions created
- approved / blocked / skipped / queued states
- final state
- artifact completeness
- run verdict

It does NOT pretend to be:
- audited PnL
- broker-confirmed fills
- a full strategy attribution report
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# =============================================================================
# SECTION 1 - REQUIRED ARTIFACT SETS
# =============================================================================
#
# WHY THIS EXISTS
# ---------------
# The final validation lesson needs a clear definition of what "complete"
# means for both the reference run and the optional custom variant run.
#
# These lists define the artifact contracts created by earlier lessons.
#
# Without an explicit artifact contract, final validation becomes vague.
# This section prevents that.
# =============================================================================

REQUIRED_REFERENCE_ARTIFACTS = [
    "run_summary.json",
    "run_events.csv",
    "execution_queue.csv",
    "final_state.json",
    "dashboard_snapshot.json",
    "run_report.md",
]

REQUIRED_VARIANT_ARTIFACTS = [
    "variant_config.json",
    "variant_change_log.json",
    "variant_run_summary.json",
    "variant_decisions.csv",
    "variant_final_state.json",
    "variant_dashboard_snapshot.json",
    "variant_report.md",
]

DEFAULT_PROJECT_ROOT = (Path.cwd() / "renga_lite_reference_bot").resolve()


# =============================================================================
# SECTION 2 - DATA MODELS
# =============================================================================
#
# WHY THIS EXISTS
# ---------------
# This lesson is not just reading files.
#
# It is building a final validation and presentation pack, so the structures
# need to be explicit and readable.
# =============================================================================

@dataclass
class ArtifactCheck:
    group_name: str
    artifact_name: str
    path: str
    exists: bool
    status: str
    message: str


@dataclass
class ValidationResult:
    item: str
    status: str
    message: str
    operational_meaning: str
    action: str


@dataclass
class ReferenceRunSummary:
    run_dir: str
    build_name: str
    run_mode: str
    session_name: str
    run_verdict: str
    validation_status: str
    symbols_processed: int
    bars_processed_total: int
    bricks_created_total: int
    features_created_total: int
    strategy_actions_total: int
    approved_actions_total: int
    blocked_actions_total: int
    skipped_actions_total: int
    queued_actions_total: int
    run_events_count: int
    execution_queue_count: int


@dataclass
class VariantRunSummary:
    run_dir: str
    variant_name: str
    reference_build_name: str
    run_mode: str
    session_name: str
    run_verdict: str
    validation_status: str
    change_log_count: int
    symbols_processed: int
    bars_processed_total: int
    bricks_created_total: int
    features_created_total: int
    strategy_actions_total: int
    approved_actions_total: int
    blocked_actions_total: int
    skipped_actions_total: int
    queued_actions_total: int


@dataclass
class ScreenshotTask:
    order: int
    title: str
    target_file: str
    what_to_capture: str
    why_it_matters: str


@dataclass
class DemoStep:
    order: int
    title: str
    what_to_show: str
    why_it_matters: str
    narration_focus: str


# =============================================================================
# SECTION 3 - GENERAL HELPERS
# =============================================================================
#
# WHY THIS EXISTS
# ---------------
# The rest of the lesson needs reliable helper functions for:
# - loading JSON
# - counting CSV rows
# - serialising nested structures
# - creating validation records
# =============================================================================

def utc_text() -> str:
    """Return a clean UTC timestamp for reports and artifacts."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def serialise_for_json(value: Any) -> Any:
    """Convert nested objects into JSON-safe structures."""
    if isinstance(value, Path):
        return str(value)

    if isinstance(value, dict):
        return {key: serialise_for_json(val) for key, val in value.items()}

    if isinstance(value, list):
        return [serialise_for_json(item) for item in value]

    return value


def load_json(path: Path) -> Dict[str, Any]:
    """Load a JSON file and return the parsed dictionary."""
    return json.loads(path.read_text(encoding="utf-8"))


def count_csv_rows(path: Path) -> int:
    """
    Count the number of data rows in a CSV file.

    IMPORTANT
    ---------
    This subtracts one row for the header when the file has content.
    Empty CSV files return zero.
    """
    if not path.exists():
        return 0

    text = path.read_text(encoding="utf-8").strip()

    if not text:
        return 0

    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        row_count = sum(1 for _ in reader)

    return max(row_count - 1, 0)


def read_first_rows(path: Path, max_rows: int = 3) -> List[Dict[str, Any]]:
    """
    Read a small preview from a CSV file.

    This is useful for creating presentation snapshots without loading or
    displaying an entire CSV file.
    """
    if not path.exists():
        return []

    if not path.read_text(encoding="utf-8").strip():
        return []

    rows: List[Dict[str, Any]] = []

    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)

        for index, row in enumerate(reader):
            if index >= max_rows:
                break

            rows.append(dict(row))

    return rows


def make_validation(
    item: str,
    status: str,
    message: str,
    operational_meaning: str,
    action: str,
) -> ValidationResult:
    """Create a structured validation record."""
    return ValidationResult(
        item=item,
        status=status,
        message=message,
        operational_meaning=operational_meaning,
        action=action,
    )


# =============================================================================
# SECTION 4 - PATH DISCOVERY
# =============================================================================
#
# WHY THIS EXISTS
# ---------------
# The lesson should be practical.
#
# If the user does not pass explicit run directories, the file should try to
# locate the latest relevant folders automatically.
#
# This prevents the final validation lesson becoming too brittle or annoying
# to run in a teaching setting.
# =============================================================================

def find_latest_lesson_folder(project_root: Path, lesson_folder_name: str) -> Optional[Path]:
    """
    Find the most recently modified folder matching the requested lesson folder.

    Example targets:
        lesson4_reference_run
        lesson5_custom_variant

    The search starts inside the project root, normally:
        renga_lite_reference_bot
    """
    if not project_root.exists():
        return None

    candidates = [path for path in project_root.rglob(lesson_folder_name) if path.is_dir()]

    if not candidates:
        return None

    candidates.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    return candidates[0]


def resolve_reference_run_dir(project_root: Path, provided_path: Optional[str]) -> Optional[Path]:
    """
    Resolve the Lesson 4 reference run directory.

    Priority:
    1. Use explicit --reference-run-dir if supplied.
    2. Otherwise auto-discover the latest lesson4_reference_run folder.
    """
    if provided_path:
        return Path(provided_path).resolve()

    return find_latest_lesson_folder(project_root, "lesson4_reference_run")


def resolve_variant_run_dir(project_root: Path, provided_path: Optional[str]) -> Optional[Path]:
    """
    Resolve the Lesson 5 custom variant directory.

    Priority:
    1. Use explicit --variant-run-dir if supplied.
    2. Otherwise auto-discover the latest lesson5_custom_variant folder.
    """
    if provided_path:
        return Path(provided_path).resolve()

    return find_latest_lesson_folder(project_root, "lesson5_custom_variant")


# =============================================================================
# SECTION 5 - ARTIFACT CHECKING
# =============================================================================
#
# WHY THIS EXISTS
# ---------------
# This is one of the most important sections in the lesson.
#
# It converts folders into explicit artifact checks instead of vague opinions.
#
# INPUT
# -----
# A run folder and the required artifact list for that run type.
#
# OUTPUT
# ------
# A list of ArtifactCheck records.
# =============================================================================

def check_artifacts(
    group_name: str,
    run_dir: Optional[Path],
    artifact_names: List[str],
) -> List[ArtifactCheck]:
    """Check whether the required artifacts exist inside the run directory."""
    checks: List[ArtifactCheck] = []

    if run_dir is None:
        for artifact_name in artifact_names:
            checks.append(
                ArtifactCheck(
                    group_name=group_name,
                    artifact_name=artifact_name,
                    path="NOT_RESOLVED",
                    exists=False,
                    status="BLOCKED" if group_name == "reference_run" else "WARN",
                    message=f"{group_name} directory was not resolved, so this artifact could not be checked.",
                )
            )

        return checks

    for artifact_name in artifact_names:
        artifact_path = run_dir / artifact_name
        exists = artifact_path.exists()

        status = "PASS" if exists else ("BLOCKED" if group_name == "reference_run" else "WARN")

        message = (
            "Artifact exists and can be used in the capstone pack."
            if exists
            else "Expected artifact was not found in the run folder."
        )

        checks.append(
            ArtifactCheck(
                group_name=group_name,
                artifact_name=artifact_name,
                path=str(artifact_path),
                exists=exists,
                status=status,
                message=message,
            )
        )

    return checks


# =============================================================================
# SECTION 6 - SUMMARY EXTRACTION
# =============================================================================
#
# WHY THIS EXISTS
# ---------------
# Final validation should not just check file existence.
#
# It should also extract the key facts needed for the final demo.
#
# These functions read the machine-readable summaries written by earlier
# lessons and turn them into compact, presentation-ready objects.
# =============================================================================

def extract_reference_summary(run_dir: Path) -> ReferenceRunSummary:
    """Read Lesson 4 artifacts and build a compact reference-run summary."""
    run_summary_path = run_dir / "run_summary.json"
    run_summary = load_json(run_summary_path)

    run_events_path = run_dir / "run_events.csv"
    execution_queue_path = run_dir / "execution_queue.csv"

    return ReferenceRunSummary(
        run_dir=str(run_dir),
        build_name=run_summary.get("build_name", "UNKNOWN_REFERENCE_BUILD"),
        run_mode=run_summary.get("run_mode", "UNKNOWN"),
        session_name=run_summary.get("session_name", "UNKNOWN_SESSION"),
        run_verdict=run_summary.get("run_verdict", "UNKNOWN"),
        validation_status=run_summary.get("validation_status", "UNKNOWN"),
        symbols_processed=int(run_summary.get("symbols_processed", 0)),
        bars_processed_total=int(run_summary.get("bars_processed_total", 0)),
        bricks_created_total=int(run_summary.get("bricks_created_total", 0)),
        features_created_total=int(run_summary.get("features_created_total", 0)),
        strategy_actions_total=int(run_summary.get("strategy_actions_total", 0)),
        approved_actions_total=int(run_summary.get("approved_actions_total", 0)),
        blocked_actions_total=int(run_summary.get("blocked_actions_total", 0)),
        skipped_actions_total=int(run_summary.get("skipped_actions_total", 0)),
        queued_actions_total=int(run_summary.get("queued_actions_total", 0)),
        run_events_count=count_csv_rows(run_events_path),
        execution_queue_count=count_csv_rows(execution_queue_path),
    )


def extract_variant_summary(run_dir: Path) -> VariantRunSummary:
    """Read Lesson 5 artifacts and build a compact custom-variant summary."""
    summary_path = run_dir / "variant_run_summary.json"
    summary = load_json(summary_path)

    return VariantRunSummary(
        run_dir=str(run_dir),
        variant_name=summary.get("variant_name", "UNKNOWN_VARIANT"),
        reference_build_name=summary.get("reference_build_name", "UNKNOWN_REFERENCE_BUILD"),
        run_mode=summary.get("run_mode", "UNKNOWN"),
        session_name=summary.get("session_name", "UNKNOWN_SESSION"),
        run_verdict=summary.get("run_verdict", "UNKNOWN"),
        validation_status=summary.get("validation_status", "UNKNOWN"),
        change_log_count=int(summary.get("change_log_count", 0)),
        symbols_processed=int(summary.get("symbols_processed", 0)),
        bars_processed_total=int(summary.get("bars_processed_total", 0)),
        bricks_created_total=int(summary.get("bricks_created_total", 0)),
        features_created_total=int(summary.get("features_created_total", 0)),
        strategy_actions_total=int(summary.get("strategy_actions_total", 0)),
        approved_actions_total=int(summary.get("approved_actions_total", 0)),
        blocked_actions_total=int(summary.get("blocked_actions_total", 0)),
        skipped_actions_total=int(summary.get("skipped_actions_total", 0)),
        queued_actions_total=int(summary.get("queued_actions_total", 0)),
    )


# =============================================================================
# SECTION 7 - FINAL VALIDATION LOGIC
# =============================================================================
#
# WHY THIS EXISTS
# ---------------
# The lesson needs one honest final verdict:
# - PASS
# - WARN
# - BLOCKED
#
# REFERENCE RULE
# --------------
# The reference run is mandatory.
#
# If the reference evidence trail is broken, the capstone pack cannot honestly
# pass.
#
# VARIANT RULE
# ------------
# The custom variant is valuable and expected by this stage, but the capstone
# can still be built around the reference machine if the variant is absent.
#
# That produces a WARN rather than a PASS.
# =============================================================================

def validate_capstone_pack(
    reference_checks: List[ArtifactCheck],
    variant_checks: List[ArtifactCheck],
    reference_summary: Optional[ReferenceRunSummary],
    variant_summary: Optional[VariantRunSummary],
    reference_run_dir: Optional[Path],
    variant_run_dir: Optional[Path],
) -> Tuple[List[ValidationResult], str, Dict[str, int]]:
    """Validate the full capstone pack and return detailed checks plus final verdict."""
    results: List[ValidationResult] = []

    # -------------------------------------------------------------------------
    # Reference run directory check
    # -------------------------------------------------------------------------
    if reference_run_dir is None:
        results.append(
            make_validation(
                "reference_run_dir",
                "BLOCKED",
                "Reference run directory was not resolved.",
                "The capstone has no benchmark evidence packet to validate.",
                "Run M10L4_run_reference_build.py or provide --reference-run-dir.",
            )
        )
    else:
        results.append(
            make_validation(
                "reference_run_dir",
                "PASS",
                f"Reference run directory resolved: {reference_run_dir}",
                "The capstone has a concrete benchmark run folder to inspect.",
                "No action required.",
            )
        )

    # -------------------------------------------------------------------------
    # Reference artifact completeness
    # -------------------------------------------------------------------------
    missing_reference = [check for check in reference_checks if not check.exists]

    if missing_reference:
        results.append(
            make_validation(
                "reference_artifact_set",
                "BLOCKED",
                f"{len(missing_reference)} reference-run artifacts are missing.",
                "The official benchmark machine does not have a complete enough evidence trail to pass final handoff.",
                "Re-run M10L4_run_reference_build.py or restore the missing reference artifacts.",
            )
        )
    else:
        results.append(
            make_validation(
                "reference_artifact_set",
                "PASS",
                "All required reference-run artifacts are present.",
                "The benchmark machine has a complete evidence packet for final validation.",
                "No action required.",
            )
        )

    # -------------------------------------------------------------------------
    # Reference run verdict
    # -------------------------------------------------------------------------
    if reference_summary is not None:
        if reference_summary.run_verdict == "PASS":
            results.append(
                make_validation(
                    "reference_run_verdict",
                    "PASS",
                    f"Reference run verdict is {reference_summary.run_verdict}.",
                    "The benchmark machine was already judged as a clean run before entering the final handoff lesson.",
                    "No action required.",
                )
            )

        elif reference_summary.run_verdict == "WARN":
            results.append(
                make_validation(
                    "reference_run_verdict",
                    "WARN",
                    f"Reference run verdict is {reference_summary.run_verdict}.",
                    "The benchmark run exists, but it carried known weaknesses or incomplete conditions.",
                    "Acknowledge those weaknesses in the final demo pack.",
                )
            )

        else:
            results.append(
                make_validation(
                    "reference_run_verdict",
                    "BLOCKED",
                    f"Reference run verdict is {reference_summary.run_verdict}.",
                    "The benchmark machine should not be presented as fully validated.",
                    "Fix the reference run before using it as the capstone benchmark.",
                )
            )

    # -------------------------------------------------------------------------
    # Variant run directory check
    # -------------------------------------------------------------------------
    if variant_run_dir is None:
        results.append(
            make_validation(
                "variant_run_dir",
                "WARN",
                "Custom variant run directory was not resolved.",
                "The final pack can still validate the benchmark reference machine, but it cannot include the expected variant branch evidence.",
                "Run M10L5_assemble_and_run_custom_variant.py or provide --variant-run-dir.",
            )
        )
    else:
        results.append(
            make_validation(
                "variant_run_dir",
                "PASS",
                f"Custom variant run directory resolved: {variant_run_dir}",
                "The capstone can include both the benchmark machine and its controlled branch.",
                "No action required.",
            )
        )

    # -------------------------------------------------------------------------
    # Variant artifact completeness
    # -------------------------------------------------------------------------
    if variant_run_dir is not None:
        missing_variant = [check for check in variant_checks if not check.exists]

        if missing_variant:
            results.append(
                make_validation(
                    "variant_artifact_set",
                    "WARN",
                    f"{len(missing_variant)} custom-variant artifacts are missing.",
                    "The capstone can still present the reference machine, but the variant branch is not fully evidenced.",
                    "Re-run M10L5_assemble_and_run_custom_variant.py or restore the missing variant artifacts.",
                )
            )
        else:
            results.append(
                make_validation(
                    "variant_artifact_set",
                    "PASS",
                    "All expected custom-variant artifacts are present.",
                    "The capstone can show both the official benchmark run and the controlled custom branch cleanly.",
                    "No action required.",
                )
            )

    # -------------------------------------------------------------------------
    # Variant run verdict
    # -------------------------------------------------------------------------
    if variant_summary is not None:
        if variant_summary.run_verdict == "PASS":
            results.append(
                make_validation(
                    "variant_run_verdict",
                    "PASS",
                    f"Variant run verdict is {variant_summary.run_verdict}.",
                    "The custom branch remained a disciplined architectural variant of the benchmark machine.",
                    "No action required.",
                )
            )

        elif variant_summary.run_verdict == "WARN":
            results.append(
                make_validation(
                    "variant_run_verdict",
                    "WARN",
                    f"Variant run verdict is {variant_summary.run_verdict}.",
                    "The custom branch is usable in the capstone discussion, but it should be presented with caveats.",
                    "Acknowledge the weaker areas of the custom branch in the final demo.",
                )
            )

        else:
            results.append(
                make_validation(
                    "variant_run_verdict",
                    "WARN",
                    f"Variant run verdict is {variant_summary.run_verdict}.",
                    "The reference machine may still be valid, but the custom branch should not be presented as a clean success story.",
                    "Use the custom branch only as a cautionary or partial example.",
                )
            )

    # -------------------------------------------------------------------------
    # Collapse validation into verdict
    # -------------------------------------------------------------------------
    counts = {"PASS": 0, "WARN": 0, "BLOCKED": 0}

    for result in results:
        counts[result.status] += 1

    if counts["BLOCKED"] > 0:
        verdict = "BLOCKED"

    elif counts["WARN"] > 0:
        verdict = "WARN"

    else:
        verdict = "PASS"

    return results, verdict, counts


# =============================================================================
# SECTION 8 - PRESENTATION-PACK BUILDERS
# =============================================================================
#
# WHY THIS EXISTS
# ---------------
# Lesson 6 is not only a validator.
#
# It is also a pack-builder that helps the learner present the finished machine.
#
# These functions create:
# - screenshot capture plan
# - demo walkthrough sequence
# - presentation snapshot
# =============================================================================

def build_screenshot_tasks(
    reference_run_dir: Optional[Path],
    variant_run_dir: Optional[Path],
) -> List[ScreenshotTask]:
    """Build a manual screenshot capture plan for the final demo."""
    tasks: List[ScreenshotTask] = []

    if reference_run_dir is not None:
        tasks.extend(
            [
                ScreenshotTask(
                    order=1,
                    title="Reference run folder view",
                    target_file=str(reference_run_dir),
                    what_to_capture="The Lesson 4 reference run folder showing the full artifact set.",
                    why_it_matters="This proves the benchmark machine left behind a proper evidence packet.",
                ),
                ScreenshotTask(
                    order=2,
                    title="Reference run report",
                    target_file=str(reference_run_dir / "run_report.md"),
                    what_to_capture="The top section of the reference run report showing build identity and run verdict.",
                    why_it_matters="This is the clean headline proof that the benchmark run was reviewed properly.",
                ),
                ScreenshotTask(
                    order=3,
                    title="Reference dashboard snapshot",
                    target_file=str(reference_run_dir / "dashboard_snapshot.json"),
                    what_to_capture="The operator summary and symbol cards from the dashboard snapshot.",
                    why_it_matters="This shows what the operator-facing machine view looks like after the run.",
                ),
                ScreenshotTask(
                    order=4,
                    title="Reference execution queue",
                    target_file=str(reference_run_dir / "execution_queue.csv"),
                    what_to_capture="The header and first few routed execution rows.",
                    why_it_matters="This shows what approved actions looked like operationally.",
                ),
                ScreenshotTask(
                    order=5,
                    title="Reference final state",
                    target_file=str(reference_run_dir / "final_state.json"),
                    what_to_capture="The end-of-run symbol states showing where the machine finished.",
                    why_it_matters="This proves the machine has a readable end-state, not just a noisy path.",
                ),
            ]
        )

    if variant_run_dir is not None:
        tasks.extend(
            [
                ScreenshotTask(
                    order=6,
                    title="Variant change log",
                    target_file=str(variant_run_dir / "variant_change_log.json"),
                    what_to_capture="The change log showing what changed from the reference build.",
                    why_it_matters="This is the clearest proof that the custom branch was deliberate and documented.",
                ),
                ScreenshotTask(
                    order=7,
                    title="Variant run summary",
                    target_file=str(variant_run_dir / "variant_run_summary.json"),
                    what_to_capture="The top of the variant run summary showing identity, verdict, and totals.",
                    why_it_matters="This makes the variant understandable as a branch of the benchmark machine.",
                ),
                ScreenshotTask(
                    order=8,
                    title="Variant decisions file",
                    target_file=str(variant_run_dir / "variant_decisions.csv"),
                    what_to_capture="The header and first few rows from the variant decisions CSV.",
                    why_it_matters="This shows how the customised machine behaved at decision level.",
                ),
            ]
        )

    return tasks


def build_demo_steps(
    reference_summary: Optional[ReferenceRunSummary],
    variant_summary: Optional[VariantRunSummary],
) -> List[DemoStep]:
    """Build a recommended walkthrough sequence for the final capstone presentation."""
    steps: List[DemoStep] = [
        DemoStep(
            order=1,
            title="Introduce the finished reference machine",
            what_to_show="Start with the benchmark reference build identity and the validated artifact folder.",
            why_it_matters="This establishes that the learner has a finished machine, not loose module fragments.",
            narration_focus="Explain that the reference build is the benchmark machine the rest of the demo depends on.",
        ),
        DemoStep(
            order=2,
            title="Show the run verdict and summary",
            what_to_show="Open run_summary.json or run_report.md and highlight the run verdict and core totals.",
            why_it_matters="This gives the audience the high-level answer before diving into detail.",
            narration_focus="Explain that the machine was not only run, but reviewed and judged.",
        ),
        DemoStep(
            order=3,
            title="Show the queue and final state",
            what_to_show="Show execution_queue.csv and final_state.json together.",
            why_it_matters="This makes the run operationally intelligible: what was routed and where the machine finished.",
            narration_focus="Explain approved, blocked, queued, and final-position states in plain English.",
        ),
        DemoStep(
            order=4,
            title="Show the dashboard-facing view",
            what_to_show="Show dashboard_snapshot.json or its key extracted fields.",
            why_it_matters="This proves the bot can be supervised and reviewed like a real operator-facing machine.",
            narration_focus="Explain that visibility is part of the product, not an optional extra.",
        ),
    ]

    if reference_summary is not None:
        steps.append(
            DemoStep(
                order=5,
                title="Summarise the benchmark machine counts",
                what_to_show=(
                    f"Highlight reference totals: symbols={reference_summary.symbols_processed}, "
                    f"actions={reference_summary.strategy_actions_total}, "
                    f"queued={reference_summary.queued_actions_total}."
                ),
                why_it_matters="This gives the audience one clean benchmark snapshot of machine behaviour.",
                narration_focus="Explain that these are operational run totals, not audited PnL metrics.",
            )
        )

    if variant_summary is not None:
        steps.extend(
            [
                DemoStep(
                    order=6,
                    title="Introduce the custom variant branch",
                    what_to_show="Show the custom variant name and change log.",
                    why_it_matters="This proves the learner can branch the machine without losing architectural discipline.",
                    narration_focus="Explain exactly what changed, why it changed, and what stayed fixed.",
                ),
                DemoStep(
                    order=7,
                    title="Show the custom variant run outcome",
                    what_to_show="Open variant_run_summary.json and variant_report.md.",
                    why_it_matters="This shows the custom branch was not just defined, but actually run and reviewed.",
                    narration_focus="Compare the variant to the benchmark machine without pretending it is a full redesign.",
                ),
            ]
        )

    steps.append(
        DemoStep(
            order=8,
            title="Close with the capstone judgement",
            what_to_show="Show the final capstone validation summary.",
            why_it_matters="This is the final handoff moment of the whole module.",
            narration_focus="Explain whether the finished bot is presentation-ready and why.",
        )
    )

    # Renumber steps cleanly in case conditional steps changed the flow.
    for index, step in enumerate(steps, start=1):
        step.order = index

    return steps


def build_presentation_snapshot(
    capstone_verdict: str,
    validation_results: List[ValidationResult],
    reference_summary: Optional[ReferenceRunSummary],
    variant_summary: Optional[VariantRunSummary],
    reference_run_dir: Optional[Path],
    variant_run_dir: Optional[Path],
) -> Dict[str, Any]:
    """Build a condensed presentation snapshot for slide text or PDF export."""
    if capstone_verdict == "PASS":
        headline_message = "Finished machine validated and ready for final presentation."

    elif capstone_verdict == "WARN":
        headline_message = "Finished machine is usable, but the final pack should acknowledge weaker areas."

    else:
        headline_message = "Finished machine should not be presented as fully validated yet."

    snapshot: Dict[str, Any] = {
        "generated_at": utc_text(),
        "capstone_verdict": capstone_verdict,
        "headline_message": headline_message,
        "reference_run_dir": str(reference_run_dir) if reference_run_dir else "NOT_RESOLVED",
        "variant_run_dir": str(variant_run_dir) if variant_run_dir else "NOT_RESOLVED",
        "validation_highlights": [serialise_for_json(asdict(result)) for result in validation_results],
    }

    if reference_summary is not None:
        snapshot["reference_summary"] = serialise_for_json(asdict(reference_summary))

    if variant_summary is not None:
        snapshot["variant_summary"] = serialise_for_json(asdict(variant_summary))

    return snapshot


# =============================================================================
# SECTION 9 - OUTPUT WRITING
# =============================================================================
#
# WHY THIS EXISTS
# ---------------
# The lesson must leave behind a proper capstone pack folder.
#
# FILES WRITTEN
# -------------
# - capstone_validation_summary.json
# - capstone_artifact_manifest.csv
# - capstone_screenshot_capture_plan.md
# - capstone_demo_walkthrough.md
# - capstone_presentation_snapshot.json
# - capstone_report.md
# =============================================================================

def resolve_output_dir(project_root: Path) -> Path:
    """Create the Lesson 6 capstone demo pack directory."""
    output_dir = project_root / "capstone_demo_pack"
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    """Write JSON to disk."""
    path.write_text(json.dumps(serialise_for_json(payload), indent=2), encoding="utf-8")


def write_artifact_manifest(path: Path, checks: List[ArtifactCheck]) -> None:
    """Write a CSV manifest of all artifact checks."""
    rows = [serialise_for_json(asdict(check)) for check in checks]

    if not rows:
        path.write_text("", encoding="utf-8")
        return

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def write_screenshot_plan(path: Path, tasks: List[ScreenshotTask]) -> None:
    """Write the screenshot capture plan markdown."""
    lines = [
        "# Module 10 Lesson 6 - Screenshot Capture Plan",
        "",
        "This file is a manual screenshot plan for the final capstone presentation.",
        "It tells the learner what to capture, in what order, and why it matters.",
        "",
    ]

    for task in tasks:
        lines.extend(
            [
                f"## {task.order}. {task.title}",
                f"- **Target file:** {task.target_file}",
                f"- **What to capture:** {task.what_to_capture}",
                f"- **Why it matters:** {task.why_it_matters}",
                "",
            ]
        )

    path.write_text("\n".join(lines), encoding="utf-8")


def write_demo_walkthrough(path: Path, steps: List[DemoStep]) -> None:
    """Write the capstone walkthrough sequence markdown."""
    lines = [
        "# Module 10 Lesson 6 - Demo Walkthrough",
        "",
        "This file is the recommended on-camera sequence for demonstrating the finished machine clearly and professionally.",
        "",
    ]

    for step in steps:
        lines.extend(
            [
                f"## {step.order}. {step.title}",
                f"- **What to show:** {step.what_to_show}",
                f"- **Why it matters:** {step.why_it_matters}",
                f"- **Narration focus:** {step.narration_focus}",
                "",
            ]
        )

    path.write_text("\n".join(lines), encoding="utf-8")


def write_capstone_report(
    path: Path,
    capstone_verdict: str,
    validation_results: List[ValidationResult],
    reference_summary: Optional[ReferenceRunSummary],
    variant_summary: Optional[VariantRunSummary],
    screenshot_tasks: List[ScreenshotTask],
    demo_steps: List[DemoStep],
) -> None:
    """Write the final human-readable capstone report."""
    lines = [
        "# Module 10 Lesson 6 - Final Validation and Demo Report",
        "",
        f"- **Capstone verdict:** {capstone_verdict}",
        f"- **Generated at:** {utc_text()}",
        "",
        "## Validation Results",
    ]

    for result in validation_results:
        lines.extend(
            [
                f"- **[{result.status}] {result.item}**",
                f"  - Message: {result.message}",
                f"  - Operational meaning: {result.operational_meaning}",
                f"  - Action: {result.action}",
            ]
        )

    if reference_summary is not None:
        lines.extend(
            [
                "",
                "## Reference Run Summary",
                f"- **Build name:** {reference_summary.build_name}",
                f"- **Run mode:** {reference_summary.run_mode}",
                f"- **Session name:** {reference_summary.session_name}",
                f"- **Run verdict:** {reference_summary.run_verdict}",
                f"- **Validation status:** {reference_summary.validation_status}",
                f"- **Symbols processed:** {reference_summary.symbols_processed}",
                f"- **Bars processed:** {reference_summary.bars_processed_total}",
                f"- **Bricks created:** {reference_summary.bricks_created_total}",
                f"- **Features created:** {reference_summary.features_created_total}",
                f"- **Strategy actions:** {reference_summary.strategy_actions_total}",
                f"- **Approved actions:** {reference_summary.approved_actions_total}",
                f"- **Blocked actions:** {reference_summary.blocked_actions_total}",
                f"- **Skipped actions:** {reference_summary.skipped_actions_total}",
                f"- **Queued actions:** {reference_summary.queued_actions_total}",
                f"- **Run events count:** {reference_summary.run_events_count}",
                f"- **Execution queue rows:** {reference_summary.execution_queue_count}",
            ]
        )

    if variant_summary is not None:
        lines.extend(
            [
                "",
                "## Custom Variant Summary",
                f"- **Variant name:** {variant_summary.variant_name}",
                f"- **Reference build:** {variant_summary.reference_build_name}",
                f"- **Run mode:** {variant_summary.run_mode}",
                f"- **Session name:** {variant_summary.session_name}",
                f"- **Run verdict:** {variant_summary.run_verdict}",
                f"- **Validation status:** {variant_summary.validation_status}",
                f"- **Change log count:** {variant_summary.change_log_count}",
                f"- **Symbols processed:** {variant_summary.symbols_processed}",
                f"- **Bars processed:** {variant_summary.bars_processed_total}",
                f"- **Bricks created:** {variant_summary.bricks_created_total}",
                f"- **Features created:** {variant_summary.features_created_total}",
                f"- **Strategy actions:** {variant_summary.strategy_actions_total}",
                f"- **Approved actions:** {variant_summary.approved_actions_total}",
                f"- **Blocked actions:** {variant_summary.blocked_actions_total}",
                f"- **Skipped actions:** {variant_summary.skipped_actions_total}",
                f"- **Queued actions:** {variant_summary.queued_actions_total}",
            ]
        )

    lines.extend(
        [
            "",
            "## Screenshot Plan Summary",
            f"- **Planned captures:** {len(screenshot_tasks)}",
            "",
            "## Demo Walkthrough Summary",
            f"- **Demo steps:** {len(demo_steps)}",
            "",
            "## Lesson 6 Outcome",
            "This capstone report validates whether the finished machine has a complete enough evidence trail to be presented professionally. It also turns the artifact set into a structured final demo pack rather than leaving the learner with loose files and vague explanations.",
            "",
        ]
    )

    path.write_text("\n".join(lines), encoding="utf-8")


# =============================================================================
# SECTION 10 - CONSOLE SUMMARY
# =============================================================================
#
# WHY THIS EXISTS
# ---------------
# The learner needs a final at-a-glance answer to whether the capstone pack is
# presentation-ready.
# =============================================================================

def print_console_summary(
    project_root: Path,
    reference_run_dir: Optional[Path],
    variant_run_dir: Optional[Path],
    validation_results: List[ValidationResult],
    verdict: str,
    counts: Dict[str, int],
    output_dir: Path,
) -> None:
    """Print the final capstone validation summary."""
    print("\n" + "=" * 88)
    print("MODULE 10 - LESSON 6 | FINAL VALIDATION AND DEMO")
    print("=" * 88)

    print(f"Project root      : {project_root}")
    print(f"Reference run dir : {reference_run_dir if reference_run_dir else 'NOT_RESOLVED'}")
    print(f"Variant run dir   : {variant_run_dir if variant_run_dir else 'NOT_RESOLVED'}")
    print(f"Capstone verdict  : {verdict}")
    print()

    print("VALIDATION COUNTS")
    print("-" * 88)
    print(f"PASS    : {counts['PASS']}")
    print(f"WARN    : {counts['WARN']}")
    print(f"BLOCKED : {counts['BLOCKED']}")
    print()

    print("VALIDATION DETAILS")
    print("-" * 88)

    for result in validation_results:
        print(f"[{result.status}] {result.item} :: {result.message}")

    print()

    print("CAPSTONE DEMO PACK")
    print("-" * 88)
    print(output_dir)

    print("\nINTERPRETATION")
    print("-" * 88)

    if verdict == "PASS":
        print("The finished machine has a clean enough evidence trail to be presented professionally.")

    elif verdict == "WARN":
        print("The finished machine is largely usable, but the demo pack should acknowledge missing or weaker areas.")

    else:
        print("The finished machine should not be presented as fully validated until the blocked issues are fixed.")

    print("=" * 88 + "\n")


# =============================================================================
# SECTION 11 - ARGUMENTS
# =============================================================================
#
# WHY THIS EXISTS
# ---------------
# The lesson should be easy to run either from auto-discovery or explicit paths.
# =============================================================================

def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for Lesson 6."""
    parser = argparse.ArgumentParser(description="Final validation and demo pack builder for Module 10.")

    parser.add_argument(
        "--project-root",
        type=str,
        default=str(DEFAULT_PROJECT_ROOT),
        help="Root folder of the finished reference bot project.",
    )

    parser.add_argument(
        "--reference-run-dir",
        type=str,
        default=None,
        help="Optional explicit path to the Lesson 4 reference run folder.",
    )

    parser.add_argument(
        "--variant-run-dir",
        type=str,
        default=None,
        help="Optional explicit path to the Lesson 5 custom variant folder.",
    )

    return parser.parse_args()


# =============================================================================
# SECTION 12 - MAIN
# =============================================================================
#
# WHY THIS EXISTS
# ---------------
# This is the full final validation and demo-pack workflow.
#
# WHAT HAPPENS HERE
# -----------------
# 1. Resolve project root
# 2. Resolve reference and variant run directories
# 3. Check artifact completeness
# 4. Extract the key run summaries
# 5. Validate final capstone readiness
# 6. Build screenshot plan and demo walkthrough
# 7. Write the capstone demo pack
# 8. Print the final verdict
# =============================================================================

def main() -> None:
    """Run the full Lesson 6 final validation and demo-pack workflow."""
    args = parse_args()

    project_root = Path(args.project_root).resolve()

    reference_run_dir = resolve_reference_run_dir(
        project_root=project_root,
        provided_path=args.reference_run_dir,
    )

    variant_run_dir = resolve_variant_run_dir(
        project_root=project_root,
        provided_path=args.variant_run_dir,
    )

    reference_checks = check_artifacts(
        group_name="reference_run",
        run_dir=reference_run_dir,
        artifact_names=REQUIRED_REFERENCE_ARTIFACTS,
    )

    variant_checks = check_artifacts(
        group_name="variant_run",
        run_dir=variant_run_dir,
        artifact_names=REQUIRED_VARIANT_ARTIFACTS,
    )

    reference_summary: Optional[ReferenceRunSummary] = None

    if reference_run_dir is not None and all(check.exists for check in reference_checks):
        reference_summary = extract_reference_summary(reference_run_dir)

    variant_summary: Optional[VariantRunSummary] = None

    if variant_run_dir is not None and all(check.exists for check in variant_checks):
        variant_summary = extract_variant_summary(variant_run_dir)

    validation_results, verdict, counts = validate_capstone_pack(
        reference_checks=reference_checks,
        variant_checks=variant_checks,
        reference_summary=reference_summary,
        variant_summary=variant_summary,
        reference_run_dir=reference_run_dir,
        variant_run_dir=variant_run_dir,
    )

    screenshot_tasks = build_screenshot_tasks(
        reference_run_dir=reference_run_dir,
        variant_run_dir=variant_run_dir,
    )

    demo_steps = build_demo_steps(
        reference_summary=reference_summary,
        variant_summary=variant_summary,
    )

    presentation_snapshot = build_presentation_snapshot(
        capstone_verdict=verdict,
        validation_results=validation_results,
        reference_summary=reference_summary,
        variant_summary=variant_summary,
        reference_run_dir=reference_run_dir,
        variant_run_dir=variant_run_dir,
    )

    output_dir = resolve_output_dir(project_root)

    write_json(
        output_dir / "capstone_validation_summary.json",
        {
            "generated_at": utc_text(),
            "capstone_verdict": verdict,
            "validation_counts": counts,
            "reference_run_dir": str(reference_run_dir) if reference_run_dir else "NOT_RESOLVED",
            "variant_run_dir": str(variant_run_dir) if variant_run_dir else "NOT_RESOLVED",
            "validation_results": [serialise_for_json(asdict(result)) for result in validation_results],
            "reference_summary": serialise_for_json(asdict(reference_summary)) if reference_summary else None,
            "variant_summary": serialise_for_json(asdict(variant_summary)) if variant_summary else None,
        },
    )

    write_artifact_manifest(
        output_dir / "capstone_artifact_manifest.csv",
        reference_checks + variant_checks,
    )

    write_screenshot_plan(
        output_dir / "capstone_screenshot_capture_plan.md",
        screenshot_tasks,
    )

    write_demo_walkthrough(
        output_dir / "capstone_demo_walkthrough.md",
        demo_steps,
    )

    write_json(
        output_dir / "capstone_presentation_snapshot.json",
        presentation_snapshot,
    )

    write_capstone_report(
        path=output_dir / "capstone_report.md",
        capstone_verdict=verdict,
        validation_results=validation_results,
        reference_summary=reference_summary,
        variant_summary=variant_summary,
        screenshot_tasks=screenshot_tasks,
        demo_steps=demo_steps,
    )

    print_console_summary(
        project_root=project_root,
        reference_run_dir=reference_run_dir,
        variant_run_dir=variant_run_dir,
        validation_results=validation_results,
        verdict=verdict,
        counts=counts,
        output_dir=output_dir,
    )


if __name__ == "__main__":
    main()