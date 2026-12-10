#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Read-only cross-agent session discovery and redacted transcript extractor.

Supports standard JSONL session formats from Codex, Claude Code, Antigravity,
CodeBuddy, and WorkBuddy (following symlinks/junctions automatically) without
dumping giant tool outputs or secrets into context.

Usage:
  # List recent sessions across detected tools
  python extract_recent_sessions.py --list --limit 10
  python extract_recent_sessions.py --list --tool codex --limit 10

  # Extract a compact, redacted turn digest from one JSONL session
  python extract_recent_sessions.py --file /path/to/session.jsonl --max-turns 20
"""

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path


SECRET_RE = re.compile(
    r"(?i)\b(?:sk-[a-zA-Z0-9_-]{12,}|ak-[a-zA-Z0-9_-]{12,}|ghp_[a-zA-Z0-9]{20,}|"
    r"gho_[a-zA-Z0-9]{20,}|eyJ[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}|"
    r"AIza[0-9A-Za-z_-]{25,})"
)

NOISE_BLOCKS = [
    re.compile(r"<system-reminder\b[^>]*>.*?</system-reminder>", re.S),
    re.compile(r"<environment_context\b[^>]*>.*?</environment_context>", re.S),
    re.compile(r"<INSTRUCTIONS>.*?</INSTRUCTIONS>", re.S),
    re.compile(r"<CONTEXT_SUMMARY>.*?</CONTEXT_SUMMARY>", re.S),
    re.compile(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", re.S),
    re.compile(r"<user_info>.*?</user_info>", re.S),
]


def redact_and_clean(text: str, max_len: int = 400) -> str:
    if not text:
        return ""
    for pat in NOISE_BLOCKS:
        text = pat.sub(" ", text)
    text = SECRET_RE.sub("[REDACTED_SECRET]", text)
    text = " ".join(text.split())
    if max_len > 0 and len(text) > max_len:
        text = text[: max_len - 1] + "…"
    return text


def extract_content_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                t = item.get("text") or item.get("content") or ""
                if isinstance(t, str) and t.strip():
                    parts.append(t)
        return "\n".join(parts)
    if isinstance(content, dict):
        return str(content.get("text") or content.get("content") or "")
    return ""


def discover_roots(extra_dirs=None):
    home = Path.home()
    candidates = {
        "codex": [home / ".codex" / "sessions", home / ".codex" / "archived_sessions"],
        "claude": [home / ".claude" / "projects"],
        "antigravity": [home / ".gemini" / "antigravity" / "brain"],
        "codebuddy": [home / ".codebuddy" / "projects"],
        "workbuddy": [home / ".workbuddy" / "projects"],
    }
    if extra_dirs:
        candidates["custom"] = [Path(p) for p in extra_dirs]
    found = {}
    for tool, paths in candidates.items():
        real_paths = []
        for p in paths:
            try:
                rp = Path(os.path.realpath(str(p)))
                if rp.exists() and rp.is_dir():
                    real_paths.append(rp)
            except Exception:
                continue
        if real_paths:
            found[tool] = real_paths
    return found


def parse_jsonl_turns(path: Path, max_line_bytes: int = 300_000):
    title = ""
    turns = []
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not line or line[0] != "{":
                continue
            if len(line) > max_line_bytes:
                head = line[:400]
                if '"user"' not in head and '"assistant"' not in head and '"user_message"' not in head:
                    continue
            try:
                obj = json.loads(line)
            except Exception:
                continue

            otype = str(obj.get("type") or "")
            if otype == "ai-title" and not title:
                title = redact_and_clean(str(obj.get("aiTitle") or ""), 100)

            role = ""
            raw_text = ""

            # Codex event/response format
            if otype == "event_msg" and isinstance(obj.get("payload"), dict):
                pl = obj["payload"]
                if pl.get("type") == "user_message":
                    role = "user"
                    raw_text = str(pl.get("message") or "")
            elif otype == "response_item" and isinstance(obj.get("payload"), dict):
                pl = obj["payload"]
                r = str(pl.get("role") or "")
                if r in ("user", "assistant"):
                    role = r
                    raw_text = extract_content_text(pl.get("content"))
            else:
                # Claude / WorkBuddy / CodeBuddy / Antigravity transcript format
                r = str(obj.get("role") or (obj.get("message") or {}).get("role") or otype).lower()
                if r in ("user", "human"):
                    role = "user"
                elif r in ("assistant", "model"):
                    role = "assistant"
                if role:
                    raw_text = extract_content_text(
                        obj.get("content")
                        or (obj.get("message") or {}).get("content")
                        or obj.get("text")
                        or ""
                    )
                    m = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", raw_text, flags=re.S)
                    if m:
                        raw_text = m.group(1)

            if role and raw_text:
                cleaned = redact_and_clean(raw_text, 450 if role == "user" else 350)
                if cleaned and not cleaned.lower().startswith("# agents.md instructions"):
                    turns.append((role, cleaned))
    return title, turns


def cmd_list(tool_filter: str, limit: int, extra_dirs):
    roots = discover_roots(extra_dirs)
    entries = []
    for tool, paths in roots.items():
        if tool_filter and tool_filter.lower() != tool:
            continue
        for root in paths:
            pattern = "transcript.jsonl" if tool == "antigravity" else "*.jsonl"
            for jf in root.rglob(pattern):
                if not jf.is_file() or jf.stat().st_size < 200:
                    continue
                entries.append((jf.stat().st_mtime, tool, jf))

    entries.sort(key=lambda x: x[0], reverse=True)
    for mtime, tool, jf in entries[:limit]:
        ts = dt.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
        title, turns = parse_jsonl_turns(jf)
        first_user = next((t for r, t in turns if r == "user"), "")
        preview = title or redact_and_clean(first_user, 90) or "(no text preview)"
        print(f"[{tool:11s}] {ts} | {len(turns):3d} turns | {jf.stat().st_size // 1024:5d} KB | {preview}")
        print(f"              {jf}")


def cmd_extract(file_path: Path, max_turns: int):
    if not file_path.is_file():
        print(f"[error] file not found: {file_path}", file=sys.stderr)
        sys.exit(1)
    title, turns = parse_jsonl_turns(file_path)
    print(f"# Session Digest: {title or file_path.name}")
    print(f"- Source: {file_path}")
    print(f"- Total extracted turns: {len(turns)}")
    if len(turns) > max_turns:
        head_n = min(4, max_turns // 4)
        tail_n = max_turns - head_n
        selected = turns[:head_n] + [("...", f"({len(turns) - max_turns} intermediate turns omitted)")] + turns[-tail_n:]
    else:
        selected = turns
    print()
    for idx, (role, text) in enumerate(selected, start=1):
        tag = role.upper()
        print(f"{idx:02d}. [{tag}] {text}")


def main():
    parser = argparse.ArgumentParser(description="Read-only cross-agent session discovery and handoff extractor.")
    parser.add_argument("--list", action="store_true", help="List recent sessions across local agent tools")
    parser.add_argument("--tool", default="", help="Filter by tool name (codex, claude, antigravity, codebuddy, workbuddy, custom)")
    parser.add_argument("--extra-dir", action="append", default=[], help="Additional session root directory to scan")
    parser.add_argument("--limit", type=int, default=10, help="Max sessions to list (default: 10)")
    parser.add_argument("--file", default="", help="Specific .jsonl session file to extract a redacted digest from")
    parser.add_argument("--max-turns", type=int, default=20, help="Max turns to show in digest (default: 20)")
    args = parser.parse_args()

    if args.file:
        cmd_extract(Path(args.file), max(4, args.max_turns))
    else:
        cmd_list(args.tool, max(1, args.limit), args.extra_dir)


if __name__ == "__main__":
    main()
