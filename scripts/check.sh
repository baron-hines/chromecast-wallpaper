#!/usr/bin/env bash
# What CI runs, by hand: ruff (lint and format), pytest, shellcheck.
#   ./scripts/check.sh            all of them
#   ./scripts/check.sh pytest     one of: ruff lint shell   (lint and shell are the two halves of ruff)
# Tools run through uv, which fetches pinned versions, so a machine needs uv and
# nothing else. Nothing here casts, uploads or touches Google.
set -euo pipefail
cd "$(dirname "$0")/.."

RUFF_VERSION=0.14.5

command -v uv >/dev/null || { echo "check.sh needs uv: https://docs.astral.sh/uv/getting-started/installation/" >&2; exit 1; }

ruff() { uv tool run --quiet "ruff@$RUFF_VERSION" "$@"; }

run_ruff() {
  ruff check .
  ruff format --check .
}

run_pytest() {
  uv run --quiet --isolated --with-requirements tests/requirements-test.txt python -m pytest -q
}

run_shell() {
  # The shellcheck-py package ships shellcheck 0.11.0; check the version so a new release can't change it silently.
  out=$(uv tool run --quiet --from shellcheck-py shellcheck -V)
  case $out in
    *"version: 0.11.0"*) ;;
    *) echo "shellcheck-py no longer ships shellcheck 0.11.0: $out" >&2; exit 1 ;;
  esac
  uv tool run --quiet --from shellcheck-py shellcheck -S warning install.sh scripts/check.sh
}

case ${1:-all} in
  all) run_ruff; run_pytest; run_shell ;;
  ruff|lint) run_ruff ;;
  pytest) run_pytest ;;
  shell) run_shell ;;
  *) echo "usage: $0 [all|ruff|pytest|shell]" >&2; exit 2 ;;
esac
echo "checks passed: ${1:-all}"