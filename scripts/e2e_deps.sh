#!/bin/sh
# Install the pinned browser-test dependencies (axe-core) for tests/e2e.
# Run from the repo root:  sh scripts/e2e_deps.sh
# The application itself never needs these; the e2e suite skips with an explicit
# message when axe-core is not installed.
set -e
cd "$(dirname "$0")/.."
NPM="$(command -v npm || true)"
if [ -z "$NPM" ]; then
  for c in /opt/homebrew/bin/npm /usr/local/bin/npm; do [ -x "$c" ] && NPM="$c" && break; done
fi
if [ -z "$NPM" ]; then
  echo "npm not found; install Node.js to run browser a11y tests." >&2
  exit 1
fi
"$NPM" install --prefix tests/e2e --no-audit --no-fund
echo "axe-core installed at tests/e2e/node_modules/axe-core (pinned in tests/e2e/package.json + package-lock.json)"
