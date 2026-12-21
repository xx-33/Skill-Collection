#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Read-only cross-agent session discovery and redacted transcript extractor.

Supports standard JSONL session formats from Codex, Claude Code, Antigravity,
CodeBuddy (CLI & IDE), WorkBuddy, plus read-only inspection of Codex SQLite
thread indexes (following symlinks/junctions automatically) without dumping
giant tool outputs or secrets into context.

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
import sqlite3
import sys
from pathlib import Path


def configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


SECRET_RE = re.compile(
    r"(?i)(?:\b(?:sk-[a-zA-Z0-9_-]{12,}|ak-[a-zA-Z0-9_-]{12,}|"
    r"(?:ghp|gho|ghu|ghs|ghr)_[a-zA-Z0-9]{20,}|"
    r"xox[bpars]-[a-zA-Z0-9-]{10,}|npm_[a-zA-Z0-9]{20,}|pypi-[a-zA-Z0-9_-]{20,}|"
    r"AKIA[0-9A-Z]{16}|AKID[0-9A-Za-z]{16,}|LTAI[0-9A-Za-z]{12,}|"
    r"eyJ[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}|"
    r"AIza[0-9A-Za-z_-]{25,})\b|"
    r"""(?:\b(?:password|passwd|api_secret|client_secret)\s*[:=]\s*['"][^'"\s]{6,}['"]))"""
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
    local_app = Path(os.environ.get("LOCALAPPDATA", str(home / "AppData" / "Local")))
    candidates = {
        "codex": [home / ".codex" / "sessions", home / ".codex" / "archived_sessions"],
        "claude": [home / ".claude" / "projects"],
        "antigravity": [home / ".gemini" / "antigravity" / "brain"],
        "codebuddy": [home / ".codebuddy" / "projects"],
        "workbuddy": [home / ".workbuddy" / "projects"],
    }
    cb_ext = local_app / "CodeBuddyExtension" / "Data"
    if cb_ext.is_dir():
        for hist in cb_ext.glob("*/CodeBuddyIDE/*/history"):
            if hist.is_dir():
                candidates["codebuddy"].append(hist)
    if extra_dirs:
        candidates["custom"] = [Path(p) for p in extra_dirs]
    found = {}
    for tool, paths in candidates.items():
        real_paths = []
        seen = set()
        for p in paths:
            try:
                rp = Path(os.path.realpath(str(p)))
                key = str(rp).lower()
                if rp.exists() and rp.is_dir() and key not in seen:
                    seen.add(key)
                    real_paths.append(rp)
            except Exception:
                continue
        if real_paths:
            found[tool] = real_paths
    return found


def list_codex_sqlite_threads(limit: int = 5):
    codex_dir = Path(os.path.realpath(str(Path.home() / ".codex")))
    if not codex_dir.is_dir():
        return []
    rows = []
    for db in sorted(codex_dir.glob("state_*.sqlite"), reverse=True):
        try:
            uri = f"file:{db.as_posix()}?mode=ro"
            conn = sqlite3.connect(uri, uri=True, timeout=1.0)
            try:
                cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='threads'")
                if not cur.fetchone():
                    continue
                cols = {r[1] for r in conn.execute("PRAGMA table_info(threads)").fetchall()}
                title_col = "title" if "title" in cols else ("name" if "name" in cols else None)
                ts_col = "updated_at" if "updated_at" in cols else ("created_at" if "created_at" in cols else None)
                id_col = "id" if "id" in cols else None
                if not (title_col and id_col):
                    continue
                order = f"ORDER BY {ts_col} DESC" if ts_col else ""
                sql = f"SELECT {id_col}, {title_col}" + (f", {ts_col}" if ts_col else "") + f" FROM threads {order} LIMIT ?"
                for r in conn.execute(sql, (limit,)).fetchall():
                    rows.append((str(db), r[0], redact_and_clean(str(r[1] or ""), 90), r[2] if len(r) > 2 else ""))
            finally:
                conn.close()
        except Exception:
            continue
    return rows


def parse_jsonl_turns(path: Path, max_line_bytes: int = 300_000, max_read_bytes: int = 0):
    title = ""
    turns = []
    read_bytes = 0
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            read_bytes += len(line)
            if max_read_bytes > 0 and read_bytes > max_read_bytes and turns:
                break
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
                if not jf.is_file():
                    continue
                try:
                    st = jf.stat()
                except OSError:
                    continue
                if st.st_size < 200:
                    continue
                entries.append((st.st_mtime, st.st_size, tool, jf))

    entries.sort(key=lambda x: x[0], reverse=True)
    for mtime, sz, tool, jf in entries[:limit]:
        ts = dt.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
        # For large files (> 2 MB), read only the leading ~256 KB to keep listing fast.
        fast_cap = 256_000 if sz > 2 * 1024 * 1024 else 0
        title, turns = parse_jsonl_turns(jf, max_read_bytes=fast_cap)
        turn_label = f"{len(turns):3d}+" if fast_cap else f"{len(turns):3d} "
        first_user = next((t for r, t in turns if r == "user"), "")
        preview = title or redact_and_clean(first_user, 90) or "(no text preview)"
        print(f"[{tool:11s}] {ts} | {turn_label} turns | {sz // 1024:5d} KB | {preview}")
        print(f"              {jf}")

    if not tool_filter or tool_filter.lower() == "codex":
        sq_rows = list_codex_sqlite_threads(limit=min(limit, 5))
        if sq_rows:
            print("\n# Codex SQLite Thread Index (read-only)")
            for db_path, tid, title, ts in sq_rows:
                print(f"- `{tid}` | {ts} | {title or '(untitled)'} ({Path(db_path).name})")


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
    configure_stdio()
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
