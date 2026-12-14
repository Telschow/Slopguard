# Repository security settings — owner checklist

Status legend: **verified** = confirmed via API/UI at the time of writing; **unverified** = not
confirmed; **recommended** = not yet enabled. Do not treat recommended as enabled.

Verified against the public repository `Telschow/Slopguard` on 2026-12-14 via the GitHub REST
API (each setting was set through the API and re-read to confirm). Re-verify before relying on
this list.

## Enabled and verified 2026-12-14 (REST API)

| Setting | Status |
|---|---|
| Repository visibility: **public**; `main` default; tags `v0.3.0a1`, `v0.3.0a2` published as pre-releases | verified |
| GitHub secret scanning | **enabled** (verified) |
| Push protection | **enabled** (verified) |
| Dependabot vulnerability alerts | **enabled** (HTTP 204, verified) |
| Dependabot security updates | **enabled** (verified; first auto-PRs already opened) |
| Dependabot version updates | configured via `.github/dependabot.yml` (uv / github-actions / npm, weekly) |
| Private vulnerability reporting | **enabled** (verified) |
| CodeQL code scanning | single SHA-pinned workflow `.github/workflows/codeql.yml` (Python); no duplicate configs |
| Branch protection on `main` | required checks `quality`, `browser-e2e`, `install-smoke`, `website` (strict); PR required (0 approvals, solo-maintainer usable); force-push and deletion disabled; enforce_admins on |
| Actions permissions | SHA pinning **required** for all actions; default workflow permissions **read** (verified compatible: `pages.yml` scopes `pages: write, id-token: write` at job level and deploys successfully); per-workflow `permissions:` blocks keep least privilege; PR-approval via token disabled |
| GitHub Pages | Actions-based deployment of `site/` only, live at https://telschow.github.io/Slopguard/; `github-pages` environment restricted to protected branches |

Note: secret-scanning validity checks and non-provider patterns are not offered on this plan
(stay disabled). The API would not persist a third-party `patterns_allowed` entry for
gitleaks, so action allowlisting relies on `sha_pinning_required` instead.

## Defense in depth already in the repo (CI-enforced, not settings)

- Gitleaks secret scan over full history (`.gitleaks.toml` allowlist, narrow) — `.github/workflows/ci.yml`.
- Local-path scan of the tracked tree; `pip-audit` dependency auditing; `bandit` static analysis.
- Frozen benchmark dataset integrity (`benchmarks/*/manifest.json` sha256) and independent metric verification (`scripts/verify_metrics.py`).
- Browser regression + accessibility (axe-core) tests; runtime-only install smoke test.
