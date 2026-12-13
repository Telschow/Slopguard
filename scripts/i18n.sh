#!/bin/sh
# Re-extract UI strings (templates + labels.py), refresh catalogs, apply translations, compile .mo.
# Run from the repo root:  sh scripts/i18n.sh
set -e
cd "$(dirname "$0")/.."
PYTHONPATH=scripts uv run pybabel extract -F babel.cfg -o src/slopguard/locales/messages.pot src/slopguard/templates src/slopguard/labels.py
PYTHONPATH=scripts uv run python scripts/i18n_apply.py
echo "Done. Catalogs: src/slopguard/locales/<lang>/LC_MESSAGES/messages.po (+ .mo)."
echo "Coverage is enforced by tests/test_i18n.py."
