#!/usr/bin/env bash

set -euo pipefail

BRAIDPOOL_DIR="${BRAIDPOOL_DIR:-/workspace/braidpool}"
PYTHON_BIN="${PYTHON_BIN:-/opt/braidpool-venv/bin/python}"
CARGO_BIN="${CARGO_BIN:-cargo}"
RUN_ID="${RUN_ID:-prototype-check-$(date +%Y%m%d-%H%M%S)}"
SCENARIO="${SCENARIO:-startup-health}"
DURATION_SEC="${DURATION_SEC:-1.0}"
ARTIFACT_ROOT="${ARTIFACT_ROOT:-${BRAIDPOOL_DIR}/tests/artifacts/prototype-checks}"
ARTIFACT_DIR="${ARTIFACT_ROOT}/${RUN_ID}"
LOG_DIR="${ARTIFACT_DIR}/logs"
PROTOTYPE_RUN_ROOT="${ARTIFACT_DIR}/prototype-runs"
RUNNER_SCRIPT="${BRAIDPOOL_DIR}/tests/test_runner.py"

mkdir -p "${LOG_DIR}"

if [[ ! -f "${RUNNER_SCRIPT}" ]]; then
    LEGACY_RUNNER="${BRAIDPOOL_DIR}/tests/run_functional_prototype.py"
    if [[ -f "${LEGACY_RUNNER}" ]]; then
        RUNNER_SCRIPT="${LEGACY_RUNNER}"
    else
        echo "[prototype] cannot find runner script"
        echo "[prototype] checked: ${RUNNER_SCRIPT} and ${LEGACY_RUNNER}"
        exit 1
    fi
fi

if [[ ! -x "${PYTHON_BIN}" ]]; then
    echo "[prototype] python interpreter not found: ${PYTHON_BIN}"
    exit 1
fi

if ! command -v "${CARGO_BIN}" >/dev/null 2>&1; then
    if [[ -x "/usr/local/cargo/bin/cargo" ]]; then
        CARGO_BIN="/usr/local/cargo/bin/cargo"
    elif [[ -x "/root/.cargo/bin/cargo" ]]; then
        CARGO_BIN="/root/.cargo/bin/cargo"
    else
        echo "[prototype] cargo not found in PATH and no fallback binary detected"
        echo "[prototype] PATH=${PATH}"
        exit 1
    fi
fi

echo "[prototype] artifact dir: ${ARTIFACT_DIR}"
echo "[prototype] running rust workspace tests"
pushd "${BRAIDPOOL_DIR}" >/dev/null
"${CARGO_BIN}" test --workspace 2>&1 | tee "${LOG_DIR}/cargo-test-workspace.log"
popd >/dev/null

echo "[prototype] running python test suite"
pushd "${BRAIDPOOL_DIR}/tests" >/dev/null
"${PYTHON_BIN}" -m pytest -q \
    test_braid.py \
    test_simulator.py \
    test_simulator_api.py \
    functional/test_prototype_harness.py \
    2>&1 | tee "${LOG_DIR}/pytest-braidpool.log"

echo "[prototype] running scenario: ${SCENARIO}"
"${PYTHON_BIN}" "${RUNNER_SCRIPT}" \
    --profile config/prototype.mock.toml \
    --artifacts-root "${PROTOTYPE_RUN_ROOT}" \
    --run-id "${RUN_ID}" \
    --scenario "${SCENARIO}" \
    --duration-sec "${DURATION_SEC}" \
    2>&1 | tee "${LOG_DIR}/prototype-mock-run.log"
popd >/dev/null

cat >"${ARTIFACT_DIR}/SUMMARY.txt" <<EOF
Prototype check run completed.
run_id=${RUN_ID}
scenario=${SCENARIO}
duration_sec=${DURATION_SEC}
artifact_dir=${ARTIFACT_DIR}
log_dir=${LOG_DIR}
prototype_run_root=${PROTOTYPE_RUN_ROOT}
EOF

echo "[prototype] completed"
echo "[prototype] summary: ${ARTIFACT_DIR}/SUMMARY.txt"
