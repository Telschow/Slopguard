# Repository security settings — owner checklist

Status legend: **verified** = confirmed via API/UI at the time of writing; **unverified** = not
confirmed; **recommended** = not yet enabled. Do not treat recommended as enabled.

Verified against the public repository `Telschow/Slopguard` on 2026-12-14 via the GitHub REST
API and UI where noted. Re-verify before relying on this list.

## Verified at audit time

| Setting | Status |
|---|---|
| Repository visibility: **public** | verified (REST `GET /repos/Telschow/Slopguard`) |
| Default branch `main` exists; tag `v0.3.0a1` published as pre-release | verified |
| Secret scanning (GitHub native) | **unverified** — check Settings → Code security and analysis |
| Push protection | **unverified** — same location |

## Recommended (require owner action in GitHub UI — no API scope used here)

- [ ] **Secret scanning** — enable (blocks leaked secrets in pushes when push protection is on).
- [ ] **Push protection** — enable.
- [ ] **Dependabot alerts** — enable.
- [ ] **Dependabot security updates** — enable (auto-PRs for vulnerable dependencies).
- [ ] **Private vulnerability reporting** — enable (Security → Advisories).
- [ ] **CodeQL code scanning** — enable with a Python workflow; treat `critical`/`high` alerts as release blockers until triaged.
- [ ] **Branch protection on `main`** — require PR reviews (≥1), require status checks (`ci` quality + browser jobs), disallow force-pushes and deletions. Do not require signed commits until the owner has a signing key configured.
- [ ] **Actions permissions** — set to "Allow select actions" or read-only repo contents; the workflows already declare least-privilege `permissions:` blocks and pin actions by commit SHA.

## Defense in depth already in the repo (CI-enforced, not settings)

- Gitleaks secret scan over full history (`.gitleaks.toml` allowlist, narrow) — `.github/workflows/ci.yml`.
- Local-path scan of the tracked tree; `pip-audit` dependency auditing; `bandit` static analysis.
- Frozen benchmark dataset integrity (`benchmarks/*/manifest.json` sha256) and independent metric verification (`scripts/verify_metrics.py`).
- Browser regression + accessibility (axe-core) tests; runtime-only install smoke test.
