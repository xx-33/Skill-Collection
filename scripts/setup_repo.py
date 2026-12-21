#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
One-command local contributor setup for Skill-Collection:
  1. Configures repo-local anonymous Git identity (`xx-33` noreply email)
  2. Points `core.hooksPath` to `.githooks` so `pre_push_check.py --public`
     runs automatically before every commit and push on this machine.

Usage:
  py scripts/setup_repo.py
"""

import os
import stat
import subprocess
import sys
from pathlib import Path


ANON_NAME = "xx-33"
ANON_EMAIL = "223436141+xx-33@users.noreply.github.com"


def run_git(repo: Path, *args: str):
    proc = subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def main():
    repo_root = Path(__file__).resolve().parent.parent
    run_git(repo_root, "config", "user.name", ANON_NAME)
    run_git(repo_root, "config", "user.email", ANON_EMAIL)
    run_git(repo_root, "config", "core.hooksPath", ".githooks")

    if os.name != "nt":
        for hook in (repo_root / ".githooks").glob("*"):
            if hook.is_file():
                hook.chmod(hook.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    print(f"Configured Skill-Collection at {repo_root}:")
    print(f"  user.name      = {run_git(repo_root, 'config', 'user.name')}")
    print(f"  user.email     = {run_git(repo_root, 'config', 'user.email')}")
    print(f"  core.hooksPath = {run_git(repo_root, 'config', 'core.hooksPath')}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[error] {exc}", file=sys.stderr)
        sys.exit(1)
