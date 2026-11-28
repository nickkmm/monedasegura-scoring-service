#!/usr/bin/env bash
# The checks for monedasegura-scoring-service. Exit 0 only when the branch is fit to review.
#
# The gate runs this script with the job's worktree as the working directory.
# Same steps as .github/workflows/ci.yml, except the Docker image build, which stays in CI.
# It uses a virtualenv in .venv/ (gitignored) inside the worktree.
set -euo pipefail

PY=${PYTHON:-python3}
command -v "$PY" >/dev/null 2>&1 || PY=python
[ -d .venv ] || "$PY" -m venv .venv
if [ -f .venv/bin/activate ]; then . .venv/bin/activate; else . .venv/Scripts/activate; fi

python -m pip install -q -e ".[dev]"
ruff check .
ruff format --check .
pytest
