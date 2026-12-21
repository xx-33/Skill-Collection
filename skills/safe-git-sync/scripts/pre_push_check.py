#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Zero-dependency Git pre-commit / pre-push safety auditor (Python stdlib only).

Checks:
  1. Current branch & remote URLs
  2. Effective Git author name/email (flags non-noreply emails when --public is set)
  3. Dangerous staged filenames (.env, *.bak, *.key, *.pem, *.keystore, *.sqlite, __pycache__, etc.)
  4. Secret / credential / private-IP regex patterns in staged diff & unpushed commits
     (supports inline `pre-push-ignore` comment allowlist for documented placeholders)

Exits with code 0 if clean, code 2 if any blocking issues are found.

Usage:
  python pre_push_check.py --repo . --public
  python pre_push_check.py --repo /path/to/repo
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path


def configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


DANGEROUS_FILE_RE = re.compile(
    r"(?i)(?:^|/)(?:\.env(?:\..+)?|config\.local\..+|.*\.bak|.*\.pem|.*\.key|.*\.p8|.*\.p12|.*\.pfx|"
    r".*\.jks|.*\.keystore|.*\.sqlite3?|.*\.db|id_rsa(?:\.pub)?|id_ed25519(?:\.pub)?|"
    r"credentials\.ya?ml|secrets?\.(?:json|ya?ml)|\.ds_store|thumbs\.db|__pycache__/.*)$"
)

SECRET_PATTERNS = [
    ("OpenAI/Relay API key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")),
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}")),
    ("Slack token", re.compile(r"\bxox[bpars]-[A-Za-z0-9-]{10,}")),
    ("npm token", re.compile(r"\bnpm_[A-Za-z0-9]{20,}")),
    ("PyPI token", re.compile(r"\bpypi-[A-Za-z0-9_-]{20,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}")),
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Tencent Cloud SecretId", re.compile(r"\bAKID[0-9A-Za-z]{16,}\b")),
    ("Alibaba Cloud AccessKeyId", re.compile(r"\bLTAI[0-9A-Za-z]{12,}\b")),
    ("Private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("JWT token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    (
        "Hardcoded password/secret assignment",
        re.compile(r"""(?i)\b(?:password|passwd|api_secret|client_secret)\s*[:=]\s*['"][^'"\s]{6,}['"]"""),
    ),
]

PRIVATE_IP_RE = re.compile(
    r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b"
)


def run_git(repo: Path, *args: str):
    proc = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def scan_added_lines(diff_text: str, check_private_ip: bool):
    findings = []
    cur_file = "(unknown)"
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            cur_file = line[6:]
            continue
        if not line.startswith("+") or line.startswith("+++"):
            continue
        content = line[1:]
        if "pre-push-ignore" in content:
            continue
        for label, pat in SECRET_PATTERNS:
            if pat.search(content):
                findings.append((cur_file, label, content.strip()[:90]))
        if check_private_ip and PRIVATE_IP_RE.search(content):
            if not re.search(r"\b(?:192\.168\.[01]\.[01]|10\.0\.0\.1)\b", content):
                findings.append((cur_file, "Private/internal IP address", content.strip()[:90]))
    return findings


def main():
    configure_stdio()
    parser = argparse.ArgumentParser(description="Safe Git pre-commit & pre-push security/identity auditor.")
    parser.add_argument("--repo", default=".", help="Path to Git repository (default: current directory)")
    parser.add_argument("--public", action="store_true", help="Enforce strict public-repo checks (noreply email + internal IP scan)")
    args = parser.parse_args()

    repo = Path(args.repo).resolve()
    rc, top, err = run_git(repo, "rev-parse", "--show-toplevel")
    if rc != 0:
        print(f"[error] Not a git repository: {repo} ({err})", file=sys.stderr)
        sys.exit(1)

    _, branch, _ = run_git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    _, remotes, _ = run_git(repo, "remote", "-v")
    _, uname, _ = run_git(repo, "config", "user.name")
    _, uemail, _ = run_git(repo, "config", "user.email")

    print("# Safe Git Pre-Push Audit")
    print(f"- Repo:   `{top}`")
    print(f"- Branch: `{branch}`")
    print(f"- Author: `{uname} <{uemail}>`")
    if remotes:
        first_remote = remotes.splitlines()[0]
        print(f"- Remote: `{first_remote}`")
    print()

    issues = []
    warnings = []

    if args.public:
        if not uemail or "noreply" not in uemail.lower():
            issues.append(
                f"Author email `{uemail}` is not a noreply address. For public repos, set a local anonymous identity: "
                f"`git config user.name \"<handle>\" && git config user.email \"<handle>@users.noreply.github.com\"`."
            )

    _, staged_names_raw, _ = run_git(repo, "diff", "--cached", "--name-only")
    staged_files = [f.strip() for f in staged_names_raw.splitlines() if f.strip()]
    for f in staged_files:
        if DANGEROUS_FILE_RE.search(f):
            issues.append(f"Dangerous/sensitive file staged: `{f}` (unstage with `git reset HEAD -- \"{f}\"`)")

    _, staged_diff, _ = run_git(repo, "diff", "--cached", "-U0")
    for fn, label, snippet in scan_added_lines(staged_diff, args.public):
        issues.append(f"[Staged] `{fn}` matched **{label}**: `{snippet}`")

    # Prefer @{upstream}; fall back to origin/<branch> if it exists
    compare_ref = ""
    rc_up, upstream, _ = run_git(repo, "rev-parse", "--abbrev-ref", "@{upstream}")
    if rc_up == 0 and upstream:
        compare_ref = upstream
    elif branch and branch != "HEAD":
        rc_or, _, _ = run_git(repo, "rev-parse", "--verify", f"origin/{branch}")
        if rc_or == 0:
            compare_ref = f"origin/{branch}"

    if compare_ref:
        _, unpushed_diff, _ = run_git(repo, "diff", f"{compare_ref}..HEAD", "-U0")
        for fn, label, snippet in scan_added_lines(unpushed_diff, args.public):
            issues.append(f"[Unpushed commit] `{fn}` matched **{label}**: `{snippet}`")
        _, unpushed_authors, _ = run_git(repo, "log", f"{compare_ref}..HEAD", "--format=%h %an <%ae>")
        if args.public and unpushed_authors:
            for row in unpushed_authors.splitlines():
                if "noreply" not in row.lower():
                    issues.append(f"[Unpushed commit author] Non-noreply author found: `{row}`")
    else:
        warnings.append("No upstream tracking branch or matching origin/<branch> found; skipped unpushed commit diff scan.")

    if warnings:
        print("## Warnings")
        for w in warnings:
            print(f"- {w}")
        print()

    if issues:
        print("## BLOCKED — Issues Found")
        for it in issues:
            print(f"- {it}")
        sys.exit(2)

    print("## PASS")
    print(f"- Staged files checked: {len(staged_files)}")
    print("- No sensitive filenames, secret patterns, or identity issues detected.")


if __name__ == "__main__":
    main()
