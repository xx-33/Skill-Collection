#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Zero-dependency multi-agent local skill linker & rule synchronizer (Python stdlib only).

Mounts skills from this repository into detected local AI coding tools
(Antigravity, Codex, CodeBuddy, WorkBuddy) using zero-admin NTFS junctions on
Windows (`mklink /J`) or symlinks on macOS/Linux (or `--mode copy`), so a
single `git pull` in Skill-Collection updates every tool immediately.

Safety guarantees:
  - Never deletes or overwrites existing plain copied skill folders unless
    `--replace-copies` is explicitly passed (which moves old copies into a
    timestamped backup directory first).
  - Tool-specific skills (`dsh-session-bulk-delete`) are excluded by default
    unless `--include-all` or `--only` is specified.
  - When `--sync-work-style-rule` is enabled, `work-style-task-execution` is
    synced into global always-on rule files and skipped/backed-up from `skills/`
    mounting to avoid loading the same content twice (override with
    `--include-work-style-skill`).
  - `--prune` removes ONLY dangling links/junctions inside target `skills/` whose
    target lies under this repo's `skills/` directory (including moved Skill-Collection paths).
  - Uses `os.path.normcase` so case-sensitive filesystems on Linux/macOS are respected.
  - Supports `--dry-run` for 100% read-only inspection.

Note: NTFS junctions store absolute paths; if you move this repository, re-run
this script with `--prune` to refresh all mounts.

Usage:
  py scripts/sync_local.py --dry-run
  py scripts/sync_local.py --replace-copies --sync-work-style-rule --prune
  py scripts/sync_local.py --tools antigravity,codex --only safe-git-sync,interactive-ui-preview
"""

import argparse
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


DEFAULT_EXCLUDES = {"dsh-session-bulk-delete"}
WORK_STYLE_SKILL = "work-style-task-execution"
MOVED_REPO_MARKER_RE = re.compile(r"[/\\]skill-collection[/\\]skills[/\\][^/\\]+$", re.I)

RULE_BEGIN = "<!-- BEGIN: Skill-Collection/work-style-task-execution -->"
RULE_END = "<!-- END: Skill-Collection/work-style-task-execution -->"


def configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def is_reparse_or_link(path: Path) -> bool:
    try:
        st = os.lstat(str(path))
        return bool(getattr(st, "st_file_attributes", 0) & 0x0400) or path.is_symlink()
    except OSError:
        return False


def remove_link_only(path: Path):
    if os.name == "nt":
        os.rmdir(str(path))
    else:
        path.unlink()


def create_dir_link(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        proc = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(dst), str(src)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or f"mklink /J exited {proc.returncode}")
    else:
        os.symlink(str(src), str(dst), target_is_directory=True)


def get_tool_targets(home: Path):
    return {
        "antigravity": {
            "detect": home / ".gemini",
            "skills_dir": home / ".gemini" / "config" / "skills",
            "rule_file": home / ".gemini" / "GEMINI.md",
        },
        "codex": {
            "detect": home / ".codex",
            "skills_dir": home / ".codex" / "skills",
            "rule_file": home / ".codex" / "AGENTS.md",
        },
        "codebuddy": {
            "detect": home / ".codebuddy",
            "skills_dir": home / ".codebuddy" / "skills",
            "rule_file": None,
        },
        "workbuddy": {
            "detect": home / ".workbuddy",
            "skills_dir": home / ".workbuddy" / "skills",
            "rule_file": None,
        },
    }


def strip_frontmatter(md_text: str) -> str:
    return re.sub(r"\A---\r?\n.*?\r?\n---\r?\n*", "", md_text, count=1, flags=re.S).strip()


def sync_rule_file(rule_file: Path, rule_body: str, dry_run: bool) -> str:
    block = f"{RULE_BEGIN}\n{rule_body}\n{RULE_END}\n"
    if not rule_file.exists():
        if dry_run:
            return f"WOULD CREATE `{rule_file}`"
        rule_file.parent.mkdir(parents=True, exist_ok=True)
        rule_file.write_text(block, encoding="utf-8")
        return f"CREATED `{rule_file}`"

    existing = rule_file.read_text(encoding="utf-8")
    pattern = re.compile(re.escape(RULE_BEGIN) + r".*?" + re.escape(RULE_END) + r"\r?\n?", flags=re.S)
    if pattern.search(existing):
        updated = pattern.sub(block, existing, count=1)
        if updated == existing:
            return f"OK (up-to-date) `{rule_file}`"
        if dry_run:
            return f"WOULD UPDATE `{rule_file}`"
        rule_file.write_text(updated, encoding="utf-8")
        return f"UPDATED `{rule_file}`"

    sep = "" if (not existing or existing.endswith("\n\n")) else ("\n" if existing.endswith("\n") else "\n\n")
    updated = existing + sep + block
    if dry_run:
        return f"WOULD APPEND `{rule_file}`"
    rule_file.write_text(updated, encoding="utf-8")
    return f"APPENDED `{rule_file}`"


def points_into_repo_skills(link_path: Path, skills_root: Path, allow_moved_repo: bool = False) -> bool:
    """Return True if link_path resolves under skills_root (or a moved Skill-Collection/skills path when dangling)."""
    try:
        resolved = os.path.realpath(str(link_path))
        raw_target = os.path.normcase(resolved)
        root_real = os.path.normcase(os.path.realpath(str(skills_root)))
        try:
            if os.path.commonpath([raw_target, root_real]) == root_real and raw_target != root_real:
                return True
        except ValueError:
            pass
        if allow_moved_repo and resolved != os.path.abspath(str(link_path)):
            return bool(MOVED_REPO_MARKER_RE.search(resolved))
        return False
    except OSError:
        return False


def main():
    configure_stdio()
    repo_root = Path(__file__).resolve().parent.parent
    skills_root = repo_root / "skills"

    parser = argparse.ArgumentParser(description="Link or sync Skill-Collection skills into local AI coding tools.")
    parser.add_argument("--home", default="", help="Override user home directory (default: current user home)")
    parser.add_argument(
        "--tools",
        default="",
        help="Comma-separated tools (antigravity,codex,codebuddy,workbuddy). Default: auto-detect installed tools.",
    )
    parser.add_argument("--mode", choices=["link", "copy"], default="link", help="Mount via junction/symlink (default) or copy")
    parser.add_argument("--only", default="", help="Comma-separated skill names to include exclusively")
    parser.add_argument("--exclude", default="", help="Extra comma-separated skill names to exclude")
    parser.add_argument("--include-all", action="store_true", help="Include tool-specific skills (e.g. dsh-session-bulk-delete)")
    parser.add_argument(
        "--replace-copies",
        action="store_true",
        help="Back up existing non-link copied skill folders and replace them with links/latest copies",
    )
    parser.add_argument(
        "--sync-work-style-rule",
        action="store_true",
        help="Sync work-style-task-execution into global always-on GEMINI.md / AGENTS.md (skips double-mounting it in skills/ for those tools)",
    )
    parser.add_argument(
        "--include-work-style-skill",
        action="store_true",
        help="Keep work-style-task-execution mounted in skills/ even when --sync-work-style-rule is set",
    )
    parser.add_argument(
        "--prune",
        action="store_true",
        help="Remove dangling links/junctions inside target skills/ dirs that point into this repo's skills/",
    )
    parser.add_argument("--dry-run", action="store_true", help="Preview actions without modifying any files")
    args = parser.parse_args()

    if not skills_root.is_dir():
        print(f"[error] skills directory not found: {skills_root}", file=sys.stderr)
        sys.exit(1)

    home = Path(args.home).resolve() if args.home else Path.home()
    targets = get_tool_targets(home)

    if args.tools.strip():
        requested = [t.strip().lower() for t in args.tools.split(",") if t.strip()]
        unknown = [t for t in requested if t not in targets]
        if unknown:
            print(f"[error] Unknown tool(s): {', '.join(unknown)}. Valid: {', '.join(targets)}", file=sys.stderr)
            sys.exit(1)
        active_tools = requested
    else:
        active_tools = [name for name, cfg in targets.items() if cfg["detect"].exists()]

    all_skills = sorted([d.name for d in skills_root.iterdir() if d.is_dir() and (d / "SKILL.md").is_file()])
    if args.only.strip():
        wanted = [s.strip() for s in args.only.split(",") if s.strip()]
        missing = [s for s in wanted if s not in all_skills]
        if missing:
            print(
                f"[warn] Unknown skill(s) in --only: {', '.join(missing)}. Available: {', '.join(all_skills)}",
                file=sys.stderr,
            )
        selected_skills = [s for s in all_skills if s in set(wanted)]
        if not selected_skills:
            print("[error] No valid skills matched --only.", file=sys.stderr)
            sys.exit(1)
    else:
        excludes = set() if args.include_all else set(DEFAULT_EXCLUDES)
        if args.exclude.strip():
            excludes.update(s.strip() for s in args.exclude.split(",") if s.strip())
        selected_skills = [s for s in all_skills if s not in excludes]

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    mode_tag = "DRY-RUN" if args.dry_run else args.mode.upper()
    print(f"# Skill-Collection Local Sync ({mode_tag})")
    print(f"- Source: `{skills_root}`")
    print(f"- Selected skills ({len(selected_skills)}/{len(all_skills)}): {', '.join(f'`{s}`' for s in selected_skills)}")
    print(f"- Target tools: {', '.join(f'`{t}`' for t in active_tools) if active_tools else '(none detected)'}\n")

    if not active_tools:
        print("No local agent directories detected. Pass `--tools antigravity` (or others) to force initialization.")
        return

    for tool in active_tools:
        cfg = targets[tool]
        sdir: Path = cfg["skills_dir"]
        backup_root = cfg["detect"] / f".skills-backup-{stamp}"
        skip_ws_for_tool = (
            args.sync_work_style_rule
            and not args.include_work_style_skill
            and cfg["rule_file"] is not None
        )
        print(f"## {tool} (`{sdir}`)")

        for sname in selected_skills:
            if sname == WORK_STYLE_SKILL and skip_ws_for_tool:
                dst_ws = sdir / sname
                if is_reparse_or_link(dst_ws) and points_into_repo_skills(dst_ws, skills_root, allow_moved_repo=True):
                    if args.dry_run:
                        print(f"- `{sname}`: WOULD UNLINK (synced via global rule `{cfg['rule_file'].name}`)")
                    else:
                        remove_link_only(dst_ws)
                        print(f"- `{sname}`: UNLINKED (synced via global rule `{cfg['rule_file'].name}`)")
                elif dst_ws.exists() and not is_reparse_or_link(dst_ws) and args.replace_copies:
                    bkp_ws = backup_root / sname
                    if args.dry_run:
                        print(f"- `{sname}`: WOULD BACK UP plain copy to `{bkp_ws}` (synced via `{cfg['rule_file'].name}`)")
                    else:
                        bkp_ws.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(dst_ws), str(bkp_ws))
                        print(f"- `{sname}`: BACKED UP plain copy to `{bkp_ws}` (synced via `{cfg['rule_file'].name}`)")
                else:
                    print(f"- `{sname}`: SKIP (synced via global rule `{cfg['rule_file'].name}`; avoids double-loading)")
                continue

            src = skills_root / sname
            dst = sdir / sname
            src_real = os.path.normcase(os.path.realpath(str(src)))

            if dst.exists() or is_reparse_or_link(dst):
                if is_reparse_or_link(dst):
                    dst_real = os.path.normcase(os.path.realpath(str(dst)))
                    if dst_real == src_real and args.mode == "link":
                        print(f"- `{sname}`: OK (already linked)")
                        continue
                    if args.dry_run:
                        print(f"- `{sname}`: WOULD RELINK -> `{src}`")
                        continue
                    remove_link_only(dst)
                else:
                    if not args.replace_copies:
                        print(f"- `{sname}`: SKIP (existing plain directory; pass `--replace-copies` to back up & replace)")
                        continue
                    bkp_dst = backup_root / sname
                    if args.dry_run:
                        print(f"- `{sname}`: WOULD BACK UP to `{bkp_dst}` and {args.mode}")
                        continue
                    bkp_dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(dst), str(bkp_dst))

            if args.dry_run:
                print(f"- `{sname}`: WOULD {args.mode.upper()} -> `{src}`")
                continue

            if args.mode == "link":
                create_dir_link(src, dst)
                print(f"- `{sname}`: LINKED -> `{src}`")
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(str(src), str(dst))
                print(f"- `{sname}`: COPIED -> `{dst}`")

        if args.prune and sdir.is_dir():
            for child in sorted(sdir.iterdir()):
                if not is_reparse_or_link(child):
                    continue
                if child.exists():
                    continue
                if not points_into_repo_skills(child, skills_root, allow_moved_repo=True):
                    continue
                if args.dry_run:
                    print(f"- `{child.name}`: WOULD PRUNE (dangling link into repo)")
                else:
                    remove_link_only(child)
                    print(f"- `{child.name}`: PRUNED (dangling link into repo)")

        if args.sync_work_style_rule and cfg["rule_file"] is not None:
            ws_md = (skills_root / WORK_STYLE_SKILL / "SKILL.md").read_text(encoding="utf-8")
            status = sync_rule_file(cfg["rule_file"], strip_frontmatter(ws_md), args.dry_run)
            print(f"- Global rule: {status}")
        print()


if __name__ == "__main__":
    main()
