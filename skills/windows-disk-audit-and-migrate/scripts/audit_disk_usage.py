#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Read-only Windows disk space & heavy directory auditor.

Reports free/used space across all detected drives (formatting tiny/virtual drives
in MB instead of misleading `0.00 GB / 100.0%`), scans high-growth user/AppData/
cache/system roots AND custom top-level folders on the target drive without
double-scanning Windows sub-roots, tracks large standalone files in User Home /
AppData, skips cloud-only placeholder files from local usage totals, reconciles
against physical drive usage, and notes depth-cap / permission / NTFS hardlink gaps.
Makes zero filesystem modifications.

Usage:
  py audit_disk_usage.py --drive C --top 20 --max-depth 8
"""

import argparse
import os
import shutil
import string
import sys
from pathlib import Path


FILE_ATTRIBUTE_REPARSE_POINT = 0x0400
FILE_ATTRIBUTE_OFFLINE = 0x1000
FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x00040000
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x00400000
CLOUD_PLACEHOLDER_MASK = (
    FILE_ATTRIBUTE_OFFLINE | FILE_ATTRIBUTE_RECALL_ON_OPEN | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
)
TINY_DRIVE_BYTES = 100 * 1024 * 1024


def configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def is_cloud_placeholder(st) -> bool:
    return bool(getattr(st, "st_file_attributes", 0) & CLOUD_PLACEHOLDER_MASK)


def dir_size_bytes(path: Path, max_depth: int = 8, watch_dirs=None):
    """Return (local_bytes, truncated, denied, cloud_bytes, watch_stats)."""
    total = 0
    cloud_total = 0
    truncated = False
    denied = 0
    watch_norm = {os.path.normcase(os.path.normpath(str(p))): str(p) for p in (watch_dirs or [])}
    watch_stats = {orig: {"bytes": 0, "denied": 0, "truncated": False} for orig in watch_norm.values()}
    stack = [(str(path), 0, [])]  # (dir_path, depth, active_watch_keys)

    while stack:
        cur, depth, active_watches = stack.pop()
        cur_norm = os.path.normcase(os.path.normpath(cur))
        cur_watches = active_watches
        if cur_norm in watch_norm:
            cur_watches = active_watches + [watch_norm[cur_norm]]
        eff_max_depth = max_depth + 2 if cur_watches else max_depth
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue
                        st = entry.stat(follow_symlinks=False)
                        if entry.is_file(follow_symlinks=False):
                            sz = st.st_size
                            if is_cloud_placeholder(st):
                                cloud_total += sz
                            else:
                                total += sz
                                for wk in cur_watches:
                                    watch_stats[wk]["bytes"] += sz
                        elif entry.is_dir(follow_symlinks=False):
                            if getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT:
                                continue
                            if depth < eff_max_depth:
                                stack.append((entry.path, depth + 1, cur_watches))
                            else:
                                truncated = True
                                for wk in cur_watches:
                                    watch_stats[wk]["truncated"] = True
                    except OSError:
                        denied += 1
                        for wk in cur_watches:
                            watch_stats[wk]["denied"] += 1
        except OSError:
            denied += 1
            for wk in cur_watches:
                watch_stats[wk]["denied"] += 1
    return total, truncated, denied, cloud_total, watch_stats


def is_reparse_point(path: Path) -> bool:
    try:
        st = os.lstat(str(path))
        return bool(getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT) or path.is_symlink()
    except OSError:
        return False


def fmt_gb(num_bytes: int) -> str:
    return f"{num_bytes / (1024 ** 3):.2f} GB"


def fmt_drive_size(num_bytes: int, total_bytes: int) -> str:
    if 0 < total_bytes < TINY_DRIVE_BYTES:
        return f"{num_bytes / (1024 ** 2):.1f} MB"
    return fmt_gb(num_bytes)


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
    parser.add_argument("--top", type=int, default=20, help="Number of largest user/AppData entries to list (default: 20)")
    parser.add_argument("--min-mb", type=int, default=100, help="Only show user/AppData entries >= N MB (default: 100)")
    parser.add_argument("--max-depth", type=int, default=8, help="Max directory recursion depth (default: 8)")
    parser.add_argument("--skip-system", action="store_true", help="Skip scanning system & root directories outside User Home")
    args = parser.parse_args()

    drives = list_all_drives()
    if drives:
        print("# All Detected Drives")
        print("| Drive | Total | Used | Used % | Free | Note |")
        print("| :---: | :---: | :---: | :---: | :---: | :--- |")
        for letter, total, used, free in drives:
            pct = (used / total * 100.0) if total else 0.0
            note = "tiny / virtual / read-only" if 0 < total < TINY_DRIVE_BYTES else ("empty" if total == 0 else "")
            print(
                f"| `{letter}:\\` | {fmt_drive_size(total, total)} | {fmt_drive_size(used, total)} | "
                f"{pct:.1f}% | **{fmt_drive_size(free, total)}** | {note} |"
            )
        print()

    target_letter = args.drive.rstrip(":\\/").upper()
    drive_root = Path(f"{target_letter}:\\")
    if not drive_root.exists():
        print(f"[error] Target drive does not exist or is not accessible: {drive_root}", file=sys.stderr)
        sys.exit(1)

    drive_used = 0
    try:
        usage = shutil.disk_usage(str(drive_root))
        drive_used = usage.used
        pct = (usage.used / usage.total * 100.0) if usage.total else 0.0
        print(f"# Disk Audit: {drive_root}")
        print(
            f"- Total: **{fmt_drive_size(usage.total, usage.total)}** | Used: **{fmt_drive_size(usage.used, usage.total)}** ({pct:.1f}%) | "
            f"Free: **{fmt_drive_size(usage.free, usage.total)}** | Max depth: `{args.max_depth}`\n"
        )
    except OSError as e:
        print(f"[error] Could not read disk usage for {drive_root}: {e}", file=sys.stderr)
        sys.exit(1)

    home = Path.home()
    home_on_target = home.drive.rstrip(":\\/").upper() == target_letter

    min_bytes = args.min_mb * 1024 * 1024
    results = []
    junctions = []
    user_scanned_total = 0
    cloud_placeholder_total = 0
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
                    try:
                        if child.is_file() and not child.is_symlink():
                            st = child.stat(follow_symlinks=False)
                            if is_cloud_placeholder(st):
                                cloud_placeholder_total += st.st_size
                            else:
                                user_scanned_total += st.st_size
                                if st.st_size >= min_bytes:
                                    results.append((st.st_size, f"{group} (file)", str(child), "standalone file"))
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
                        sz, trunc, denied, c_sz, _ = dir_size_bytes(child, max_depth=args.max_depth)
                        user_scanned_total += sz
                        cloud_placeholder_total += c_sz
                        if trunc:
                            depth_warnings.append(str(child))
                        if sz >= min_bytes:
                            note_parts = []
                            if trunc:
                                note_parts.append("depth-capped")
                            if denied:
                                note_parts.append(f"{denied} unreadable")
                            if c_sz >= min_bytes:
                                note_parts.append(f"{fmt_gb(c_sz)} cloud-only skipped")
                            results.append((sz, group, str(child), "; ".join(note_parts)))
                    except OSError:
                        continue
            except OSError:
                continue

        results.sort(key=lambda x: x[0], reverse=True)
        print(f"## Largest User / AppData Entries (>= {args.min_mb} MB, excluding junctions & cloud-only placeholders)")
        print("| # | Size | Area | Path | Note |")
        print("| :---: | :---: | :--- | :--- | :--- |")
        for idx, (sz, group, p, note) in enumerate(results[: args.top], start=1):
            print(f"| {idx} | {fmt_gb(sz)} | {group} | `{p}` | {note} |")

    sys_scanned_total = 0
    if not args.skip_system and drive_root.exists():
        print(f"\n## Root & System Footprint on {drive_root}")
        print("| Size | Path | Role | Note |")
        print("| :---: | :--- | :--- | :--- |")

        win_sub_roots = [
            (drive_root / "Windows" / "Temp", "Windows Temp / Cache (in Windows)"),
            (drive_root / "Windows" / "SoftwareDistribution" / "Download", "Windows Update Cache (in Windows)"),
        ]
        win_watch_paths = [p for p, _ in win_sub_roots if p.exists() and not is_reparse_point(p)]
        win_watch_totals = {}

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
                try:
                    name_low = entry.name.lower()
                    if is_reparse_point(entry):
                        try:
                            junctions.append((str(entry), os.path.realpath(str(entry))))
                        except OSError:
                            junctions.append((str(entry), "(unknown)"))
                        continue

                    if entry.is_file():
                        st = entry.stat(follow_symlinks=False)
                        if is_cloud_placeholder(st):
                            cloud_placeholder_total += st.st_size
                            continue
                        sz = st.st_size
                        sys_scanned_total += sz
                        if sz >= 16 * 1024 * 1024 or name_low in ("pagefile.sys", "hiberfil.sys", "swapfile.sys"):
                            root_rows.append((sz, str(entry), "Root / OS System File", ""))
                    elif entry.is_dir():
                        if name_low == "users" and home_on_target:
                            home_resolved = home.resolve()
                            for uchild in entry.iterdir():
                                try:
                                    if is_reparse_point(uchild):
                                        continue
                                    if uchild.resolve() == home_resolved:
                                        continue
                                    if uchild.is_dir():
                                        usz, utrunc, udenied, uc_sz, _ = dir_size_bytes(uchild, max_depth=max(4, args.max_depth - 2))
                                        sys_scanned_total += usz
                                        cloud_placeholder_total += uc_sz
                                        if usz >= min_bytes:
                                            unote = " ".join(
                                                x for x in ("depth-capped" if utrunc else "", f"{udenied} unreadable" if udenied else "") if x
                                            )
                                            root_rows.append((usz, str(uchild), "Other User / Public Profile", unote))
                                except OSError:
                                    continue
                            continue

                        role = known_roles.get(name_low, "Top-Level Custom Directory")
                        watches = win_watch_paths if name_low == "windows" else None
                        sz, trunc, denied, c_sz, wt = dir_size_bytes(
                            entry, max_depth=max(4, args.max_depth - 2), watch_dirs=watches
                        )
                        if name_low == "windows":
                            win_watch_totals.update(wt)
                        sys_scanned_total += sz
                        cloud_placeholder_total += c_sz
                        if sz >= min_bytes or name_low in known_roles:
                            note = " ".join(x for x in ("depth-capped" if trunc else "", f"{denied} unreadable" if denied else "") if x)
                            root_rows.append((sz, str(entry), role, note))
                except OSError:
                    continue
        except OSError:
            pass

        for ep, role in win_sub_roots:
            key = str(ep)
            if key in win_watch_totals:
                ws = win_watch_totals[key]
                wnotes = []
                if ws["bytes"] == 0 and ws["denied"] > 0:
                    wnotes.append("access denied (run elevated)")
                elif ws["denied"] > 0:
                    wnotes.append(f"{ws['denied']} unreadable")
                if ws["truncated"]:
                    wnotes.append("depth-capped")
                if not wnotes:
                    wnotes.append("computed in Windows pass")
                print(f"| {fmt_gb(ws['bytes'])} | `{ep}` | {role} | {'; '.join(wnotes)} |")

        root_rows.sort(key=lambda x: x[0], reverse=True)
        for sz, p, role, note in root_rows:
            print(f"| {fmt_gb(sz)} | `{p}` | {role} | {note} |")

    if drive_used > 0:
        combined = user_scanned_total + sys_scanned_total
        print("\n## Scan Reconciliation Summary")
        if home_on_target:
            print(f"- Current User/AppData scanned total: **{fmt_gb(user_scanned_total)}**")
        if cloud_placeholder_total > 0:
            print(f"- Cloud-only / offline placeholder bytes excluded: **{fmt_gb(cloud_placeholder_total)}**")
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
                    "(normal NTFS hardlink sharing in WinSxS / pnpm / uv caches, or sparse files such as vhdx)"
                )

    if depth_warnings:
        print(f"\n> Note: {len(depth_warnings)} user/AppData folder(s) hit `--max-depth {args.max_depth}`; re-run with a larger value for exact totals.")

    if junctions:
        print("\n## Already Migrated / Reparse Points Detected")
        for src, dst in junctions:
            print(f"- `{src}` -> `{dst}`")


if __name__ == "__main__":
    main()
