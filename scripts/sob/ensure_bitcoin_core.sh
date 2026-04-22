#!/usr/bin/env bash

set -euo pipefail

BITCOIN_CORE_DIR="${BITCOIN_CORE_DIR:-/workspace/bitcoin-core}"
BITCOIN_CORE_REMOTE="${BITCOIN_CORE_REMOTE:-https://github.com/bitcoin/bitcoin.git}"
BITCOIN_CORE_BRANCH="${BITCOIN_CORE_BRANCH:-master}"
BITCOIN_CORE_BUILD_DIR="${BITCOIN_CORE_BUILD_DIR:-${BITCOIN_CORE_DIR}/build}"
BITCOIN_CORE_BUILD_JOBS="${BITCOIN_CORE_BUILD_JOBS:-2}"
BITCOIN_CORE_BUILD_TYPE="${BITCOIN_CORE_BUILD_TYPE:-Release}"
BITCOIND_BIN="${BITCOIN_CORE_BUILD_DIR}/bin/bitcoind"
BITCOIN_CLI_BIN="${BITCOIN_CORE_BUILD_DIR}/bin/bitcoin-cli"

UPDATE=0
CONFIGURE_ONLY=0
FORCE_BUILD=0

while (($# > 0)); do
    case "$1" in
        --update)
            UPDATE=1
            ;;
        --configure-only)
            CONFIGURE_ONLY=1
            ;;
        --force-build)
            FORCE_BUILD=1
            ;;
        --branch)
            BITCOIN_CORE_BRANCH="$2"
            shift
            ;;
        --remote)
            BITCOIN_CORE_REMOTE="$2"
            shift
            ;;
        --dir)
            BITCOIN_CORE_DIR="$2"
            BITCOIN_CORE_BUILD_DIR="${BITCOIN_CORE_DIR}/build"
            shift
            ;;
        --jobs)
            BITCOIN_CORE_BUILD_JOBS="$2"
            shift
            ;;
        --build-type)
            BITCOIN_CORE_BUILD_TYPE="$2"
            shift
            ;;
        *)
            echo "Unknown argument: $1"
            echo "Usage: $0 [--update] [--configure-only] [--force-build] [--branch <name>] [--remote <url>] [--dir <path>] [--jobs <n>] [--build-type <type>]"
            exit 1
            ;;
    esac
    shift
done

if [[ ! -d "${BITCOIN_CORE_DIR}/.git" ]]; then
    echo "[sob] cloning Bitcoin Core into ${BITCOIN_CORE_DIR}"
    git clone --branch "${BITCOIN_CORE_BRANCH}" "${BITCOIN_CORE_REMOTE}" "${BITCOIN_CORE_DIR}"
elif [[ "${UPDATE}" -eq 1 ]]; then
    echo "[sob] updating Bitcoin Core in ${BITCOIN_CORE_DIR}"
    git -C "${BITCOIN_CORE_DIR}" fetch origin --prune
    if git -C "${BITCOIN_CORE_DIR}" show-ref --verify --quiet "refs/heads/${BITCOIN_CORE_BRANCH}"; then
        git -C "${BITCOIN_CORE_DIR}" checkout "${BITCOIN_CORE_BRANCH}"
    else
        git -C "${BITCOIN_CORE_DIR}" checkout -b "${BITCOIN_CORE_BRANCH}" "origin/${BITCOIN_CORE_BRANCH}"
    fi
    git -C "${BITCOIN_CORE_DIR}" pull --ff-only origin "${BITCOIN_CORE_BRANCH}"
fi

if [[ "${UPDATE}" -eq 0 && "${FORCE_BUILD}" -eq 0 && -x "${BITCOIND_BIN}" && -x "${BITCOIN_CLI_BIN}" ]]; then
    echo "[sob] existing Bitcoin Core binaries found; skipping configure/build"
    echo "[sob] bitcoind: ${BITCOIND_BIN}"
    echo "[sob] bitcoin-cli: ${BITCOIN_CLI_BIN}"
    exit 0
fi

echo "[sob] configuring Bitcoin Core in ${BITCOIN_CORE_BUILD_DIR}"
echo "[sob] build type: ${BITCOIN_CORE_BUILD_TYPE}, jobs: ${BITCOIN_CORE_BUILD_JOBS}"
cmake -S "${BITCOIN_CORE_DIR}" -B "${BITCOIN_CORE_BUILD_DIR}" -G Ninja \
    -DCMAKE_BUILD_TYPE="${BITCOIN_CORE_BUILD_TYPE}" \
    -DBUILD_DAEMON=ON \
    -DBUILD_CLI=ON \
    -DBUILD_TESTS=ON \
    -DBUILD_GUI=OFF \
    -DBUILD_BENCH=OFF \
    -DBUILD_FUZZ_BINARY=OFF \
    -DENABLE_WALLET=ON \
    -DWITH_ZMQ=ON \
    -DENABLE_IPC=OFF

if [[ "${CONFIGURE_ONLY}" -eq 0 ]]; then
    echo "[sob] building bitcoind and bitcoin-cli"
    cmake --build "${BITCOIN_CORE_BUILD_DIR}" --target bitcoind bitcoin-cli -j"${BITCOIN_CORE_BUILD_JOBS}"
fi

echo "[sob] Bitcoin Core is ready"
