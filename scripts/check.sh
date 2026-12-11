#!/usr/bin/env bash
set -euo pipefail
ruff check .
mypy mecs
QT_QPA_PLATFORM=offscreen pytest
echo "All checks passed."
