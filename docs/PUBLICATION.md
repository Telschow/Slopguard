# Release procedure (maintainer)

This repository **is** the public repository. There is no separate private mirror to
synchronize; do not use `git push --mirror`, `--all`, or `--tags` against any remote.

## Tagging and releasing a preview

```bash
# on main, after CI is green:
git tag -a v0.3.0a2 -m "Public preview correction release v0.3.0a2"
git push origin main          # push the branch only
git push origin v0.3.0a2     # push the single approved tag
```

Then create the release on GitHub from that tag, mark it **pre-release**, and paste the
release notes from `docs/RELEASE_NOTES.md` (dated sections only; do not edit historical
entries).

## Repository hygiene checks before publishing

- `git grep -I -n -E '/Users/|/home/' $(git rev-list --all)` → must be empty
  (CI enforces a local-path scan; secrets are scanned with gitleaks).
- Frozen benchmark datasets: `uv run python scripts/verify_metrics.py` → OK.
- Public file inventory: everything tracked here is intended to be public. Internal
  development reports and agent tooling notes are not part of this repository.

## Repository settings (owner, manual)

Description, topics, social preview, Dependabot, secret scanning, push protection and
private vulnerability reporting are configured in GitHub settings — see
`docs/SECURITY_SETTINGS.md` for the checklist and current status.
