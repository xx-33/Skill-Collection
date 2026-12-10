---
name: safe-git-sync
version: 1.0.0
description: >-
  Bidirectional safe Git synchronization covering both safe pull (preserving
  local uncommitted environment config files when remote modifies or blanks
  them) and safe commit/push (blocking leaked secrets, local config files,
  mismatched author identity, wrong remote/branch, and accidental force-push).
  Use this skill whenever `git pull` fails due to local config conflicts, when
  merging remote schema changes into local configs, or before committing and
  pushing changes to any public or shared Git repository. Skip for read-only
  `git status`/`git log` inspection.
---

# Safe Git Sync (Safe Pull + Safe Commit & Push)

A complete two-way safety discipline for Git repositories:
- **Part 1 — Safe Pull**: pull remote updates without losing local environment
  configs (endpoints, local settings) or breaking on locked log files / hanging
  credential helpers.
- **Part 2 — Safe Commit & Push**: prevent leaking secrets, staging local
  config/temp files, exposing personal/work Git author identity on public repos,
  or accidentally force-pushing.

---

## Part 1: Safe Pull (Keep Local Environment Config)

Use this flow when `git pull` fails with (or pre-flight shows)
`Your local changes would be overwritten by merge` **and**
`git log --oneline origin/<branch>..HEAD` is empty (no unpushed local commits;
if unpushed commits exist, stop and switch to commit/stash + rebase/merge).

### 1.1 Read-Only Reconnaissance
```bash
cd <repo>
git fetch origin
git log --oneline HEAD..origin/<branch>          # Commits behind remote
git log --oneline origin/<branch>..HEAD          # MUST be empty for reset flow
git diff --name-status HEAD...origin/<branch>    # Files modified remotely
git status --short                               # Uncommitted local files
git diff -- <config-file>                        # Local edits
git diff HEAD...origin/<branch> -- <config-file> # Remote edits
```

Classify overlapping files:
- **Local environment config** (`config.json`, `.env`, `application.yml`) → back up.
- **Logs / traces / CRLF-only diffs** → safe to discard.
- **Remote cleared values, no new keys** → restore backup after pull.
- **Remote added new non-empty keys/sections** → use recursive merge (Step 1.5)
  so new schema fields are kept alongside local values.

### 1.2 Verified Timestamped Backup
```bash
cp <config-file> "<config-file>.$(date +%Y%m%d).bak"
ls -la "<config-file>.$(date +%Y%m%d).bak"
```

### 1.3 Reset Conflicting Local Edits (Inform User First)
```bash
git checkout -- .
```
- **Locked runtime log file pitfall (Windows)**: if a running process locks a
  tracked log file (e.g. `logs/app.log`) and `git checkout -- .` / `reset --hard`
  fails with `unable to unlink old ...: Invalid argument`, exclude it:
  ```bash
  git checkout origin/<branch> -- . ':!logs/app.log'
  git update-ref HEAD origin/<branch>
  ```

### 1.4 Pull Remote Updates
```bash
git pull --ff-only
```
- **Credential-helper hang pitfall**: in non-interactive shells, disable GUI
  credential prompts:
  ```bash
  GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never git fetch origin
  ```
- **Specific stable cutoff** (optional):
  ```bash
  TARGET=$(git rev-list -1 --before="YYYY-MM-DD 00:00 +0800" origin/<branch>)
  git checkout "$TARGET" -- .
  git update-ref HEAD "$TARGET"
  ```

### 1.5 Restore or Recursively Merge Local Config
- No new remote keys: `cp "<config-file>.$(date +%Y%m%d).bak" <config-file>`.
- Remote added new JSON keys/sections:
  ```python
  import json

  with open("<config-file>.<YYYYMMDD>.bak", encoding="utf-8") as f:
      local_cfg = json.load(f)
  with open("<config-file>", encoding="utf-8") as f:
      remote_cfg = json.load(f)

  added_top = [k for k in remote_cfg if k not in local_cfg]

  def merge_missing(dst, src):
      for k, v in src.items():
          if k not in dst:
              dst[k] = v
          elif isinstance(v, dict) and isinstance(dst.get(k), dict):
              merge_missing(dst[k], v)
      return dst

  with open("<config-file>", "w", encoding="utf-8") as f:
      json.dump(merge_missing(local_cfg, remote_cfg), f, ensure_ascii=False, indent=2)
  print("Added top-level keys:", added_top)
  ```
- Verify the restored config parses cleanly and remind the user **never to stage
  or commit** that modified local config file.

---

## Part 2: Safe Commit & Push (Anti-Leak & Identity Guard)

Run this gate before **every** `git commit` and `git push`—especially on public
or team-shared repositories.

### 2.1 Stage Explicitly (Never Blind `git add .`)
- Stage only intentional target files (`git add <file1> <file2>`).
- Verify no local env configs (`.env`, `config.json`, `*.bak`), logs, caches
  (`__pycache__/`, `.DS_Store`, `Thumbs.db`), or huge binaries slipped into the
  index:
  ```bash
  git status --short
  ```
- If a local config file was accidentally staged, unstage it immediately without
  losing local edits: `git reset HEAD -- <config-file>`.

### 2.2 Run Automated Pre-Push Audit Script
Run the bundled zero-dependency checker [pre_push_check.py](./scripts/pre_push_check.py):

```bash
python scripts/pre_push_check.py --repo . --public
```
(Omit `--public` for private/internal corporate repos where work email is expected.)

What it verifies automatically:
1. **Remote & branch confirmation**: prints exact `origin` URL and target branch.
2. **Author / Committer identity check**: inspects effective `user.name` and
   `user.email`; warns or fails if a public repo is about to inherit a corporate
   email instead of a repo-local anonymous identity (e.g.,
   `git config user.name "<handle>"` and
   `git config user.email "<handle>@users.noreply.github.com"`).
3. **Dangerous filename check**: flags staged `.env*`, `*.bak`, `*.pem`,
   `*.key`, `*.keystore`, `*.p12`, `id_rsa*`, `__pycache__`, `.DS_Store`.
4. **Secret & private-data regex scan**: scans staged diff (`git diff --cached`)
   and unpushed commits (`origin/<branch>..HEAD`) for API keys (`sk-`, `ghp_`,
   `AIza`, `AKIA`, JWTs), `password=` assignments, and private RFC1918 IPs.

### 2.3 Commit, Inspect Log, and Push Safely
1. Commit with a clear message (e.g. Conventional Commits `<type>(<scope>): <subject>`).
2. Always inspect the actual commit author and file list before pushing:
   ```bash
   git log -1 --stat --format=fuller
   ```
3. Push without force by default:
   ```bash
   git push origin <branch>
   ```
4. **Force-push gate**: never run `git push --force` unless the user explicitly
   requests history rewriting (e.g. scrubbing an accidental leak). Always warn
   first, prefer `--force-with-lease` on shared branches, and verify remote state
   afterward.
