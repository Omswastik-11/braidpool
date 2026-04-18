# Prototype Architecture

This document describes the current prototype architecture for Braidpool functional testing and how it will be extended.

## Scope of current prototype

Current scope is intentionally infrastructure-first:

1. Local subprocess spawning.
2. Config-driven node selection and network options.
3. Resource and cleanup management.
4. Deterministic run directories.
5. Scenario plugin layer for extendable test flows.
6. Extensible base for API/simulator integration.

## Current component architecture

```mermaid
flowchart TB
    CLI[run_functional_prototype.py]
    CFG[config.py profile loader]
    SEL[node selection only/enable/disable]
    PM[process_manager.py]
   SCN[scenarios.py plugin layer]
    WT[waiters.py]
    ART[artifacts.py]
   JSON[run_metadata.json resource_snapshots.json scenario_result.json]

    NODEA[spawned node process A]
    NODEB[spawned node process B]

    CLI --> CFG
    CFG --> SEL
    SEL --> PM
   CLI --> SCN
   SCN --> PM
   SCN --> WT
    PM --> WT
    PM --> ART
    ART --> JSON
    PM --> NODEA
    PM --> NODEB
```

## Process lifecycle sequence

```mermaid
sequenceDiagram
    participant U as User/CI
    participant R as Prototype Runner
    participant C as Config Loader
    participant P as Process Manager
    participant N as Node Subprocesses
    participant A as Artifact Writer

    U->>R: start with profile and node toggles
    R->>C: load TOML profile
    C-->>R: resolved config
    R->>P: start enabled nodes
    P->>N: spawn processes
    P->>P: run startup checks
    P->>A: write metadata and snapshots
    R->>P: stop all nodes
    P->>N: terminate then kill fallback if needed
    P->>A: write final status artifacts
```

## Deterministic artifact layout

```mermaid
flowchart LR
    ROOT[tests/artifacts]
    PROFILE[profile name]
    RUN[run_id]
    LOGS[logs]
    NODES[nodes]
    META[run_metadata.json]
    RES[resource_snapshots.json]

    ROOT --> PROFILE --> RUN
    RUN --> LOGS
    RUN --> NODES
    RUN --> META
    RUN --> RES
```

## Mapping to design requirements

1. Spawn single/multiple Braidpool + Bitcoin nodes:
   - Implemented in process manager using per-node commands from profile.
2. Network configuration + opt-in/out options:
   - Implemented via TOML node args and node selection controls.
3. Resource management and cleanup:
   - Implemented via snapshots and terminate/kill fallback logic.
4. Deterministic test directories:
   - Implemented by `<artifacts_root>/<profile>/<run_id>` structure.
5. Extensibility toward API/simulator tests:
   - Preserved through profile model and decoupled runner/manager modules.

## Current status

Done:

1. Core orchestration framework modules.
2. Profile and selection model.
3. Artifact + resource snapshot plumbing.
4. Scenario plugin hooks (`idle`, `startup-health`) with scenario result artifacts.
5. Harness self-tests in pytest.

Pending (next extension stage):

1. Add probes/assertion layer for:
   - RPC readiness and expected responses
   - ZMQ event propagation
   - P2P handshake and peer state assertions
2. Add scenario suite covering:
   - startup/teardown smoke
   - two-node connectivity
   - hashblock to getblocktemplate integration
   - retry/backoff behavior
3. Add plugin extension points for simulator/API checks.

## Extension path

```mermaid
flowchart LR
    P0[Current prototype infra]
    P1[Add probes and assertions]
    P2[Add real Braidpool+bitcoind scenarios]
    P3[Add simulator/API scenario plugins]
    P4[CI integration and competency gate]

    P0 --> P1 --> P2 --> P3 --> P4
```

## Planned extension architecture

```mermaid
flowchart TB
    Runner[Runner]
    Config[Config profiles]
    ProcMgr[Process manager]
    Probe[RPC/ZMQ/P2P probes]
    Assert[Scenario assertions]
    Sim[Simulator/API plugin]
    Report[CI reports and artifacts]

    Runner --> Config
    Runner --> ProcMgr
    Runner --> Probe
    Probe --> Assert
    Runner --> Sim
    Runner --> Report
    ProcMgr --> Report
    Probe --> Report
    Assert --> Report
```
