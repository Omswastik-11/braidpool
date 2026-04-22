#!/usr/bin/env bash

set -euo pipefail

BRAIDPOOL_DIR="${BRAIDPOOL_DIR:-/workspace/braidpool}"
PYTHON_BIN="${PYTHON_BIN:-/opt/braidpool-venv/bin/python}"
CARGO_BIN="${CARGO_BIN:-cargo}"
BITCOIN_CORE_DIR="${BITCOIN_CORE_DIR:-/workspace/bitcoin-core}"
BITCOIND_BIN="${BITCOIND_BIN:-${BITCOIN_CORE_DIR}/build/bin/bitcoind}"
RUN_ID="${RUN_ID:-prototype-check-$(date +%Y%m%d-%H%M%S)}"
SCENARIO="${SCENARIO:-startup-health}"
SCENARIO_FILE="${SCENARIO_FILE:-functional/scenarios/three_node_regtest.py}"
PROTOTYPE_PROFILE="${PROTOTYPE_PROFILE:-config/functional.local.toml}"
PROTOTYPE_PROFILE_NAME="${PROTOTYPE_PROFILE_NAME:-functional-local}"
PROTOTYPE_ENABLE_NODES="${PROTOTYPE_ENABLE_NODES:-bitcoin-cpunet braidpool-a braidpool-b}"
DURATION_SEC="${DURATION_SEC:-1.0}"
ARTIFACT_ROOT="${ARTIFACT_ROOT:-${BRAIDPOOL_DIR}/tests/artifacts/prototype-checks}"
ARTIFACT_DIR="${ARTIFACT_ROOT}/${RUN_ID}"
LOG_DIR="${ARTIFACT_DIR}/logs"
PROTOTYPE_RUN_ROOT="${ARTIFACT_DIR}/prototype-runs"
PROTOTYPE_RUN_DIR="${PROTOTYPE_RUN_ROOT}/${PROTOTYPE_PROFILE_NAME}/${RUN_ID}"
RUNNER_SCRIPT="${BRAIDPOOL_DIR}/tests/test_runner.py"
ENSURE_BITCOIN_SCRIPT="${BRAIDPOOL_DIR}/scripts/sob/ensure_bitcoin_core.sh"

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

if [[ -x "${BITCOIND_BIN}" ]]; then
    export PATH="$(dirname "${BITCOIND_BIN}"):${PATH}"
fi

if ! command -v bitcoind >/dev/null 2>&1; then
    echo "[prototype] bitcoind not found in PATH"
    echo "[prototype] expected binary: ${BITCOIND_BIN}"
    if [[ -f "${ENSURE_BITCOIN_SCRIPT}" ]]; then
        echo "[prototype] bootstrapping Bitcoin Core via ensure_bitcoin_core.sh --update"
        bash "${ENSURE_BITCOIN_SCRIPT}" --update
        if [[ -x "${BITCOIND_BIN}" ]]; then
            export PATH="$(dirname "${BITCOIND_BIN}"):${PATH}"
        fi
    else
        echo "[prototype] missing ensure script: ${ENSURE_BITCOIN_SCRIPT}"
        exit 1
    fi
fi

if ! command -v bitcoind >/dev/null 2>&1; then
    echo "[prototype] bitcoind still not found after bootstrap"
    echo "[prototype] expected binary: ${BITCOIND_BIN}"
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

echo "[prototype] pre-building node binary to avoid startup timeout during cargo run"
"${CARGO_BIN}" build --manifest-path node/Cargo.toml --bin node 2>&1 | tee "${LOG_DIR}/cargo-build-node.log"
popd >/dev/null

echo "[prototype] running python test suite"
pushd "${BRAIDPOOL_DIR}/tests" >/dev/null
"${PYTHON_BIN}" -m pytest -q \
    test_braid.py \
    test_simulator.py \
    test_simulator_api.py \
    functional/test_prototype_harness.py \
    2>&1 | tee "${LOG_DIR}/pytest-braidpool.log"

echo "[prototype] running framework lifecycle with profile: ${PROTOTYPE_PROFILE}"
echo "[prototype] enabled nodes: ${PROTOTYPE_ENABLE_NODES}"
RUNNER_CMD=(
    "${PYTHON_BIN}" "${RUNNER_SCRIPT}"
    --profile "${PROTOTYPE_PROFILE}"
    --artifacts-root "${PROTOTYPE_RUN_ROOT}"
    --run-id "${RUN_ID}"
    --duration-sec "${DURATION_SEC}"
)

for node in ${PROTOTYPE_ENABLE_NODES}; do
    RUNNER_CMD+=(--enable-node "${node}")
done

if [[ -n "${SCENARIO_FILE}" ]]; then
    echo "[prototype] running scenario file: ${SCENARIO_FILE}"
    RUNNER_CMD+=(--scenario-file "${SCENARIO_FILE}")
else
    echo "[prototype] running scenario: ${SCENARIO}"
    RUNNER_CMD+=(--scenario "${SCENARIO}")
fi

"${RUNNER_CMD[@]}" 2>&1 | tee "${LOG_DIR}/prototype-run.log"

for node in bitcoin-cpunet braidpool-a braidpool-b; do
    if [[ ! -f "${PROTOTYPE_RUN_DIR}/logs/${node}.stdout.log" ]]; then
        echo "[prototype] missing stdout log for ${node}" >&2
        exit 1
    fi
    if [[ ! -f "${PROTOTYPE_RUN_DIR}/logs/${node}.stderr.log" ]]; then
        echo "[prototype] missing stderr log for ${node}" >&2
        exit 1
    fi
done

if [[ ! -f "${PROTOTYPE_RUN_DIR}/run_metadata.json" ]]; then
    echo "[prototype] missing run_metadata.json" >&2
    exit 1
fi

if [[ ! -f "${PROTOTYPE_RUN_DIR}/scenario_result.json" ]]; then
    echo "[prototype] missing scenario_result.json" >&2
    exit 1
fi

if [[ ! -f "${PROTOTYPE_RUN_DIR}/resource_snapshots.json" ]]; then
    echo "[prototype] missing resource_snapshots.json" >&2
    exit 1
fi

BITCOIN_STDOUT_SIZE="$(wc -c < "${PROTOTYPE_RUN_DIR}/logs/bitcoin-cpunet.stdout.log")"
BRAID_A_STDOUT_SIZE="$(wc -c < "${PROTOTYPE_RUN_DIR}/logs/braidpool-a.stdout.log")"
BRAID_B_STDOUT_SIZE="$(wc -c < "${PROTOTYPE_RUN_DIR}/logs/braidpool-b.stdout.log")"
popd >/dev/null

cat >"${ARTIFACT_DIR}/SUMMARY.txt" <<EOF
Prototype check run completed.
run_id=${RUN_ID}
scenario=${SCENARIO}
scenario_file=${SCENARIO_FILE}
profile=${PROTOTYPE_PROFILE}
duration_sec=${DURATION_SEC}
artifact_dir=${ARTIFACT_DIR}
log_dir=${LOG_DIR}
prototype_run_root=${PROTOTYPE_RUN_ROOT}
prototype_run_dir=${PROTOTYPE_RUN_DIR}
run_metadata=${PROTOTYPE_RUN_DIR}/run_metadata.json
scenario_result=${PROTOTYPE_RUN_DIR}/scenario_result.json
resource_snapshots=${PROTOTYPE_RUN_DIR}/resource_snapshots.json
bitcoin_stdout_bytes=${BITCOIN_STDOUT_SIZE}
braidpool_a_stdout_bytes=${BRAID_A_STDOUT_SIZE}
braidpool_b_stdout_bytes=${BRAID_B_STDOUT_SIZE}
EOF

echo "[prototype] completed"
echo "[prototype] summary: ${ARTIFACT_DIR}/SUMMARY.txt"
