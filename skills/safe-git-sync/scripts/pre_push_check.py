#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Zero-dependency Git pre-commit / pre-push safety auditor (Python stdlib only).

Checks:
  1. Current branch & remote URLs
  2. Effective Git author & committer name/email (flags non-noreply emails when --public is set)
  3. Dangerous filenames in BOTH staged changes and unpushed commits (.env, *.bak, *.key, *.pem,
     *.keystore, *.sqlite, __pycache__, etc., while allowing .env.example/.sample/.template)
  4. Secret / credential / webhook / private-IP regex patterns in staged diff & every unpushed commit
     (covers brand-new repos / first push via `HEAD --not --remotes`, and supports inline
     `pre-push-ignore` comment allowlist for documented placeholders)

Exits with code 0 if clean, code 2 if any blocking issues are found.

Usage:
  python pre_push_check.py --repo . --public
  python pre_push_check.py --repo /path/to/repo
"""

import argparse
import os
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


SAFE_FILE_RE = re.compile(r"(?i)(?:^|/)\.env\.(?:example|sample|template|dist)$")

DANGEROUS_FILE_RE = re.compile(
    r"(?i)(?:^|/)(?:\.env(?:\..+)?|config\.local\..+|.*\.bak|.*\.pem|.*\.key|.*\.p8|.*\.p12|.*\.pfx|"
    r".*\.jks|.*\.keystore|.*\.sqlite3?|.*\.db|id_rsa(?:\.pub)?|id_ed25519(?:\.pub)?|"
    r"credentials\.ya?ml|secrets?\.(?:json|ya?ml)|\.ds_store|thumbs\.db|__pycache__/.*)$"
)

SECRET_PATTERNS = [
    ("OpenAI/Relay API key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")),
    ("GitHub token", re.compile(r"\b(?:(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")),
    ("HuggingFace token", re.compile(r"\bhf_[A-Za-z0-9]{20,}")),
    ("Slack token", re.compile(r"\bxox[bpars]-[A-Za-z0-9-]{10,}")),
    ("npm token", re.compile(r"\bnpm_[A-Za-z0-9]{20,}")),
    ("PyPI token", re.compile(r"\bpypi-[A-Za-z0-9_-]{20,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}")),
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Tencent Cloud SecretId", re.compile(r"\bAKID[0-9A-Za-z]{16,}\b")),
    ("Alibaba Cloud AccessKeyId", re.compile(r"\bLTAI[0-9A-Za-z]{12,}\b")),
    (
        "Chat webhook URL",
        re.compile(
            r"https://(?:open\.feishu\.cn/open-apis/bot/v2/hook/|"
            r"oapi\.dingtalk\.com/robot/send\?access_token=|"
            r"qyapi\.weixin\.qq\.com/cgi-bin/webhook/send\?key=|"
            r"hooks\.slack\.com/services/)[A-Za-z0-9/_-]+"
        ),
    ),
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


def is_dangerous_file(path_str: str) -> bool:
    norm = path_str.replace("\\", "/")
    if SAFE_FILE_RE.search(norm):
        return False
    return bool(DANGEROUS_FILE_RE.search(norm))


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
    seen = set()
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
        snippet = content.strip()[:90]
        for label, pat in SECRET_PATTERNS:
            if pat.search(content):
                key = (cur_file, label, snippet)
                if key not in seen:
                    seen.add(key)
                    findings.append(key)
        if check_private_ip and PRIVATE_IP_RE.search(content):
            if not re.search(r"\b(?:192\.168\.[01]\.[01]|10\.0\.0\.1)\b", content):
                key = (cur_file, "Private/internal IP address", snippet)
                if key not in seen:
                    seen.add(key)
                    findings.append(key)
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
    _, cfg_name, _ = run_git(repo, "config", "user.name")
    _, cfg_email, _ = run_git(repo, "config", "user.email")

    uname = (os.environ.get("GIT_AUTHOR_NAME") or cfg_name or "").strip()
    uemail = (os.environ.get("GIT_AUTHOR_EMAIL") or cfg_email or "").strip()
    cemail = (os.environ.get("GIT_COMMITTER_EMAIL") or cfg_email or "").strip()

    print("# Safe Git Pre-Push Audit")
    print(f"- Repo:   `{top}`")
    print(f"- Branch: `{branch}`")
    print(f"- Author: `{uname} <{uemail}>`")
    if cemail and cemail != uemail:
        print(f"- Committer Email: `{cemail}`")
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
                f"`git config user.name \"<handle>\" && git config user.email \"<id>+<handle>@users.noreply.github.com\"`."
            )
        if cemail and "noreply" not in cemail.lower() and cemail != uemail:
            issues.append(f"Committer email `{cemail}` (via GIT_COMMITTER_EMAIL/config) is not a noreply address.")

    _, staged_names_raw, _ = run_git(repo, "diff", "--cached", "--name-only", "--diff-filter=ACMR")
    staged_files = [f.strip() for f in staged_names_raw.splitlines() if f.strip()]
    for f in staged_files:
        if is_dangerous_file(f):
            issues.append(f"Dangerous/sensitive file staged: `{f}` (unstage with `git reset HEAD -- \"{f}\"`)")

    _, staged_diff, _ = run_git(repo, "diff", "--cached", "-U0")
    for fn, label, snippet in scan_added_lines(staged_diff, args.public):
        issues.append(f"[Staged] `{fn}` matched **{label}**: `{snippet}`")

    # Inspect unpushed commits if HEAD exists:
    # 1) @{upstream}..HEAD -> 2) origin/<branch>..HEAD -> 3) HEAD --not --remotes (catches first push / new branch)
    rc_head, _, _ = run_git(repo, "rev-parse", "--verify", "HEAD")
    if rc_head == 0:
        range_args = []
        range_desc = ""
        rc_up, upstream, _ = run_git(repo, "rev-parse", "--abbrev-ref", "@{upstream}")
        if rc_up == 0 and upstream:
            range_args = [f"{upstream}..HEAD"]
            range_desc = range_args[0]
        elif branch and branch != "HEAD":
            rc_or, _, _ = run_git(repo, "rev-parse", "--verify", f"origin/{branch}")
            if rc_or == 0:
                range_args = [f"origin/{branch}..HEAD"]
                range_desc = range_args[0]
        if not range_args:
            range_args = ["HEAD", "--not", "--remotes"]
            range_desc = "HEAD --not --remotes (new branch / initial push)"

        _, unpushed_files_raw, _ = run_git(repo, "log", *range_args, "--name-only", "--diff-filter=ACMR", "--format=")
        seen_unpushed_files = set()
        for line in unpushed_files_raw.splitlines():
            f = line.strip()
            if f and f not in seen_unpushed_files:
                seen_unpushed_files.add(f)
                if is_dangerous_file(f):
                    issues.append(f"[Unpushed commit: {range_desc}] Dangerous/sensitive file committed: `{f}`")

        _, unpushed_diff, _ = run_git(repo, "log", *range_args, "-p", "-U0", "--format=", "--no-color")
        for fn, label, snippet in scan_added_lines(unpushed_diff, args.public):
            issues.append(f"[Unpushed commit] `{fn}` matched **{label}**: `{snippet}`")

        if args.public:
            _, unpushed_ident, _ = run_git(repo, "log", *range_args, "--format=%h|%an <%ae>|%cn <%ce>")
            for row in unpushed_ident.splitlines():
                parts = row.split("|")
                if len(parts) != 3:
                    continue
                sha, author_id, committer_id = parts
                if "noreply" not in author_id.lower():
                    issues.append(f"[Unpushed commit author] Non-noreply author in `{sha}`: `{author_id}`")
                if "noreply" not in committer_id.lower():
                    issues.append(f"[Unpushed commit committer] Non-noreply committer in `{sha}`: `{committer_id}`")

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
