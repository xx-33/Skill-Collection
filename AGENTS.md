# Agent Instructions for Skill-Collection

Before editing, adding, deleting, or pushing anything in this repository, you
**MUST** read and strictly follow the **"操作前必读准则与提交维护规范"** section
in [README.md](./README.md).

## Non-Negotiable Quick Checklist
1. **Sync first**: run `git fetch origin` and check `git status --short --branch` before editing (multiple AI tools collaborate on this repo).
2. **Public-only hygiene**: never commit secrets, real names, corporate emails, internal IPs, or personal/non-public skills here (use a separate private repo for those).
3. **Anonymous Git author**: ensure repo-local `user.name` is `xx-33` and `user.email` is `223436141+xx-33@users.noreply.github.com` before every commit.
4. **Verify before commit**: bump `version:` in `SKILL.md` frontmatter and log changes in `CHANGELOG.md`, syntax-check any modified script in `scripts/`, update the `README.md` catalog table & total count, and run `python skills/safe-git-sync/scripts/pre_push_check.py --repo . --public`.
5. **True erasure for removed sensitive items**: if removing leaked secrets or non-public skills from this public repo, never leave them recoverable in old Git commits—get user confirmation, scrub history, verify zero remaining Git objects, and force-push.
