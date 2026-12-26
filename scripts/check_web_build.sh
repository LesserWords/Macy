#!/usr/bin/env sh
# The browser journeys serve web/dist. Stop when it is missing or older than its sources (#335).
# A deleted file changes the time of its folder, so `find` sees that too.
# It compares file times: a file copied with an older time (`cp -p`) counts as built.
set -eu
cd "$(dirname "$0")/.."

BUILD=web/dist/index.html
if [ -f "$BUILD" ]; then
  newer="$(find web/src web/index.html web/package.json web/package-lock.json web/tsconfig.json \
    web/vite.config.ts -newer "$BUILD")"
  [ -n "$newer" ] || exit 0
  echo "check_web_build.sh: web/dist is older than $(echo "$newer" | head -n 1)." >&2
else
  echo "check_web_build.sh: web/dist is missing." >&2
fi
echo "Run: npm --prefix web ci && npm --prefix web run build" >&2
exit 2
