#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Read-only Windows disk space & heavy directory auditor.

Reports free/used space across all detected drives, scans high-growth
user/AppData/cache/system roots, shows core OS directories for full-disk
reconciliation, and notes any depth-cap / permission gaps.
Makes zero filesystem modifications.

Usage:
  python audit_disk_usage.py --drive C --top 20 --max-depth 8
"""

import argparse
import os
import shutil
import string
import sys
from pathlib import Path


def configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def dir_size_bytes(path: Path, max_depth: int = 8):
    total = 0
    truncated = False
    denied = 0
    stack = [(str(path), 0)]
    while stack:
        cur, depth = stack.pop()
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue
                        st = entry.stat(follow_symlinks=False)
                        if entry.is_file(follow_symlinks=False):
                            total += st.st_size
                        elif entry.is_dir(follow_symlinks=False):
                            if getattr(st, "st_file_attributes", 0) & 0x0400:
                                continue
                            if depth < max_depth:
                                stack.append((entry.path, depth + 1))
                            else:
                                truncated = True
                    except OSError:
                        denied += 1
        except OSError:
            denied += 1
    return total, truncated, denied


def is_reparse_point(path: Path) -> bool:
    try:
        st = os.lstat(str(path))
        return bool(getattr(st, "st_file_attributes", 0) & 0x0400) or path.is_symlink()
    except OSError:
        return False


def fmt_gb(num_bytes: int) -> str:
    return f"{num_bytes / (1024 ** 3):.2f} GB"


def list_all_drives():
    drives = []
    for letter in string.ascii_uppercase:
        root = f"{letter}:\\"
        if os.path.exists(root):
            try:
                u = shutil.disk_usage(root)
                drives.append((letter, u.total, u.used, u.free))
            except OSError:
                continue
    return drives


def main():
    configure_stdio()
    parser = argparse.ArgumentParser(description="Read-only Windows disk usage & heavy-folder auditor.")
    parser.add_argument("--drive", default="C", help="Drive letter to inspect in detail (default: C)")
    parser.add_argument("--top", type=int, default=20, help="Number of largest user/AppData directories to list (default: 20)")
    parser.add_argument("--min-mb", type=int, default=100, help="Only show user/AppData directories >= N MB (default: 100)")
    parser.add_argument("--max-depth", type=int, default=8, help="Max directory recursion depth (default: 8)")
    parser.add_argument("--skip-system", action="store_true", help="Skip scanning C:\\Windows, Program Files, and ProgramData")
    args = parser.parse_args()

    drives = list_all_drives()
    if drives:
        print("# All Detected Drives")
        print("| Drive | Total | Used | Used % | Free |")
        print("| :---: | :---: | :---: | :---: | :---: |")
        for letter, total, used, free in drives:
            pct = (used / total * 100.0) if total else 0.0
            print(f"| `{letter}:\\` | {fmt_gb(total)} | {fmt_gb(used)} | {pct:.1f}% | **{fmt_gb(free)}** |")
        print()

    target_letter = args.drive.rstrip(":\\/").upper()
    drive_root = Path(f"{target_letter}:\\")
    drive_used = 0
    try:
        usage = shutil.disk_usage(str(drive_root))
        drive_used = usage.used
        pct = (usage.used / usage.total * 100.0) if usage.total else 0.0
        print(f"# Disk Audit: {drive_root}")
        print(
            f"- Total: **{fmt_gb(usage.total)}** | Used: **{fmt_gb(usage.used)}** ({pct:.1f}%) | "
            f"Free: **{fmt_gb(usage.free)}** | Max depth: `{args.max_depth}`\n"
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
    user_scanned_total = 0
    depth_warnings = []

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
                sz, trunc, denied = dir_size_bytes(child, max_depth=args.max_depth)
                user_scanned_total += sz
                if trunc:
                    depth_warnings.append(str(child))
                if sz >= min_bytes:
                    results.append((sz, group, str(child), ("depth-capped" if trunc else "") + (f" ({denied} unreadable)" if denied else "")))
        except OSError:
            continue

    results.sort(key=lambda x: x[0], reverse=True)
    print(f"## Largest User / AppData Directories (>= {args.min_mb} MB, excluding junctions)")
    print("| # | Size | Area | Path | Note |")
    print("| :---: | :---: | :--- | :--- | :--- |")
    for idx, (sz, group, p, note) in enumerate(results[: args.top], start=1):
        print(f"| {idx} | {fmt_gb(sz)} | {group} | `{p}` | {note.strip()} |")

    sys_scanned_total = 0
    if not args.skip_system:
        print(f"\n## System & Common Root Footprint on {drive_root}")
        print("| Size | Path | Role | Note |")
        print("| :---: | :--- | :--- | :--- |")
        extra_roots = [
            (drive_root / "Windows" / "Temp", "Temp / Cache"),
            (drive_root / "Windows" / "SoftwareDistribution" / "Download", "Windows Update Cache"),
            (drive_root / "$Recycle.Bin", "Recycle Bin"),
            (drive_root / "tmp", "Temp"),
            (drive_root / "ProgramData", "App Shared Data"),
            (drive_root / "Program Files", "Core / Installed Apps"),
            (drive_root / "Program Files (x86)", "Core / Installed Apps (x86)"),
            (drive_root / "Windows", "OS Core"),
        ]
        for ep, role in extra_roots:
            if not ep.exists():
                continue
            sz, trunc, denied = dir_size_bytes(ep, max_depth=max(4, args.max_depth - 2))
            if ep.parent != drive_root / "Windows":
                sys_scanned_total += sz
            note = " ".join(x for x in ("depth-capped" if trunc else "", f"{denied} unreadable" if denied else "") if x)
            print(f"| {fmt_gb(sz)} | `{ep}` | {role} | {note} |")

        for rf in ("pagefile.sys", "hiberfil.sys", "swapfile.sys"):
            fp = drive_root / rf
            try:
                if fp.exists() and fp.is_file():
                    sz = fp.stat().st_size
                    sys_scanned_total += sz
                    print(f"| {fmt_gb(sz)} | `{fp}` | OS System File | |")
            except OSError:
                continue

    if drive_used > 0:
        combined = user_scanned_total + sys_scanned_total
        gap = max(0, drive_used - combined)
        print("\n## Scan Reconciliation Summary")
        print(f"- User/AppData scanned total: **{fmt_gb(user_scanned_total)}**")
        if not args.skip_system:
            print(f"- System/Root scanned total (excl. nested subdirs): **{fmt_gb(sys_scanned_total)}**")
            print(f"- Combined accounted total: **{fmt_gb(combined)}** vs Drive Used **{fmt_gb(drive_used)}**")
            print(f"- Unscanned / OS-protected / depth-capped gap: **~{fmt_gb(gap)}**")

    if depth_warnings:
        print(f"\n> Note: {len(depth_warnings)} user/AppData folder(s) hit `--max-depth {args.max_depth}`; re-run with a larger value for exact totals.")

    if junctions:
        print("\n## Already Migrated (Junctions / Symlinks Detected)")
        for src, dst in junctions:
            print(f"- `{src}` -> `{dst}`")


if __name__ == "__main__":
    main()
