# Prototype TestFramework Architecture for SoB Proposal

This is the architecture note for the prototype testframework built for the SoB proposal.

The goal is simple: check that the proposed framework design works in real runs.

This document explains what is currently implemented in this branch and how the 3-node run works.

## Scope

This prototype currently focuses on infrastructure behavior and reproducible execution:

1. Spawn and manage local subprocesses for test nodes.
2. Apply profile-driven node configuration and node selection controls.
3. Enforce deterministic startup/teardown and cleanup behavior.
4. Persist deterministic artifacts for debugging and review.
5. Support scenario-driven checks through scenario files.

## Layered architecture

```mermaid
flowchart LR
    subgraph L1[Execution Layer]
        ENTRY[scripts/sob/run_braidpool_prototype_checks.sh]
        RUNNER[tests/test_runner.py]
    end

    subgraph L2[Infra Layer]
        CFG[framework/config.py<br/>NetworkConfig class]
        PM[framework/process_manager.py<br/>NodeManager class]
        WT[framework/waiters.py]
        ART[framework/artifacts.py]
    end

    subgraph L3[Scenario Layer]
        SCN[framework/scenarios.py<br/>scenario-file execution]
        RES[scenario_result.json]
    end

    subgraph L4[Runtime Layer]
        N1[Node subprocess A]
        N2[Node subprocess B]
        N3[Node subprocess C]
    end

    ENTRY --> RUNNER
    RUNNER --> CFG
    RUNNER --> PM
    RUNNER --> SCN
    PM --> WT
    PM --> ART
    PM --> N1
    PM --> N2
    PM --> N3
    SCN --> WT
    SCN --> RES
    ART --> RES
```

## Execution flow

```mermaid
sequenceDiagram
    participant U as User/CI
    participant E as Prototype script
    participant R as test_runner.py
    participant C as config.py
    participant P as process_manager.py
    participant N as Node processes
    participant A as Artifact files

    U->>E: run prototype-checks
    E->>E: run cargo and pytest suites
    E->>R: run scenario command
    R->>C: load profile + apply node selection
    R->>P: start enabled nodes
    P->>N: spawn subprocesses
    P->>P: startup checks
    R->>A: write run metadata
    R->>R: execute scenario
    R->>A: write scenario result
    R->>P: stop all nodes
    P->>A: write resource snapshots and final logs
```

## Runtime entrypoints

1. `docker compose run --rm prototype-checks`
   - Main one-command execution path for reviewers.
2. `docker compose run --rm sob-dev`
   - Interactive container for manual debug runs.
3. `bash scripts/sob/run_braidpool_prototype_checks.sh`
   - Single script entrypoint used by `prototype-checks`.

## Artifact structure

Script-level artifacts are written to:

`tests/artifacts/prototype-checks/<run_id>/`

Key outputs:

1. `SUMMARY.txt`
2. `logs/cargo-test-workspace.log`
3. `logs/pytest-braidpool.log`
4. `logs/prototype-run.log`

Runner-level artifacts are nested under:

`tests/artifacts/prototype-checks/<run_id>/prototype-runs/functional-local/<run_id>/`

Key outputs:

1. `run_metadata.json`
2. `resource_snapshots.json`
3. `scenario_result.json`
4. `logs/*.stdout.log`
5. `logs/*.stderr.log`
6. `nodes/`

## Mapping to requirements

1. Spawn single or multiple nodes:
   - Implemented by per-node command definitions in profile files and process manager lifecycle control.
2. Opt-in and opt-out network/runtime behavior:
   - Implemented by profile defaults plus CLI node selection (`only`, `enable`, `disable`).
3. Resource handling and cleanup:
   - Implemented by deterministic stop order, terminate/kill fallback, and resource snapshot capture.
4. Deterministic data directories:
   - Implemented by profile/run-id based artifact paths.

## Current implementation status

Completed in this prototype:

1. Core runner and framework modules.
2. Profile-driven node selection and runtime controls.
3. Scenario-file execution for `tests/functional/scenarios/three_node_regtest.py`.
4. Deterministic artifact generation with metadata and resource snapshots.
5. End-to-end harness tests in pytest.

Planned next extensions:

1. Add dedicated probes/assertions for RPC, ZMQ, and P2P verification.
2. Add scenario suites for template refresh and peer communication behavior.
3. Add CI-friendly report outputs (JUnit/summary).

## Scenario Execution Modes

### Built-in Scenarios (framework/scenarios.py)

Scenarios bundled with the framework:
- `idle`: Spawns nodes and verifies TCP readiness (default)
- `startup-health`: Comprehensive startup diagnostics

Usage:
```bash
python tests/test_runner.py --profile config/functional.local.toml --scenario idle
```

### Scenario Files (custom Python scripts)

External scenario modules for protocol-specific testing:

**Location**: `tests/functional/scenarios/*.py`

**Format**: Each file exports a `run_scenario(manager, duration_sec)` function that:
1. Receives a started `NodeManager` instance
2. Performs test actions (RPC calls, P2P interactions, assertions)
3. Returns a `scenario_result` dict with validation evidence

**Example**: `three_node_regtest.py`
```python
def run_scenario(manager, duration_sec):
    """Validates 3-node Bitcoin + Braidpool startup and P2P readiness."""
    # Verify all required nodes started
    # Check TCP connectivity for each node
    # Record per-node evidence (PIDs, commands, log paths)
    # Return validated_nodes dict
```

Usage:
```bash
python tests/test_runner.py \
  --profile config/functional.local.toml \
  --enable-node bitcoin-cpunet \
  --enable-node braidpool-a \
  --enable-node braidpool-b \
  --scenario-file functional/scenarios/three_node_regtest.py \
  --scenario-func run_scenario
```

The `scenario_result.json` output includes per-node metadata:
```json
{
  "bitcoin-cpunet": {
    "running": true,
    "tcp_ready": true,
    "pid": 431,
    "command": [...],
    "stdout_log": "...",
    "check_host": "127.0.0.1",
    "check_port": 18443
  }
}
```

## Core Framework Classes

### NetworkConfig (formerly ProfileConfig)

Located in `tests/framework/config.py`, this class represents a named test profile:

- **Purpose**: Load and parse TOML profiles defining node topology and configurations
- **Key methods**:
  - `load_profile(profile_path)`: Load from file with node-specific configuration
  - `apply_node_selection(only/enable/disable)`: Filter nodes based on CLI controls
  - `validate()`: Ensure profile is well-formed
- **Key fields**: `nodes` dict mapping node names to `NodeProcessConfig` dataclass
- **Backward compatibility**: `ProfileConfig` alias still works for existing code

### NodeManager (formerly ProcessManager)

Located in `tests/framework/process_manager.py`, this class manages subprocess lifecycle:

- **Purpose**: Spawn, monitor readiness, and teardown test nodes
- **Key methods**:
  - `start_enabled_nodes()`: Spawn all enabled nodes and perform readiness checks
  - `start_node(name)`: Spawn a single node with TCP readiness validation
  - `stop_all()`: Terminate and clean up all nodes
- **Key features**:
  - `{datadir}` placeholder expansion in command arguments
  - Deterministic startup timeout per node (default 120s, braidpool nodes 300s)
  - Resource snapshots captured on stop
- **Backward compatibility**: `ProcessManager` alias still works for existing code

## Profile Naming Convention

The implementation has migrated from prototype-style naming to functional-style:

- `tests/config/functional.local.toml` (was: prototype.local.toml)
  - 3-node Bitcoin + Braidpool topology on localhost
  - Nodes: bitcoin-cpunet, braidpool-a, braidpool-b
  - All nodes default to disabled (enabled via CLI)
  
- `tests/config/functional.mock.toml` (was: prototype.mock.toml)
  - Mock HTTP server topology for testing without real services
  - Supports fast iteration on test scenarios
