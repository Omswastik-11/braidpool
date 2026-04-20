"""Functional tests covering profile parsing and process manager behavior."""

from __future__ import annotations

from pathlib import Path
import socket
import sys
import tempfile

from framework.config import apply_node_selection, load_profile
from framework.process_manager import ProcessManager


def _q(value: str) -> str:
    """Return TOML-safe quoted text used by inline profile builders."""

    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _arr(values: list[str]) -> str:
    """Render a TOML inline string array from Python values."""

    return "[" + ", ".join(_q(v) for v in values) + "]"


def _write_profile(tmp_path: Path, profile_name: str, run_id: str, nodes: list[dict[str, object]]) -> Path:
    """Create a temporary profile TOML file tailored for one test scenario."""

    artifacts_root = (tmp_path / "artifacts").as_posix()
    lines = [
        "[profile]",
        f"name = {_q(profile_name)}",
        f"artifacts_root = {_q(artifacts_root)}",
        f"run_id = {_q(run_id)}",
        "startup_timeout_sec = 8",
        "shutdown_timeout_sec = 5",
        "poll_interval_sec = 0.1",
        "",
        "[options]",
        "allow_optional_nodes = true",
        "",
    ]

    for node in nodes:
        lines.extend(
            [
                "[[nodes]]",
                f"name = {_q(str(node['name']))}",
                f"kind = {_q(str(node.get('kind', 'generic')))}",
                f"enabled = {str(bool(node.get('enabled', True))).lower()}",
                f"optional = {str(bool(node.get('optional', False))).lower()}",
                f"command = {_arr([str(v) for v in node['command']])}",
                f"args = {_arr([str(v) for v in node.get('args', [])])}",
            ]
        )
        if node.get("workdir") is not None:
            lines.append(f"workdir = {_q(str(node['workdir']))}")
        if node.get("check_port") is not None:
            lines.append(f"check_port = {int(node['check_port'])}")
        if node.get("check_host") is not None:
            lines.append(f"check_host = {_q(str(node['check_host']))}")
        lines.append("")

    profile_path = tmp_path / "profile.toml"
    profile_path.write_text("\n".join(lines), encoding="utf-8")
    return profile_path


def _free_port() -> int:
    """Allocate and return an available localhost TCP port for a test."""

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_profile_load_and_opt_in_out_selection(tmp_path: Path) -> None:
    """Validate node enablement controls when loading and selecting profile nodes."""

    profile_path = _write_profile(
        tmp_path,
        profile_name="selection-test",
        run_id="deterministic",
        nodes=[
            {
                "name": "node-a",
                "enabled": False,
                "command": [sys.executable, "-c", "import time; time.sleep(60)"],
            },
            {
                "name": "node-b",
                "enabled": True,
                "command": [sys.executable, "-c", "import time; time.sleep(60)"],
            },
        ],
    )
    profile = load_profile(profile_path, repo_root=tmp_path)

    apply_node_selection(profile, only_nodes=["node-a"])
    assert [node.name for node in profile.enabled_nodes()] == ["node-a"]

    apply_node_selection(profile, enable_nodes=["node-b"], disable_nodes=["node-a"])
    assert [node.name for node in profile.enabled_nodes()] == ["node-b"]


def test_process_manager_spawns_and_cleans_single_process(tmp_path: Path) -> None:
    """Verify one managed process starts, snapshots resources, and shuts down cleanly."""

    profile_path = _write_profile(
        tmp_path,
        profile_name="single-proc",
        run_id="run-fixed",
        nodes=[
            {
                "name": "sleeper",
                "enabled": True,
                "command": [sys.executable, "-c", "import time; time.sleep(60)"],
            }
        ],
    )
    profile = load_profile(profile_path, repo_root=tmp_path)

    with ProcessManager(profile) as manager:
        started = manager.start_enabled_nodes()
        assert started == ["sleeper"]

        snapshot = manager.snapshot_resources(note="during-test")
        assert snapshot["nodes"]["sleeper"]["running"] is True

        manager.stop_all()
        assert manager.leaked_processes() == []

    assert (profile.artifacts_root / "single-proc" / "run-fixed").exists()


def test_process_manager_waits_for_port_and_uses_deterministic_datadir(tmp_path: Path) -> None:
    """Ensure TCP readiness checks and deterministic artifact datadir layout work."""

    port = _free_port()
    profile_path = _write_profile(
        tmp_path,
        profile_name="port-health",
        run_id="stable-path",
        nodes=[
            {
                "name": "http-node",
                "enabled": True,
                "command": [sys.executable, "-m", "http.server"],
                "args": [str(port), "--bind", "127.0.0.1"],
                "check_port": port,
                "check_host": "127.0.0.1",
            }
        ],
    )
    profile = load_profile(profile_path, repo_root=tmp_path)

    with ProcessManager(profile) as manager:
        manager.start_enabled_nodes()

        expected_run_dir = profile.artifacts_root / "port-health" / "stable-path"
        assert manager.layout.run_dir == expected_run_dir
        assert (manager.layout.nodes_dir / "http-node").exists()

        manager.stop_all()


def test_optional_node_failure_does_not_abort_startup(tmp_path: Path) -> None:
    """Confirm optional node startup failures are recorded without aborting run startup."""

    missing_binary = str((Path(tempfile.gettempdir()) / "definitely_missing_bin").resolve())
    profile_path = _write_profile(
        tmp_path,
        profile_name="optional-failure",
        run_id="run-fixed",
        nodes=[
            {
                "name": "optional-bad-node",
                "enabled": True,
                "optional": True,
                "command": [missing_binary],
            },
            {
                "name": "required-good-node",
                "enabled": True,
                "command": [sys.executable, "-c", "import time; time.sleep(60)"],
            },
        ],
    )
    profile = load_profile(profile_path, repo_root=tmp_path)

    with ProcessManager(profile) as manager:
        started = manager.start_enabled_nodes()
        assert "required-good-node" in started
        assert "optional-bad-node" not in started
        assert "optional-bad-node" in manager.start_failures

        manager.stop_all()
