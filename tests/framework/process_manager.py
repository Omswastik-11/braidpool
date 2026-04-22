"""Process lifecycle manager for prototype functional test runs.

This module owns subprocess startup, readiness checks, shutdown behavior,
resource snapshots, and metadata output for deterministic debugging artifacts.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
from typing import Any, TextIO

from .artifacts import RunLayout, node_datadir, prepare_run_layout, write_json
from .config import NetworkConfig, NodeProcessConfig
from .waiters import wait_for_condition, wait_for_tcp_port

try:
    import psutil  # type: ignore
except ImportError:  # pragma: no cover - fallback path for environments without psutil
    psutil = None


@dataclass
class ManagedProcess:
    """Runtime state for one started node process and its log streams."""

    config: NodeProcessConfig
    command: list[str]
    datadir: Path
    stdout_log: Path
    stderr_log: Path
    process: subprocess.Popen[str]
    stdout_stream: TextIO
    stderr_stream: TextIO


class NodeManager:
    """Manage configured node subprocesses and run-level artifact generation."""

    def __init__(self, profile: NetworkConfig, *, clean_artifacts: bool = True) -> None:
        """Initialize manager state and prepare run directories."""

        self.profile = profile
        self.layout: RunLayout = prepare_run_layout(profile, clean_existing=clean_artifacts)
        self.processes: dict[str, ManagedProcess] = {}
        self.start_failures: dict[str, str] = {}
        self.resource_snapshots: list[dict[str, Any]] = []
        self.stop_events: list[dict[str, Any]] = []

    def __enter__(self) -> NodeManager:
        """Support context manager usage for deterministic setup/teardown."""

        return self

    def __exit__(self, exc_type, exc, _tb) -> None:
        """Ensure processes are stopped and final metadata is persisted on exit."""

        status = "failed" if exc else "completed"
        self.stop_all()
        self.snapshot_resources(note="post-stop")
        self.write_metadata(status=status)

    def _resolve_workdir(self, workdir: str | None) -> Path:
        """Resolve optional node workdir relative to repository root."""

        if workdir is None:
            return self.profile.repo_root
        raw = Path(workdir)
        if raw.is_absolute():
            return raw
        return (self.profile.repo_root / raw).resolve()

    def _build_env(self, config: NodeProcessConfig, datadir: Path) -> dict[str, str]:
        """Build effective environment for a node process with framework defaults."""

        env = dict(os.environ)
        env.update(config.env)
        env.setdefault("BRAIDPOOL_TEST_NODE", config.name)
        env.setdefault("BRAIDPOOL_TEST_DATADIR", str(datadir))
        return env

    def _wait_for_node_startup(self, managed: ManagedProcess) -> None:
        """Wait for node startup either via TCP probe or process-alive condition."""

        config = managed.config
        timeout_sec = config.startup_timeout_sec or self.profile.startup_timeout_sec

        if config.check_port is not None:
            wait_for_tcp_port(
                config.check_host,
                config.check_port,
                timeout_sec=timeout_sec,
                poll_interval_sec=self.profile.poll_interval_sec,
            )
            return

        wait_for_condition(
            lambda: managed.process.poll() is None,
            timeout_sec=min(timeout_sec, 1.0),
            poll_interval_sec=self.profile.poll_interval_sec,
            description=f"node {config.name} to remain alive",
        )

    def _close_streams(self, managed: ManagedProcess) -> None:
        """Close stdout/stderr file streams for a managed process."""

        if not managed.stdout_stream.closed:
            managed.stdout_stream.close()
        if not managed.stderr_stream.closed:
            managed.stderr_stream.close()

    def start_node(self, config: NodeProcessConfig) -> ManagedProcess:
        """Start one node process, wait for startup readiness, and register it."""

        if config.name in self.processes:
            raise ValueError(f"Node '{config.name}' already started")

        datadir = node_datadir(self.layout, config.name)
        stdout_log = self.layout.logs_dir / f"{config.name}.stdout.log"
        stderr_log = self.layout.logs_dir / f"{config.name}.stderr.log"

        stdout_stream = stdout_log.open("w", encoding="utf-8")
        stderr_stream = stderr_log.open("w", encoding="utf-8")

        command = [*config.command, *config.args]
        command = [part.replace("{datadir}", str(datadir)) for part in command]
        process = subprocess.Popen(
            command,
            cwd=str(self._resolve_workdir(config.workdir)),
            env=self._build_env(config, datadir),
            stdout=stdout_stream,
            stderr=stderr_stream,
            text=True,
        )

        managed = ManagedProcess(
            config=config,
            command=command,
            datadir=datadir,
            stdout_log=stdout_log,
            stderr_log=stderr_log,
            process=process,
            stdout_stream=stdout_stream,
            stderr_stream=stderr_stream,
        )

        try:
            self._wait_for_node_startup(managed)
        except Exception:
            if managed.process.poll() is None:
                managed.process.terminate()
                try:
                    managed.process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    managed.process.kill()
                    managed.process.wait(timeout=1)
            self._close_streams(managed)
            raise

        self.processes[config.name] = managed
        return managed

    def start_enabled_nodes(self) -> list[str]:
        """Start all enabled nodes from the profile and record startup failures."""

        started: list[str] = []
        self.start_failures.clear()

        for node in self.profile.enabled_nodes():
            try:
                self.start_node(node)
                started.append(node.name)
            except Exception as exc:
                self.start_failures[node.name] = str(exc)
                if not node.optional:
                    raise

        self.write_metadata(status="running")
        return started

    def _terminate_process_tree(self, process: subprocess.Popen[str]) -> None:
        """Terminate a process (and children when available) within timeout bounds."""

        if process.poll() is not None:
            return

        timeout_sec = self.profile.shutdown_timeout_sec

        if psutil is not None:
            try:
                parent = psutil.Process(process.pid)
                children = parent.children(recursive=True)
                for child in children:
                    child.terminate()
            except psutil.Error:
                children = []
            process.terminate()

            try:
                process.wait(timeout=timeout_sec)
            except subprocess.TimeoutExpired:
                for child in children:
                    try:
                        child.kill()
                    except psutil.Error:
                        pass
                process.kill()
                process.wait(timeout=timeout_sec)
            return

        process.terminate()
        try:
            process.wait(timeout=timeout_sec)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=timeout_sec)

    def stop_node(self, name: str) -> None:
        """Stop one managed node and release associated file handles."""

        managed = self.processes.get(name)
        if managed is None:
            return

        self._terminate_process_tree(managed.process)
        self.stop_events.append(
            {
                "node": name,
                "pid": managed.process.pid,
                "returncode": managed.process.returncode,
                "stopped_utc": datetime.now(timezone.utc).isoformat(),
            }
        )
        self._close_streams(managed)
        self.processes.pop(name, None)

    def stop_all(self) -> None:
        """Stop all managed nodes in reverse start order."""

        for name in list(self.processes.keys())[::-1]:
            self.stop_node(name)

    def leaked_processes(self) -> list[str]:
        """Return names of processes that are still running after shutdown attempts."""

        leaked: list[str] = []
        for name, managed in self.processes.items():
            if managed.process.poll() is None:
                leaked.append(name)
        return leaked

    def snapshot_resources(self, *, note: str = "") -> dict[str, Any]:
        """Capture a point-in-time resource snapshot for all managed processes."""

        snapshot: dict[str, Any] = {
            "note": note,
            "time_utc": datetime.now(timezone.utc).isoformat(),
            "nodes": {},
        }

        for name, managed in self.processes.items():
            process = managed.process
            entry: dict[str, Any] = {
                "pid": process.pid,
                "running": process.poll() is None,
                "command": managed.command,
                "datadir": str(managed.datadir),
                "stdout_log": str(managed.stdout_log),
                "stderr_log": str(managed.stderr_log),
            }

            if psutil is not None and process.poll() is None:
                try:
                    proc = psutil.Process(process.pid)
                    entry["rss_mb"] = round(proc.memory_info().rss / 1024 / 1024, 3)
                    entry["num_threads"] = proc.num_threads()
                    entry["num_children"] = len(proc.children(recursive=True))
                except psutil.Error:
                    entry["resource_error"] = "psutil_failed"

            snapshot["nodes"][name] = entry

        self.resource_snapshots.append(snapshot)
        write_json(self.layout.resources_file, self.resource_snapshots)
        return snapshot

    def write_metadata(self, *, status: str) -> None:
        """Write run metadata for current profile, node selection, and status."""

        payload = {
            "status": status,
            "profile": {
                "name": self.profile.name,
                "run_id": self.profile.run_id,
                "repo_root": str(self.profile.repo_root),
                "artifacts_root": str(self.profile.artifacts_root),
                "startup_timeout_sec": self.profile.startup_timeout_sec,
                "shutdown_timeout_sec": self.profile.shutdown_timeout_sec,
                "poll_interval_sec": self.profile.poll_interval_sec,
                "options": self.profile.options,
            },
            "enabled_nodes": [node.name for node in self.profile.enabled_nodes()],
            "start_failures": self.start_failures,
            "stop_events": self.stop_events,
            "logs_dir": str(self.layout.logs_dir),
            "nodes_dir": str(self.layout.nodes_dir),
        }
        write_json(self.layout.metadata_file, payload)


# Backward-compatible alias while call sites migrate to NodeManager naming.
ProcessManager = NodeManager
