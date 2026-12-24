#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROFILE="${1:-normal}"

exec python3 "$SCRIPT_DIR/controller.py" \
    --profile "$PROFILE" \
    --config "$SCRIPT_DIR/profiles.yaml"
