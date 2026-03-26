#!/usr/bin/env python3
"""
MODULE 9 - LESSON 1
What the Operations Layer Actually Does

This file builds the first operational scaffold for the Renko Bot Build project.

IMPORTANT:
- This is NOT the full logging lesson.
- This is NOT the full persistence lesson.
- This is NOT the full reporting lesson.
- This is the bootstrap lesson that creates the operational structure
  those later lessons will build into.

WHY THIS FILE EXISTS
--------------------
Students often think "operations" is just support fluff around the bot.
It is not.

The operations layer is what gives the bot:
- a known runtime home
- known folders for logs, state, reports, and configuration
- placeholder files for later lessons
- a repeatable, inspectable, local-first structure
- a machine-readable bootstrap snapshot

In plain English:
this script turns "operations" from a vague idea into a visible local structure.

HOW IT FITS IN THE ARCHITECTURE
-------------------------------
raw market data
-> transformation
-> features
-> signals
-> risk
-> execution
-> dashboard
-> operations layer

This script is part of the operations layer.
It does not trade.
It prepares the bot to be run like a product rather than a throwaway script.

INPUTS
------
- No required user inputs.
- It runs from the current project folder.
- It uses the folder containing this script as the project root.

OUTPUTS
-------
- A local runtime folder structure
- Default config file
- Placeholder state file
- Placeholder recovery checkpoint file
- Placeholder documentation files
- A bootstrap snapshot JSON export
- A readable terminal report showing operational readiness

PROBLEMS THIS PREVENTS
----------------------
Without this file, students commonly end up with:
- random folders
- unclear file locations
- state that only exists in memory
- nowhere obvious for logs to go
- no standard runtime shape
- no clear baseline for later operational lessons

This script fixes that early.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Any
import json


# --------------------------------------------------------------------------------------
# SECTION 1 - SMALL TIME / FILE HELPERS
# --------------------------------------------------------------------------------------
# This section exists so the rest of the script stays clean and readable.
# We want very predictable timestamps and JSON writes because operations work
# depends on consistency, not cleverness.
# --------------------------------------------------------------------------------------

UTC = timezone.utc


def utc_now_iso() -> str:
    """
    Return a stable UTC timestamp string.

    WHY THIS EXISTS
    ---------------
    Operations data should be timestamped consistently.
    UTC is used here because it avoids timezone ambiguity in machine-readable files.

    OUTPUT
    ------
    Example:
    2026-03-25T19:30:00Z
    """
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    """
    Write a JSON file in a readable, stable format.

    WHY THIS EXISTS
    ---------------
    Later lessons will inspect state, reporting, and snapshots.
    Human-readable JSON makes that easy.

    INPUT
    -----
    path    : file location to write
    payload : dictionary to serialize

    OUTPUT
    ------
    Writes a UTF-8 JSON file to disk.
    """
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def write_text_if_missing(path: Path, content: str) -> bool:
    """
    Create a text file only if it does not already exist.

    WHY THIS EXISTS
    ---------------
    Operations files should not be overwritten casually.
    This script is a bootstrap script, not a destructive reset tool.

    RETURNS
    -------
    True  -> file was created this run
    False -> file already existed
    """
    if path.exists():
        return False
    path.write_text(content, encoding="utf-8")
    return True


def write_json_if_missing(path: Path, payload: Dict[str, Any]) -> bool:
    """
    Create a JSON file only if it does not already exist.

    WHY THIS EXISTS
    ---------------
    The operator may later edit config or state deliberately.
    Bootstrap should create missing files, not silently overwrite them.

    RETURNS
    -------
    True  -> file was created this run
    False -> file already existed
    """
    if path.exists():
        return False
    write_json(path, payload)
    return True


# --------------------------------------------------------------------------------------
# SECTION 2 - DATA SHAPES FOR A CLEAN OPERATIONS SNAPSHOT
# --------------------------------------------------------------------------------------
# These dataclasses make the runtime scaffold explicit.
# In operational work, clarity beats magic.
# --------------------------------------------------------------------------------------

@dataclass
class OperationsPaths:
    """
    Every major operational path the bot should know about.

    WHY THIS EXISTS
    ---------------
    Students need to see that operations is not abstract.
    It has concrete homes in the file system.
    """
    project_root: str
    runtime_root: str
    config_dir: str
    logs_dir: str
    state_dir: str
    checkpoints_dir: str
    reports_dir: str
    versions_dir: str


@dataclass
class ComponentStatus:
    """
    A readable readiness view for each operational area.

    STATUS LANGUAGE
    ---------------
    READY               -> area exists and is immediately usable
    READY_FOR_LATER     -> area exists as a landing zone, full logic comes later
    MISSING             -> required operational area is absent
    """
    config: str
    logs: str
    state: str
    recovery: str
    reporting: str
    version_discipline: str


@dataclass
class BootstrapSnapshot:
    """
    Machine-readable summary of what the bootstrap created / verified.

    WHY THIS EXISTS
    ---------------
    Operations should be inspectable by both humans and code.
    This snapshot is a first example of that discipline.
    """
    generated_at_utc: str
    deployment_mode: str
    scaffold_status: str
    paths: Dict[str, str]
    component_status: Dict[str, str]
    created_this_run: List[str]
    already_present: List[str]
    issues_found: List[str]
    next_build_steps: List[str]


# --------------------------------------------------------------------------------------
# SECTION 3 - PROJECT PATHS
# --------------------------------------------------------------------------------------
# The course reference path is local-first.
# So this script assumes the project root is the folder containing this file,
# then creates a predictable runtime folder tree beneath it.
# --------------------------------------------------------------------------------------

SCRIPT_PATH = Path(__file__).resolve()
PROJECT_ROOT = SCRIPT_PATH.parent
RUNTIME_ROOT = PROJECT_ROOT / "runtime"

CONFIG_DIR = RUNTIME_ROOT / "config"
LOGS_DIR = RUNTIME_ROOT / "logs"
STATE_DIR = RUNTIME_ROOT / "state"
CHECKPOINTS_DIR = RUNTIME_ROOT / "checkpoints"
REPORTS_DIR = RUNTIME_ROOT / "reports"
VERSIONS_DIR = RUNTIME_ROOT / "versions"

# A small set of files that make the runtime layer visible immediately.
RUNTIME_CONFIG_PATH = CONFIG_DIR / "runtime_config.json"
RUNTIME_STATE_PATH = STATE_DIR / "runtime_state.json"
RECOVERY_CHECKPOINT_PATH = CHECKPOINTS_DIR / "recovery_checkpoint.json"
BOOTSTRAP_SNAPSHOT_PATH = RUNTIME_ROOT / "ops_bootstrap_snapshot.json"

LOGS_README_PATH = LOGS_DIR / "README.txt"
REPORTS_README_PATH = REPORTS_DIR / "README.txt"
VERSIONS_README_PATH = VERSIONS_DIR / "README.txt"
CHECKPOINTS_README_PATH = CHECKPOINTS_DIR / "README.txt"


# --------------------------------------------------------------------------------------
# SECTION 4 - DEFAULT CONTENT
# --------------------------------------------------------------------------------------
# These are intentionally simple.
# This lesson is about the operational scaffold, not the full implementation.
# Later lessons will deepen the contents of these areas.
# --------------------------------------------------------------------------------------

DEFAULT_RUNTIME_CONFIG = {
    "bot_name": "RENKO_BOT_BUILD",
    "deployment_mode": "LOCAL_FIRST",
    "trading_mode": "PAPER_SIM_REFERENCE_PATH",
    "timezone": "UTC",
    "notes": [
        "This config was created by Module 9 Lesson 1 bootstrap.",
        "Later lessons will add richer logging, persistence, reporting, and release discipline."
    ],
    "runtime_paths": {
        "config_dir": str(CONFIG_DIR),
        "logs_dir": str(LOGS_DIR),
        "state_dir": str(STATE_DIR),
        "checkpoints_dir": str(CHECKPOINTS_DIR),
        "reports_dir": str(REPORTS_DIR),
        "versions_dir": str(VERSIONS_DIR)
    }
}

DEFAULT_RUNTIME_STATE = {
    "session_status": "NOT_RUNNING",
    "last_start_utc": None,
    "last_stop_utc": None,
    "last_heartbeat_utc": None,
    "open_positions": [],
    "last_processed_event_id": 0,
    "last_trade_id": None,
    "last_report_date": None,
    "notes": [
        "This is a placeholder state file created by Module 9 Lesson 1.",
        "Module 9 Lesson 3 will define stronger persistence and restart behaviour."
    ]
}

DEFAULT_RECOVERY_CHECKPOINT = {
    "checkpoint_status": "EMPTY_CHECKPOINT",
    "checkpoint_created_utc": utc_now_iso(),
    "can_resume_safely": False,
    "resume_reason": "No live checkpoint data recorded yet.",
    "notes": [
        "This is a placeholder recovery checkpoint.",
        "Module 9 Lesson 3 will add real recovery logic and safe resume rules."
    ]
}

LOGS_README_TEXT = """RENKO BOT BUILD - LOGS AREA

This folder is the operational home for:
- system logs
- error logs
- trade/event logs

This bootstrap lesson only prepares the folder.
Module 9 Lesson 2 will add real logging structure and write behaviour.
"""

REPORTS_README_TEXT = """RENKO BOT BUILD - REPORTS AREA

This folder is the operational home for:
- daily P&L summaries
- trade summaries
- risk summaries
- error summaries

This bootstrap lesson only prepares the folder.
Module 9 Lesson 4 will add actual reporting logic.
"""

VERSIONS_README_TEXT = """RENKO BOT BUILD - VERSIONS AREA

This folder is the operational home for:
- version notes
- release notes
- stable build references

This bootstrap lesson only prepares the folder.
Module 9 Lesson 6 will connect this discipline to proper version control and release management.
"""

CHECKPOINTS_README_TEXT = """RENKO BOT BUILD - CHECKPOINTS AREA

This folder is the operational home for:
- restart checkpoints
- recovery markers
- safe resume snapshots

This bootstrap lesson only prepares the folder.
Module 9 Lesson 3 will build the real recovery process.
"""


# --------------------------------------------------------------------------------------
# SECTION 5 - BOOTSTRAP THE LOCAL-FIRST OPERATIONS SCAFFOLD
# --------------------------------------------------------------------------------------
# This is the core lesson build.
# It creates the operational shape of the bot in a controlled, non-destructive way.
# --------------------------------------------------------------------------------------

def ensure_directory(path: Path, created_this_run: List[str], already_present: List[str]) -> None:
    """
    Ensure a directory exists and record whether it was created now or already existed.

    WHY THIS EXISTS
    ---------------
    Operational bootstrap should be inspectable.
    The student should see what was actually created versus what was already there.
    """
    if path.exists():
        already_present.append(str(path))
        return

    path.mkdir(parents=True, exist_ok=True)
    created_this_run.append(str(path))


def bootstrap_runtime_structure() -> Dict[str, List[str]]:
    """
    Create the runtime folder tree.

    OUTPUT
    ------
    A dictionary with:
    - created_this_run
    - already_present

    WHY THIS EXISTS
    ---------------
    The bot needs fixed operational homes.
    Random folder habits create operational confusion later.
    """
    created_this_run: List[str] = []
    already_present: List[str] = []

    for directory in [
        RUNTIME_ROOT,
        CONFIG_DIR,
        LOGS_DIR,
        STATE_DIR,
        CHECKPOINTS_DIR,
        REPORTS_DIR,
        VERSIONS_DIR,
    ]:
        ensure_directory(directory, created_this_run, already_present)

    return {
        "created_this_run": created_this_run,
        "already_present": already_present
    }


def bootstrap_placeholder_files(created_this_run: List[str], already_present: List[str]) -> None:
    """
    Create non-destructive placeholder files.

    WHY THIS EXISTS
    ---------------
    Lesson 1 should make the operations layer visible immediately.
    These files also give later lessons known file locations to build from.

    IMPORTANT
    ---------
    We only create files if they do not exist already.
    That prevents accidental overwrites of later student work.
    """
    file_plan = [
        (RUNTIME_CONFIG_PATH, DEFAULT_RUNTIME_CONFIG, "json"),
        (RUNTIME_STATE_PATH, DEFAULT_RUNTIME_STATE, "json"),
        (RECOVERY_CHECKPOINT_PATH, DEFAULT_RECOVERY_CHECKPOINT, "json"),
        (LOGS_README_PATH, LOGS_README_TEXT, "text"),
        (REPORTS_README_PATH, REPORTS_README_TEXT, "text"),
        (VERSIONS_README_PATH, VERSIONS_README_TEXT, "text"),
        (CHECKPOINTS_README_PATH, CHECKPOINTS_README_TEXT, "text"),
    ]

    for path, content, file_type in file_plan:
        if file_type == "json":
            created = write_json_if_missing(path, content)
        else:
            created = write_text_if_missing(path, content)

        if created:
            created_this_run.append(str(path))
        else:
            already_present.append(str(path))


# --------------------------------------------------------------------------------------
# SECTION 6 - READINESS EVALUATION
# --------------------------------------------------------------------------------------
# Bootstrap is not enough on its own.
# We also want a readable judgement of what operational areas now exist.
# --------------------------------------------------------------------------------------

def path_exists(path: Path) -> bool:
    """Small readability helper."""
    return path.exists()


def evaluate_component_status() -> ComponentStatus:
    """
    Evaluate the operational component areas.

    IMPORTANT
    ---------
    'READY_FOR_LATER' means:
    the folder / file landing zone exists,
    but the full operational behaviour will be built in later lessons.

    This is honest and educational.
    We do not pretend Lesson 1 already finished Lessons 2 to 6.
    """
    config_status = "READY" if path_exists(RUNTIME_CONFIG_PATH) else "MISSING"
    logs_status = "READY_FOR_LATER" if path_exists(LOGS_DIR) else "MISSING"
    state_status = "READY_FOR_LATER" if path_exists(RUNTIME_STATE_PATH) else "MISSING"
    recovery_status = "READY_FOR_LATER" if path_exists(RECOVERY_CHECKPOINT_PATH) else "MISSING"
    reporting_status = "READY_FOR_LATER" if path_exists(REPORTS_DIR) else "MISSING"
    version_status = "READY_FOR_LATER" if path_exists(VERSIONS_DIR) else "MISSING"

    return ComponentStatus(
        config=config_status,
        logs=logs_status,
        state=state_status,
        recovery=recovery_status,
        reporting=reporting_status,
        version_discipline=version_status
    )


def collect_issues(status: ComponentStatus) -> List[str]:
    """
    Convert missing operational areas into a simple issues list.

    WHY THIS EXISTS
    ---------------
    The operator should not have to infer whether the scaffold is broken.
    Operational checks should be explicit.
    """
    issues: List[str] = []

    for component_name, component_value in asdict(status).items():
        if component_value == "MISSING":
            issues.append(f"{component_name} is missing")

    return issues


def build_paths_object() -> OperationsPaths:
    """
    Build the full path object for reporting and JSON export.
    """
    return OperationsPaths(
        project_root=str(PROJECT_ROOT),
        runtime_root=str(RUNTIME_ROOT),
        config_dir=str(CONFIG_DIR),
        logs_dir=str(LOGS_DIR),
        state_dir=str(STATE_DIR),
        checkpoints_dir=str(CHECKPOINTS_DIR),
        reports_dir=str(REPORTS_DIR),
        versions_dir=str(VERSIONS_DIR)
    )


def build_bootstrap_snapshot(created_this_run: List[str], already_present: List[str]) -> BootstrapSnapshot:
    """
    Build the machine-readable bootstrap snapshot.

    WHY THIS EXISTS
    ---------------
    Good operations work should be exportable and inspectable.
    This snapshot is the first small example of that standard.
    """
    paths_obj = build_paths_object()
    component_status = evaluate_component_status()
    issues_found = collect_issues(component_status)

    scaffold_status = "READY" if not issues_found else "INCOMPLETE"

    next_build_steps = [
        "Module 9 Lesson 2 will implement real system, error, trade, and event logging.",
        "Module 9 Lesson 3 will implement persistent state and restart recovery logic.",
        "Module 9 Lesson 4 will implement daily reporting and operational summaries.",
        "Module 9 Lesson 6 will connect the build to proper version and release discipline."
    ]

    return BootstrapSnapshot(
        generated_at_utc=utc_now_iso(),
        deployment_mode="LOCAL_FIRST",
        scaffold_status=scaffold_status,
        paths=asdict(paths_obj),
        component_status=asdict(component_status),
        created_this_run=created_this_run,
        already_present=already_present,
        issues_found=issues_found,
        next_build_steps=next_build_steps
    )


# --------------------------------------------------------------------------------------
# SECTION 7 - HUMAN-READABLE TERMINAL REPORT
# --------------------------------------------------------------------------------------
# Operations should not live only in machine files.
# The operator needs a clean visual summary too.
# --------------------------------------------------------------------------------------

def print_divider() -> None:
    print("=" * 100)


def print_section(title: str) -> None:
    print(f"\n{title}")
    print("-" * len(title))


def print_bootstrap_report(snapshot: BootstrapSnapshot) -> None:
    """
    Print a readable operational report to the terminal.

    WHY THIS EXISTS
    ---------------
    Students need to understand the structure in plain English,
    not just see files appear in Explorer / Finder.
    """
    print_divider()
    print("MODULE 9 LESSON 1 - OPERATIONS BOOTSTRAP REPORT")
    print_divider()

    print(f"Generated at UTC     : {snapshot.generated_at_utc}")
    print(f"Deployment mode      : {snapshot.deployment_mode}")
    print(f"Scaffold status      : {snapshot.scaffold_status}")

    print_section("PATHS")
    for key, value in snapshot.paths.items():
        print(f"{key:20s}: {value}")

    print_section("COMPONENT STATUS")
    for key, value in snapshot.component_status.items():
        print(f"{key:20s}: {value}")

    print_section("CREATED THIS RUN")
    if snapshot.created_this_run:
        for item in snapshot.created_this_run:
            print(f"- {item}")
    else:
        print("- Nothing new created. Existing scaffold reused.")

    print_section("ALREADY PRESENT")
    if snapshot.already_present:
        for item in snapshot.already_present:
            print(f"- {item}")
    else:
        print("- No pre-existing runtime items found.")

    print_section("ISSUES FOUND")
    if snapshot.issues_found:
        for issue in snapshot.issues_found:
            print(f"- {issue}")
    else:
        print("- None. The Lesson 1 operational scaffold is in place.")

    print_section("NEXT BUILD STEPS")
    for step in snapshot.next_build_steps:
        print(f"- {step}")

    print_section("SNAPSHOT EXPORTED")
    print(f"- {BOOTSTRAP_SNAPSHOT_PATH}")

    print_divider()


# --------------------------------------------------------------------------------------
# SECTION 8 - MAIN SCRIPT FLOW
# --------------------------------------------------------------------------------------
# This is intentionally simple:
# 1) create the runtime structure
# 2) create placeholder files safely
# 3) evaluate readiness
# 4) export the snapshot
# 5) print the report
#
# Simple and explicit is the correct standard for operational bootstrap code.
# --------------------------------------------------------------------------------------

def main() -> None:
    """
    Main entry point for the operations bootstrap.

    PRACTICAL FLOW
    --------------
    First run:
    - creates the runtime scaffold and placeholder files

    Later runs:
    - reuses what is already there
    - avoids overwriting existing work
    - refreshes the snapshot report

    This is exactly the kind of non-destructive operational behaviour
    we want students to internalise.
    """
    bootstrap_result = bootstrap_runtime_structure()
    created_this_run = bootstrap_result["created_this_run"]
    already_present = bootstrap_result["already_present"]

    bootstrap_placeholder_files(created_this_run, already_present)

    snapshot = build_bootstrap_snapshot(
        created_this_run=created_this_run,
        already_present=already_present
    )

    # Export a machine-readable snapshot every run.
    # This gives the operator a clear record of the current scaffold state.
    write_json(BOOTSTRAP_SNAPSHOT_PATH, asdict(snapshot))

    # Show the same state in a readable terminal form.
    print_bootstrap_report(snapshot)


if __name__ == "__main__":
    main()