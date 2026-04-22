# Prototype TestFramework for SoB Proposal

This is a prototype of testframework that tests the feasibility of the proposed functional testing framework in SoB Proposal [link](https://gist.github.com/Omswastik-11/08bae1e7eeb0fdbec4d6173f3c46c9fd).

This README shows how to run the workflow and inspect the generated artifacts.

The prototype focuses on infrastructure behavior:

1. Process orchestration for test nodes.
2. Deterministic artifact generation.
3. Scenario-driven health validation.

## Main components

1. `tests/test_runner.py`
   - CLI runner for profile-based execution.
2. `tests/framework/*`
   - Core framework modules (config, process_manager, waiters, artifacts, scenarios).
3. `tests/config/functional.local.toml`
   - Local profile for 3-node Bitcoin + Braidpool setup (nodes disabled by default).
4. `tests/config/functional.mock.toml`
   - Mock HTTP server profile for quick validation.
5. `tests/functional/scenarios/three_node_regtest.py`
   - Scenario that validates 3-node startup, connectivity, and readiness.
6. `scripts/sob/run_braidpool_prototype_checks.sh`
   - Script that runs Rust tests, Python tests, and prototype scenario checks.

## Prerequisites

1. Docker Desktop is running.
2. `docker compose` is available.

## Quick start

Run these commands from repository root.

1. Build the container image:

```bash
docker compose build sob-dev
```

2. Run the full prototype check flow:

```bash
docker compose run --rm prototype-checks
```

3. Inspect generated run folders:

```bash
ls tests/artifacts/prototype-checks
```

## Manual run with custom options

1. Start an interactive container:

```bash
docker compose run --rm sob-dev
```

2. Run checks with custom options:

```bash
RUN_ID=my-run SCENARIO=startup-health DURATION_SEC=1.0 bash scripts/sob/run_braidpool_prototype_checks.sh
```

Supported environment options:

1. `RUN_ID` - Folder name for this execution.
2. `SCENARIO` - Scenario name passed to the runner.
3. `DURATION_SEC` - Scenario duration hint in seconds.
4. `ARTIFACT_ROOT` - Optional custom artifact root path.

## Running the 3-node scenario

To run a dedicated 3-node Bitcoin + Braidpool test:

```bash
docker compose run --rm sob-dev bash -c "cd tests && python test_runner.py \
  --profile config/functional.local.toml \
  --enable-node bitcoin-cpunet \
  --enable-node braidpool-a \
  --enable-node braidpool-b \
  --scenario-file functional/scenarios/three_node_regtest.py"
```

This starts:
- Bitcoin Core in regtest mode
- Braidpool-A as a seed node
- Braidpool-B connected to Braidpool-A

All nodes are validated for TCP readiness and logged.

## Artifact layout

Each run writes to:

`tests/artifacts/prototype-checks/<run_id>/`

Key files:

1. `SUMMARY.txt` - Run summary and output paths.
2. `logs/cargo-test-workspace.log` - Rust test output.
3. `logs/pytest-braidpool.log` - Python test output.
4. `prototype-runs/functional-local/<run_id>/run_metadata.json` - Profile and run metadata.
5. `prototype-runs/functional-local/<run_id>/resource_snapshots.json` - Process/resource snapshots.
6. `prototype-runs/functional-local/<run_id>/scenario_result.json` - Scenario results with node evidence.
7. `prototype-runs/functional-local/<run_id>/logs/*` - Per-node stdout/stderr logs.

## Framework classes

The framework uses two main classes for managing tests:

1. `NetworkConfig` (in tests/framework/config.py)
   - Loads TOML profiles defining node topology and configuration
   - Supports node selection via CLI options (only, enable, disable)
   - Validates profile structure

2. `NodeManager` (in tests/framework/process_manager.py)
   - Spawns and manages node subprocesses
   - Handles startup readiness checks (TCP validation)
   - Captures process metadata and logs
   - Performs deterministic cleanup

## Troubleshooting

1. If image build fails:

```bash
docker compose build --no-cache sob-dev
```

2. If a run fails, start by checking:
   - `SUMMARY.txt`
   - `logs/prototype-mock-run.log` or similar
   - `prototype-runs/functional-local/<run_id>/scenario_result.json`

## Next steps

1. Add probe helpers for RPC, ZMQ, and P2P validation.
2. Expand integration scenarios beyond startup health.
3. Add machine-readable reports (JUnit format).
