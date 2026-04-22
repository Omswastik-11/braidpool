"""Profile and node configuration helpers for the prototype test harness.

This module loads TOML profile files, applies optional CLI overrides,
validates node configuration, and exposes node selection controls.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import tomllib


@dataclass
class NodeProcessConfig:
    """Runtime process configuration for a single managed node."""

    name: str
    command: list[str]
    args: list[str] = field(default_factory=list)
    kind: str = "generic"
    enabled: bool = True
    optional: bool = False
    workdir: str | None = None
    env: dict[str, str] = field(default_factory=dict)
    check_port: int | None = None
    check_host: str = "127.0.0.1"
    startup_timeout_sec: float | None = None


@dataclass
class NetworkConfig:
    """Resolved network configuration used by node lifecycle orchestration."""

    name: str
    repo_root: Path
    artifacts_root: Path
    run_id: str
    startup_timeout_sec: float
    shutdown_timeout_sec: float
    poll_interval_sec: float
    source_path: Path | None = None
    options: dict[str, Any] = field(default_factory=dict)
    nodes: list[NodeProcessConfig] = field(default_factory=list)

    def enabled_nodes(self) -> list[NodeProcessConfig]:
        """Return only nodes that are currently enabled after selection rules."""

        return [node for node in self.nodes if node.enabled]

    def select_nodes(
        self,
        *,
        only: list[str] | None = None,
        enable: list[str] | None = None,
        disable: list[str] | None = None,
    ) -> NetworkConfig:
        """Apply node selection controls and return self for fluent chaining."""

        apply_node_selection(
            self,
            only_nodes=only,
            enable_nodes=enable,
            disable_nodes=disable,
        )
        return self

    def validate(self) -> None:
        """Validate core configuration invariants expected by lifecycle manager."""

        if not self.nodes:
            raise ValueError("NetworkConfig must define at least one node")

        names = [node.name for node in self.nodes]
        if len(set(names)) != len(names):
            raise ValueError("NetworkConfig node names must be unique")

        for node in self.nodes:
            if not node.command:
                raise ValueError(f"Node '{node.name}' must define a non-empty command")

    @classmethod
    def load_profile(
        cls,
        path: str | Path,
        *,
        repo_root: str | Path | None = None,
        overrides: dict[str, Any] | None = None,
    ) -> NetworkConfig:
        """Load a profile from TOML and return a NetworkConfig."""

        cfg = load_profile(path, repo_root=repo_root, overrides=overrides)
        cfg.validate()
        return cfg


def _resolve_path(path_value: str, base_dir: Path) -> Path:
    """Resolve a profile path value relative to the provided base directory."""

    raw = Path(path_value)
    if raw.is_absolute():
        return raw
    return (base_dir / raw).resolve()


def _set_nested_value(data: dict[str, Any], key_path: str, value: Any) -> None:
    """Set a dotted key path into a nested dictionary, creating tables as needed."""

    current: dict[str, Any] = data
    parts = key_path.split(".")
    for key in parts[:-1]:
        if key not in current or not isinstance(current[key], dict):
            current[key] = {}
        current = current[key]
    current[parts[-1]] = value


def _apply_overrides(raw: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Apply dotted-key overrides to raw parsed TOML configuration data."""

    updated = dict(raw)
    for key_path, value in overrides.items():
        _set_nested_value(updated, key_path, value)
    return updated


def _coerce_nodes(raw_nodes: list[dict[str, Any]]) -> list[NodeProcessConfig]:
    """Validate and coerce raw TOML node tables into dataclass instances."""

    nodes: list[NodeProcessConfig] = []
    seen_names: set[str] = set()

    for index, node_raw in enumerate(raw_nodes):
        name = str(node_raw.get("name", f"node-{index}"))
        if name in seen_names:
            raise ValueError(f"Duplicate node name in profile: {name}")
        seen_names.add(name)

        command = [str(part) for part in node_raw.get("command", [])]
        if not command:
            raise ValueError(f"Node '{name}' must define a non-empty 'command' array")

        args = [str(part) for part in node_raw.get("args", [])]
        env = {str(k): str(v) for k, v in node_raw.get("env", {}).items()}

        raw_timeout = node_raw.get("startup_timeout_sec")
        startup_timeout_sec = float(raw_timeout) if raw_timeout is not None else None

        node = NodeProcessConfig(
            name=name,
            command=command,
            args=args,
            kind=str(node_raw.get("kind", "generic")),
            enabled=bool(node_raw.get("enabled", True)),
            optional=bool(node_raw.get("optional", False)),
            workdir=str(node_raw["workdir"]) if node_raw.get("workdir") is not None else None,
            env=env,
            check_port=int(node_raw["check_port"]) if node_raw.get("check_port") is not None else None,
            check_host=str(node_raw.get("check_host", "127.0.0.1")),
            startup_timeout_sec=startup_timeout_sec,
        )
        nodes.append(node)

    return nodes


def load_profile(
    profile_path: str | Path,
    *,
    repo_root: str | Path | None = None,
    overrides: dict[str, Any] | None = None,
) -> NetworkConfig:
    """Load and validate a profile TOML file into a resolved NetworkConfig.

    Optional overrides can update nested profile fields before final coercion.
    """

    path = Path(profile_path).resolve()
    raw = tomllib.loads(path.read_text(encoding="utf-8"))

    if overrides:
        raw = _apply_overrides(raw, overrides)

    repo_root_path = Path(repo_root).resolve() if repo_root else path.parents[2]
    profile_raw = raw.get("profile", {})
    options_raw = raw.get("options", {})
    nodes_raw = raw.get("nodes", [])

    if not isinstance(options_raw, dict):
        raise ValueError("[options] must be a TOML table")
    if not isinstance(nodes_raw, list):
        raise ValueError("[[nodes]] entries must be a TOML array of tables")

    artifacts_root_raw = str(profile_raw.get("artifacts_root", "tests/artifacts"))

    profile = NetworkConfig(
        name=str(profile_raw.get("name", path.stem)),
        repo_root=repo_root_path,
        artifacts_root=_resolve_path(artifacts_root_raw, repo_root_path),
        run_id=str(profile_raw.get("run_id", "prototype-run")),
        startup_timeout_sec=float(profile_raw.get("startup_timeout_sec", 20.0)),
        shutdown_timeout_sec=float(profile_raw.get("shutdown_timeout_sec", 10.0)),
        poll_interval_sec=float(profile_raw.get("poll_interval_sec", 0.2)),
        source_path=path,
        options=dict(options_raw),
        nodes=_coerce_nodes(nodes_raw),
    )

    profile.validate()

    return profile


def apply_node_selection(
    profile: NetworkConfig,
    *,
    only_nodes: list[str] | None = None,
    enable_nodes: list[str] | None = None,
    disable_nodes: list[str] | None = None,
) -> None:
    """Apply only/enable/disable selection lists onto profile node states in-place."""

    only = set(only_nodes or [])
    enable = set(enable_nodes or [])
    disable = set(disable_nodes or [])

    known = {node.name for node in profile.nodes}
    unknown = (only | enable | disable) - known
    if unknown:
        unknown_sorted = ", ".join(sorted(unknown))
        raise ValueError(f"Unknown node names in selection: {unknown_sorted}")

    if only:
        for node in profile.nodes:
            node.enabled = node.name in only

    if enable:
        for node in profile.nodes:
            if node.name in enable:
                node.enabled = True

    if disable:
        for node in profile.nodes:
            if node.name in disable:
                node.enabled = False


# Backward-compatible alias while docs and call sites migrate to NetworkConfig naming.
ProfileConfig = NetworkConfig
