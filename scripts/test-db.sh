#!/usr/bin/env sh
# Throwaway migrated `macy_test` database on its own port, apart from the dev stack (#241).
# Compose project `macy-test-<port>`; the dev database (`macy-db-1`, port 5432) is never touched.
#
# Usage:
#   sh scripts/test-db.sh --port 45432        # start, migrate, print TEST_DATABASE_URL
#   sh scripts/test-db.sh --port 45432 down   # remove the project and its volume
#   out="$(sh scripts/test-db.sh --port 45432)" && eval "$out"   # export it; stop on failure
set -eu

usage() {
    echo "Usage: sh scripts/test-db.sh --port N [down]" >&2
    exit 2
}

PORT=""
ACTION=up
while [ $# -gt 0 ]; do
    case "$1" in
        --port)
            [ $# -ge 2 ] || usage
            PORT="$2"
            shift 2
            ;;
        down)
            ACTION=down
            shift
            ;;
        *) usage ;;
    esac
done
# 1-65535, no leading zero (it would name a second project for the same port).
case "$PORT" in '' | 0* | *[!0-9]* | ??????*) usage ;; esac
[ "$PORT" -le 65535 ] || usage
if [ "$PORT" -eq 5432 ]; then
    echo "test-db: refusing port 5432: it belongs to the dev database (macy-db-1)" >&2
    exit 2
fi

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export E2E_DB_PORT="$PORT" POSTGRES_DB=macy_test
compose() {
    docker compose -p "macy-test-$PORT" -f "$ROOT/infra/compose.yaml" -f "$ROOT/infra/compose.e2e.yaml" \
        -f "$ROOT/infra/compose.test-db.yaml" "$@" >&2
}

if [ "$ACTION" = down ]; then
    compose down -v
    exit 0
fi
compose up -d --wait db
compose run --rm --no-deps migrate up
# 127.0.0.1, not localhost: on some Windows hosts each localhost connect waits about 60 s.
echo "export TEST_DATABASE_URL=\"postgres://app:app_secret@127.0.0.1:$PORT/macy_test?sslmode=disable\""
