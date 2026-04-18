# Prototype Architecture

This document describes the current prototype architecture for Braidpool functional testing.

It is aligned with the final proposal design (Execution, Infra, Scenario, Runtime layers) and maps to the code currently present in this branch.

## Scope

This prototype currently focuses on infrastructure reliability and reproducible execution:

1. Spawn and manage local subprocesses for test nodes.
2. Apply profile-driven node configuration and node selection controls.
3. Enforce deterministic startup/teardown and cleanup behavior.
4. Persist deterministic artifacts for debugging and review.
5. Support scenario-driven checks through a plugin-style scenario layer.

## Layered architecture

```mermaid
flowchart LR
    subgraph L1[Execution Layer]
        ENTRY[scripts/sob/run_braidpool_prototype_checks.sh]
        RUNNER[tests/test_runner.py]
    end

    subgraph L2[Infra Layer]
        CFG[framework/config.py]
        PM[framework/process_manager.py]
        WT[framework/waiters.py]
        ART[framework/artifacts.py]
    end

    subgraph L3[Scenario Layer]
        SCN[framework/scenarios.py]
        RES[scenario_result.json]
    end

    subgraph L4[Runtime Layer]
        N1[Node subprocess A]
        N2[Node subprocess B]
    end

    ENTRY --> RUNNER
    RUNNER --> CFG
    RUNNER --> PM
    RUNNER --> SCN
    PM --> WT
    PM --> ART
    PM --> N1
    PM --> N2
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
4. `logs/prototype-mock-run.log`

Runner-level artifacts are nested under:

`tests/artifacts/prototype-checks/<run_id>/prototype-runs/prototype-mock/<run_id>/`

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
3. Scenario execution for `idle` and `startup-health`.
4. Deterministic artifact generation with metadata and resource snapshots.
5. End-to-end harness tests in pytest.

Planned next extensions:

1. Add dedicated probes/assertions for RPC, ZMQ, and P2P verification.
2. Add scenario suites for template refresh and peer communication behavior.
3. Add CI-friendly report outputs (JUnit/summary).

## Naming note

The proposal draft uses `functional.*` profile naming as a target style.

Current implementation in this branch uses:

1. `tests/config/prototype.local.toml`
2. `tests/config/prototype.mock.toml`
