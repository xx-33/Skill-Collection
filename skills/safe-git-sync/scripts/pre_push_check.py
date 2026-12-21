#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Zero-dependency Git pre-commit / pre-push safety auditor (Python stdlib only).

Checks:
  1. Target branch / remote URLs / push refs (supports Git pre-push hook stdin)
  2. Effective Git author & committer name/email (flags non-noreply emails when --public is set)
  3. Dangerous filenames in staged changes and/or unpushed commits (.env, *.bak, *.key, *.pem,
     *.keystore, *.sqlite, credentials.json, .envrc, etc., while allowing .env.example/.sample/.template/.dist;
     uses `-c core.quotepath=false` and `-z` NUL-delimited parsing so non-ASCII/Chinese filenames cannot bypass)
  4. Secret / credential / DB URL / webhook / private-IP regex patterns in staged diff & every unpushed commit
     (covers brand-new repos, first push, non-current branch push, and pushing to a second new remote;
     supports inline `pre-push-ignore` comment allowlist for documented placeholders)

Exits with code 0 if clean, code 2 if any blocking issues are found, code 1 on usage/git errors.

Usage:
  py pre_push_check.py --repo . --public
  py pre_push_check.py --repo . --mode staged --public
  py pre_push_check.py --repo . --mode push --remote origin --refs-stdin --public
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path


ZERO_SHA = "0" * 40


def configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


SAFE_FILE_RE = re.compile(r"(?i)(?:^|/)\.env\.(?:example|sample|template|dist)$")

DANGEROUS_FILE_RE = re.compile(
    r"(?i)(?:^|/)(?:\.env(?:\..+)?|\.envrc|config\.local\..+|.*\.bak|.*\.pem|.*\.key|.*\.p8|.*\.p12|.*\.pfx|"
    r".*\.jks|.*\.keystore|.*\.ppk|.*\.kdbx|.*\.ovpn|.*\.tfstate(?:\.backup)?|.*\.tfvars|"
    r"\.npmrc|\.pypirc|\.netrc|.*\.sqlite3?|.*\.db|"
    r"id_(?:rsa|dsa|ecdsa|ed25519)(?:\.pub)?|"
    r"credentials\.(?:json|ya?ml)|service[-_]account.*\.json|google-services\.json|"
    r"secrets?\.(?:json|ya?ml)|\.ds_store|thumbs\.db|__pycache__/.*)$"
)

PLACEHOLDER_IPS = {"192.168.0.0", "192.168.0.1", "192.168.1.0", "192.168.1.1", "10.0.0.1"}

SECRET_PATTERNS = [
    ("OpenAI/Anthropic/Relay API key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")),
    ("Stripe live key", re.compile(r"\b(?:sk|rk)_live_[A-Za-z0-9]{16,}")),
    ("GitHub token", re.compile(r"\b(?:(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")),
    ("GitLab token", re.compile(r"\bglpat-[A-Za-z0-9_-]{16,}")),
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
    (
        "Database URL with credentials",
        re.compile(r"\b(?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|redis|amqp)://[^/\s:@'\"`]+:[^/\s@'\"`]+@"),
    ),
    (
        "Private key block",
        re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED |PGP )?PRIVATE KEY(?: BLOCK)?-----"),
    ),
    ("JWT token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    (
        "Bearer token literal",
        re.compile(r"(?i)\bAuthorization['\"]?\s*[:=]\s*['\"]?Bearer\s+(?!<|\$|your[-_]|example|placeholder|xxx|\*\*\*)([A-Za-z0-9._+/=-]{20,})"),
    ),
    (
        "Hardcoded secret assignment",
        re.compile(
            r"""(?i)\b(?:password|passwd|api[_-]?key|api[_-]?secret|client[_-]?secret|access[_-]?token|auth[_-]?token)\s*[:=]\s*['"](?!your[-_]|example|placeholder|dummy|mock|change[-_]?me|<|\$|\*\*\*|xxx)[^'"\s]{6,}['"]"""
        ),
    ),
    (
        "Unquoted .env secret assignment",
        re.compile(
            r"""^\s*(?:export\s+)?(?:[A-Z0-9_]*_)?(?:PASSWORD|PASSWD|SECRET|API_KEY|ACCESS_TOKEN|AUTH_TOKEN|PRIVATE_KEY)(?:_(?:KEY|TOKEN|SECRET|VALUE|[0-9]+))?=(?!<|\$|your[-_]|example|placeholder|change[-_]?me|xxx|\*\*\*|true\b|false\b|none\b)[^\s'"#()]{6,}\s*$"""
        ),
    ),
]

PRIVATE_IP_RE = re.compile(
    r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b"
)


def is_dangerous_file(path_str: str) -> bool:
    norm = path_str.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    if SAFE_FILE_RE.search(norm):
        return False
    return bool(DANGEROUS_FILE_RE.search(norm))


def run_git(repo: Path, *args: str, strip: bool = True):
    cmd = ["git", "-c", "core.quotepath=false", *args]
    proc = subprocess.run(
        cmd,
        cwd=str(repo),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = proc.stdout.strip() if strip else proc.stdout
    return proc.returncode, out, proc.stderr.strip()


def split_nul_paths(raw: str):
    return [p for p in raw.split("\x00") if p]


def scan_added_lines(diff_text: str, check_private_ip: bool):
    findings = []
    seen = set()
    cur_file = "(unknown)"
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            cur_file = line[6:]
            continue
        if line.startswith("+++ ") and not line.startswith("+++ /dev/null"):
            cur_file = line[4:]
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
        if check_private_ip:
            for ip_m in PRIVATE_IP_RE.finditer(content):
                if ip_m.group(0) in PLACEHOLDER_IPS:
                    continue
                key = (cur_file, "Private/internal IP address", snippet)
                if key not in seen:
                    seen.add(key)
                    findings.append(key)
                break
    return findings


def resolve_commit_ranges(repo: Path, branch: str, remote_name: str, refs_stdin: bool):
    """Return list of (range_desc, git_log_range_args)."""
    ranges = []
    if refs_stdin:
        raw_lines = [ln.strip() for ln in sys.stdin.read().splitlines() if ln.strip()]
        if not raw_lines:
            return ranges
        target_remote = (remote_name or "origin").strip()
        for ln in raw_lines:
            parts = ln.split()
            if len(parts) != 4:
                continue
            local_ref, local_sha, remote_ref, remote_sha = parts
            if local_sha == ZERO_SHA:
                continue  # deleting remote ref
            rc_c, commit_sha, _ = run_git(repo, "rev-parse", "--verify", f"{local_sha}^{{commit}}")
            if rc_c != 0 or not commit_sha:
                continue  # non-commit tag/blob
            if remote_sha != ZERO_SHA:
                rc_r, _, _ = run_git(repo, "cat-file", "-e", f"{remote_sha}^{{commit}}")
                if rc_r == 0:
                    ranges.append((f"{remote_ref}: {remote_sha[:7]}..{commit_sha[:7]}", [f"{remote_sha}..{commit_sha}"]))
                    continue
            ranges.append(
                (f"{local_ref} -> {target_remote}/{remote_ref}", [commit_sha, "--not", f"--remotes={target_remote}"])
            )
        return ranges

    rc_head, _, _ = run_git(repo, "rev-parse", "--verify", "HEAD")
    if rc_head != 0:
        return ranges

    if remote_name:
        if branch and branch != "HEAD":
            rc_rm, _, _ = run_git(repo, "rev-parse", "--verify", f"{remote_name}/{branch}")
            if rc_rm == 0:
                return [(f"{remote_name}/{branch}..HEAD", [f"{remote_name}/{branch}..HEAD"])]
        return [(f"HEAD --not --remotes={remote_name}", ["HEAD", "--not", f"--remotes={remote_name}"])]

    rc_up, upstream, _ = run_git(repo, "rev-parse", "--abbrev-ref", "@{upstream}")
    if rc_up == 0 and upstream:
        return [(f"{upstream}..HEAD", [f"{upstream}..HEAD"])]
    if branch and branch != "HEAD":
        rc_or, _, _ = run_git(repo, "rev-parse", "--verify", f"origin/{branch}")
        if rc_or == 0:
            return [(f"origin/{branch}..HEAD", [f"origin/{branch}..HEAD"])]
    return [("HEAD --not --remotes (new branch / initial push)", ["HEAD", "--not", "--remotes"])]


def main():
    configure_stdio()
    parser = argparse.ArgumentParser(description="Safe Git pre-commit & pre-push security/identity auditor.")
    parser.add_argument("--repo", default=".", help="Path to Git repository (default: current directory)")
    parser.add_argument("--public", action="store_true", help="Enforce strict public-repo checks (noreply email + internal IP scan)")
    parser.add_argument(
        "--mode",
        choices=["all", "staged", "push"],
        default="all",
        help="Scan scope: 'staged' (for pre-commit), 'push' (for pre-push), or 'all' (default)",
    )
    parser.add_argument("--remote", default="", help="Target remote name (ensures pushes to a second new remote are scanned)")
    parser.add_argument("--refs-stdin", action="store_true", help="Read Git pre-push hook ref tuples from stdin")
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
    print(f"- Mode:   `{args.mode}`")
    print(f"- Branch: `{branch}`")
    print(f"- Author: `{uname} <{uemail}>`")
    if cemail and cemail != uemail:
        print(f"- Committer Email: `{cemail}`")
    if remotes:
        first_remote = remotes.splitlines()[0]
        print(f"- Remote: `{first_remote}`")
    print()

    issues = []
    staged_count = 0
    ranges_checked = 0

    if args.public:
        if not uemail or "noreply" not in uemail.lower():
            issues.append(
                f"Author email `{uemail}` is not a noreply address. For public repos, set a local anonymous identity: "
                f"`git config user.name \"<handle>\" && git config user.email \"<id>+<handle>@users.noreply.github.com\"`."
            )
        if cemail and "noreply" not in cemail.lower() and cemail != uemail:
            issues.append(f"Committer email `{cemail}` (via GIT_COMMITTER_EMAIL/config) is not a noreply address.")

    if args.mode in ("all", "staged"):
        _, staged_names_raw, _ = run_git(
            repo, "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR", strip=False
        )
        staged_files = split_nul_paths(staged_names_raw)
        staged_count = len(staged_files)
        for f in staged_files:
            if is_dangerous_file(f):
                issues.append(f"Dangerous/sensitive file staged: `{f}` (unstage with `git reset HEAD -- \"{f}\"`)")

        _, staged_diff, _ = run_git(
            repo,
            "-c",
            "diff.noprefix=false",
            "-c",
            "diff.mnemonicPrefix=false",
            "diff",
            "--cached",
            "-U0",
            "--no-ext-diff",
            "--no-textconv",
            "--no-color",
        )
        for fn, label, snippet in scan_added_lines(staged_diff, args.public):
            issues.append(f"[Staged] `{fn}` matched **{label}**: `{snippet}`")

    if args.mode in ("all", "push"):
        ranges = resolve_commit_ranges(repo, branch, args.remote, args.refs_stdin)
        ranges_checked = len(ranges)
        for range_desc, range_args in ranges:
            _, unpushed_files_raw, _ = run_git(
                repo,
                "log",
                *range_args,
                "--name-only",
                "-z",
                "--diff-filter=ACMR",
                "--format=",
                strip=False,
            )
            seen_unpushed_files = set()
            for f in split_nul_paths(unpushed_files_raw):
                f = f.lstrip("\r\n")
                if f and f not in seen_unpushed_files:
                    seen_unpushed_files.add(f)
                    if is_dangerous_file(f):
                        issues.append(f"[Unpushed commit: {range_desc}] Dangerous/sensitive file committed: `{f}`")

            _, unpushed_diff, _ = run_git(
                repo,
                "-c",
                "diff.noprefix=false",
                "-c",
                "diff.mnemonicPrefix=false",
                "log",
                *range_args,
                "-p",
                "-U0",
                "--no-ext-diff",
                "--no-textconv",
                "--format=",
                "--no-color",
            )
            for fn, label, snippet in scan_added_lines(unpushed_diff, args.public):
                issues.append(f"[Unpushed commit: {range_desc}] `{fn}` matched **{label}**: `{snippet}`")

            if args.public:
                _, unpushed_ident, _ = run_git(
                    repo, "log", *range_args, "--format=%h%x1f%an <%ae>%x1f%cn <%ce>"
                )
                for row in unpushed_ident.splitlines():
                    if not row.strip():
                        continue
                    parts = row.split("\x1f")
                    if len(parts) != 3:
                        continue
                    sha, author_id, committer_id = parts
                    if "noreply" not in author_id.lower():
                        issues.append(f"[Unpushed commit author] Non-noreply author in `{sha}`: `{author_id}`")
                    if "noreply" not in committer_id.lower():
                        issues.append(f"[Unpushed commit committer] Non-noreply committer in `{sha}`: `{committer_id}`")

    if issues:
        print("## BLOCKED — Issues Found")
        for it in issues:
            print(f"- {it}")
        sys.exit(2)

    print("## PASS")
    if args.mode in ("all", "staged"):
        print(f"- Staged files checked: {staged_count}")
    if args.mode in ("all", "push"):
        print(f"- Commit ranges checked: {ranges_checked}")
    print("- No sensitive filenames, secret patterns, or identity issues detected.")


if __name__ == "__main__":
    main()
