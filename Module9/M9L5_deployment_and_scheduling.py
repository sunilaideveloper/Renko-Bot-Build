#!/usr/bin/env python3
"""
MODULE 9 - LESSON 5
Add Deployment and Scheduling Concepts

WHAT THIS FILE DOES
-------------------
This file builds the reference deployment and scheduling control layer for the course.

It creates:
- deployment profiles
- schedule configurations
- preflight checks
- launch verdict logic
- JSON exports
- human-readable summary exports

WHY THIS EXISTS
---------------
A bot should not launch just because a timer fired.

The scheduler's job is only to wake the launch controller.
The launch controller's job is to decide whether the bot is actually safe to run.

This lesson demonstrates that distinction.

WHAT THIS FILE DOES NOT DO
--------------------------
- It does NOT register a real Windows Task Scheduler task
- It does NOT register a real cron job
- It does NOT deploy to a cloud server
- It does NOT start a live trading bot process

WHY IT DOES NOT DO THOSE THINGS
-------------------------------
This lesson is about launch control concepts and operational discipline.

Actual OS-level scheduler registration is platform-specific.
The important logic is the launch gate:
- is the profile valid?
- is the time allowed?
- did the previous session end cleanly?
- does the last report say the day was trusted?
- is recovery still required?
- is this a reference-path deployment or extension-lane only?

That logic should exist before OS-level automation is attached.

HOW IT FITS INTO THE COURSE ARCHITECTURE
----------------------------------------
raw market data
-> transformation
-> features
-> signals
-> risk
-> execution
-> dashboard
-> operations

This file belongs inside the operations layer.

REFERENCE PATH FOR THIS LESSON
------------------------------
- local manual
- then local scheduled

EXTENSION LANE
--------------
- remote deployment
- remote orchestration
- richer infra

Those are kept out of the default launch path until the local build is stable.

DEMO SCENARIOS
--------------
This file generates three demo scenarios:

1) LOCAL SCHEDULED READY DEMO
   - inside launch window
   - clean prior state
   - trusted prior report
   - launch should be allowed

2) LOCAL SCHEDULED OUTSIDE WINDOW DEMO
   - healthy bot
   - but current time is outside the allowed launch window
   - launch should be skipped

3) REMOTE EXTENSION DEMO
   - remote deployment requested
   - local baseline not certified yet
   - launch should be blocked as extension-lane only

IMPORTANT PRINCIPLE
-------------------
A scheduler should not decide whether the bot is safe to run.
It should only ask the launch controller.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone, time
from pathlib import Path
from typing import Dict, Any, List, Tuple
import json
import shutil


# ======================================================================================
# SECTION 1 - TIME HELPERS
# ======================================================================================
# Deployment and scheduling logic depend heavily on time and day-of-week rules.
# Using UTC here keeps the lesson consistent and avoids timezone confusion.
# ======================================================================================

UTC = timezone.utc


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(UTC)


def utc_now_iso() -> str:
    """
    Return a stable UTC timestamp string.

    EXAMPLE
    -------
    2026-03-25T21:45:00Z

    WHY THIS EXISTS
    ---------------
    All exported deployment files should be timestamped consistently.
    """
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso_utc(ts: str) -> datetime:
    """
    Parse a UTC timestamp string ending with 'Z'.

    WHY THIS EXISTS
    ---------------
    The demo scenarios use explicit timestamps.
    The launch controller needs to compare those timestamps against schedule rules.
    """
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(UTC)


def parse_hhmm(value: str) -> time:
    """
    Parse an HH:MM string into a time object.

    WHY THIS EXISTS
    ---------------
    Schedule windows and cutoffs are defined in simple operator-friendly strings.
    """
    return datetime.strptime(value, "%H:%M").time()


def weekday_code(dt: datetime) -> str:
    """
    Convert a datetime into a short weekday code.

    OUTPUT
    ------
    MON, TUE, WED, THU, FRI, SAT, SUN
    """
    return ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"][dt.weekday()]


# ======================================================================================
# SECTION 2 - FILE HELPERS
# ======================================================================================
# Operational tooling should be boring and explicit.
# These helpers keep the lesson readable and reproducible.
# ======================================================================================

def ensure_dir(path: Path) -> None:
    """Create a directory if it does not already exist."""
    path.mkdir(parents=True, exist_ok=True)


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    """
    Write a JSON file in readable form.

    WHY THIS EXISTS
    ---------------
    This lesson exports deployment and launch artifacts that students should inspect directly.
    """
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def read_json(path: Path) -> Dict[str, Any]:
    """Read a JSON file from disk."""
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


# ======================================================================================
# SECTION 3 - DATACLASSES
# ======================================================================================
# These make the deployment model explicit.
# This is important teaching: students should see the operational schema clearly.
# ======================================================================================

@dataclass
class DeploymentProfile:
    """
    Describes how the bot is intended to be deployed.

    REFERENCE PATH MODES
    --------------------
    LOCAL_MANUAL
    LOCAL_SCHEDULED

    EXTENSION-LANE MODE
    -------------------
    REMOTE_EXTENSION

    WHY THIS EXISTS
    ---------------
    Deployment should not be an implied idea.
    It should be an explicit object with clear operational rules.
    """
    profile_name: str
    deployment_mode: str
    deployment_lane: str
    environment_scope: str
    scheduler_type: str
    auto_start_enabled: bool
    preflight_required: bool
    recovery_check_required: bool
    daily_report_gate_required: bool
    local_baseline_certified: bool
    launcher_command: str
    notes: List[str]


@dataclass
class ScheduleConfig:
    """
    Describes when launch is allowed.

    WHY THIS EXISTS
    ---------------
    Scheduling is more than just one time.
    The launch controller needs a real rule set:
    - allowed weekdays
    - allowed launch window
    - shutdown cutoff
    - evaluation frequency
    """
    schedule_name: str
    enabled_weekdays: List[str]
    launch_window_start_utc: str
    launch_window_end_utc: str
    shutdown_cutoff_utc: str
    evaluation_frequency_minutes: int
    skip_if_recovery_required: bool
    skip_if_manual_review: bool
    skip_if_preflight_fail: bool


@dataclass
class PreflightCheck:
    """
    One deployment preflight check result.

    STATUS VALUES
    -------------
    PASS
    WARN
    FAIL

    WHY THIS EXISTS
    ---------------
    Launch decisions should not be vague.
    Preflight should surface each concern explicitly.
    """
    name: str
    status: str
    reason: str


@dataclass
class PreflightReport:
    """
    Summary of all preflight checks.

    WHY THIS EXISTS
    ---------------
    The launch controller should not only return a final verdict.
    It should also show the operator what passed, warned, or failed.
    """
    generated_at_utc: str
    namespace: str
    profile_name: str
    overall_status: str
    pass_count: int
    warn_count: int
    fail_count: int
    checks: List[Dict[str, Any]]


@dataclass
class LaunchVerdict:
    """
    Final launch decision.

    VERDICT VALUES
    --------------
    LAUNCH_ALLOWED
    LAUNCH_SKIPPED
    LAUNCH_BLOCKED
    MANUAL_ONLY

    WHY THIS EXISTS
    ---------------
    A scheduler-safe bot needs a final explicit launch decision object.
    """
    generated_at_utc: str
    namespace: str
    profile_name: str
    deployment_mode: str
    deployment_lane: str
    simulated_now_utc: str
    weekday_code: str
    day_allowed: bool
    schedule_window_status: str
    cutoff_status: str
    preflight_status: str
    report_trust_status: str
    recovery_required: bool
    verdict: str
    safe_to_launch: bool
    reason: str
    required_actions: List[str]
    launcher_command: str


# ======================================================================================
# SECTION 4 - PATHS
# ======================================================================================
# This lesson keeps its demo assets self-contained so the student can inspect them
# without depending on prior lesson files.
# ======================================================================================

SCRIPT_PATH = Path(__file__).resolve()
PROJECT_ROOT = SCRIPT_PATH.parent

RUNTIME_ROOT = PROJECT_ROOT / "runtime"
LESSON_ROOT = RUNTIME_ROOT / "lesson5_deployment"

ensure_dir(LESSON_ROOT)


# ======================================================================================
# SECTION 5 - DEMO NAMESPACE BUILDERS
# ======================================================================================
# Each demo namespace contains:
# - config/runtime_config.json
# - state/runtime_state.json
# - reports/latest_daily_report.json
# - logs/ folder
# - deployment/deployment_profile.json
# - deployment/schedule_config.json
#
# This gives the launch controller enough persisted evidence to make a launch decision.
# ======================================================================================

def reset_namespace(namespace_root: Path) -> None:
    """
    Reset a demo namespace fully.

    WHY THIS EXISTS
    ---------------
    Lesson demos should be reproducible.
    """
    if namespace_root.exists():
        shutil.rmtree(namespace_root)
    ensure_dir(namespace_root)


def build_namespace_files(
    namespace: str,
    profile: DeploymentProfile,
    schedule: ScheduleConfig,
    runtime_state: Dict[str, Any],
    daily_report: Dict[str, Any],
) -> Path:
    """
    Create the persisted files for one demo namespace.

    WHY THIS EXISTS
    ---------------
    The launch controller should read from persisted evidence, not in-memory guesses.
    """
    namespace_root = LESSON_ROOT / namespace
    reset_namespace(namespace_root)

    config_dir = namespace_root / "config"
    state_dir = namespace_root / "state"
    reports_dir = namespace_root / "reports"
    logs_dir = namespace_root / "logs"
    deployment_dir = namespace_root / "deployment"

    for path in [config_dir, state_dir, reports_dir, logs_dir, deployment_dir]:
        ensure_dir(path)

    # A very small runtime config file.
    runtime_config = {
        "bot_name": "RENKO_BOT_BUILD",
        "deployment_mode": profile.deployment_mode,
        "deployment_lane": profile.deployment_lane,
        "scheduler_type": profile.scheduler_type,
        "notes": [
            "Created by Module 9 Lesson 5 demo scaffold.",
            "This file exists so launch preflight can verify the config area is present."
        ],
    }

    write_json(config_dir / "runtime_config.json", runtime_config)
    write_json(state_dir / "runtime_state.json", runtime_state)
    write_json(reports_dir / "latest_daily_report.json", daily_report)
    write_json(deployment_dir / "deployment_profile.json", asdict(profile))
    write_json(deployment_dir / "schedule_config.json", asdict(schedule))

    return namespace_root


def create_demo_namespaces() -> List[Tuple[str, str]]:
    """
    Create all lesson demo namespaces.

    RETURNS
    -------
    List of tuples:
    (namespace, simulated_now_utc)

    WHY THIS EXISTS
    ---------------
    One script run should demonstrate:
    - allowed local scheduled launch
    - skipped local scheduled launch
    - blocked remote extension launch
    """
    demo_rows: List[Tuple[str, str]] = []

    # --------------------------------------------------------------------------
    # DEMO 1 - LOCAL SCHEDULED READY
    # --------------------------------------------------------------------------
    # Healthy local scheduled profile.
    # This should pass preflight and be allowed to launch.
    # --------------------------------------------------------------------------
    profile_ready = DeploymentProfile(
        profile_name="local_scheduled_reference_ready",
        deployment_mode="LOCAL_SCHEDULED",
        deployment_lane="REFERENCE_PATH",
        environment_scope="LOCAL_MACHINE",
        scheduler_type="EXTERNAL_LOCAL_SCHEDULER",
        auto_start_enabled=True,
        preflight_required=True,
        recovery_check_required=True,
        daily_report_gate_required=True,
        local_baseline_certified=True,
        launcher_command="python bot_main.py --profile local_scheduled_reference_ready",
        notes=[
            "Reference path demo.",
            "Local scheduled launch is acceptable when preflight, recovery, and reporting are healthy.",
        ],
    )

    schedule_ready = ScheduleConfig(
        schedule_name="us_session_local_reference",
        enabled_weekdays=["MON", "TUE", "WED", "THU", "FRI"],
        launch_window_start_utc="13:30",
        launch_window_end_utc="19:30",
        shutdown_cutoff_utc="20:00",
        evaluation_frequency_minutes=5,
        skip_if_recovery_required=True,
        skip_if_manual_review=True,
        skip_if_preflight_fail=True,
    )

    runtime_ready = {
        "session_status": "STOPPED",
        "execution_state": "STOPPED",
        "last_shutdown_status": "CLEAN",
        "recovery_required": False,
        "open_position_count": 0,
        "open_order_count": 0,
        "last_processed_event_id": 3500,
        "next_expected_event_id": 3501,
    }

    report_ready = {
        "report_date": "2026-03-24",
        "operations_summary": {
            "report_trust_status": "TRUSTED"
        },
        "manual_review_flags": [
            "No material manual-review flags raised for this day."
        ]
    }

    build_namespace_files(
        namespace="lesson5_local_scheduled_ready_demo",
        profile=profile_ready,
        schedule=schedule_ready,
        runtime_state=runtime_ready,
        daily_report=report_ready,
    )
    demo_rows.append(("lesson5_local_scheduled_ready_demo", "2026-03-25T14:30:00Z"))

    # --------------------------------------------------------------------------
    # DEMO 2 - LOCAL SCHEDULED OUTSIDE WINDOW
    # --------------------------------------------------------------------------
    # Healthy local scheduled profile, but the clock is outside the launch window.
    # This should be skipped, not blocked.
    # --------------------------------------------------------------------------
    profile_outside = DeploymentProfile(
        profile_name="local_scheduled_reference_outside_window",
        deployment_mode="LOCAL_SCHEDULED",
        deployment_lane="REFERENCE_PATH",
        environment_scope="LOCAL_MACHINE",
        scheduler_type="EXTERNAL_LOCAL_SCHEDULER",
        auto_start_enabled=True,
        preflight_required=True,
        recovery_check_required=True,
        daily_report_gate_required=True,
        local_baseline_certified=True,
        launcher_command="python bot_main.py --profile local_scheduled_reference_outside_window",
        notes=[
            "Healthy profile.",
            "Launch should be skipped if the schedule window does not allow a run.",
        ],
    )

    schedule_outside = ScheduleConfig(
        schedule_name="us_session_local_reference",
        enabled_weekdays=["MON", "TUE", "WED", "THU", "FRI"],
        launch_window_start_utc="13:30",
        launch_window_end_utc="19:30",
        shutdown_cutoff_utc="20:00",
        evaluation_frequency_minutes=5,
        skip_if_recovery_required=True,
        skip_if_manual_review=True,
        skip_if_preflight_fail=True,
    )

    runtime_outside = {
        "session_status": "STOPPED",
        "execution_state": "STOPPED",
        "last_shutdown_status": "CLEAN",
        "recovery_required": False,
        "open_position_count": 0,
        "open_order_count": 0,
        "last_processed_event_id": 4100,
        "next_expected_event_id": 4101,
    }

    report_outside = {
        "report_date": "2026-03-24",
        "operations_summary": {
            "report_trust_status": "TRUSTED"
        },
        "manual_review_flags": [
            "No material manual-review flags raised for this day."
        ]
    }

    build_namespace_files(
        namespace="lesson5_local_scheduled_outside_window_demo",
        profile=profile_outside,
        schedule=schedule_outside,
        runtime_state=runtime_outside,
        daily_report=report_outside,
    )
    demo_rows.append(("lesson5_local_scheduled_outside_window_demo", "2026-03-25T21:10:00Z"))

    # --------------------------------------------------------------------------
    # DEMO 3 - REMOTE EXTENSION LANE
    # --------------------------------------------------------------------------
    # Remote deployment is requested, but the local baseline is not certified yet.
    # This should be blocked as extension-lane only.
    # --------------------------------------------------------------------------
    profile_remote = DeploymentProfile(
        profile_name="remote_extension_not_yet_approved",
        deployment_mode="REMOTE_EXTENSION",
        deployment_lane="EXTENSION_LANE",
        environment_scope="REMOTE_SERVER",
        scheduler_type="REMOTE_ORCHESTRATOR",
        auto_start_enabled=True,
        preflight_required=True,
        recovery_check_required=True,
        daily_report_gate_required=True,
        local_baseline_certified=False,
        launcher_command="python bot_main.py --profile remote_extension_not_yet_approved",
        notes=[
            "Remote deployment is an extension-lane path.",
            "It should not become the default path until the local baseline is proven stable.",
        ],
    )

    schedule_remote = ScheduleConfig(
        schedule_name="remote_candidate_schedule",
        enabled_weekdays=["MON", "TUE", "WED", "THU", "FRI"],
        launch_window_start_utc="13:30",
        launch_window_end_utc="19:30",
        shutdown_cutoff_utc="20:00",
        evaluation_frequency_minutes=5,
        skip_if_recovery_required=True,
        skip_if_manual_review=True,
        skip_if_preflight_fail=True,
    )

    runtime_remote = {
        "session_status": "STOPPED",
        "execution_state": "STOPPED",
        "last_shutdown_status": "CLEAN",
        "recovery_required": False,
        "open_position_count": 0,
        "open_order_count": 0,
        "last_processed_event_id": 5000,
        "next_expected_event_id": 5001,
    }

    report_remote = {
        "report_date": "2026-03-24",
        "operations_summary": {
            "report_trust_status": "TRUSTED"
        },
        "manual_review_flags": [
            "No material manual-review flags raised for this day."
        ]
    }

    build_namespace_files(
        namespace="lesson5_remote_extension_demo",
        profile=profile_remote,
        schedule=schedule_remote,
        runtime_state=runtime_remote,
        daily_report=report_remote,
    )
    demo_rows.append(("lesson5_remote_extension_demo", "2026-03-25T14:30:00Z"))

    return demo_rows


# ======================================================================================
# SECTION 6 - DEPLOYMENT CONTROLLER
# ======================================================================================
# This is the core lesson build.
# It reads persisted deployment files, runs preflight, and produces a launch verdict.
# ======================================================================================

class DeploymentController:
    """
    Scheduler-ready deployment and launch controller.

    WHY THIS CLASS EXISTS
    ---------------------
    The scheduler should not decide whether the bot is safe to run.
    This controller should decide.

    It does that by:
    - reading the deployment profile
    - reading the schedule config
    - reading runtime state
    - reading the latest daily report
    - checking preflight
    - applying the time rules
    - returning an explicit launch verdict
    """

    def __init__(self, namespace: str) -> None:
        self.namespace = namespace
        self.namespace_root = LESSON_ROOT / namespace

        self.config_dir = self.namespace_root / "config"
        self.state_dir = self.namespace_root / "state"
        self.reports_dir = self.namespace_root / "reports"
        self.logs_dir = self.namespace_root / "logs"
        self.deployment_dir = self.namespace_root / "deployment"

        self.runtime_config_path = self.config_dir / "runtime_config.json"
        self.runtime_state_path = self.state_dir / "runtime_state.json"
        self.latest_daily_report_path = self.reports_dir / "latest_daily_report.json"
        self.profile_path = self.deployment_dir / "deployment_profile.json"
        self.schedule_path = self.deployment_dir / "schedule_config.json"

        self.preflight_report_path = self.deployment_dir / "preflight_report.json"
        self.launch_verdict_path = self.deployment_dir / "launch_verdict.json"
        self.summary_text_path = self.deployment_dir / "deployment_summary.txt"

    # ----------------------------------------------------------------------------------
    # LOADERS
    # ----------------------------------------------------------------------------------

    def load_profile(self) -> Dict[str, Any]:
        return read_json(self.profile_path)

    def load_schedule(self) -> Dict[str, Any]:
        return read_json(self.schedule_path)

    def load_runtime_state(self) -> Dict[str, Any]:
        return read_json(self.runtime_state_path)

    def load_latest_daily_report(self) -> Dict[str, Any]:
        return read_json(self.latest_daily_report_path)

    # ----------------------------------------------------------------------------------
    # PRECHECK HELPERS
    # ----------------------------------------------------------------------------------

    def _make_check(self, name: str, status: str, reason: str) -> PreflightCheck:
        """
        Small helper for creating a preflight check row.

        WHY THIS EXISTS
        ---------------
        This keeps the check-building code readable and consistent.
        """
        return PreflightCheck(name=name, status=status, reason=reason)

    def run_preflight(self) -> PreflightReport:
        """
        Run deployment preflight checks.

        CHECK TYPES
        -----------
        - required file and folder presence
        - schedule consistency
        - prior shutdown state
        - recovery-required flag
        - prior report trust status
        - deployment lane classification

        WHY THIS EXISTS
        ---------------
        A launch attempt should be evidence-based, not timer-based.
        """
        checks: List[PreflightCheck] = []

        # ----------------------------------------------------------------------
        # File and directory presence checks
        # ----------------------------------------------------------------------
        checks.append(
            self._make_check(
                "runtime_config_exists",
                "PASS" if self.runtime_config_path.exists() else "FAIL",
                "Runtime config file is present." if self.runtime_config_path.exists() else "Runtime config file is missing."
            )
        )

        checks.append(
            self._make_check(
                "runtime_state_exists",
                "PASS" if self.runtime_state_path.exists() else "FAIL",
                "Runtime state file is present." if self.runtime_state_path.exists() else "Runtime state file is missing."
            )
        )

        checks.append(
            self._make_check(
                "latest_daily_report_exists",
                "PASS" if self.latest_daily_report_path.exists() else "FAIL",
                "Latest daily report file is present." if self.latest_daily_report_path.exists() else "Latest daily report file is missing."
            )
        )

        checks.append(
            self._make_check(
                "logs_dir_exists",
                "PASS" if self.logs_dir.exists() else "FAIL",
                "Logs directory is present." if self.logs_dir.exists() else "Logs directory is missing."
            )
        )

        checks.append(
            self._make_check(
                "deployment_profile_exists",
                "PASS" if self.profile_path.exists() else "FAIL",
                "Deployment profile file is present." if self.profile_path.exists() else "Deployment profile file is missing."
            )
        )

        checks.append(
            self._make_check(
                "schedule_config_exists",
                "PASS" if self.schedule_path.exists() else "FAIL",
                "Schedule config file is present." if self.schedule_path.exists() else "Schedule config file is missing."
            )
        )

        # If essential files are missing, stop reading deeper state and return a fail report.
        essential_fail = any(check.status == "FAIL" for check in checks)
        if essential_fail:
            return self._finalize_preflight(checks)

        profile = self.load_profile()
        schedule = self.load_schedule()
        runtime_state = self.load_runtime_state()
        daily_report = self.load_latest_daily_report()

        # ----------------------------------------------------------------------
        # Schedule validity check
        # ----------------------------------------------------------------------
        start_t = parse_hhmm(schedule["launch_window_start_utc"])
        end_t = parse_hhmm(schedule["launch_window_end_utc"])
        cutoff_t = parse_hhmm(schedule["shutdown_cutoff_utc"])

        if start_t < end_t <= cutoff_t:
            checks.append(
                self._make_check(
                    "schedule_window_valid",
                    "PASS",
                    "Launch window and cutoff ordering are valid."
                )
            )
        else:
            checks.append(
                self._make_check(
                    "schedule_window_valid",
                    "FAIL",
                    "Schedule ordering is invalid. Expected start < end <= cutoff."
                )
            )

        # ----------------------------------------------------------------------
        # Prior shutdown / recovery checks
        # ----------------------------------------------------------------------
        last_shutdown_status = runtime_state.get("last_shutdown_status", "UNKNOWN")
        recovery_required = bool(runtime_state.get("recovery_required", False))
        open_positions = int(runtime_state.get("open_position_count", 0))
        open_orders = int(runtime_state.get("open_order_count", 0))

        if last_shutdown_status == "DIRTY":
            checks.append(
                self._make_check(
                    "last_shutdown_cleanliness",
                    "FAIL",
                    "Previous session ended dirty. Launch should not proceed routinely."
                )
            )
        elif last_shutdown_status == "CLEAN" and open_orders == 0 and not recovery_required:
            checks.append(
                self._make_check(
                    "last_shutdown_cleanliness",
                    "PASS",
                    "Previous session ended cleanly with no unresolved orders and no recovery requirement."
                )
            )
        elif last_shutdown_status == "CLEAN" and open_positions > 0 and open_orders == 0:
            checks.append(
                self._make_check(
                    "last_shutdown_cleanliness",
                    "WARN",
                    "Previous session ended cleanly, but open exposure remains and should be reviewed before active launch."
                )
            )
        else:
            checks.append(
                self._make_check(
                    "last_shutdown_cleanliness",
                    "WARN",
                    "Previous session state is not fully routine and should be reviewed."
                )
            )

        checks.append(
            self._make_check(
                "recovery_flag_clear",
                "PASS" if not recovery_required else "FAIL",
                "Recovery flag is clear." if not recovery_required else "Recovery is still required from the prior session."
            )
        )

        # ----------------------------------------------------------------------
        # Daily report trust gate
        # ----------------------------------------------------------------------
        trust_status = daily_report.get("operations_summary", {}).get("report_trust_status", "UNKNOWN")

        if trust_status == "TRUSTED":
            checks.append(
                self._make_check(
                    "daily_report_trust_status",
                    "PASS",
                    "Latest daily report is trusted."
                )
            )
        elif trust_status == "CAUTION":
            checks.append(
                self._make_check(
                    "daily_report_trust_status",
                    "WARN",
                    "Latest daily report is cautionary and should be reviewed before scheduled launch."
                )
            )
        else:
            checks.append(
                self._make_check(
                    "daily_report_trust_status",
                    "FAIL",
                    "Latest daily report requires manual review."
                )
            )

        # ----------------------------------------------------------------------
        # Deployment lane check
        # ----------------------------------------------------------------------
        deployment_mode = profile.get("deployment_mode", "UNKNOWN")
        deployment_lane = profile.get("deployment_lane", "UNKNOWN")
        local_baseline_certified = bool(profile.get("local_baseline_certified", False))

        if deployment_mode in {"LOCAL_MANUAL", "LOCAL_SCHEDULED"} and deployment_lane == "REFERENCE_PATH":
            checks.append(
                self._make_check(
                    "deployment_lane_validity",
                    "PASS",
                    "Deployment profile is on the reference path."
                )
            )
        elif deployment_mode == "REMOTE_EXTENSION" and deployment_lane == "EXTENSION_LANE":
            if local_baseline_certified:
                checks.append(
                    self._make_check(
                        "deployment_lane_validity",
                        "WARN",
                        "Remote extension path is present. Treat with extra care even though local baseline is certified."
                    )
                )
            else:
                checks.append(
                    self._make_check(
                        "deployment_lane_validity",
                        "WARN",
                        "Remote deployment is extension-lane only and local baseline is not yet certified."
                    )
                )
        else:
            checks.append(
                self._make_check(
                    "deployment_lane_validity",
                    "FAIL",
                    "Deployment profile contains an invalid lane/mode combination."
                )
            )

        return self._finalize_preflight(checks)

    def _finalize_preflight(self, checks: List[PreflightCheck]) -> PreflightReport:
        """
        Convert individual checks into a single report.

        WHY THIS EXISTS
        ---------------
        Launch logic needs one overall preflight status,
        but the operator still needs to see the detailed checks.
        """
        pass_count = sum(1 for c in checks if c.status == "PASS")
        warn_count = sum(1 for c in checks if c.status == "WARN")
        fail_count = sum(1 for c in checks if c.status == "FAIL")

        if fail_count > 0:
            overall_status = "FAIL"
        elif warn_count > 0:
            overall_status = "WARN"
        else:
            overall_status = "PASS"

        profile_name = "UNKNOWN"
        if self.profile_path.exists():
            try:
                profile_name = self.load_profile().get("profile_name", "UNKNOWN")
            except Exception:
                profile_name = "UNKNOWN"

        report = PreflightReport(
            generated_at_utc=utc_now_iso(),
            namespace=self.namespace,
            profile_name=profile_name,
            overall_status=overall_status,
            pass_count=pass_count,
            warn_count=warn_count,
            fail_count=fail_count,
            checks=[asdict(c) for c in checks],
        )

        write_json(self.preflight_report_path, asdict(report))
        return report

    # ----------------------------------------------------------------------------------
    # LAUNCH VERDICT
    # ----------------------------------------------------------------------------------

    def evaluate_launch(self, simulated_now_utc: str) -> LaunchVerdict:
        """
        Evaluate whether a launch attempt should be allowed.

        LOGIC ORDER
        -----------
        1) Manual mode check
        2) Day / window / cutoff checks
        3) Preflight fail block
        4) Recovery / manual review gates
        5) Remote extension-lane block if local baseline not certified
        6) Otherwise allow launch

        WHY THIS EXISTS
        ---------------
        The scheduler should not make a blind launch decision.
        This controller should.
        """
        profile = self.load_profile()
        schedule = self.load_schedule()
        runtime_state = self.load_runtime_state()
        daily_report = self.load_latest_daily_report()
        preflight = self.run_preflight()

        now_dt = parse_iso_utc(simulated_now_utc)
        day_code = weekday_code(now_dt)
        now_t = now_dt.time()

        launch_start = parse_hhmm(schedule["launch_window_start_utc"])
        launch_end = parse_hhmm(schedule["launch_window_end_utc"])
        shutdown_cutoff = parse_hhmm(schedule["shutdown_cutoff_utc"])

        day_allowed = day_code in schedule["enabled_weekdays"]

        if launch_start <= now_t <= launch_end:
            schedule_window_status = "INSIDE_WINDOW"
        else:
            schedule_window_status = "OUTSIDE_WINDOW"

        if now_t < shutdown_cutoff:
            cutoff_status = "BEFORE_CUTOFF"
        else:
            cutoff_status = "AFTER_CUTOFF"

        trust_status = daily_report.get("operations_summary", {}).get("report_trust_status", "UNKNOWN")
        recovery_required = bool(runtime_state.get("recovery_required", False))

        deployment_mode = profile["deployment_mode"]
        deployment_lane = profile["deployment_lane"]
        local_baseline_certified = bool(profile.get("local_baseline_certified", False))

        verdict = ""
        safe_to_launch = False
        reason = ""
        required_actions: List[str] = []

        # ----------------------------------------------------------------------
        # Manual-only mode
        # ----------------------------------------------------------------------
        if deployment_mode == "LOCAL_MANUAL":
            verdict = "MANUAL_ONLY"
            safe_to_launch = False
            reason = "Profile is manual-only. Scheduled launch should not auto-start this bot."
            required_actions = [
                "Launch manually if you want to run this profile.",
                "Keep manual mode for early-stage or operator-supervised workflows.",
            ]

        # ----------------------------------------------------------------------
        # Day / schedule skip conditions
        # ----------------------------------------------------------------------
        elif not day_allowed:
            verdict = "LAUNCH_SKIPPED"
            safe_to_launch = False
            reason = "Current weekday is not enabled by the schedule."
            required_actions = [
                "Do not launch.",
                "Wait for the next enabled schedule day.",
            ]

        elif schedule_window_status == "OUTSIDE_WINDOW":
            verdict = "LAUNCH_SKIPPED"
            safe_to_launch = False
            reason = "Current time is outside the allowed launch window."
            required_actions = [
                "Do not launch.",
                "Wait until the next valid launch window.",
            ]

        elif cutoff_status == "AFTER_CUTOFF":
            verdict = "LAUNCH_SKIPPED"
            safe_to_launch = False
            reason = "Current time is after the session launch cutoff."
            required_actions = [
                "Do not start a fresh session after cutoff.",
                "Wait for the next trading day window.",
            ]

        # ----------------------------------------------------------------------
        # Preflight fail block
        # ----------------------------------------------------------------------
        elif preflight.overall_status == "FAIL" and schedule["skip_if_preflight_fail"]:
            verdict = "LAUNCH_BLOCKED"
            safe_to_launch = False
            reason = "Preflight failed. Launch is blocked."
            required_actions = [
                "Inspect the preflight report.",
                "Resolve failed checks before retrying launch.",
            ]

        # ----------------------------------------------------------------------
        # Recovery / trust gates
        # ----------------------------------------------------------------------
        elif recovery_required and schedule["skip_if_recovery_required"]:
            verdict = "LAUNCH_BLOCKED"
            safe_to_launch = False
            reason = "Recovery is still required from the prior session."
            required_actions = [
                "Complete recovery review first.",
                "Do not allow scheduled launch to bypass unresolved prior state.",
            ]

        elif trust_status == "MANUAL_REVIEW" and schedule["skip_if_manual_review"]:
            verdict = "LAUNCH_BLOCKED"
            safe_to_launch = False
            reason = "Latest daily report requires manual review."
            required_actions = [
                "Review the prior day report before relaunch.",
                "Do not treat this as a routine scheduled start.",
            ]

        # ----------------------------------------------------------------------
        # Remote extension lane block
        # ----------------------------------------------------------------------
        elif deployment_mode == "REMOTE_EXTENSION" and not local_baseline_certified:
            verdict = "LAUNCH_BLOCKED"
            safe_to_launch = False
            reason = (
                "Remote deployment is an extension-lane path and the local baseline "
                "has not yet been certified as stable."
            )
            required_actions = [
                "Keep remote deployment out of the default path for now.",
                "Prove the local scheduled baseline first.",
                "Only promote remote deployment after the reference path is stable.",
            ]

        # ----------------------------------------------------------------------
        # Otherwise allow launch
        # ----------------------------------------------------------------------
        else:
            verdict = "LAUNCH_ALLOWED"
            safe_to_launch = True
            reason = "Profile, schedule, prior state, and trust gates all allow launch."
            required_actions = [
                "Run the launcher command.",
                "Monitor startup logs and early session health.",
            ]

        launch_verdict = LaunchVerdict(
            generated_at_utc=utc_now_iso(),
            namespace=self.namespace,
            profile_name=profile["profile_name"],
            deployment_mode=deployment_mode,
            deployment_lane=deployment_lane,
            simulated_now_utc=simulated_now_utc,
            weekday_code=day_code,
            day_allowed=day_allowed,
            schedule_window_status=schedule_window_status,
            cutoff_status=cutoff_status,
            preflight_status=preflight.overall_status,
            report_trust_status=trust_status,
            recovery_required=recovery_required,
            verdict=verdict,
            safe_to_launch=safe_to_launch,
            reason=reason,
            required_actions=required_actions,
            launcher_command=profile["launcher_command"],
        )

        write_json(self.launch_verdict_path, asdict(launch_verdict))
        self.write_text_summary(preflight, launch_verdict)
        return launch_verdict

    # ----------------------------------------------------------------------------------
    # TEXT SUMMARY
    # ----------------------------------------------------------------------------------

    def write_text_summary(self, preflight: PreflightReport, verdict: LaunchVerdict) -> None:
        """
        Export a human-readable deployment summary.

        WHY THIS EXISTS
        ---------------
        JSON is good for tooling.
        Text is good for operators.
        This lesson exports both because serious operational tooling should support both.
        """
        lines: List[str] = []

        lines.append("=" * 100)
        lines.append("RENKO BOT BUILD - DEPLOYMENT AND SCHEDULING SUMMARY")
        lines.append("=" * 100)
        lines.append(f"Namespace                : {verdict.namespace}")
        lines.append(f"Profile                  : {verdict.profile_name}")
        lines.append(f"Deployment mode          : {verdict.deployment_mode}")
        lines.append(f"Deployment lane          : {verdict.deployment_lane}")
        lines.append(f"Simulated now UTC        : {verdict.simulated_now_utc}")
        lines.append(f"Weekday code             : {verdict.weekday_code}")
        lines.append("")

        lines.append("PRECHECK SUMMARY")
        lines.append("-" * 16)
        lines.append(f"Preflight status         : {preflight.overall_status}")
        lines.append(f"Pass count               : {preflight.pass_count}")
        lines.append(f"Warn count               : {preflight.warn_count}")
        lines.append(f"Fail count               : {preflight.fail_count}")
        lines.append("")

        lines.append("PRECHECK DETAILS")
        lines.append("-" * 16)
        for row in preflight.checks:
            lines.append(f"{row['name']:28s} | {row['status']:4s} | {row['reason']}")
        lines.append("")

        lines.append("LAUNCH VERDICT")
        lines.append("-" * 14)
        lines.append(f"Verdict                  : {verdict.verdict}")
        lines.append(f"Safe to launch           : {verdict.safe_to_launch}")
        lines.append(f"Day allowed              : {verdict.day_allowed}")
        lines.append(f"Schedule window status   : {verdict.schedule_window_status}")
        lines.append(f"Cutoff status            : {verdict.cutoff_status}")
        lines.append(f"Report trust status      : {verdict.report_trust_status}")
        lines.append(f"Recovery required        : {verdict.recovery_required}")
        lines.append(f"Reason                   : {verdict.reason}")
        lines.append("")
        lines.append("REQUIRED ACTIONS")
        lines.append("-" * 16)
        for action in verdict.required_actions:
            lines.append(f"- {action}")
        lines.append("")
        lines.append(f"Launcher command         : {verdict.launcher_command}")

        self.summary_text_path.write_text("\n".join(lines), encoding="utf-8")

    # ----------------------------------------------------------------------------------
    # TERMINAL SUMMARY
    # ----------------------------------------------------------------------------------

    def print_terminal_summary(self, preflight: PreflightReport, verdict: LaunchVerdict) -> None:
        """
        Print a concise operator summary.

        WHY THIS EXISTS
        ---------------
        Students should be able to see the decision quickly in the terminal,
        then inspect the exported files in more detail.
        """
        divider = "=" * 100
        print(divider)
        print("MODULE 9 LESSON 5 - DEPLOYMENT / SCHEDULING SUMMARY")
        print(divider)
        print(f"Namespace                  : {verdict.namespace}")
        print(f"Profile                    : {verdict.profile_name}")
        print(f"Deployment mode            : {verdict.deployment_mode}")
        print(f"Deployment lane            : {verdict.deployment_lane}")
        print(f"Simulated now UTC          : {verdict.simulated_now_utc}")
        print(f"Weekday                    : {verdict.weekday_code}")
        print(f"Preflight status           : {preflight.overall_status}")
        print(f"Schedule window status     : {verdict.schedule_window_status}")
        print(f"Cutoff status              : {verdict.cutoff_status}")
        print(f"Report trust status        : {verdict.report_trust_status}")
        print(f"Recovery required          : {verdict.recovery_required}")
        print(f"Launch verdict             : {verdict.verdict}")
        print(f"Safe to launch             : {verdict.safe_to_launch}")
        print(f"Reason                     : {verdict.reason}")
        print()

        print("Required actions")
        print("----------------")
        for action in verdict.required_actions:
            print(f"- {action}")
        print()

        print("Exported files")
        print("--------------")
        print(f"Preflight report           : {self.preflight_report_path}")
        print(f"Launch verdict             : {self.launch_verdict_path}")
        print(f"Text summary               : {self.summary_text_path}")
        print(divider)


# ======================================================================================
# SECTION 7 - DEMO RUNNER
# ======================================================================================
# One command creates the demo namespaces, evaluates launch decisions, and prints
# clean summaries for all scenarios.
# ======================================================================================

def run_demo_scenarios() -> None:
    """
    Run all lesson demo scenarios.

    WHAT THE STUDENT SHOULD DO AFTER RUNNING
    ----------------------------------------
    Compare the three outputs and observe the difference between:
    - allowed launch
    - skipped launch
    - blocked launch

    That comparison is the core teaching point of the lesson.
    """
    demo_rows = create_demo_namespaces()

    for namespace, simulated_now_utc in demo_rows:
        controller = DeploymentController(namespace)
        preflight = controller.run_preflight()
        verdict = controller.evaluate_launch(simulated_now_utc)
        controller.print_terminal_summary(preflight, verdict)
        print()


# ======================================================================================
# SECTION 8 - MAIN FLOW
# ======================================================================================
# This lesson is intentionally simple to run:
# - create demo assets
# - evaluate all scenarios
# - export deployment artifacts
# - print summaries
# ======================================================================================

def main() -> None:
    """
    Main entry point for the lesson.

    WHY THIS FLOW IS CORRECT
    ------------------------
    The lesson is about operational decision logic, not platform-specific scheduler setup.
    Running one command should therefore:
    - build the persisted demo evidence
    - perform preflight
    - produce launch verdicts
    - export the artifacts for inspection
    """
    run_demo_scenarios()


if __name__ == "__main__":
    main()