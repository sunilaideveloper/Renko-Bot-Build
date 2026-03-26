#!/usr/bin/env python3
"""
MODULE 9 - LESSON 6
Add Version Control and Release Discipline

WHAT THIS FILE DOES
-------------------
This file builds the reference version-control / release-discipline layer for the course.

It creates:
- release candidate requests
- code fingerprints
- config snapshots
- release checks
- release verdicts
- separate stable and experiment registries
- exported release bundles

WHY THIS EXISTS
---------------
A bot should not be deployed from:
- "whatever is in the folder today"
- an untagged experiment
- a moving config target
- operator memory

A bot should be deployed only from a controlled release object.

This lesson makes that concrete.

IMPORTANT NOTE ABOUT GIT
------------------------
This file does NOT replace Git.

Git should still be used for:
- history
- branches
- diffs
- commits
- tags

This lesson adds operational release discipline around that:
- config snapshotting
- stable vs experiment separation
- release notes requirement
- release verdict requirement
- registry tracking

WHAT THIS FILE DOES NOT DO
--------------------------
- It does NOT call real Git commands
- It does NOT push to a remote repository
- It does NOT create real Git tags
- It does NOT manage a hosted CI/CD platform

WHY IT DOES NOT DO THOSE THINGS
-------------------------------
This lesson is about the operational logic around release discipline.
It must work as a clear local-first teaching artifact.

Once students understand this release model, attaching it to a real Git workflow is straightforward.

DEMO SCENARIOS
--------------
1) APPROVED STABLE RELEASE
   - good prior state
   - trusted prior report
   - valid stable tag
   - release notes present
   - base version exists
   - should become RELEASE_APPROVED

2) EXPERIMENT-ONLY RELEASE
   - valid experiment lane candidate
   - exported to experiment lane only
   - should become EXPERIMENT_ONLY

3) BLOCKED RELEASE CANDIDATE
   - stable candidate requested
   - prior runtime state still dirty / recovery required
   - prior report requires manual review
   - release notes missing
   - should become RELEASE_BLOCKED

IMPORTANT PRINCIPLE
-------------------
Do not deploy from a loose working folder.
Deploy only from a tagged build with:
- source fingerprint
- config snapshot
- release notes
- explicit release verdict
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Tuple
import hashlib
import json
import shutil


# ======================================================================================
# SECTION 1 - TIME HELPERS
# ======================================================================================
# Release objects should be timestamped consistently.
# UTC is used to keep the exported artifacts machine-readable and unambiguous.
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
    2026-03-25T22:20:00Z

    WHY THIS EXISTS
    ---------------
    Release manifests, snapshots, and verdicts should all carry a consistent timestamp.
    """
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


# ======================================================================================
# SECTION 2 - FILE HELPERS
# ======================================================================================
# Operational release tooling should be explicit and predictable.
# These helpers keep the code readable and the artifacts easy to inspect.
# ======================================================================================

def ensure_dir(path: Path) -> None:
    """Create a directory if it does not already exist."""
    path.mkdir(parents=True, exist_ok=True)


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    """
    Write a JSON file in readable form.

    WHY THIS EXISTS
    ---------------
    Students should be able to inspect every exported release artifact directly.
    """
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def read_json(path: Path) -> Dict[str, Any]:
    """Read a JSON file from disk."""
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_text(path: Path, content: str) -> None:
    """Write a plain-text file."""
    path.write_text(content, encoding="utf-8")


def read_text(path: Path) -> str:
    """Read a plain-text file."""
    return path.read_text(encoding="utf-8")


# ======================================================================================
# SECTION 3 - HASH / FINGERPRINT HELPERS
# ======================================================================================
# Version discipline should identify exactly what was approved.
# Hashes are used here as a clean local-first fingerprinting mechanism.
# ======================================================================================

def sha256_bytes(data: bytes) -> str:
    """Return a SHA-256 hex digest for a bytes object."""
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    """Return a SHA-256 hex digest for a text string."""
    return sha256_bytes(text.encode("utf-8"))


def fingerprint_files(files: List[Path], base_root: Path) -> Tuple[str, List[Dict[str, str]]]:
    """
    Build a combined fingerprint for a set of files plus per-file fingerprints.

    WHY THIS EXISTS
    ---------------
    A release should not only say "version X".
    It should also be able to say:
    - these were the exact files used
    - these were their fingerprints

    INPUTS
    ------
    files     : list of files to fingerprint
    base_root : root used to generate relative file paths in the export

    OUTPUTS
    -------
    combined_fingerprint : one hash representing the set as a whole
    file_rows            : per-file fingerprint records

    IMPORTANT
    ---------
    The combined fingerprint includes:
    - relative path names
    - file content hashes

    That means a renamed or changed file alters the final fingerprint.
    """
    per_file_rows: List[Dict[str, str]] = []
    fingerprint_lines: List[str] = []

    for file_path in sorted(files):
        relative_name = str(file_path.relative_to(base_root))
        file_hash = sha256_bytes(file_path.read_bytes())

        per_file_rows.append(
            {
                "relative_path": relative_name,
                "sha256": file_hash,
            }
        )
        fingerprint_lines.append(f"{relative_name}|{file_hash}")

    combined_fingerprint = sha256_text("\n".join(fingerprint_lines))
    return combined_fingerprint, per_file_rows


# ======================================================================================
# SECTION 4 - DATACLASSES
# ======================================================================================
# These dataclasses make the release model explicit.
# Students should see clearly what a release candidate and release decision contain.
# ======================================================================================

@dataclass
class ReleaseCandidateRequest:
    """
    Describes a requested candidate release.

    WHY THIS EXISTS
    ---------------
    Release should start with an explicit request object, not a vague operator intention.

    IMPORTANT FIELDS
    ----------------
    requested_version_tag : the requested build identity
    build_lane            : STABLE or EXPERIMENT
    change_scope          : HOTFIX / MINOR / MAJOR / EXPERIMENT
    git_commit_hint       : a commit-like reference tying the candidate back to Git history
    target_deployment_*   : where the release is intended to run
    """
    requested_version_tag: str
    build_lane: str
    change_scope: str
    git_commit_hint: str
    base_version_tag: str
    target_deployment_mode: str
    target_deployment_lane: str
    operator_note: str


@dataclass
class ConfigSnapshot:
    """
    Frozen config description for a release candidate.

    WHY THIS EXISTS
    ---------------
    Code-only tagging is not enough.
    The bot's runtime behaviour also depends on its config.
    """
    generated_at_utc: str
    namespace: str
    requested_version_tag: str
    config_fingerprint: str
    config_files: List[Dict[str, str]]
    config_roles: List[str]


@dataclass
class BuildManifest:
    """
    Full identity object for the release candidate.

    WHY THIS EXISTS
    ---------------
    A stable release should be a real object with evidence, not just a tag string.

    THIS OBJECT CAPTURES
    --------------------
    - candidate metadata
    - source fingerprint
    - config fingerprint
    - file lists
    """
    generated_at_utc: str
    namespace: str
    requested_version_tag: str
    build_lane: str
    change_scope: str
    git_commit_hint: str
    base_version_tag: str
    target_deployment_mode: str
    target_deployment_lane: str
    source_fingerprint: str
    config_fingerprint: str
    source_files: List[Dict[str, str]]
    config_files: List[Dict[str, str]]


@dataclass
class ReleaseCheck:
    """
    One release-discipline check row.

    STATUS VALUES
    -------------
    PASS
    WARN
    FAIL

    WHY THIS EXISTS
    ---------------
    The release decision should be explainable, not magical.
    """
    name: str
    status: str
    reason: str


@dataclass
class ReleaseCheckReport:
    """
    Summary of all release checks.

    WHY THIS EXISTS
    ---------------
    The final verdict is important, but the detailed checks explain why.
    """
    generated_at_utc: str
    namespace: str
    requested_version_tag: str
    overall_status: str
    pass_count: int
    warn_count: int
    fail_count: int
    checks: List[Dict[str, Any]]


@dataclass
class ReleaseVerdict:
    """
    Final release decision.

    VERDICT VALUES
    --------------
    RELEASE_APPROVED
    EXPERIMENT_ONLY
    RELEASE_BLOCKED

    WHY THIS EXISTS
    ---------------
    The release lane must be explicit.
    """
    generated_at_utc: str
    namespace: str
    requested_version_tag: str
    build_lane: str
    change_scope: str
    target_deployment_mode: str
    target_deployment_lane: str
    deployment_eligibility: str
    verdict: str
    safe_to_deploy: bool
    reason: str
    required_actions: List[str]
    export_dir: str
    stable_registry_path: str
    experiment_registry_path: str


# ======================================================================================
# SECTION 5 - LESSON PATHS / REGISTRIES
# ======================================================================================
# This lesson maintains separate registries and export lanes.
# That physical separation reinforces the stable vs experiment distinction.
# ======================================================================================

SCRIPT_PATH = Path(__file__).resolve()
PROJECT_ROOT = SCRIPT_PATH.parent

RUNTIME_ROOT = PROJECT_ROOT / "runtime"
LESSON_ROOT = RUNTIME_ROOT / "lesson6_versioning"

SOURCE_SCENARIOS_ROOT = LESSON_ROOT / "candidate_workspaces"
STABLE_BUILDS_ROOT = LESSON_ROOT / "stable_builds"
EXPERIMENTS_ROOT = LESSON_ROOT / "experiments"
BLOCKED_CANDIDATES_ROOT = LESSON_ROOT / "blocked_candidates"

STABLE_REGISTRY_PATH = LESSON_ROOT / "stable_registry.json"
EXPERIMENT_REGISTRY_PATH = LESSON_ROOT / "experiment_registry.json"


# ======================================================================================
# SECTION 6 - DEMO CONTENT BUILDERS
# ======================================================================================
# The lesson is easier to teach if the candidate workspaces are concrete.
# We therefore generate small source/config workspaces for each scenario.
# ======================================================================================

def reset_lesson_root() -> None:
    """
    Reset the full lesson workspace.

    WHY THIS EXISTS
    ---------------
    The lesson should be reproducible.
    Each run should generate the same clean demo structure.
    """
    if LESSON_ROOT.exists():
        shutil.rmtree(LESSON_ROOT)

    for path in [
        SOURCE_SCENARIOS_ROOT,
        STABLE_BUILDS_ROOT,
        EXPERIMENTS_ROOT,
        BLOCKED_CANDIDATES_ROOT,
    ]:
        ensure_dir(path)

    # Stable registry tracks only deployable approved stable releases.
    write_json(
        STABLE_REGISTRY_PATH,
        {
            "registry_name": "stable_registry",
            "entries": [
                {
                    "version_tag": "v2026.03.20-stable.3",
                    "approved_at_utc": "2026-03-20T20:05:00Z",
                    "source_fingerprint": "prior_stable_source_fingerprint",
                    "config_fingerprint": "prior_stable_config_fingerprint",
                    "deployment_mode": "LOCAL_SCHEDULED",
                    "deployment_lane": "REFERENCE_PATH",
                }
            ],
        },
    )

    # Experiment registry tracks non-default experimental candidates.
    write_json(
        EXPERIMENT_REGISTRY_PATH,
        {
            "registry_name": "experiment_registry",
            "entries": []
        },
    )


def build_source_files(source_dir: Path, code_version: str, experiment_hint: str = "") -> None:
    """
    Write a small set of demo source files.

    WHY THIS EXISTS
    ---------------
    The release lesson should fingerprint real files, not abstract placeholders.

    IMPORTANT
    ---------
    These are tiny demo files, not the actual bot build.
    They exist only to make release fingerprints concrete.
    """
    ensure_dir(source_dir)

    bot_main = f'''"""
BOT MAIN
CODE_VERSION = "{code_version}"
"""

def main():
    print("Starting bot with code version: {code_version}")

if __name__ == "__main__":
    main()
'''

    renko_engine = f'''"""
RENKO ENGINE
CODE_VERSION = "{code_version}"
"""

def build_renko():
    return {{"engine_version": "{code_version}", "mode": "confirmed_bricks"}}
'''

    risk_layer = f'''"""
RISK LAYER
CODE_VERSION = "{code_version}"
"""

def fixed_risk_amount():
    return 250.0
'''

    execution_layer = f'''"""
EXECUTION LAYER
CODE_VERSION = "{code_version}"
EXPERIMENT_HINT = "{experiment_hint}"
"""

def execution_mode():
    return "paper_sim"
'''

    ops_launcher = f'''"""
OPS LAUNCHER
CODE_VERSION = "{code_version}"
"""

def launch_policy():
    return "launch_from_tagged_release_only"
'''

    write_text(source_dir / "bot_main.py", bot_main)
    write_text(source_dir / "renko_engine.py", renko_engine)
    write_text(source_dir / "risk_layer.py", risk_layer)
    write_text(source_dir / "execution_layer.py", execution_layer)
    write_text(source_dir / "ops_launcher.py", ops_launcher)


def build_config_files(config_dir: Path, deployment_mode: str, deployment_lane: str, risk_amount: float) -> None:
    """
    Write a small set of config files.

    WHY THIS EXISTS
    ---------------
    The lesson needs to show that config is versioned alongside code.

    CONFIG ROLES INCLUDED
    ---------------------
    - strategy config
    - risk config
    - execution config
    - deployment profile
    - schedule config
    - operations config
    """
    ensure_dir(config_dir)

    strategy_config = {
        "strategy_name": "renko_ma_stoch_reference",
        "renko_mode": "close_only",
        "entry_rule": "k_cross_d_with_trend_filter",
    }

    risk_config = {
        "fixed_risk_per_trade": risk_amount,
        "size_model": "stop_linked_fixed_risk",
        "veto_enabled": True,
    }

    execution_config = {
        "adapter": "paper_sim",
        "fill_model": "simple_fill_reference",
        "allow_live_broker": False,
    }

    deployment_profile = {
        "deployment_mode": deployment_mode,
        "deployment_lane": deployment_lane,
        "scheduler_type": "EXTERNAL_LOCAL_SCHEDULER" if deployment_mode != "LOCAL_MANUAL" else "NONE",
        "launch_policy": "launch_from_approved_release_only",
    }

    schedule_config = {
        "enabled_weekdays": ["MON", "TUE", "WED", "THU", "FRI"],
        "launch_window_start_utc": "13:30",
        "launch_window_end_utc": "19:30",
        "shutdown_cutoff_utc": "20:00",
    }

    operations_config = {
        "logging_enabled": True,
        "state_persistence_enabled": True,
        "daily_reporting_enabled": True,
        "release_gate_enabled": True,
    }

    write_json(config_dir / "strategy_config.json", strategy_config)
    write_json(config_dir / "risk_config.json", risk_config)
    write_json(config_dir / "execution_config.json", execution_config)
    write_json(config_dir / "deployment_profile.json", deployment_profile)
    write_json(config_dir / "schedule_config.json", schedule_config)
    write_json(config_dir / "operations_config.json", operations_config)


def build_state_and_report_files(
    state_dir: Path,
    reports_dir: Path,
    last_shutdown_status: str,
    recovery_required: bool,
    open_position_count: int,
    open_order_count: int,
    report_trust_status: str,
) -> None:
    """
    Write runtime state and latest daily report files.

    WHY THIS EXISTS
    ---------------
    Stable release approval should be gated by recent operational truth, not only code quality.
    """
    ensure_dir(state_dir)
    ensure_dir(reports_dir)

    runtime_state = {
        "session_status": "STOPPED" if last_shutdown_status == "CLEAN" else "RUNNING",
        "execution_state": "STOPPED" if last_shutdown_status == "CLEAN" else "UNKNOWN",
        "last_shutdown_status": last_shutdown_status,
        "recovery_required": recovery_required,
        "open_position_count": open_position_count,
        "open_order_count": open_order_count,
        "last_processed_event_id": 6000,
        "next_expected_event_id": 6001,
    }

    latest_daily_report = {
        "report_date": "2026-03-24",
        "operations_summary": {
            "report_trust_status": report_trust_status
        }
    }

    write_json(state_dir / "runtime_state.json", runtime_state)
    write_json(reports_dir / "latest_daily_report.json", latest_daily_report)


def build_candidate_request(
    release_dir: Path,
    candidate: ReleaseCandidateRequest,
) -> None:
    """
    Write the candidate request JSON file.

    WHY THIS EXISTS
    ---------------
    Release should begin from an explicit request object.
    """
    ensure_dir(release_dir)
    write_json(release_dir / "candidate_request.json", asdict(candidate))


def create_demo_workspaces() -> List[str]:
    """
    Create all lesson demo workspaces.

    RETURNS
    -------
    List of namespace names.

    WHY THIS EXISTS
    ---------------
    One command should generate:
    - one approved stable release
    - one experiment-only release
    - one blocked release
    """
    namespaces: List[str] = []

    # --------------------------------------------------------------------------
    # DEMO 1 - APPROVED STABLE RELEASE
    # --------------------------------------------------------------------------
    ns = "lesson6_stable_release_demo"
    workspace = SOURCE_SCENARIOS_ROOT / ns
    source_dir = workspace / "source"
    config_dir = workspace / "config"
    state_dir = workspace / "state"
    reports_dir = workspace / "reports"
    release_dir = workspace / "release"

    ensure_dir(workspace)
    build_source_files(source_dir, code_version="v2026.03.25-stable.1")
    build_config_files(config_dir, deployment_mode="LOCAL_SCHEDULED", deployment_lane="REFERENCE_PATH", risk_amount=250.0)
    build_state_and_report_files(
        state_dir=state_dir,
        reports_dir=reports_dir,
        last_shutdown_status="CLEAN",
        recovery_required=False,
        open_position_count=0,
        open_order_count=0,
        report_trust_status="TRUSTED",
    )
    build_candidate_request(
        release_dir=release_dir,
        candidate=ReleaseCandidateRequest(
            requested_version_tag="v2026.03.25-stable.1",
            build_lane="STABLE",
            change_scope="MINOR",
            git_commit_hint="a1b2c3d4",
            base_version_tag="v2026.03.20-stable.3",
            target_deployment_mode="LOCAL_SCHEDULED",
            target_deployment_lane="REFERENCE_PATH",
            operator_note="Stable release candidate after local scheduled baseline validation.",
        ),
    )
    write_text(
        release_dir / "release_notes.md",
        (
            "# Release Notes\n\n"
            "- Promotes the current local-first reference build.\n"
            "- Keeps paper-sim execution path.\n"
            "- Freezes deployment profile and schedule config.\n"
            "- No recovery flags outstanding and prior report trust is clean.\n"
        ),
    )
    namespaces.append(ns)

    # --------------------------------------------------------------------------
    # DEMO 2 - EXPERIMENT-ONLY RELEASE
    # --------------------------------------------------------------------------
    ns = "lesson6_experiment_release_demo"
    workspace = SOURCE_SCENARIOS_ROOT / ns
    source_dir = workspace / "source"
    config_dir = workspace / "config"
    state_dir = workspace / "state"
    reports_dir = workspace / "reports"
    release_dir = workspace / "release"

    ensure_dir(workspace)
    build_source_files(
        source_dir,
        code_version="exp-2026.03.25-renko-burst-test.1",
        experiment_hint="burst_filter_experiment_enabled"
    )
    build_config_files(config_dir, deployment_mode="LOCAL_MANUAL", deployment_lane="EXTENSION_LANE", risk_amount=200.0)
    build_state_and_report_files(
        state_dir=state_dir,
        reports_dir=reports_dir,
        last_shutdown_status="CLEAN",
        recovery_required=False,
        open_position_count=0,
        open_order_count=0,
        report_trust_status="TRUSTED",
    )
    build_candidate_request(
        release_dir=release_dir,
        candidate=ReleaseCandidateRequest(
            requested_version_tag="exp-2026.03.25-renko-burst-test.1",
            build_lane="EXPERIMENT",
            change_scope="EXPERIMENT",
            git_commit_hint="e5f6g7h8",
            base_version_tag="v2026.03.20-stable.3",
            target_deployment_mode="LOCAL_MANUAL",
            target_deployment_lane="EXTENSION_LANE",
            operator_note="Manual-only experiment for burst filtering behaviour. Not for default deployment.",
        ),
    )
    write_text(
        release_dir / "release_notes.md",
        (
            "# Release Notes\n\n"
            "- Experimental burst-filter candidate.\n"
            "- Manual-only lane.\n"
            "- Not approved for the stable deployment path.\n"
            "- Intended for controlled local comparison only.\n"
        ),
    )
    namespaces.append(ns)

    # --------------------------------------------------------------------------
    # DEMO 3 - BLOCKED STABLE RELEASE
    # --------------------------------------------------------------------------
    ns = "lesson6_blocked_release_demo"
    workspace = SOURCE_SCENARIOS_ROOT / ns
    source_dir = workspace / "source"
    config_dir = workspace / "config"
    state_dir = workspace / "state"
    reports_dir = workspace / "reports"
    release_dir = workspace / "release"

    ensure_dir(workspace)
    build_source_files(source_dir, code_version="v2026.03.25-stable.2")
    build_config_files(config_dir, deployment_mode="LOCAL_SCHEDULED", deployment_lane="REFERENCE_PATH", risk_amount=275.0)
    build_state_and_report_files(
        state_dir=state_dir,
        reports_dir=reports_dir,
        last_shutdown_status="DIRTY",
        recovery_required=True,
        open_position_count=1,
        open_order_count=1,
        report_trust_status="MANUAL_REVIEW",
    )
    build_candidate_request(
        release_dir=release_dir,
        candidate=ReleaseCandidateRequest(
            requested_version_tag="v2026.03.25-stable.2",
            build_lane="STABLE",
            change_scope="HOTFIX",
            git_commit_hint="z9y8x7w6",
            base_version_tag="v2026.03.20-stable.3",
            target_deployment_mode="LOCAL_SCHEDULED",
            target_deployment_lane="REFERENCE_PATH",
            operator_note="Requested hotfix promotion, but operational state is not clean.",
        ),
    )
    # IMPORTANT:
    # We intentionally do NOT write release_notes.md for this blocked demo.
    # Missing release notes is part of the failure picture.
    namespaces.append(ns)

    return namespaces


# ======================================================================================
# SECTION 7 - RELEASE MANAGER
# ======================================================================================
# This is the core lesson build.
# It:
# - loads the candidate request
# - fingerprints source/config
# - writes a config snapshot
# - writes a build manifest
# - runs release checks
# - produces a verdict
# - exports the candidate into the correct lane
# ======================================================================================

class ReleaseManager:
    """
    Local-first release discipline manager.

    WHY THIS CLASS EXISTS
    ---------------------
    The bot should not move from code workspace to deployment target casually.
    It should pass through an explicit release gate first.
    """

    def __init__(self, namespace: str) -> None:
        self.namespace = namespace
        self.workspace = SOURCE_SCENARIOS_ROOT / namespace

        self.source_dir = self.workspace / "source"
        self.config_dir = self.workspace / "config"
        self.state_dir = self.workspace / "state"
        self.reports_dir = self.workspace / "reports"
        self.release_dir = self.workspace / "release"

        self.candidate_request_path = self.release_dir / "candidate_request.json"
        self.release_notes_path = self.release_dir / "release_notes.md"

        self.runtime_state_path = self.state_dir / "runtime_state.json"
        self.latest_daily_report_path = self.reports_dir / "latest_daily_report.json"

        self.config_snapshot_path = self.release_dir / "config_snapshot.json"
        self.build_manifest_path = self.release_dir / "build_manifest.json"
        self.release_check_report_path = self.release_dir / "release_check_report.json"
        self.release_verdict_path = self.release_dir / "release_verdict.json"
        self.summary_text_path = self.release_dir / "release_summary.txt"

    # ----------------------------------------------------------------------------------
    # LOADERS
    # ----------------------------------------------------------------------------------

    def load_candidate_request(self) -> Dict[str, Any]:
        """Load the candidate request JSON."""
        return read_json(self.candidate_request_path)

    def load_runtime_state(self) -> Dict[str, Any]:
        """Load the runtime state JSON."""
        return read_json(self.runtime_state_path)

    def load_latest_daily_report(self) -> Dict[str, Any]:
        """Load the latest daily report JSON."""
        return read_json(self.latest_daily_report_path)

    def load_stable_registry(self) -> Dict[str, Any]:
        """Load the stable registry JSON."""
        return read_json(STABLE_REGISTRY_PATH)

    def load_experiment_registry(self) -> Dict[str, Any]:
        """Load the experiment registry JSON."""
        return read_json(EXPERIMENT_REGISTRY_PATH)

    # ----------------------------------------------------------------------------------
    # FILE DISCOVERY
    # ----------------------------------------------------------------------------------

    def list_source_files(self) -> List[Path]:
        """
        Return all source files to fingerprint.

        WHY THIS EXISTS
        ---------------
        The source fingerprint should represent the actual candidate code files.
        """
        if not self.source_dir.exists():
            return []
        return [p for p in self.source_dir.rglob("*") if p.is_file()]

    def list_config_files(self) -> List[Path]:
        """
        Return all config files to fingerprint.

        WHY THIS EXISTS
        ---------------
        The config snapshot must be based on real config files, not implied settings.
        """
        if not self.config_dir.exists():
            return []
        return [p for p in self.config_dir.rglob("*") if p.is_file()]

    # ----------------------------------------------------------------------------------
    # SNAPSHOT / MANIFEST
    # ----------------------------------------------------------------------------------

    def build_config_snapshot(self) -> Dict[str, Any]:
        """
        Build and export the config snapshot.

        WHY THIS EXISTS
        ---------------
        A release should freeze config intent at release time.
        """
        candidate = self.load_candidate_request()
        config_files = self.list_config_files()

        combined_fingerprint, file_rows = fingerprint_files(config_files, self.workspace)

        config_roles = [
            "strategy_config",
            "risk_config",
            "execution_config",
            "deployment_profile",
            "schedule_config",
            "operations_config",
        ]

        snapshot = asdict(
            ConfigSnapshot(
                generated_at_utc=utc_now_iso(),
                namespace=self.namespace,
                requested_version_tag=candidate["requested_version_tag"],
                config_fingerprint=combined_fingerprint,
                config_files=file_rows,
                config_roles=config_roles,
            )
        )

        write_json(self.config_snapshot_path, snapshot)
        return snapshot

    def build_build_manifest(self, config_snapshot: Dict[str, Any]) -> Dict[str, Any]:
        """
        Build and export the release build manifest.

        WHY THIS EXISTS
        ---------------
        The release object should describe both:
        - what code was used
        - what config was used
        """
        candidate = self.load_candidate_request()
        source_files = self.list_source_files()

        source_fingerprint, source_rows = fingerprint_files(source_files, self.workspace)

        manifest = asdict(
            BuildManifest(
                generated_at_utc=utc_now_iso(),
                namespace=self.namespace,
                requested_version_tag=candidate["requested_version_tag"],
                build_lane=candidate["build_lane"],
                change_scope=candidate["change_scope"],
                git_commit_hint=candidate["git_commit_hint"],
                base_version_tag=candidate["base_version_tag"],
                target_deployment_mode=candidate["target_deployment_mode"],
                target_deployment_lane=candidate["target_deployment_lane"],
                source_fingerprint=source_fingerprint,
                config_fingerprint=config_snapshot["config_fingerprint"],
                source_files=source_rows,
                config_files=config_snapshot["config_files"],
            )
        )

        write_json(self.build_manifest_path, manifest)
        return manifest

    # ----------------------------------------------------------------------------------
    # RELEASE CHECKS
    # ----------------------------------------------------------------------------------

    def _check(self, name: str, status: str, reason: str) -> ReleaseCheck:
        """Small helper for building a release check row."""
        return ReleaseCheck(name=name, status=status, reason=reason)

    def _stable_registry_contains(self, version_tag: str) -> bool:
        """
        Check whether a stable base version exists.

        WHY THIS EXISTS
        ---------------
        Stable promotion should usually be anchored to an existing stable base.
        """
        registry = self.load_stable_registry()
        return any(entry["version_tag"] == version_tag for entry in registry.get("entries", []))

    def run_release_checks(self, config_snapshot: Dict[str, Any], manifest: Dict[str, Any]) -> Dict[str, Any]:
        """
        Run release-discipline checks.

        WHY THIS EXISTS
        ---------------
        Release should not be a rename.
        It should be an evidence-based gate.

        CHECK THEMES
        ------------
        - workspace completeness
        - tag validity
        - Git reference hint presence
        - release notes presence
        - clean operational state
        - prior daily report trust
        - lane correctness
        - base version existence
        - config completeness
        """
        candidate = self.load_candidate_request()
        runtime_state = self.load_runtime_state()
        daily_report = self.load_latest_daily_report()

        checks: List[ReleaseCheck] = []

        source_files = self.list_source_files()
        config_files = self.list_config_files()
        release_notes_present = self.release_notes_path.exists()

        # ----------------------------------------------------------------------
        # File presence checks
        # ----------------------------------------------------------------------
        checks.append(
            self._check(
                "source_files_present",
                "PASS" if len(source_files) > 0 else "FAIL",
                "Source files are present." if len(source_files) > 0 else "No source files were found."
            )
        )

        checks.append(
            self._check(
                "config_files_present",
                "PASS" if len(config_files) >= 6 else "FAIL",
                "Required config files are present." if len(config_files) >= 6 else "Config snapshot is incomplete."
            )
        )

        # ----------------------------------------------------------------------
        # Tag format validity
        # ----------------------------------------------------------------------
        version_tag = candidate["requested_version_tag"]
        build_lane = candidate["build_lane"]

        if build_lane == "STABLE":
            tag_ok = version_tag.startswith("v") and "-stable." in version_tag
            checks.append(
                self._check(
                    "version_tag_format",
                    "PASS" if tag_ok else "FAIL",
                    "Stable tag format is valid." if tag_ok else "Stable tags should look like vYYYY.MM.DD-stable.N."
                )
            )
        else:
            tag_ok = version_tag.startswith("exp-")
            checks.append(
                self._check(
                    "version_tag_format",
                    "PASS" if tag_ok else "FAIL",
                    "Experiment tag format is valid." if tag_ok else "Experiment tags should start with exp-."
                )
            )

        # ----------------------------------------------------------------------
        # Git reference hint
        # ----------------------------------------------------------------------
        git_hint = candidate.get("git_commit_hint", "")
        git_hint_ok = isinstance(git_hint, str) and len(git_hint) >= 7
        checks.append(
            self._check(
                "git_commit_hint_present",
                "PASS" if git_hint_ok else "FAIL",
                "Git commit hint is present." if git_hint_ok else "Git commit hint is missing or too short."
            )
        )

        # ----------------------------------------------------------------------
        # Release notes
        # ----------------------------------------------------------------------
        if release_notes_present:
            notes_text = read_text(self.release_notes_path)
            notes_ok = len(notes_text.strip()) >= 80
            checks.append(
                self._check(
                    "release_notes_present",
                    "PASS" if notes_ok else "FAIL",
                    "Release notes are present and substantive." if notes_ok else "Release notes exist but are too thin."
                )
            )
        else:
            checks.append(
                self._check(
                    "release_notes_present",
                    "FAIL",
                    "Release notes file is missing."
                )
            )

        # ----------------------------------------------------------------------
        # Change scope validity
        # ----------------------------------------------------------------------
        valid_change_scopes = {"HOTFIX", "MINOR", "MAJOR", "EXPERIMENT"}
        change_scope_ok = candidate["change_scope"] in valid_change_scopes
        checks.append(
            self._check(
                "change_scope_valid",
                "PASS" if change_scope_ok else "FAIL",
                "Change scope is valid." if change_scope_ok else "Change scope is not one of the allowed values."
            )
        )

        # ----------------------------------------------------------------------
        # Stable / experiment lane separation
        # ----------------------------------------------------------------------
        target_deployment_lane = candidate["target_deployment_lane"]
        target_deployment_mode = candidate["target_deployment_mode"]

        if build_lane == "STABLE":
            lane_ok = target_deployment_lane == "REFERENCE_PATH"
            checks.append(
                self._check(
                    "stable_lane_separation",
                    "PASS" if lane_ok else "FAIL",
                    "Stable candidate targets the reference deployment lane." if lane_ok else "Stable candidate is pointed at the wrong lane."
                )
            )
        else:
            lane_ok = target_deployment_lane == "EXTENSION_LANE"
            mode_ok = target_deployment_mode == "LOCAL_MANUAL"
            checks.append(
                self._check(
                    "experiment_lane_separation",
                    "PASS" if lane_ok else "FAIL",
                    "Experiment candidate stays in the extension lane." if lane_ok else "Experiment candidate should stay out of the reference lane."
                )
            )
            checks.append(
                self._check(
                    "experiment_mode_manual_only",
                    "PASS" if mode_ok else "FAIL",
                    "Experiment candidate remains manual-only." if mode_ok else "Experiment candidate should remain local-manual in the reference lesson."
                )
            )

        # ----------------------------------------------------------------------
        # Base stable version existence
        # ----------------------------------------------------------------------
        base_version_tag = candidate["base_version_tag"]
        if build_lane == "STABLE":
            base_exists = self._stable_registry_contains(base_version_tag)
            checks.append(
                self._check(
                    "base_stable_version_exists",
                    "PASS" if base_exists else "FAIL",
                    "Base stable version exists in the stable registry." if base_exists else "Base stable version does not exist in the stable registry."
                )
            )
        else:
            base_exists = self._stable_registry_contains(base_version_tag)
            checks.append(
                self._check(
                    "base_stable_reference_exists",
                    "PASS" if base_exists else "WARN",
                    "Experiment references an existing stable base." if base_exists else "Experiment base reference was not found in the stable registry."
                )
            )

        # ----------------------------------------------------------------------
        # Prior runtime state
        # ----------------------------------------------------------------------
        last_shutdown_status = runtime_state.get("last_shutdown_status", "UNKNOWN")
        recovery_required = bool(runtime_state.get("recovery_required", False))
        open_position_count = int(runtime_state.get("open_position_count", 0))
        open_order_count = int(runtime_state.get("open_order_count", 0))

        if (
            last_shutdown_status == "CLEAN"
            and not recovery_required
            and open_position_count == 0
            and open_order_count == 0
        ):
            checks.append(
                self._check(
                    "prior_runtime_state_clean",
                    "PASS",
                    "Prior runtime state is clean with no unresolved exposure or order state."
                )
            )
        else:
            checks.append(
                self._check(
                    "prior_runtime_state_clean",
                    "FAIL" if build_lane == "STABLE" else "WARN",
                    "Prior runtime state is not clean enough for routine promotion."
                )
            )

        # ----------------------------------------------------------------------
        # Prior daily report trust
        # ----------------------------------------------------------------------
        trust_status = daily_report.get("operations_summary", {}).get("report_trust_status", "UNKNOWN")

        if trust_status == "TRUSTED":
            checks.append(
                self._check(
                    "prior_report_trust_status",
                    "PASS",
                    "Prior daily report trust status is trusted."
                )
            )
        elif trust_status == "CAUTION":
            checks.append(
                self._check(
                    "prior_report_trust_status",
                    "WARN",
                    "Prior daily report is cautionary."
                )
            )
        else:
            checks.append(
                self._check(
                    "prior_report_trust_status",
                    "FAIL" if build_lane == "STABLE" else "WARN",
                    "Prior daily report requires manual review."
                )
            )

        # ----------------------------------------------------------------------
        # Config snapshot completeness
        # ----------------------------------------------------------------------
        config_roles = config_snapshot.get("config_roles", [])
        config_complete = len(config_roles) >= 6 and bool(config_snapshot.get("config_fingerprint"))
        checks.append(
            self._check(
                "config_snapshot_complete",
                "PASS" if config_complete else "FAIL",
                "Config snapshot is complete." if config_complete else "Config snapshot is incomplete."
            )
        )

        # ----------------------------------------------------------------------
        # Manifest fingerprint completeness
        # ----------------------------------------------------------------------
        fingerprints_ok = bool(manifest.get("source_fingerprint")) and bool(manifest.get("config_fingerprint"))
        checks.append(
            self._check(
                "manifest_fingerprints_present",
                "PASS" if fingerprints_ok else "FAIL",
                "Source and config fingerprints are present." if fingerprints_ok else "Manifest is missing one or more fingerprints."
            )
        )

        return self._finalize_check_report(candidate["requested_version_tag"], checks)

    def _finalize_check_report(self, requested_version_tag: str, checks: List[ReleaseCheck]) -> Dict[str, Any]:
        """
        Turn release checks into a single report.

        WHY THIS EXISTS
        ---------------
        The final verdict needs one overall status,
        but the operator still needs to inspect the underlying checks.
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

        report = asdict(
            ReleaseCheckReport(
                generated_at_utc=utc_now_iso(),
                namespace=self.namespace,
                requested_version_tag=requested_version_tag,
                overall_status=overall_status,
                pass_count=pass_count,
                warn_count=warn_count,
                fail_count=fail_count,
                checks=[asdict(c) for c in checks],
            )
        )

        write_json(self.release_check_report_path, report)
        return report

    # ----------------------------------------------------------------------------------
    # RELEASE VERDICT / EXPORT
    # ----------------------------------------------------------------------------------

    def _export_candidate_bundle(self, export_root: Path, version_tag: str) -> Path:
        """
        Export the release artifacts into the correct lane folder.

        WHY THIS EXISTS
        ---------------
        Deployment should point at a release bundle, not at a loose working folder.
        """
        export_dir = export_root / version_tag
        if export_dir.exists():
            shutil.rmtree(export_dir)
        ensure_dir(export_dir)

        # Copy the actual source / config snapshot for the release bundle.
        shutil.copytree(self.source_dir, export_dir / "source")
        shutil.copytree(self.config_dir, export_dir / "config")

        # Copy release artifacts.
        shutil.copy2(self.candidate_request_path, export_dir / "candidate_request.json")
        shutil.copy2(self.config_snapshot_path, export_dir / "config_snapshot.json")
        shutil.copy2(self.build_manifest_path, export_dir / "build_manifest.json")
        shutil.copy2(self.release_check_report_path, export_dir / "release_check_report.json")
        shutil.copy2(self.release_verdict_path, export_dir / "release_verdict.json")

        if self.release_notes_path.exists():
            shutil.copy2(self.release_notes_path, export_dir / "release_notes.md")

        return export_dir

    def _append_stable_registry(self, manifest: Dict[str, Any]) -> None:
        """
        Append an approved stable release to the stable registry.

        WHY THIS EXISTS
        ---------------
        Deployment should consume stable approved releases from a registry,
        not guess which build is current.
        """
        registry = self.load_stable_registry()
        registry["entries"].append(
            {
                "version_tag": manifest["requested_version_tag"],
                "approved_at_utc": utc_now_iso(),
                "source_fingerprint": manifest["source_fingerprint"],
                "config_fingerprint": manifest["config_fingerprint"],
                "deployment_mode": manifest["target_deployment_mode"],
                "deployment_lane": manifest["target_deployment_lane"],
            }
        )
        write_json(STABLE_REGISTRY_PATH, registry)

    def _append_experiment_registry(self, manifest: Dict[str, Any]) -> None:
        """
        Append an experiment candidate to the experiment registry.

        WHY THIS EXISTS
        ---------------
        Experiments should be tracked, but kept out of the stable registry.
        """
        registry = self.load_experiment_registry()
        registry["entries"].append(
            {
                "version_tag": manifest["requested_version_tag"],
                "recorded_at_utc": utc_now_iso(),
                "source_fingerprint": manifest["source_fingerprint"],
                "config_fingerprint": manifest["config_fingerprint"],
                "deployment_mode": manifest["target_deployment_mode"],
                "deployment_lane": manifest["target_deployment_lane"],
            }
        )
        write_json(EXPERIMENT_REGISTRY_PATH, registry)

    def evaluate_release(self, check_report: Dict[str, Any], manifest: Dict[str, Any]) -> Dict[str, Any]:
        """
        Produce the final release verdict.

        DECISION RULES
        --------------
        STABLE + PASS    -> RELEASE_APPROVED
        STABLE + WARN    -> RELEASE_BLOCKED
        STABLE + FAIL    -> RELEASE_BLOCKED

        EXPERIMENT + PASS/WARN -> EXPERIMENT_ONLY
        EXPERIMENT + FAIL      -> RELEASE_BLOCKED

        WHY THIS EXISTS
        ---------------
        Stable promotion should be stricter than experiment tracking.
        """
        candidate = self.load_candidate_request()

        build_lane = candidate["build_lane"]
        overall_status = check_report["overall_status"]

        verdict = ""
        deployment_eligibility = ""
        safe_to_deploy = False
        reason = ""
        required_actions: List[str] = []
        export_root: Path

        if build_lane == "STABLE" and overall_status == "PASS":
            verdict = "RELEASE_APPROVED"
            deployment_eligibility = "DEPLOYABLE_STABLE"
            safe_to_deploy = True
            reason = "Stable candidate passed release checks and is approved for the stable lane."
            required_actions = [
                "Consume this build via the stable release path only.",
                "Point deployment to the approved release bundle, not the workspace.",
            ]
            export_root = STABLE_BUILDS_ROOT

        elif build_lane == "EXPERIMENT" and overall_status in {"PASS", "WARN"}:
            verdict = "EXPERIMENT_ONLY"
            deployment_eligibility = "MANUAL_EXPERIMENT_ONLY"
            safe_to_deploy = False
            reason = "Candidate is retained in the experiment lane only and is not approved for stable deployment."
            required_actions = [
                "Keep this build out of the stable deployment path.",
                "Use it only for controlled manual experiment work.",
                "Promote only after it earns a later stable candidate review.",
            ]
            export_root = EXPERIMENTS_ROOT

        else:
            verdict = "RELEASE_BLOCKED"
            deployment_eligibility = "NOT_DEPLOYABLE"
            safe_to_deploy = False
            reason = "Candidate failed the release gate or was not clean enough for promotion."
            required_actions = [
                "Inspect the release check report.",
                "Resolve operational and documentation issues before requesting release again.",
            ]
            export_root = BLOCKED_CANDIDATES_ROOT

        # Build verdict object first so it can be included in the exported bundle.
        provisional_export_dir = str(export_root / candidate["requested_version_tag"])

        verdict_payload = asdict(
            ReleaseVerdict(
                generated_at_utc=utc_now_iso(),
                namespace=self.namespace,
                requested_version_tag=candidate["requested_version_tag"],
                build_lane=build_lane,
                change_scope=candidate["change_scope"],
                target_deployment_mode=candidate["target_deployment_mode"],
                target_deployment_lane=candidate["target_deployment_lane"],
                deployment_eligibility=deployment_eligibility,
                verdict=verdict,
                safe_to_deploy=safe_to_deploy,
                reason=reason,
                required_actions=required_actions,
                export_dir=provisional_export_dir,
                stable_registry_path=str(STABLE_REGISTRY_PATH),
                experiment_registry_path=str(EXPERIMENT_REGISTRY_PATH),
            )
        )

        write_json(self.release_verdict_path, verdict_payload)

        # Export the candidate into the correct lane.
        actual_export_dir = self._export_candidate_bundle(export_root, candidate["requested_version_tag"])

        # Update verdict with actual export path and rewrite.
        verdict_payload["export_dir"] = str(actual_export_dir)
        write_json(self.release_verdict_path, verdict_payload)
        shutil.copy2(self.release_verdict_path, actual_export_dir / "release_verdict.json")

        # Registry updates happen after successful export.
        if verdict == "RELEASE_APPROVED":
            self._append_stable_registry(manifest)
        elif verdict == "EXPERIMENT_ONLY":
            self._append_experiment_registry(manifest)

        self.write_summary_text(check_report, verdict_payload)
        return verdict_payload

    # ----------------------------------------------------------------------------------
    # TEXT SUMMARY / TERMINAL SUMMARY
    # ----------------------------------------------------------------------------------

    def write_summary_text(self, check_report: Dict[str, Any], verdict: Dict[str, Any]) -> None:
        """
        Export a human-readable release summary.

        WHY THIS EXISTS
        ---------------
        JSON is for tooling and structured review.
        Text is for quick operator review.
        """
        lines: List[str] = []

        lines.append("=" * 100)
        lines.append("RENKO BOT BUILD - VERSION / RELEASE SUMMARY")
        lines.append("=" * 100)
        lines.append(f"Namespace                  : {self.namespace}")
        lines.append(f"Requested version tag      : {verdict['requested_version_tag']}")
        lines.append(f"Build lane                 : {verdict['build_lane']}")
        lines.append(f"Change scope               : {verdict['change_scope']}")
        lines.append(f"Target deployment mode     : {verdict['target_deployment_mode']}")
        lines.append(f"Target deployment lane     : {verdict['target_deployment_lane']}")
        lines.append("")

        lines.append("CHECK REPORT")
        lines.append("-" * 12)
        lines.append(f"Overall status             : {check_report['overall_status']}")
        lines.append(f"Pass count                 : {check_report['pass_count']}")
        lines.append(f"Warn count                 : {check_report['warn_count']}")
        lines.append(f"Fail count                 : {check_report['fail_count']}")
        lines.append("")
        lines.append("CHECK DETAILS")
        lines.append("-" * 13)
        for row in check_report["checks"]:
            lines.append(f"{row['name']:30s} | {row['status']:4s} | {row['reason']}")
        lines.append("")

        lines.append("RELEASE VERDICT")
        lines.append("-" * 15)
        lines.append(f"Verdict                    : {verdict['verdict']}")
        lines.append(f"Deployment eligibility     : {verdict['deployment_eligibility']}")
        lines.append(f"Safe to deploy             : {verdict['safe_to_deploy']}")
        lines.append(f"Reason                     : {verdict['reason']}")
        lines.append("")
        lines.append("REQUIRED ACTIONS")
        lines.append("-" * 16)
        for action in verdict["required_actions"]:
            lines.append(f"- {action}")
        lines.append("")
        lines.append(f"Export dir                 : {verdict['export_dir']}")
        lines.append(f"Stable registry            : {verdict['stable_registry_path']}")
        lines.append(f"Experiment registry        : {verdict['experiment_registry_path']}")

        write_text(self.summary_text_path, "\n".join(lines))

    def print_terminal_summary(self, check_report: Dict[str, Any], verdict: Dict[str, Any]) -> None:
        """
        Print a concise terminal summary.

        WHY THIS EXISTS
        ---------------
        Students should get a fast read in the terminal, then inspect the exported files.
        """
        divider = "=" * 100
        print(divider)
        print("MODULE 9 LESSON 6 - VERSION CONTROL / RELEASE SUMMARY")
        print(divider)
        print(f"Namespace                  : {self.namespace}")
        print(f"Requested version tag      : {verdict['requested_version_tag']}")
        print(f"Build lane                 : {verdict['build_lane']}")
        print(f"Change scope               : {verdict['change_scope']}")
        print(f"Target deployment mode     : {verdict['target_deployment_mode']}")
        print(f"Target deployment lane     : {verdict['target_deployment_lane']}")
        print(f"Check overall status       : {check_report['overall_status']}")
        print(f"Pass / Warn / Fail         : {check_report['pass_count']} / {check_report['warn_count']} / {check_report['fail_count']}")
        print(f"Release verdict            : {verdict['verdict']}")
        print(f"Deployment eligibility     : {verdict['deployment_eligibility']}")
        print(f"Safe to deploy             : {verdict['safe_to_deploy']}")
        print(f"Reason                     : {verdict['reason']}")
        print()

        print("Required actions")
        print("----------------")
        for action in verdict["required_actions"]:
            print(f"- {action}")
        print()

        print("Exported files")
        print("--------------")
        print(f"Config snapshot            : {self.config_snapshot_path}")
        print(f"Build manifest             : {self.build_manifest_path}")
        print(f"Release check report       : {self.release_check_report_path}")
        print(f"Release verdict            : {self.release_verdict_path}")
        print(f"Text summary               : {self.summary_text_path}")
        print(divider)

    # ----------------------------------------------------------------------------------
    # MAIN ORCHESTRATION FOR A SINGLE NAMESPACE
    # ----------------------------------------------------------------------------------

    def run(self) -> Dict[str, Any]:
        """
        Run the full release flow for one candidate workspace.

        FLOW
        ----
        1) build config snapshot
        2) build manifest
        3) run checks
        4) produce verdict
        5) print summary

        WHY THIS FLOW IS CORRECT
        ------------------------
        Release discipline is sequential:
        snapshot first, evaluate second, promote or block third.
        """
        config_snapshot = self.build_config_snapshot()
        manifest = self.build_build_manifest(config_snapshot)
        check_report = self.run_release_checks(config_snapshot, manifest)
        verdict = self.evaluate_release(check_report, manifest)
        self.print_terminal_summary(check_report, verdict)
        return verdict


# ======================================================================================
# SECTION 8 - DEMO RUNNER
# ======================================================================================
# One command creates all candidate workspaces and runs all release scenarios.
# ======================================================================================

def run_demo_scenarios() -> None:
    """
    Run the lesson demo scenarios.

    WHAT THE STUDENT SHOULD DO AFTER RUNNING
    ----------------------------------------
    Compare:
    - the approved stable release
    - the experiment-only release
    - the blocked release

    That comparison is the core teaching point of the lesson.
    """
    reset_lesson_root()
    namespaces = create_demo_workspaces()

    for namespace in namespaces:
        manager = ReleaseManager(namespace)
        manager.run()
        print()


# ======================================================================================
# SECTION 9 - MAIN FLOW
# ======================================================================================
# This lesson is intentionally simple to run:
# - build demo workspaces
# - evaluate release discipline for each candidate
# - export bundles into stable / experiment / blocked lanes
# ======================================================================================

def main() -> None:
    """
    Main entry point for the lesson.

    WHY THIS FLOW IS CORRECT
    ------------------------
    The lesson is about release discipline, not about typing Git commands.
    One clean run should therefore:
    - create candidates
    - evaluate them
    - export the correct lane artifacts
    """
    run_demo_scenarios()


if __name__ == "__main__":
    main()