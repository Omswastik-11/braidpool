#!/usr/bin/env python3

"""CLI entrypoint for executing prototype functional scenarios and collecting artifacts."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from framework.artifacts import write_json
from framework.config import apply_node_selection, load_profile
from framework.process_manager import ProcessManager
from framework.scenarios import available_scenarios, run_named_scenario


def _build_parser() -> argparse.ArgumentParser:
    """Create and return the command-line parser for prototype test runs."""

    scenario_help = ", ".join(available_scenarios())
    parser = argparse.ArgumentParser(
        description="Prototype functional test harness for spawning local Braidpool/Bitcoin subprocesses.",
    )
    parser.add_argument(
        "--profile",
        default="config/prototype.local.toml",
        help="Path to TOML profile file relative to tests/ or absolute path.",
    )
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[1]),
        help="Repository root used to resolve relative work directories.",
    )
    parser.add_argument("--run-id", help="Deterministic run id for artifact output path.")
    parser.add_argument("--artifacts-root", help="Override artifacts root directory.")
    parser.add_argument(
        "--only-node",
        action="append",
        default=[],
        help="Run only this node (repeat for multiple nodes).",
    )
    parser.add_argument(
        "--enable-node",
        action="append",
        default=[],
        help="Enable this node in addition to profile defaults.",
    )
    parser.add_argument(
        "--disable-node",
        action="append",
        default=[],
        help="Disable this node even if profile enables it.",
    )
    parser.add_argument(
        "--duration-sec",
        type=float,
        default=3.0,
        help="Scenario duration hint in seconds (used by built-in scenarios).",
    )
    parser.add_argument(
        "--scenario",
        help=f"Scenario to run while nodes are alive. Available: {scenario_help}. Defaults to profile option or idle.",
    )
    parser.add_argument("--keep-artifacts", action="store_true", help="Do not clean previous run directory before start.")
    parser.add_argument("--dry-run", action="store_true", help="Print resolved config and exit without spawning.")
    return parser


def _resolve_profile_path(profile_arg: str) -> Path:
    """Resolve profile path arguments relative to the tests directory."""

    profile_path = Path(profile_arg)
    if profile_path.is_absolute():
        return profile_path
    return (Path(__file__).resolve().parent / profile_path).resolve()


def _print_profile_summary(profile) -> None:
    """Print the resolved profile and node settings for dry-run inspection."""

    print(f"Profile: {profile.name}")
    print(f"Run ID: {profile.run_id}")
    print(f"Artifacts root: {profile.artifacts_root}")
    print("Nodes:")
    for node in profile.nodes:
        status = "enabled" if node.enabled else "disabled"
        optional = "optional" if node.optional else "required"
        cmd = " ".join([*node.command, *node.args])
        print(f"  - {node.name} [{status}, {optional}, kind={node.kind}]")
        print(f"    cmd: {cmd}")
        if node.check_port is not None:
            print(f"    health: tcp://{node.check_host}:{node.check_port}")


def main() -> int:
    """Run the prototype scenario lifecycle and return a process exit code."""

    parser = _build_parser()
    args = parser.parse_args()

    overrides = {}
    if args.run_id:
        overrides["profile.run_id"] = args.run_id
    if args.artifacts_root:
        overrides["profile.artifacts_root"] = args.artifacts_root

    profile = load_profile(
        _resolve_profile_path(args.profile),
        repo_root=args.repo_root,
        overrides=overrides or None,
    )

    scenario_name = args.scenario or str(profile.options.get("scenario", "idle"))
    if scenario_name not in set(available_scenarios()):
        known = ", ".join(available_scenarios())
        parser.error(f"Unknown scenario '{scenario_name}'. Available: {known}")

    apply_node_selection(
        profile,
        only_nodes=args.only_node,
        enable_nodes=args.enable_node,
        disable_nodes=args.disable_node,
    )

    if args.dry_run:
        _print_profile_summary(profile)
        return 0

    with ProcessManager(profile, clean_artifacts=not args.keep_artifacts) as manager:
        started = manager.start_enabled_nodes()
        if not started:
            print("No nodes are enabled. Use --enable-node or adjust profile config.")
            return 2

        print(f"Started nodes: {', '.join(started)}")
        print(f"Run artifacts: {manager.layout.run_dir}")
        print(f"Scenario: {scenario_name}")

        manager.snapshot_resources(note="after-start")
        scenario_result = run_named_scenario(scenario_name, manager, duration_sec=args.duration_sec)
        write_json(manager.layout.run_dir / "scenario_result.json", scenario_result)
        manager.snapshot_resources(note="before-stop")
        manager.stop_all()

        leaked = manager.leaked_processes()
        if leaked:
            print(f"Leaked processes detected: {', '.join(leaked)}")
            return 3

    print("Prototype run completed successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
