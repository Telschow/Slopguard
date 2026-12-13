# Publication procedure (for owner review — NOT executed)

Nothing here has been run against any remote. The original development repository (all commits,
tags, `docs/archive/` with negative results) is preserved untouched, plus a local bundle backup.

## 0. Backup (done locally, recoverable)

```bash
git bundle create slopguard-backup-$(date +%Y%m%d).bundle --all   # verify: git bundle verify <file>
```

## 1. Sanitized public release candidate (built locally, original untouched)

```bash
# fresh mirror clone, then rewrite ONLY the copy:
git clone --mirror <local-path-to-dev-repo> slopguard-public.git && cd slopguard-public.git
uvx git-filter-repo --force \
  --invert-paths \
  --path docs/archive --path docs/agents \
  --path docs/AUDIT.md --path docs/EVAL_AUDIT.md \
  --path docs/PHASE3-5_DELIVERY.md --path docs/VALUE_VALIDATION_DELIVERY.md \
  --replace-text <(printf '$HOME/<project>/==>\n$HOME==>/home/<user>\n')  # scrub local paths
# verify: git rev-list --objects --all | wc -l ; git grep -c -E '/Users/[a-z]|/home/[a-z]' $(git rev-list --all)  # must be 0
# verify: docs/archive absent from every reachable commit; run the acceptance gate on this candidate
```

Meaningful engineering commits are preserved (full message history); internal development
artifacts (phase reports, agent tooling notes, historical absolute paths) are absent from the
candidate's reachable history. The pre-move paths (`docs/AUDIT.md` etc.) are removed from all
commits as well; their content survives in the original repo and bundle, and the go/no-go
substance is carried publicly in `docs/RELEASE_NOTES.md`.

## 2. Review checklist before publishing

- [ ] Owner approves license → copy `docs/proposed-licenses/APACHE-2.0.txt` to `LICENSE`
      (ADR-0006; update README §License status and THIRD_PARTY_NOTICES.md accordingly).
- [ ] Run the full acceptance gate on the sanitized candidate (see `docs/RELEASE_AUDIT.md`).
- [ ] Confirm the candidate's README screenshot renders (`docs/screenshots/queue.png`).
- [ ] Confirm no secrets/paths: `git grep -I -n -E '/Users/|/home/' $(git rev-list --all)` → empty.

## 3. Publication commands (owner executes; not run here)

```bash
git init --bare Slopguard.git            # or create the GitHub repo Telschow/Slopguard empty
cd slopguard-public.git
git push --mirror <public-remote-url>     # only after license + visibility decisions
git -C <dev-repo> tag v0.3.0a1             # recommended tag on the candidate head
# GitHub settings: description "Local-first, observe-only AI attention firewall for your inbox"
# topics: email, spam-filter, phishing-detection, llm, privacy, local-first, fastapi,
#         open-source, accessibility, i18n, security
# social preview: 1280x640 crop of docs/screenshots/queue.png on the pine-green (#1d6f4f) brand background
```

## 4. Recommended release metadata

- Tag: `v0.3.0a1` · Title: "Public preview — attention queue" · version in code: `0.3.0a1`
- Mark as **pre-release** on GitHub.
- Release notes body: `docs/RELEASE_NOTES.md`.
