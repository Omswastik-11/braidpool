"""Example 3-node regtest scenario for the prototype functional harness.

This scenario expects one bitcoind and two braidpool nodes to be enabled and
started by the shared runner/process manager lifecycle.
"""

from __future__ import annotations

from typing import Any
import time

from framework.waiters import wait_for_tcp_port


EXPECTED_NODES = ("bitcoin-cpunet", "braidpool-a", "braidpool-b")


def run_scenario(manager, duration_sec: float) -> dict[str, Any]:
    """Validate 3-node startup health and return structured scenario evidence."""

    enabled_names = {node.name for node in manager.profile.enabled_nodes()}
    missing = sorted(set(EXPECTED_NODES) - enabled_names)
    if missing:
        raise RuntimeError(
            "three_node_regtest requires enabled nodes: "
            + ", ".join(EXPECTED_NODES)
            + "; missing: "
            + ", ".join(missing)
        )

    details: dict[str, dict[str, Any]] = {}
    for name in EXPECTED_NODES:
        managed = manager.processes.get(name)
        if managed is None:
            raise RuntimeError(f"required node '{name}' was not started")
        if managed.process.poll() is not None:
            raise RuntimeError(f"required node '{name}' exited during startup")

        node_details: dict[str, Any] = {
            "kind": managed.config.kind,
            "pid": managed.process.pid,
            "command": managed.command,
            "datadir": str(managed.datadir),
            "stdout_log": str(managed.stdout_log),
            "stderr_log": str(managed.stderr_log),
            "running": True,
        }

        if managed.config.check_port is not None:
            wait_for_tcp_port(
                managed.config.check_host,
                managed.config.check_port,
                timeout_sec=min(managed.config.startup_timeout_sec or manager.profile.startup_timeout_sec, 5.0),
                poll_interval_sec=manager.profile.poll_interval_sec,
            )
            node_details["tcp_ready"] = True
            node_details["check_host"] = managed.config.check_host
            node_details["check_port"] = managed.config.check_port

        details[name] = node_details

    if duration_sec > 0:
        time.sleep(duration_sec)

    return {
        "scenario": "three-node-regtest",
        "validated_nodes": details,
        "duration_sec": max(duration_sec, 0.0),
        "proof_note": "nodes started, readiness checks passed, and per-node log paths recorded",
    }
