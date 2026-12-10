#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Read-only Windows disk space & heavy directory auditor.

Reports drive free/used space and scans common high-growth user/AppData/cache
directories to help produce an A/B/C/D cleanup & junction-migration checklist.
Makes zero filesystem modifications.

Usage:
  python audit_disk_usage.py --drive C --top 20
"""

import argparse
import os
import shutil
from pathlib import Path


def dir_size_bytes(path: Path, max_depth: int = 8) -> int:
    total = 0
    stack = [(str(path), 0)]
    while stack:
        cur, depth = stack.pop()
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    try:
                        # Do not follow symlinks/junctions (avoids double counting migrated dirs)
                        if entry.is_symlink():
                            continue
                        if entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                        elif entry.is_dir(follow_symlinks=False) and depth < max_depth:
                            # Skip Windows directory junctions / reparse points
                            st = entry.stat(follow_symlinks=False)
                            if getattr(st, "st_file_attributes", 0) & 0x0400:
                                continue
                            stack.append((entry.path, depth + 1))
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def is_reparse_point(path: Path) -> bool:
    try:
        st = os.lstat(str(path))
        return bool(getattr(st, "st_file_attributes", 0) & 0x0400) or path.is_symlink()
    except OSError:
        return False


def fmt_gb(num_bytes: int) -> str:
    return f"{num_bytes / (1024 ** 3):.2f} GB"


def main():
    parser = argparse.ArgumentParser(description="Read-only Windows disk usage & heavy-folder auditor.")
    parser.add_argument("--drive", default="C", help="Drive letter to inspect (default: C)")
    parser.add_argument("--top", type=int, default=20, help="Number of largest directories to list (default: 20)")
    parser.add_argument("--min-mb", type=int, default=100, help="Only show directories >= N MB (default: 100)")
    args = parser.parse_args()

    drive_root = f"{args.drive.rstrip(':\\/')}:\\"
    try:
        usage = shutil.disk_usage(drive_root)
        pct = (usage.used / usage.total * 100.0) if usage.total else 0.0
        print(f"# Disk Audit: {drive_root}")
        print(
            f"- Total: **{fmt_gb(usage.total)}** | Used: **{fmt_gb(usage.used)}** ({pct:.1f}%) | "
            f"Free: **{fmt_gb(usage.free)}**\n"
        )
    except OSError as e:
        print(f"[warn] Could not read disk usage for {drive_root}: {e}\n")

    home = Path.home()
    scan_parents = [
        ("User Home", home),
        ("AppData\\Local", Path(os.environ.get("LOCALAPPDATA", str(home / "AppData" / "Local")))),
        ("AppData\\Roaming", Path(os.environ.get("APPDATA", str(home / "AppData" / "Roaming")))),
    ]

    min_bytes = args.min_mb * 1024 * 1024
    results = []
    junctions = []

    for group, parent in scan_parents:
        if not parent.exists() or not parent.is_dir():
            continue
        try:
            for child in parent.iterdir():
                if not child.is_dir():
                    continue
                if child.name.lower() == "appdata" and parent == home:
                    continue
                if is_reparse_point(child):
                    try:
                        target = os.path.realpath(str(child))
                    except OSError:
                        target = "(unknown)"
                    junctions.append((str(child), target))
                    continue
                sz = dir_size_bytes(child)
                if sz >= min_bytes:
                    results.append((sz, group, str(child)))
        except OSError:
            continue

    results.sort(key=lambda x: x[0], reverse=True)
    print(f"## Largest Local Directories (>= {args.min_mb} MB, excluding junctions)")
    print("| # | Size | Area | Path |")
    print("| :---: | :---: | :--- | :--- |")
    for idx, (sz, group, p) in enumerate(results[: args.top], start=1):
        print(f"| {idx} | {fmt_gb(sz)} | {group} | `{p}` |")

    if junctions:
        print("\n## Already Migrated (Junctions / Symlinks Detected)")
        for src, dst in junctions:
            print(f"- `{src}` -> `{dst}`")


if __name__ == "__main__":
    main()
