#!/bin/bash
# Apply the reference solution inside the task container (workspace at /app).
set -euo pipefail

SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
APP_DIR="${APP_DIR:-/app}"

cp "$SOLUTION_DIR/finance/contracts.py" "$APP_DIR/finance/contracts.py"

cd "$APP_DIR"
python -m unittest discover -s tests -p 'test_public.py' -q
