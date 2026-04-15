# module10_lesson2_build_config_and_runner_structure.py

"""
MODULE 10 - LESSON 2
Build the Config and Runner Structure

PURPOSE
-------
This file builds the control centre for the final reference bot.

Lesson 1 locked the final Bot Assembly Matrix.
That answered:
    "What exact machine are we building?"

Lesson 2 answers:
    "How do we control and launch that machine from one disciplined place?"

This file centralises:
- blueprint handling
- environment assumptions
- project paths
- symbol universe
- runtime mode
- launch validation
- runner manifest creation
- runner plan creation
- runner stub creation

WHY THIS FILE EXISTS
--------------------
A serious capstone bot should NOT depend on:
- random hardcoded symbols
- duplicated folder paths
- hidden runtime mode switches
- API assumptions buried in logic
- environment settings scattered across files

Instead, it should launch from:
- one resolved blueprint
- one resolved config object
- one validated runtime context
- one runner plan

That is what this file builds.

WHAT THIS FILE DOES
-------------------
1. Loads a locked blueprint from Lesson 1 if provided.
2. Falls back to an internal reference blueprint if no external file is given.
3. Builds a central BotConfig object.
4. Creates a clean project folder structure.
5. Creates reference config artifacts on disk:
   - resolved_bot_config.json
   - runner_manifest.json
   - runner_plan.md
   - .env.example
   - symbols_reference.txt
   - run_reference_bot.py
6. Validates whether the chosen launch mode is sensible.
7. Prints a commissioning-style launch summary.

IMPORTANT SCOPE NOTE
--------------------
This lesson is NOT yet connecting the full live pipeline.
It is building the launch structure that later lessons will use.

INPUTS
------
Optional command line arguments:
- --blueprint PATH
    Path to a JSON blueprint produced by Lesson 1.
- --mode dry_run|paper
    Launch mode for this runner structure.
- --project-root PATH
    Where the final bot folder should be created.

OUTPUTS
-------
The script creates a central project structure and writes reference files into it.

Those outputs are the first serious launch artifacts for the finished bot.

RUN EXAMPLES
------------
Default dry-run commissioning:
    python module10_lesson2_build_config_and_runner_structure.py

Use a saved Lesson 1 blueprint:
    python module10_lesson2_build_config_and_runner_structure.py --blueprint path/to/final_bot_blueprint.json

Paper-style config validation:
    python module10_lesson2_build_config_and_runner_structure.py --mode paper
"""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# ============================================================================
# SECTION 1 - INTERNAL REFERENCE BLUEPRINT
# ----------------------------------------------------------------------------
# This is the fallback capstone blueprint used when the student does not
# provide a Lesson 1 blueprint JSON file.
#
# WHY THIS EXISTS
# ---------------
# The lesson should still be runnable on its own as a teaching file.
# That means we need a known good default build to work from.
#
# WHAT THIS REPRESENTS
# --------------------
# This is the clean RENGA Lite reference path for Module 10.
# ============================================================================

REFERENCE_BLUEPRINT: Dict[str, Any] = {
    "blueprint_name": "reference_renga_lite",
    "generated_at": "internal_reference",
    "architecture_order": [
        "data_layer",
        "renko_engine",
        "feature_pack",
        "strategy",
        "validation_path",
        "risk_logic",
        "execution_mode",
        "dashboard",
        "operations_setup",
    ],
    "selections": {
        "data_layer": "databento_futures",
        "renko_engine": "renga_close_only",
        "feature_pack": "trend_stoch_confirmed",
        "strategy": "kd_cross_trend_long_short",
        "validation_path": "backtest_plus_walkforward",
        "risk_logic": "fixed_fractional",
        "execution_mode": "paper_alert_router",
        "dashboard": "streamlit_operator_dashboard",
        "operations_setup": "live_supervised_session",
    },
    "final_status": "PASS",
    "lock_status": "LOCKED",
    "status_counts": {"PASS": 99, "WARN": 0, "BLOCKED": 0},
}


# ============================================================================
# SECTION 2 - DEFAULT SYMBOL MAP
# ----------------------------------------------------------------------------
# This lesson needs a practical symbol universe reference.
#
# WHY THIS EXISTS
# ---------------
# Symbols should not be scattered or buried in strategy logic.
# This map gives the runner structure a sensible default watchlist depending
# on the chosen data layer.
# ============================================================================

DEFAULT_SYMBOLS_BY_DATA_LAYER: Dict[str, List[str]] = {
    "databento_futures": ["ES.c.0", "NQ.c.0", "GC.c.0"],
    "alpaca_equities": ["SPY", "QQQ", "AAPL"],
    "csv_research_only": ["RESEARCH_SYMBOL_1", "RESEARCH_SYMBOL_2"],
}


# ============================================================================
# SECTION 3 - CHECK RESULT MODEL
# ----------------------------------------------------------------------------
# Structured validation results keep the runner summary readable and consistent.
#
# WHY THIS EXISTS
# ---------------
# Capstone operational files should not return vague one-line messages.
# We need:
# - status
# - what was checked
# - why it matters
# - what action is required
# ============================================================================

@dataclass
class CheckResult:
    category: str
    item: str
    status: str
    message: str
    operational_meaning: str
    action: str


# ============================================================================
# SECTION 4 - CONFIG MODELS
# ----------------------------------------------------------------------------
# These dataclasses separate the main configuration responsibilities:
#
# - BlueprintInfo     = what machine was approved in Lesson 1
# - EnvironmentConfig = machine-specific environment assumptions / secrets
# - PathsConfig       = project folder structure
# - SymbolsConfig     = the allowed symbol universe
# - RuntimeConfig     = how this session is launching
# - BotConfig         = the central resolved launch packet
#
# WHY THIS EXISTS
# ---------------
# This is the heart of Lesson 2:
# centralise control instead of scattering settings everywhere.
# ============================================================================

@dataclass
class BlueprintInfo:
    blueprint_name: str
    blueprint_source: str
    final_status: str
    lock_status: str
    selections: Dict[str, str]


@dataclass
class EnvironmentConfig:
    run_mode: str
    databento_api_key_present: bool
    alpaca_api_key_present: bool
    alpaca_secret_key_present: bool
    timezone: str = "America/New_York"


@dataclass
class PathsConfig:
    project_root: Path
    config_dir: Path
    logs_dir: Path
    reports_dir: Path
    state_dir: Path
    run_packets_dir: Path


@dataclass
class SymbolsConfig:
    universe_name: str
    symbols: List[str]
    symbols_file: Path


@dataclass
class RuntimeConfig:
    session_name: str
    max_positions: int
    session_filter: str
    open_lockout_minutes: int
    burst_skip_threshold: int
    dry_run: bool


@dataclass
class BotConfig:
    build_name: str
    created_at: str
    blueprint: BlueprintInfo
    environment: EnvironmentConfig
    paths: PathsConfig
    symbols: SymbolsConfig
    runtime: RuntimeConfig
    runner_boot_order: List[str] = field(default_factory=list)


# ============================================================================
# SECTION 5 - SERIALISATION HELPERS
# ----------------------------------------------------------------------------
# Path objects are useful inside Python, but they need converting to strings
# before we write JSON artifacts.
#
# WHY THIS EXISTS
# ---------------
# Without this helper, the JSON config files would fail to save cleanly.
# ============================================================================

def serialise_for_json(value: Any) -> Any:
    """Recursively convert Path objects into JSON-safe strings."""
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {k: serialise_for_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [serialise_for_json(v) for v in value]
    return value


def config_to_dict(config: BotConfig) -> Dict[str, Any]:
    """Convert the full BotConfig object into a JSON-safe dictionary."""
    return serialise_for_json(asdict(config))


def make_check(
    category: str,
    item: str,
    status: str,
    message: str,
    operational_meaning: str,
    action: str,
) -> CheckResult:
    """Create a structured check result."""
    return CheckResult(
        category=category,
        item=item,
        status=status,
        message=message,
        operational_meaning=operational_meaning,
        action=action,
    )


# ============================================================================
# SECTION 6 - BLUEPRINT LOADING
# ----------------------------------------------------------------------------
# The first job of the runner structure is to resolve the approved blueprint.
#
# WHY THIS EXISTS
# ---------------
# Lesson 2 should inherit from Lesson 1 where possible.
# But it must also remain runnable as a standalone teaching file.
#
# INPUT
# -----
# Optional external blueprint path.
#
# OUTPUT
# ------
# A usable blueprint dictionary plus a source label.
# ============================================================================

def load_blueprint(blueprint_path: Optional[str]) -> Tuple[Dict[str, Any], str]:
    """Load a Lesson 1 blueprint from disk, or fall back to the internal reference blueprint."""
    if blueprint_path is None:
        return REFERENCE_BLUEPRINT, "internal_reference"

    path = Path(blueprint_path)
    if not path.exists():
        raise FileNotFoundError(f"Blueprint file not found: {path}")

    blueprint = json.loads(path.read_text(encoding="utf-8"))
    return blueprint, str(path.resolve())


# ============================================================================
# SECTION 7 - PATH BUILDING
# ----------------------------------------------------------------------------
# This section defines the actual final bot folder structure.
#
# WHY THIS EXISTS
# ---------------
# A serious bot should have a predictable home:
# - config
# - logs
# - reports
# - state
# - run packets
#
# INPUT
# -----
# project_root path from CLI or default location
#
# OUTPUT
# ------
# A populated PathsConfig object
# ============================================================================

def build_paths(project_root: Optional[str]) -> PathsConfig:
    """Create the final bot folder layout."""
    root = Path(project_root).resolve() if project_root else (Path.cwd() / "renga_lite_reference_bot").resolve()

    return PathsConfig(
        project_root=root,
        config_dir=root / "config",
        logs_dir=root / "logs",
        reports_dir=root / "reports",
        state_dir=root / "state",
        run_packets_dir=root / "run_packets",
    )


def ensure_directories(paths: PathsConfig) -> None:
    """Create the project directories required for the final bot structure."""
    for folder in [
        paths.project_root,
        paths.config_dir,
        paths.logs_dir,
        paths.reports_dir,
        paths.state_dir,
        paths.run_packets_dir,
    ]:
        folder.mkdir(parents=True, exist_ok=True)


# ============================================================================
# SECTION 8 - ENVIRONMENT BUILDING
# ----------------------------------------------------------------------------
# The runner needs to know what mode it is launching in and whether the
# relevant credentials appear to be present.
#
# WHY THIS EXISTS
# ---------------
# Environment values should not be hardcoded into trading logic.
# They are external operational assumptions.
#
# IMPORTANT TEACHING POINT
# ------------------------
# Presence does NOT mean correctness.
# This lesson only checks whether values appear to exist.
# ============================================================================

def build_environment(run_mode: str) -> EnvironmentConfig:
    """Build environment config based on runtime mode and available env vars."""
    return EnvironmentConfig(
        run_mode=run_mode,
        databento_api_key_present=bool(os.getenv("DATABENTO_API_KEY")),
        alpaca_api_key_present=bool(os.getenv("ALPACA_API_KEY")),
        alpaca_secret_key_present=bool(os.getenv("ALPACA_SECRET_KEY")),
    )


# ============================================================================
# SECTION 9 - SYMBOL BUILDING
# ----------------------------------------------------------------------------
# Symbols are an operational control item.
#
# WHY THIS EXISTS
# ---------------
# Students should not bury watchlists in strategy code.
# This lesson makes the symbol universe explicit and portable.
#
# INPUT
# -----
# Selected data layer from the blueprint
# Config directory path
#
# OUTPUT
# ------
# A SymbolsConfig object plus a reference symbols file path
# ============================================================================

def build_symbols(data_layer: str, config_dir: Path) -> SymbolsConfig:
    """Build a sensible default symbol universe from the selected data layer."""
    symbols = DEFAULT_SYMBOLS_BY_DATA_LAYER.get(data_layer, ["UNSPECIFIED_SYMBOL"])
    symbols_file = config_dir / "symbols_reference.txt"

    return SymbolsConfig(
        universe_name=f"{data_layer}_default_universe",
        symbols=symbols,
        symbols_file=symbols_file,
    )


# ============================================================================
# SECTION 10 - RUNTIME BUILDING
# ----------------------------------------------------------------------------
# This section defines session-level operational behaviour.
#
# WHY THIS EXISTS
# ---------------
# The bot needs a controlled runtime profile, not just architecture selections.
#
# WHAT LIVES HERE
# ---------------
# - session name
# - session filter
# - lockout
# - burst skip
# - max positions
# - dry-run switch
# ============================================================================

def build_runtime(run_mode: str, build_name: str) -> RuntimeConfig:
    """Create runtime settings for this launch packet."""
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    return RuntimeConfig(
        session_name=f"{build_name}_{run_mode}_{timestamp}",
        max_positions=3,
        session_filter="US_RTH",
        open_lockout_minutes=5,
        burst_skip_threshold=3,
        dry_run=(run_mode == "dry_run"),
    )


# ============================================================================
# SECTION 11 - BOOT ORDER
# ----------------------------------------------------------------------------
# This is the clean runner boot sequence for the final machine.
#
# WHY THIS EXISTS
# ---------------
# Runner files should not just "do stuff".
# They should have a disciplined launch order that mirrors the architecture.
# ============================================================================

def build_runner_boot_order() -> List[str]:
    """Return the controlled boot sequence for the final reference bot."""
    return [
        "1. Load blueprint",
        "2. Resolve environment",
        "3. Resolve paths",
        "4. Resolve symbols",
        "5. Resolve runtime settings",
        "6. Validate launch packet",
        "7. Create runner manifest",
        "8. Create reporting artifacts",
        "9. Hand off into full pipeline connection (Lesson 3)",
    ]


# ============================================================================
# SECTION 12 - BOT CONFIG ASSEMBLY
# ----------------------------------------------------------------------------
# This is the main central configuration assembly block.
#
# WHY THIS EXISTS
# ---------------
# This is the single most important design move in the lesson:
# one resolved BotConfig object that represents the launch packet.
#
# INPUT
# -----
# blueprint, blueprint source, run mode, and project root
#
# OUTPUT
# ------
# one full BotConfig object
# ============================================================================

def assemble_config(
    blueprint: Dict[str, Any],
    blueprint_source: str,
    run_mode: str,
    project_root: Optional[str],
) -> BotConfig:
    """Assemble the central launch packet for the final bot."""
    selections = blueprint["selections"]
    paths = build_paths(project_root)
    environment = build_environment(run_mode)
    symbols = build_symbols(selections["data_layer"], paths.config_dir)
    runtime = build_runtime(run_mode, blueprint["blueprint_name"])

    blueprint_info = BlueprintInfo(
        blueprint_name=blueprint["blueprint_name"],
        blueprint_source=blueprint_source,
        final_status=blueprint["final_status"],
        lock_status=blueprint["lock_status"],
        selections=selections,
    )

    config = BotConfig(
        build_name=blueprint["blueprint_name"],
        created_at=datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        blueprint=blueprint_info,
        environment=environment,
        paths=paths,
        symbols=symbols,
        runtime=runtime,
        runner_boot_order=build_runner_boot_order(),
    )

    return config


# ============================================================================
# SECTION 13 - VALIDATION
# ----------------------------------------------------------------------------
# This is the launch-discipline layer for Lesson 2.
#
# WHY THIS EXISTS
# ---------------
# A good runner should validate before launch.
#
# WHAT IT CHECKS
# --------------
# - blueprint status
# - blueprint lock state
# - symbol availability
# - project path readiness
# - data-layer / symbol coherence
# - run-mode / execution-mode coherence
# - credential presence for paper mode
#
# IMPORTANT
# ---------
# These checks do NOT prove the whole bot will trade correctly.
# They prove the launch structure is coherent enough to carry forward.
# ============================================================================

def validate_config(config: BotConfig) -> List[CheckResult]:
    """Validate whether the runner structure is coherent for this build and mode."""
    checks: List[CheckResult] = []

    # --- Blueprint status
    if config.blueprint.final_status == "BLOCKED":
        checks.append(
            make_check(
                "blueprint",
                "final_status",
                "BLOCKED",
                "The incoming blueprint is blocked.",
                "The bot design itself was not approved in Lesson 1, so this runner structure should not continue.",
                "Fix the Lesson 1 blueprint before building the runner structure.",
            )
        )
    else:
        checks.append(
            make_check(
                "blueprint",
                "final_status",
                "PASS",
                f"Blueprint status is {config.blueprint.final_status}.",
                "The design was at least structurally acceptable before entering the config stage.",
                "No action required.",
            )
        )

    # --- Blueprint lock state
    if config.blueprint.lock_status == "LOCKED":
        checks.append(
            make_check(
                "blueprint",
                "lock_status",
                "PASS",
                "Blueprint is formally locked.",
                "This build can be treated as the approved reference machine rather than a floating draft.",
                "No action required.",
            )
        )
    elif config.blueprint.lock_status == "PROVISIONAL":
        checks.append(
            make_check(
                "blueprint",
                "lock_status",
                "WARN",
                "Blueprint is only provisional.",
                "The machine can be scaffolded, but known weaknesses remain in the approved design.",
                "Proceed carefully and document why the provisional build is acceptable.",
            )
        )
    else:
        checks.append(
            make_check(
                "blueprint",
                "lock_status",
                "BLOCKED",
                "Blueprint is not locked.",
                "The build has not been frozen, so the runner would be launching from unstable design assumptions.",
                "Do not proceed until the matrix is formally locked.",
            )
        )

    # --- Symbols present
    if len(config.symbols.symbols) == 0:
        checks.append(
            make_check(
                "symbols",
                "symbol_list",
                "BLOCKED",
                "No symbols were resolved for the session.",
                "The machine has no watchlist or tradeable universe to operate on.",
                "Add at least one valid symbol to the symbol universe.",
            )
        )
    else:
        checks.append(
            make_check(
                "symbols",
                "symbol_list",
                "PASS",
                f"Resolved {len(config.symbols.symbols)} symbols for the session.",
                "The bot has an explicit universe rather than relying on hidden instrument assumptions.",
                "No action required.",
            )
        )

    # --- Data layer vs symbol pattern coherence
    if config.blueprint.selections["data_layer"] == "databento_futures":
        futures_style = all(".c." in symbol or "." not in symbol for symbol in config.symbols.symbols)
        if futures_style:
            checks.append(
                make_check(
                    "symbols",
                    "data_layer_symbol_fit",
                    "PASS",
                    "Symbols broadly match a futures-style data path.",
                    "The watchlist looks consistent with the selected futures data layer.",
                    "No action required.",
                )
            )
        else:
            checks.append(
                make_check(
                    "symbols",
                    "data_layer_symbol_fit",
                    "WARN",
                    "The selected symbols do not obviously look like futures-style symbols.",
                    "The machine may still be configurable, but the symbol naming does not cleanly match the selected data path.",
                    "Review symbol format and confirm the selected data layer is correct.",
                )
            )

    # --- Paths
    required_paths = [
        config.paths.project_root,
        config.paths.config_dir,
        config.paths.logs_dir,
        config.paths.reports_dir,
        config.paths.state_dir,
        config.paths.run_packets_dir,
    ]
    if all(path.exists() for path in required_paths):
        checks.append(
            make_check(
                "paths",
                "project_structure",
                "PASS",
                "All required project folders exist.",
                "The runner structure has a physical home on disk for config, logs, reports, state, and run packets.",
                "No action required.",
            )
        )
    else:
        checks.append(
            make_check(
                "paths",
                "project_structure",
                "BLOCKED",
                "One or more required project folders are missing.",
                "The machine has nowhere reliable to store its control artifacts.",
                "Create the full project folder structure before treating the runner as ready.",
            )
        )

    # --- Run mode vs execution mode
    execution_mode = config.blueprint.selections["execution_mode"]
    if config.environment.run_mode == "dry_run" and execution_mode in {"paper_alert_router", "broker_paper_executor"}:
        checks.append(
            make_check(
                "runtime",
                "run_mode_execution_mode_alignment",
                "WARN",
                "The blueprint supports paper-style execution, but this session is launching in dry-run mode.",
                "The machine is being commissioned safely, but not yet using its paper-capable path.",
                "This is acceptable for setup and validation; use paper mode later when ready.",
            )
        )
    elif config.environment.run_mode == "paper" and execution_mode == "research_only":
        checks.append(
            make_check(
                "runtime",
                "run_mode_execution_mode_alignment",
                "BLOCKED",
                "Paper mode was requested, but the blueprint execution path is research-only.",
                "The runtime is asking for a more operational session than the approved machine supports.",
                "Change the build or reduce the runtime mode.",
            )
        )
    else:
        checks.append(
            make_check(
                "runtime",
                "run_mode_execution_mode_alignment",
                "PASS",
                "Run mode and execution path are broadly aligned.",
                "The session is launching in a way that makes sense relative to the build design.",
                "No action required.",
            )
        )

    # --- Credentials for paper mode
    if config.environment.run_mode == "paper":
        data_layer = config.blueprint.selections["data_layer"]
        if data_layer == "databento_futures":
            if config.environment.databento_api_key_present:
                checks.append(
                    make_check(
                        "environment",
                        "paper_credentials",
                        "PASS",
                        "Databento API key is present for paper-style launch.",
                        "The machine has the basic credential presence needed for a futures-oriented paper session.",
                        "No action required.",
                    )
                )
            else:
                checks.append(
                    make_check(
                        "environment",
                        "paper_credentials",
                        "BLOCKED",
                        "Paper mode was requested, but DATABENTO_API_KEY is not present.",
                        "The runner structure may exist, but the selected paper-style futures path cannot be treated as launch-ready.",
                        "Add the relevant environment variable or switch back to dry_run.",
                    )
                )
        elif data_layer == "alpaca_equities":
            if config.environment.alpaca_api_key_present and config.environment.alpaca_secret_key_present:
                checks.append(
                    make_check(
                        "environment",
                        "paper_credentials",
                        "PASS",
                        "Alpaca API credentials are present for paper-style launch.",
                        "The machine has the basic credential presence needed for an equities paper session.",
                        "No action required.",
                    )
                )
            else:
                checks.append(
                    make_check(
                        "environment",
                        "paper_credentials",
                        "BLOCKED",
                        "Paper mode was requested, but Alpaca credentials are incomplete.",
                        "The runner structure exists, but the selected paper equities path is not launch-ready.",
                        "Add ALPACA_API_KEY and ALPACA_SECRET_KEY or switch back to dry_run.",
                    )
                )
        else:
            checks.append(
                make_check(
                    "environment",
                    "paper_credentials",
                    "WARN",
                    "Paper mode was requested with a non-standard data path.",
                    "The lesson cannot verify a clean paper credential model for this path.",
                    "Review the selected data layer and confirm the required credentials manually.",
                )
            )
    else:
        checks.append(
            make_check(
                "environment",
                "paper_credentials",
                "PASS",
                "Dry-run mode does not require live-style credentials to continue this lesson.",
                "The machine can be commissioned structurally without pretending it is ready to pull a live feed.",
                "No action required.",
            )
        )

    return checks


def determine_overall_status(checks: List[CheckResult]) -> Tuple[str, Dict[str, int]]:
    """Collapse all validation results into one overall launch judgement."""
    counts = {"PASS": 0, "WARN": 0, "BLOCKED": 0}
    for check in checks:
        counts[check.status] += 1

    if counts["BLOCKED"] > 0:
        return "BLOCKED", counts
    if counts["WARN"] > 0:
        return "WARN", counts
    return "PASS", counts


# ============================================================================
# SECTION 14 - MANIFEST / REPORT / TEMPLATE WRITING
# ----------------------------------------------------------------------------
# This section writes the actual files that make Lesson 2 useful.
#
# WHY THIS EXISTS
# ---------------
# A serious capstone lesson should leave behind real artifacts, not just
# terminal text.
#
# FILES WRITTEN
# -------------
# - resolved_bot_config.json
# - runner_manifest.json
# - runner_plan.md
# - .env.example
# - symbols_reference.txt
# - run_reference_bot.py
# ============================================================================

def build_run_packet_dir(paths: PathsConfig, session_name: str) -> Path:
    """Create the specific run packet folder for this session."""
    packet_dir = paths.run_packets_dir / session_name
    packet_dir.mkdir(parents=True, exist_ok=True)
    return packet_dir


def write_symbols_file(symbols: SymbolsConfig) -> None:
    """Write the reference symbol universe to disk."""
    content = "\n".join(symbols.symbols) + "\n"
    symbols.symbols_file.write_text(content, encoding="utf-8")


def write_env_example(config: BotConfig) -> Path:
    """Write a clean .env.example file for the selected build path."""
    env_file = config.paths.project_root / ".env.example"

    lines = [
        "# Example environment file for the final reference bot",
        f"RUN_MODE={config.environment.run_mode}",
        f"BOT_TIMEZONE={config.environment.timezone}",
        "",
    ]

    data_layer = config.blueprint.selections["data_layer"]
    if data_layer == "databento_futures":
        lines.extend([
            "# Required for Databento futures style paths",
            "DATABENTO_API_KEY=YOUR_KEY_HERE",
        ])
    elif data_layer == "alpaca_equities":
        lines.extend([
            "# Required for Alpaca equities style paths",
            "ALPACA_API_KEY=YOUR_KEY_HERE",
            "ALPACA_SECRET_KEY=YOUR_SECRET_HERE",
        ])
    else:
        lines.extend([
            "# Add your external provider credentials here if needed",
            "CUSTOM_DATA_KEY=YOUR_KEY_HERE",
        ])

    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return env_file


def write_runner_stub(config: BotConfig) -> Path:
    """Create a placeholder runner file for later capstone lessons."""
    runner_path = config.paths.project_root / "run_reference_bot.py"

    runner_code = f'''"""
RUNNER STUB - GENERATED BY MODULE 10 LESSON 2

This is a placeholder runner file created by the Lesson 2 config + runner structure build.

Its purpose is to show the learner what the final bot launch entry point will look like.
Later lessons will replace this scaffold with the real connected launch logic.

Resolved build:
    {config.build_name}

Resolved config file:
    config/resolved_bot_config.json

Resolved runner manifest:
    run_packets/{config.runtime.session_name}/runner_manifest.json
"""

from pathlib import Path
import json

def main() -> None:
    project_root = Path(__file__).resolve().parent
    config_path = project_root / "config" / "resolved_bot_config.json"
    manifest_path = project_root / "run_packets" / "{config.runtime.session_name}" / "runner_manifest.json"

    print("=" * 72)
    print("REFERENCE BOT RUNNER STUB")
    print("=" * 72)
    print(f"Build name   : {config.build_name}")
    print(f"Config path  : {{config_path}}")
    print(f"Manifest path: {{manifest_path}}")
    print()
    print("This stub proves the final bot now has a defined launch entry point.")
    print("Later lessons will connect the full pipeline behind this runner.")
    print("=" * 72)

if __name__ == "__main__":
    main()
'''
    runner_path.write_text(runner_code, encoding="utf-8")
    return runner_path


def build_runner_manifest(config: BotConfig, checks: List[CheckResult], overall_status: str) -> Dict[str, Any]:
    """Build the final runner manifest for this session."""
    return {
        "session_name": config.runtime.session_name,
        "created_at": config.created_at,
        "build_name": config.build_name,
        "overall_status": overall_status,
        "run_mode": config.environment.run_mode,
        "blueprint_name": config.blueprint.blueprint_name,
        "blueprint_source": config.blueprint.blueprint_source,
        "blueprint_lock_status": config.blueprint.lock_status,
        "symbols": config.symbols.symbols,
        "boot_order": config.runner_boot_order,
        "module_wiring": {
            "data_layer": config.blueprint.selections["data_layer"],
            "renko_engine": config.blueprint.selections["renko_engine"],
            "feature_pack": config.blueprint.selections["feature_pack"],
            "strategy": config.blueprint.selections["strategy"],
            "validation_path": config.blueprint.selections["validation_path"],
            "risk_logic": config.blueprint.selections["risk_logic"],
            "execution_mode": config.blueprint.selections["execution_mode"],
            "dashboard": config.blueprint.selections["dashboard"],
            "operations_setup": config.blueprint.selections["operations_setup"],
        },
        "validation_results": [serialise_for_json(asdict(check)) for check in checks],
    }


def write_runner_manifest(packet_dir: Path, manifest: Dict[str, Any]) -> Path:
    """Write the runner manifest JSON file."""
    path = packet_dir / "runner_manifest.json"
    path.write_text(json.dumps(serialise_for_json(manifest), indent=2), encoding="utf-8")
    return path


def write_resolved_config(config: BotConfig) -> Path:
    """Write the resolved central bot config JSON file."""
    config_path = config.paths.config_dir / "resolved_bot_config.json"
    config_path.write_text(json.dumps(config_to_dict(config), indent=2), encoding="utf-8")
    return config_path


def write_runner_plan(config: BotConfig, checks: List[CheckResult], overall_status: str, packet_dir: Path) -> Path:
    """Write a human-readable runner plan for inspection and PDF-style export."""
    path = packet_dir / "runner_plan.md"

    lines = [
        "# Module 10 Lesson 2 - Runner Plan",
        "",
        f"- **Build name:** {config.build_name}",
        f"- **Session name:** {config.runtime.session_name}",
        f"- **Created at:** {config.created_at}",
        f"- **Run mode:** {config.environment.run_mode}",
        f"- **Overall status:** {overall_status}",
        "",
        "## Boot Order",
    ]

    for step in config.runner_boot_order:
        lines.append(f"- {step}")

    lines.extend([
        "",
        "## Module Wiring",
        f"- **Data layer:** {config.blueprint.selections['data_layer']}",
        f"- **Renko engine:** {config.blueprint.selections['renko_engine']}",
        f"- **Feature pack:** {config.blueprint.selections['feature_pack']}",
        f"- **Strategy:** {config.blueprint.selections['strategy']}",
        f"- **Validation path:** {config.blueprint.selections['validation_path']}",
        f"- **Risk logic:** {config.blueprint.selections['risk_logic']}",
        f"- **Execution mode:** {config.blueprint.selections['execution_mode']}",
        f"- **Dashboard:** {config.blueprint.selections['dashboard']}",
        f"- **Operations setup:** {config.blueprint.selections['operations_setup']}",
        "",
        "## Validation Results",
    ])

    for check in checks:
        lines.extend([
            f"- **[{check.status}] {check.category} / {check.item}**",
            f"  - Message: {check.message}",
            f"  - Operational meaning: {check.operational_meaning}",
            f"  - Action: {check.action}",
        ])

    lines.extend([
        "",
        "## Lesson 2 Outcome",
        "This runner plan is the first launch-control artifact for the final reference bot.",
        "It centralises the machine assumptions and prepares the handoff into Lesson 3 pipeline connection work.",
        "",
    ])

    path.write_text("\n".join(lines), encoding="utf-8")
    return path


# ============================================================================
# SECTION 15 - CONSOLE SUMMARY
# ----------------------------------------------------------------------------
# This gives the learner a commissioning-style readout of the resolved config.
#
# WHY THIS EXISTS
# ---------------
# Good capstone files should explain themselves at the point of execution.
# ============================================================================

def print_summary(
    config: BotConfig,
    checks: List[CheckResult],
    overall_status: str,
    counts: Dict[str, int],
    created_files: Dict[str, Path],
) -> None:
    """Print a clean launch summary to the console."""
    print("\n" + "=" * 78)
    print("MODULE 10 - LESSON 2 | CONFIG AND RUNNER STRUCTURE")
    print("=" * 78)

    print(f"Build name      : {config.build_name}")
    print(f"Blueprint source: {config.blueprint.blueprint_source}")
    print(f"Run mode        : {config.environment.run_mode}")
    print(f"Session name    : {config.runtime.session_name}")
    print(f"Overall status  : {overall_status}")
    print()

    print("MODULE WIRING")
    print("-" * 78)
    for key, value in config.blueprint.selections.items():
        print(f"{key:18s} -> {value}")
    print()

    print("SYMBOL UNIVERSE")
    print("-" * 78)
    print(f"Universe name   : {config.symbols.universe_name}")
    print(f"Symbols         : {', '.join(config.symbols.symbols)}")
    print()

    print("BOOT ORDER")
    print("-" * 78)
    for step in config.runner_boot_order:
        print(step)
    print()

    print("STATUS COUNTS")
    print("-" * 78)
    print(f"PASS    : {counts['PASS']}")
    print(f"WARN    : {counts['WARN']}")
    print(f"BLOCKED : {counts['BLOCKED']}")
    print()

    print("VALIDATION RESULTS")
    print("-" * 78)
    for check in checks:
        print(f"[{check.status}] {check.category}/{check.item} :: {check.message}")

    print("\nCREATED FILES")
    print("-" * 78)
    for label, path in created_files.items():
        print(f"{label:22s} -> {path}")

    print("\nINTERPRETATION")
    print("-" * 78)
    if overall_status == "PASS":
        print("The runner structure is clean and fit to carry into Lesson 3 pipeline connection.")
    elif overall_status == "WARN":
        print("The runner structure exists and is usable, but there are operational weaknesses to understand before proceeding.")
    else:
        print("The runner structure is blocked. Do not carry this forward until the blocked issues are fixed.")

    print("=" * 78 + "\n")


# ============================================================================
# SECTION 16 - ARGUMENT PARSING
# ----------------------------------------------------------------------------
# This makes the lesson practical to demo in several modes without editing code.
# ============================================================================

def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description="Build the final bot config and runner structure.")
    parser.add_argument(
        "--blueprint",
        type=str,
        default=None,
        help="Optional path to a Lesson 1 blueprint JSON file.",
    )
    parser.add_argument(
        "--mode",
        type=str,
        choices=["dry_run", "paper"],
        default="dry_run",
        help="Runtime mode to validate and scaffold.",
    )
    parser.add_argument(
        "--project-root",
        type=str,
        default=None,
        help="Optional root folder for the final bot project structure.",
    )
    return parser.parse_args()


# ============================================================================
# SECTION 17 - MAIN
# ----------------------------------------------------------------------------
# This is the commissioning entry point for Lesson 2.
#
# WHAT HAPPENS HERE
# -----------------
# 1. Resolve the blueprint
# 2. Assemble the central BotConfig
# 3. Create the physical project structure
# 4. Validate the launch packet
# 5. Write config and runner artifacts
# 6. Print the launch summary
#
# WHY THIS MATTERS
# ----------------
# This is the first point in Module 10 where the bot gets a true control centre.
# ============================================================================

def main() -> None:
    """Run the full Lesson 2 config and runner structure workflow."""
    args = parse_args()

    blueprint, blueprint_source = load_blueprint(args.blueprint)
    config = assemble_config(
        blueprint=blueprint,
        blueprint_source=blueprint_source,
        run_mode=args.mode,
        project_root=args.project_root,
    )

    ensure_directories(config.paths)

    checks = validate_config(config)
    overall_status, counts = determine_overall_status(checks)

    packet_dir = build_run_packet_dir(config.paths, config.runtime.session_name)

    write_symbols_file(config.symbols)
    env_path = write_env_example(config)
    runner_stub_path = write_runner_stub(config)
    resolved_config_path = write_resolved_config(config)

    manifest = build_runner_manifest(config, checks, overall_status)
    manifest_path = write_runner_manifest(packet_dir, manifest)
    runner_plan_path = write_runner_plan(config, checks, overall_status, packet_dir)

    created_files = {
        "resolved_config": resolved_config_path,
        "runner_manifest": manifest_path,
        "runner_plan": runner_plan_path,
        "env_example": env_path,
        "symbols_file": config.symbols.symbols_file,
        "runner_stub": runner_stub_path,
    }

    print_summary(config, checks, overall_status, counts, created_files)


if __name__ == "__main__":
    main()