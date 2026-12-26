#!/usr/bin/env sh
# Single entry point for all quality gates (ADR-006). Used by pre-commit and CI.
#
# Usage:
#   sh scripts/check.sh                          # the full gate
#   sh scripts/check.sh --after-tests <test>...  # after a full run that failed only in <test>...:
#                                                # every step, but pytest runs only those tests and
#                                                # adds their coverage to the coverage of that run
set -eu

if [ "${1-}" = --after-tests ]; then
  shift
  case "${1-}" in
    '' | -*)
      echo "check.sh: name each test that failed: --after-tests tests/test_x.py::test_y ..." >&2
      exit 2
      ;;
  esac
elif [ $# -gt 0 ]; then
  echo "check.sh: unknown argument $1" >&2
  exit 2
fi

# git reads these before the current folder, so the gate's tests could act on another repository.
for name in GIT_DIR GIT_WORK_TREE; do
  if eval "[ -n \"\${$name+set}\" ]"; then
    echo "check.sh: $name is set; unset $name and run the gate again." >&2
    exit 2
  fi
done

sh scripts/check_web_build.sh

uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run complexipy engine --max-complexity-allowed 15 --output-format json --output artifacts/complexipy.json
uv run vulture
uv run lint-imports
npx --yes jscpd@4.0.5 .
npx --yes squawk-cli --no-error-on-unmatched-pattern db/migrations/*.sql
if [ $# -gt 0 ]; then
  # One worker: it gets its own copy of the test database, as in the full run.
  uv run pytest -n 1 --cov-append "$@"
  # pytest keeps here each test that failed and did not pass since.
  failed="$(cat .pytest_cache/v/cache/lastfailed 2>/dev/null || echo '{}')"
  if [ "$failed" != '{}' ]; then
    echo "check.sh: these tests failed and did not pass since; name them too: $failed" >&2
    exit 1
  fi
else
  uv run pytest -n auto --dist worksteal
fi
BASE_BRANCH="${DIFF_COVER_BASE:-origin/dev}"
if ! git rev-parse --verify "$BASE_BRANCH" >/dev/null 2>&1; then
  BASE_BRANCH="origin/main"
fi
uv run diff-cover coverage.xml --compare-branch="$BASE_BRANCH" --fail-under=100
uv run python scripts/hotspots.py artifacts/complexipy.json artifacts/coverage.json artifacts/hotspots.json
uv run python scripts/check_oss_hygiene.py
uv run python scripts/check_traceability.py
OPENSPEC_TELEMETRY=0 npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive
