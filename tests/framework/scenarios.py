"""Scenario registry and execution logic for prototype functional runs."""

from __future__ import annotations

from typing import Any, Callable
import http.client
import time

from .process_manager import ProcessManager
from .waiters import wait_for_tcp_port


ScenarioHandler = Callable[[ProcessManager, float], dict[str, Any]]


def _probe_http_health(host: str, port: int, timeout_sec: float) -> tuple[bool, int | None, str | None]:
    """Perform a minimal HTTP probe used as runtime interaction evidence."""

    conn = http.client.HTTPConnection(host, port, timeout=timeout_sec)
    try:
        conn.request("GET", "/")
        response = conn.getresponse()
        _ = response.read(32)
        return True, int(response.status), None
    except Exception as exc:  # pragma: no cover - network errors are runtime dependent
        return False, None, str(exc)
    finally:
        conn.close()


def _scenario_idle(manager: ProcessManager, duration_sec: float) -> dict[str, Any]:
    """Baseline scenario that keeps started nodes alive for a short duration."""

    if duration_sec > 0:
        time.sleep(duration_sec)

    return {
        "scenario": "idle",
        "slept_sec": max(duration_sec, 0.0),
        "started_nodes": sorted(manager.processes.keys()),
    }


def _scenario_startup_health(manager: ProcessManager, duration_sec: float) -> dict[str, Any]:
    """Scenario that verifies node process state, TCP readiness, and mock HTTP probe."""

    details: dict[str, dict[str, Any]] = {}

    for node in manager.profile.enabled_nodes():
        proc = manager.processes.get(node.name)
        running = proc is not None and proc.process.poll() is None

        entry: dict[str, Any] = {
            "running": running,
            "kind": node.kind,
        }

        if node.check_port is not None:
            try:
                wait_for_tcp_port(
                    node.check_host,
                    node.check_port,
                    timeout_sec=min(node.startup_timeout_sec or manager.profile.startup_timeout_sec, 3.0),
                    poll_interval_sec=manager.profile.poll_interval_sec,
                )
                entry["tcp_ok"] = True
            except TimeoutError:
                entry["tcp_ok"] = False

        # For mock http nodes, perform one request probe so artifacts include
        # runtime interaction evidence and process logs are non-empty.
        if entry.get("tcp_ok") and node.check_port is not None and node.kind == "mock":
            http_ok, status_code, probe_error = _probe_http_health(
                node.check_host,
                node.check_port,
                timeout_sec=min(node.startup_timeout_sec or manager.profile.startup_timeout_sec, 3.0),
            )
            entry["http_probe_ok"] = http_ok
            if status_code is not None:
                entry["http_status"] = status_code
            if probe_error is not None:
                entry["http_probe_error"] = probe_error

        details[node.name] = entry

    if duration_sec > 0:
        time.sleep(duration_sec)

    failed_nodes = [
        name
        for name, entry in details.items()
        if (not entry.get("running", False))
        or ("tcp_ok" in entry and not entry.get("tcp_ok", False))
        or ("http_probe_ok" in entry and not entry.get("http_probe_ok", False))
    ]
    if failed_nodes:
        failed = ", ".join(sorted(failed_nodes))
        raise RuntimeError(f"startup-health scenario failed for nodes: {failed}")

    return {
        "scenario": "startup-health",
        "checked_nodes": details,
        "slept_sec": max(duration_sec, 0.0),
    }


SCENARIOS: dict[str, ScenarioHandler] = {
    "idle": _scenario_idle,
    "startup-health": _scenario_startup_health,
}


def available_scenarios() -> list[str]:
    """Return sorted scenario names that can be executed by the runner."""

    return sorted(SCENARIOS.keys())


def run_named_scenario(name: str, manager: ProcessManager, duration_sec: float) -> dict[str, Any]:
    """Execute a registered scenario by name and return its structured result."""

    handler = SCENARIOS.get(name)
    if handler is None:
        known = ", ".join(available_scenarios())
        raise ValueError(f"Unknown scenario '{name}'. Known scenarios: {known}")
    return handler(manager, duration_sec)
