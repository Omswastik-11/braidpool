# Prototype Functional Test Harness

I implemented this prototype to test the feasibility of the proposed design in practice.

This README shows how to run the workflow and inspect the generated artifacts.

The prototype is focused on infrastructure behavior:

1. Process orchestration for test nodes.
2. Deterministic artifact generation.
3. Scenario-driven health validation.

## Main components

1. `tests/test_runner.py`
   - CLI runner for profile-based execution.
2. `tests/framework/*`
   - Core framework modules (`config`, `process_manager`, `waiters`, `artifacts`, `scenarios`).
3. `tests/config/prototype.local.toml`
   - Local profile for real-process setup (mostly disabled by default).
4. `tests/config/prototype.mock.toml`
   - Fast mock profile used for quick validation.
5. `scripts/sob/run_braidpool_prototype_checks.sh`
   - One script that runs Rust tests, Python tests, and prototype scenario checks.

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

## Manual run (custom run id and scenario)

1. Start an interactive container:

```bash
docker compose run --rm sob-dev
```

2. Run checks with custom options:

```bash
RUN_ID=my-run SCENARIO=startup-health DURATION_SEC=1.0 bash scripts/sob/run_braidpool_prototype_checks.sh
```

Supported environment options:

1. `RUN_ID`
   - Folder name for this execution.
2. `SCENARIO`
   - Scenario name passed to the runner.
3. `DURATION_SEC`
   - Scenario duration hint in seconds.
4. `ARTIFACT_ROOT`
   - Optional custom artifact root path.

## Artifact layout

Each run writes to:

`tests/artifacts/prototype-checks/<run_id>/`

Key files:

1. `SUMMARY.txt`
   - Run summary and main output paths.
2. `logs/cargo-test-workspace.log`
   - Rust workspace test output.
3. `logs/pytest-braidpool.log`
   - Python test suite output.
4. `logs/prototype-mock-run.log`
   - Prototype runner output.
5. `prototype-runs/prototype-mock/<run_id>/run_metadata.json`
   - Resolved profile and run metadata.
6. `prototype-runs/prototype-mock/<run_id>/resource_snapshots.json`
   - Process/resource snapshots.
7. `prototype-runs/prototype-mock/<run_id>/scenario_result.json`
   - Scenario-level checks and results.
8. `prototype-runs/prototype-mock/<run_id>/logs/*`
   - Per-process stdout/stderr logs.

## Troubleshooting

1. If image build fails, rerun:

```bash
docker compose build --no-cache sob-dev
```

2. If a run fails, start with:

1. `SUMMARY.txt`
2. `logs/prototype-mock-run.log`
3. `prototype-runs/prototype-mock/<run_id>/scenario_result.json`

## Next extension targets

1. Add probe/assertion helpers for RPC, ZMQ, and P2P.
2. Add richer integration scenarios beyond startup health.
3. Add CI-ready machine-readable reports (JUnit/summary).
