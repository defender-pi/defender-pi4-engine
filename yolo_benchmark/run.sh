#!/usr/bin/env bash
# =============================================================================
# run.sh  -  YOLO benchmark launcher (WSL / Linux)
#
# Usage:
#   ./run.sh <model> <format> [port] [log_path]
#
#   model   : v11nano | v26nano
#   format  : pytorch | onnx | ncnn
#   port    : optional TCP port  (default: 8888)
#   log_path: optional log file  (default: logs/<format>_<model>.log)
#
# Examples:
#   ./run.sh v11nano pytorch
#   ./run.sh v26nano ncnn  8889
#   ./run.sh v11nano onnx  8888  logs/custom.log
#
# Then on Windows run:  python cam_client.py --ip 127.0.0.1
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

MODEL="${1:-}"
FORMAT="${2:-}"
PORT="${3:-8888}"
LOG_ARG="${4:-}"

# ---------------------------------------------------------------------------
# Validate
# ---------------------------------------------------------------------------

usage() {
    echo ""
    echo "Usage: ./run.sh <model> <format> [port] [log_path]"
    echo ""
    echo "  model   : v11nano | v26nano"
    echo "  format  : pytorch | onnx | ncnn"
    echo "  port    : optional (default: 8888)"
    echo "  log_path: optional (default: logs/<format>_<model>.log)"
    echo ""
    echo "Then on Windows run: python cam_client.py --ip 127.0.0.1"
    exit 1
}

[[ -z "${MODEL}"  ]] && { echo "[ERROR] Missing model.";  usage; }
[[ -z "${FORMAT}" ]] && { echo "[ERROR] Missing format."; usage; }

if [[ "${MODEL}" != "v11nano" && "${MODEL}" != "v26nano" ]]; then
    echo "[ERROR] Unknown model: ${MODEL}"
    exit 1
fi

if [[ "${FORMAT}" != "pytorch" && "${FORMAT}" != "onnx" && "${FORMAT}" != "ncnn" ]]; then
    echo "[ERROR] Unknown format: ${FORMAT}"
    exit 1
fi

# ---------------------------------------------------------------------------
# Default log path
# ---------------------------------------------------------------------------

mkdir -p "${SCRIPT_DIR}/logs"

if [[ -z "${LOG_ARG}" ]]; then
    LOG_ARG="${SCRIPT_DIR}/logs/${FORMAT}_${MODEL}.log"
fi

# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------

echo "[INFO] Model   : ${MODEL}"
echo "[INFO] Format  : ${FORMAT}"
echo "[INFO] Port    : ${PORT}"
echo "[INFO] Log     : ${LOG_ARG}"
echo ""
echo "[INFO] Waiting for Windows camera client on port ${PORT} ..."
echo "[INFO] Run on Windows:  python cam_client.py --ip 127.0.0.1"
echo ""

case "${FORMAT}" in
    pytorch)
        python3 "${SCRIPT_DIR}/scripts/benchmark_pytorch.py" \
            --model "${MODEL}" \
            --port  "${PORT}"  \
            --log   "${LOG_ARG}"
        ;;
    onnx)
        python3 "${SCRIPT_DIR}/scripts/benchmark_onnx.py" \
            --model "${MODEL}" \
            --port  "${PORT}"  \
            --log   "${LOG_ARG}"
        ;;
    ncnn)
        BIN="${SCRIPT_DIR}/benchmark_ncnn"
        if [[ ! -x "${BIN}" ]]; then
            echo "[ERROR] benchmark_ncnn not found."
            echo "        Run  ./build_ncnn.sh  first."
            exit 1
        fi
        "${BIN}" "${MODEL}" "${PORT}" "${LOG_ARG}"
        ;;
esac