#!/usr/bin/env python3

"""CLI entrypoint for executing prototype functional scenarios and collecting artifacts."""

from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path
import sys
from typing import Any, Callable

from framework.artifacts import write_json
from framework.config import apply_node_selection, load_profile
from framework.process_manager import NodeManager
from framework.scenarios import available_scenarios, run_named_scenario


ScenarioFileHandler = Callable[[NodeManager, float], dict[str, Any]]


def _build_parser() -> argparse.ArgumentParser:
    """Create and return the command-line parser for prototype test runs."""

    scenario_help = ", ".join(available_scenarios())
    parser = argparse.ArgumentParser(
        description="Prototype functional test harness for spawning local Braidpool/Bitcoin subprocesses.",
    )
    parser.add_argument(
        "--profile",
        default="config/functional.local.toml",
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
    parser.add_argument(
        "--scenario-file",
        help="Path to a Python scenario file relative to tests/ or absolute path. When set, this overrides --scenario.",
    )
    parser.add_argument(
        "--scenario-func",
        default="run_scenario",
        help="Function name exported by --scenario-file (default: run_scenario).",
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


def _resolve_tests_relative_path(path_arg: str) -> Path:
    """Resolve file path arguments relative to the tests directory."""

    raw_path = Path(path_arg)
    if raw_path.is_absolute():
        return raw_path
    return (Path(__file__).resolve().parent / raw_path).resolve()


def _load_scenario_file_handler(scenario_file: Path, function_name: str) -> ScenarioFileHandler:
    """Dynamically load a scenario function from a Python file path."""

    if not scenario_file.exists():
        raise FileNotFoundError(f"Scenario file does not exist: {scenario_file}")

    module_name = f"sob_scenario_{scenario_file.stem}_{abs(hash(str(scenario_file)))}"
    spec = importlib.util.spec_from_file_location(module_name, scenario_file)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load scenario module from: {scenario_file}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    handler = getattr(module, function_name, None)
    if not callable(handler):
        raise AttributeError(
            f"Scenario file '{scenario_file}' must define callable '{function_name}(manager, duration_sec)'"
        )

    return handler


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

    scenario_file: Path | None = None
    scenario_name: str | None = None

    if args.scenario_file:
        scenario_file = _resolve_tests_relative_path(args.scenario_file)
    else:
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

    with NodeManager(profile, clean_artifacts=not args.keep_artifacts) as manager:
        started = manager.start_enabled_nodes()
        if not started:
            if manager.start_failures:
                print("Enabled nodes failed to start:")
                for name, reason in sorted(manager.start_failures.items()):
                    print(f"  - {name}: {reason}")
                print("Inspect per-node stderr logs under the run artifacts logs directory.")
            else:
                print("No nodes are enabled. Use --enable-node or adjust profile config.")
            return 2

        print(f"Started nodes: {', '.join(started)}")
        print(f"Run artifacts: {manager.layout.run_dir}")
        if scenario_file is not None:
            print(f"Scenario file: {scenario_file}")
            print(f"Scenario function: {args.scenario_func}")
        else:
            print(f"Scenario: {scenario_name}")

        manager.snapshot_resources(note="after-start")
        if scenario_file is not None:
            scenario_handler = _load_scenario_file_handler(scenario_file, args.scenario_func)
            scenario_result = scenario_handler(manager, args.duration_sec)
            scenario_result.setdefault("scenario_mode", "file")
            scenario_result.setdefault("scenario_file", str(scenario_file))
            scenario_result.setdefault("scenario_function", args.scenario_func)
        else:
            assert scenario_name is not None
            scenario_result = run_named_scenario(scenario_name, manager, duration_sec=args.duration_sec)
            scenario_result.setdefault("scenario_mode", "builtin")
            scenario_result.setdefault("scenario_name", scenario_name)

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
