#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Read-only Windows disk space & heavy directory auditor.

Reports free/used space across all detected drives, scans high-growth
user/AppData/cache/system roots AND custom top-level folders on the target
drive (e.g. C:\\Aneo, C:\\Tools, C:\\Users\\Public), reconciles totals against
actual drive usage, and notes depth-cap / permission / NTFS hardlink gaps.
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
    parser.add_argument("--skip-system", action="store_true", help="Skip scanning system & root directories outside User Home")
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
    home_on_target = home.drive.rstrip(":\\/").upper() == target_letter

    min_bytes = args.min_mb * 1024 * 1024
    results = []
    junctions = []
    user_scanned_total = 0
    depth_warnings = []

    if home_on_target:
        scan_parents = [
            ("User Home", home),
            ("AppData\\Local", Path(os.environ.get("LOCALAPPDATA", str(home / "AppData" / "Local")))),
            ("AppData\\LocalLow", home / "AppData" / "LocalLow"),
            ("AppData\\Roaming", Path(os.environ.get("APPDATA", str(home / "AppData" / "Roaming")))),
        ]
        for group, parent in scan_parents:
            if not parent.exists() or not parent.is_dir():
                continue
            if parent.drive.rstrip(":\\/").upper() != target_letter or is_reparse_point(parent):
                if is_reparse_point(parent):
                    try:
                        junctions.append((str(parent), os.path.realpath(str(parent))))
                    except OSError:
                        junctions.append((str(parent), "(unknown)"))
                continue
            try:
                for child in parent.iterdir():
                    if child.is_file() and not child.is_symlink():
                        try:
                            user_scanned_total += child.stat().st_size
                        except OSError:
                            pass
                        continue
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
                        note = ("depth-capped" if trunc else "") + (f" ({denied} unreadable)" if denied else "")
                        results.append((sz, group, str(child), note.strip()))
            except OSError:
                continue

        results.sort(key=lambda x: x[0], reverse=True)
        print(f"## Largest User / AppData Directories (>= {args.min_mb} MB, excluding junctions)")
        print("| # | Size | Area | Path | Note |")
        print("| :---: | :---: | :--- | :--- | :--- |")
        for idx, (sz, group, p, note) in enumerate(results[: args.top], start=1):
            print(f"| {idx} | {fmt_gb(sz)} | {group} | `{p}` | {note} |")

    sys_scanned_total = 0
    if not args.skip_system and drive_root.exists():
        print(f"\n## Root & System Footprint on {drive_root}")
        print("| Size | Path | Role | Note |")
        print("| :---: | :--- | :--- | :--- |")

        # Sub-breakdowns inside Windows (for actionable cleanup visibility; not double-counted in sys_scanned_total)
        win_sub_roots = [
            (drive_root / "Windows" / "Temp", "Windows Temp / Cache (in Windows)"),
            (drive_root / "Windows" / "SoftwareDistribution" / "Download", "Windows Update Cache (in Windows)"),
        ]
        for ep, role in win_sub_roots:
            if ep.exists() and not is_reparse_point(ep):
                sz, trunc, denied = dir_size_bytes(ep, max_depth=max(4, args.max_depth - 2))
                note = " ".join(x for x in ("depth-capped" if trunc else "", f"{denied} unreadable" if denied else "") if x)
                print(f"| {fmt_gb(sz)} | `{ep}` | {role} | {note} |")

        known_roles = {
            "$recycle.bin": "Recycle Bin",
            "programdata": "App Shared Data",
            "program files": "Core / Installed Apps",
            "program files (x86)": "Core / Installed Apps (x86)",
            "windows": "OS Core",
            "system volume information": "Restore Points / Shadow Copies",
            "recovery": "Windows Recovery",
        }

        root_rows = []
        try:
            for entry in drive_root.iterdir():
                name_low = entry.name.lower()
                if is_reparse_point(entry):
                    try:
                        junctions.append((str(entry), os.path.realpath(str(entry))))
                    except OSError:
                        junctions.append((str(entry), "(unknown)"))
                    continue

                if entry.is_file():
                    try:
                        sz = entry.stat().st_size
                        sys_scanned_total += sz
                        if sz >= 16 * 1024 * 1024 or name_low in ("pagefile.sys", "hiberfil.sys", "swapfile.sys"):
                            root_rows.append((sz, str(entry), "Root / OS System File", ""))
                    except OSError:
                        continue
                elif entry.is_dir():
                    if name_low == "users" and home_on_target:
                        # Scan other user profiles (e.g. Public, Default, secondary accounts) without re-scanning current home
                        try:
                            for uchild in entry.iterdir():
                                if is_reparse_point(uchild):
                                    continue
                                if uchild.resolve() == home.resolve():
                                    continue
                                if uchild.is_dir():
                                    usz, utrunc, udenied = dir_size_bytes(uchild, max_depth=max(4, args.max_depth - 2))
                                    sys_scanned_total += usz
                                    if usz >= min_bytes:
                                        unote = " ".join(
                                            x for x in ("depth-capped" if utrunc else "", f"{udenied} unreadable" if udenied else "") if x
                                        )
                                        root_rows.append((usz, str(uchild), "Other User / Public Profile", unote))
                        except OSError:
                            pass
                        continue

                    role = known_roles.get(name_low, "Top-Level Custom Directory")
                    sz, trunc, denied = dir_size_bytes(entry, max_depth=max(4, args.max_depth - 2))
                    sys_scanned_total += sz
                    if sz >= min_bytes or name_low in known_roles:
                        note = " ".join(x for x in ("depth-capped" if trunc else "", f"{denied} unreadable" if denied else "") if x)
                        root_rows.append((sz, str(entry), role, note))
        except OSError:
            pass

        root_rows.sort(key=lambda x: x[0], reverse=True)
        for sz, p, role, note in root_rows:
            print(f"| {fmt_gb(sz)} | `{p}` | {role} | {note} |")

    if drive_used > 0:
        combined = user_scanned_total + sys_scanned_total
        print("\n## Scan Reconciliation Summary")
        if home_on_target:
            print(f"- Current User/AppData scanned total: **{fmt_gb(user_scanned_total)}**")
        if not args.skip_system:
            print(f"- Root/System/Other-Profiles scanned total: **{fmt_gb(sys_scanned_total)}**")
            print(f"- Combined accounted total: **{fmt_gb(combined)}** vs Drive Used **{fmt_gb(drive_used)}**")
            if combined <= drive_used:
                gap = drive_used - combined
                print(f"- Unscanned / OS-protected (e.g. System Volume Information) / depth-capped gap: **~{fmt_gb(gap)}**")
            else:
                overlap = combined - drive_used
                print(
                    f"- Apparent file sum exceeds physical Used by **~{fmt_gb(overlap)}** "
                    "(normal NTFS hardlink sharing in WinSxS / pnpm / uv caches)"
                )

    if depth_warnings:
        print(f"\n> Note: {len(depth_warnings)} user/AppData folder(s) hit `--max-depth {args.max_depth}`; re-run with a larger value for exact totals.")

    if junctions:
        print("\n## Already Migrated / Reparse Points Detected")
        for src, dst in junctions:
            print(f"- `{src}` -> `{dst}`")


if __name__ == "__main__":
    main()
