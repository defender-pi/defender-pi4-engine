#!/usr/bin/env bash
# =============================================================================
# build_ncnn.sh  –  Build benchmark_ncnn inside WSL Ubuntu
#
# Usage:
#   ./build_ncnn.sh           # Release build (default)
#   ./build_ncnn.sh Debug     # Debug build
#
# Requirements (auto-installed if missing):
#   cmake, g++, libopencv-dev
# =============================================================================

set -euo pipefail

BUILD_TYPE="${1:-Release}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="${SCRIPT_DIR}/build"

NCNN_ROOT="/mnt/c/Users/Swarag/defender/ncnn/ncnn/build/install"

# ---------------------------------------------------------------------------
# Check / install dependencies
# ---------------------------------------------------------------------------

need_install=()

command -v cmake  &>/dev/null || need_install+=(cmake)
command -v g++    &>/dev/null || need_install+=(g++)
pkg-config --modversion opencv4 &>/dev/null || need_install+=(libopencv-dev)

if [[ ${#need_install[@]} -gt 0 ]]; then
    echo "[INFO] Installing missing packages: ${need_install[*]}"
    sudo apt-get update -qq
    sudo apt-get install -y "${need_install[@]}"
fi

# ---------------------------------------------------------------------------
# Sanity check ncnn
# ---------------------------------------------------------------------------

if [[ ! -f "${NCNN_ROOT}/lib/libncnn.a" ]]; then
    echo "[ERROR] libncnn.a not found at: ${NCNN_ROOT}/lib/libncnn.a"
    echo "        Build ncnn first:"
    echo "          cd /mnt/c/Users/Swarag/defender/ncnn/ncnn"
    echo "          mkdir build && cd build"
    echo "          cmake .. -DCMAKE_BUILD_TYPE=Release -DNCNN_BUILD_EXAMPLES=OFF"
    echo "          make -j\$(nproc) && make install"
    exit 1
fi

# ---------------------------------------------------------------------------
# Configure + Build
# ---------------------------------------------------------------------------

echo ""
echo "[INFO] BUILD_TYPE : ${BUILD_TYPE}"
echo "[INFO] NCNN_ROOT  : ${NCNN_ROOT}"
echo "[INFO] Build dir  : ${BUILD_DIR}"
echo ""

cmake -S "${SCRIPT_DIR}" \
      -B "${BUILD_DIR}" \
      -DCMAKE_BUILD_TYPE="${BUILD_TYPE}" \
      -DNCNN_ROOT="${NCNN_ROOT}" \
      -DCMAKE_EXPORT_COMPILE_COMMANDS=ON

cmake --build "${BUILD_DIR}" --config "${BUILD_TYPE}" --parallel "$(nproc)"

# Copy binary to project root for easy access from run.sh
cp "${BUILD_DIR}/benchmark_ncnn" "${SCRIPT_DIR}/benchmark_ncnn"

echo ""
echo "[OK] Build succeeded."
echo "     Executable: ${SCRIPT_DIR}/benchmark_ncnn"
echo ""