#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Read-only cross-agent session discovery and redacted transcript extractor.

Supports standard JSONL session formats from Codex, Antigravity
(`USER_INPUT` / `PLANNER_RESPONSE` + `tool_calls`), Gemini CLI, CodeBuddy CLI,
and WorkBuddy, plus read-only inspection of Codex SQLite thread indexes
(following symlinks/junctions automatically). Also reports non-JSONL stores
such as CodeBuddy IDE `history/*.json` and DeepSeek Harness `sessions/*.zstd`
honestly without crashing or guessing.

Usage:
  py extract_recent_sessions.py --list --limit 10
  py extract_recent_sessions.py --list --tool antigravity --limit 10
  py extract_recent_sessions.py --file /path/to/session.jsonl --max-turns 20
"""

import argparse
import datetime as dt
import json
import os
import re
import sqlite3
import sys
from pathlib import Path


VALID_TOOLS = ("codex", "antigravity", "gemini-cli", "codebuddy", "workbuddy", "dsh", "custom")


def configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


SECRET_RE = re.compile(
    r"(?is)(?:"
    r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY(?: BLOCK)?-----.*?-----END (?:[A-Z0-9 ]+ )?PRIVATE KEY(?: BLOCK)?-----|"
    r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY(?: BLOCK)?-----|"
    r"\b(?:sk-[a-zA-Z0-9_-]{12,}|ak-[a-zA-Z0-9_-]{12,}|(?:sk|rk)_live_[a-zA-Z0-9]{16,}|"
    r"(?:ghp|gho|ghu|ghs|ghr)_[a-zA-Z0-9]{20,}|github_pat_[a-zA-Z0-9_]{20,}|"
    r"glpat-[a-zA-Z0-9_-]{16,}|hf_[a-zA-Z0-9]{20,}|"
    r"xox[bpars]-[a-zA-Z0-9-]{10,}|npm_[a-zA-Z0-9]{20,}|pypi-[a-zA-Z0-9_-]{20,}|"
    r"AKIA[0-9A-Z]{16}|AKID[0-9A-Za-z]{16,}|LTAI[0-9A-Za-z]{12,}|"
    r"eyJ[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}|"
    r"AIza[0-9A-Za-z_-]{25,})\b|"
    r"https://(?:open\.feishu\.cn/open-apis/bot/v2/hook/|oapi\.dingtalk\.com/robot/send\?access_token=|"
    r"qyapi\.weixin\.qq\.com/cgi-bin/webhook/send\?key=|hooks\.slack\.com/services/)[A-Za-z0-9/_-]+|"
    r"\b(?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|redis|amqp)://[^/\s:@'\"`]+:[^/\s@'\"`]+@|"
    r"\bBearer\s+[A-Za-z0-9._+/=-]{16,}|"
    r"""\b(?:x-api-key|cookie)\s*[:=]\s*['"]?[^\r\n'"}{&;]{6,}['"]?|"""
    r"""\b(?:password|passwd|api[_-]?key|api[_-]?secret|client[_-]?secret|access[_-]?token|auth[_-]?token)['"]?\s*[:=]\s*['"]?[^\s'"&,;}{]{6,}['"]?"""
    r")"
)

NOISE_BLOCKS = [
    re.compile(r"<system-reminder\b[^>]*>.*?</system-reminder>", re.S),
    re.compile(r"<environment_context\b[^>]*>.*?</environment_context>", re.S),
    re.compile(r"<INSTRUCTIONS>.*?</INSTRUCTIONS>", re.S),
    re.compile(r"<CONTEXT_SUMMARY>.*?</CONTEXT_SUMMARY>", re.S),
    re.compile(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", re.S),
    re.compile(r"<user_info>.*?</user_info>", re.S),
]

TOOL_HINT_KEYS = ("Path", "path", "file_path", "CommandLine", "command", "cmd", "url", "query", "pattern")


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


def format_tool_call(name: str, raw_args) -> str:
    if not name:
        return ""
    args_obj = raw_args
    if isinstance(raw_args, str):
        s = raw_args.strip()
        if s.startswith("{"):
            try:
                args_obj = json.loads(s)
            except Exception:
                args_obj = None
    hint = ""
    if isinstance(args_obj, dict):
        for k in TOOL_HINT_KEYS:
            val = args_obj.get(k)
            if isinstance(val, str) and val.strip():
                hint = redact_and_clean(val.strip(), 70)
                break
    return f"[tool: {name}({hint})]" if hint else f"[tool: {name}]"


def extract_content_and_tools(content):
    """Return (text, [tool_summary, ...]) from string/list/dict message content."""
    if isinstance(content, str):
        return content, []
    if isinstance(content, list):
        parts = []
        tools = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                itype = str(item.get("type") or "")
                if itype in ("tool_use", "function_call"):
                    raw_a = item.get("input") if "input" in item else (item.get("arguments") if "arguments" in item else item.get("args"))
                    ts = format_tool_call(str(item.get("name") or ""), raw_a)
                    if ts:
                        tools.append(ts)
                else:
                    t = item.get("text") or item.get("content") or ""
                    if isinstance(t, str) and t.strip():
                        parts.append(t)
        return "\n".join(parts), tools
    if isinstance(content, dict):
        return str(content.get("text") or content.get("content") or ""), []
    return "", []


def discover_roots(extra_dirs=None):
    home = Path.home()
    local_app = Path(os.environ.get("LOCALAPPDATA", str(home / "AppData" / "Local")))
    dsh_home = Path(os.environ.get("DSH_HOME", str(home / ".dsh")))
    candidates = {
        "codex": [home / ".codex" / "sessions", home / ".codex" / "archived_sessions"],
        "antigravity": [home / ".gemini" / "antigravity" / "brain"],
        "gemini-cli": [home / ".gemini" / "tmp"],
        "codebuddy": [home / ".codebuddy" / "projects"],
        "workbuddy": [home / ".workbuddy" / "projects"],
        "dsh": [dsh_home / "sessions"],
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
                key = os.path.normcase(str(rp))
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
            # Use Path.as_uri() so Windows paths containing '#', '?', '%', or spaces work reliably.
            uri = db.resolve().as_uri() + "?mode=ro"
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


def extract_tail_title(path: Path, tail_bytes: int = 65_536) -> str:
    """Scan the end of large JSONL files for trailing `ai-title` entries."""
    try:
        sz = path.stat().st_size
        with path.open("rb") as fh:
            if sz > tail_bytes:
                fh.seek(sz - tail_bytes)
                fh.readline()  # discard partial first line
            chunk = fh.read().decode("utf-8", errors="replace")
        for line in reversed(chunk.splitlines()):
            if '"ai-title"' not in line:
                continue
            try:
                obj = json.loads(line.lstrip("\ufeff"))
            except Exception:
                continue
            if obj.get("type") == "ai-title" and obj.get("aiTitle"):
                return redact_and_clean(str(obj.get("aiTitle")), 100)
    except Exception:
        pass
    return ""


def parse_jsonl_turns(path: Path, max_line_bytes: int = 300_000, max_read_bytes: int = 0):
    title = ""
    turns = []
    read_bytes = 0
    with path.open("r", encoding="utf-8-sig", errors="replace") as fh:
        for line in fh:
            read_bytes += len(line.encode("utf-8", errors="replace"))
            if max_read_bytes > 0 and read_bytes > max_read_bytes and turns:
                break
            line = line.lstrip("\ufeff")
            if not line or line[0] != "{":
                continue
            if len(line) > max_line_bytes:
                head = line[:400]
                if not any(tok in head for tok in ('"user"', '"assistant"', '"user_message"', '"USER_INPUT"', '"PLANNER_RESPONSE"')):
                    continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue

            otype = str(obj.get("type") or "")
            if otype == "ai-title" and not title:
                title = redact_and_clean(str(obj.get("aiTitle") or ""), 100)

            role = ""
            raw_text = ""
            tool_tags = []

            if otype == "event_msg" and isinstance(obj.get("payload"), dict):
                pl = obj["payload"]
                if pl.get("type") == "user_message":
                    role = "user"
                    raw_text = str(pl.get("message") or "")
            elif otype == "response_item" and isinstance(obj.get("payload"), dict):
                pl = obj["payload"]
                ptype = str(pl.get("type") or "")
                if ptype in ("function_call", "custom_tool_call"):
                    role = "assistant"
                    ts = format_tool_call(str(pl.get("name") or ""), pl.get("arguments") or pl.get("input") or pl.get("args"))
                    if ts:
                        tool_tags.append(ts)
                else:
                    r = str(pl.get("role") or "")
                    if r in ("user", "assistant"):
                        role = r
                        raw_text, tool_tags = extract_content_and_tools(pl.get("content"))
            elif otype == "USER_INPUT":
                # Antigravity transcript.jsonl format
                role = "user"
                raw_text, tool_tags = extract_content_and_tools(obj.get("content") or "")
                m = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", raw_text, flags=re.S)
                if m:
                    raw_text = m.group(1)
            elif otype == "PLANNER_RESPONSE":
                # Antigravity transcript.jsonl format
                role = "assistant"
                raw_text, tool_tags = extract_content_and_tools(obj.get("content") or "")
                for tc in (obj.get("tool_calls") or []):
                    if isinstance(tc, dict):
                        fn = tc.get("function") if isinstance(tc.get("function"), dict) else tc
                        raw_a = fn.get("args") if "args" in fn else (fn.get("arguments") if "arguments" in fn else fn.get("input"))
                        ts = format_tool_call(str(fn.get("name") or ""), raw_a)
                        if ts:
                            tool_tags.append(ts)
            else:
                msg = obj.get("message") if isinstance(obj.get("message"), dict) else {}
                r = str(obj.get("role") or msg.get("role") or otype).lower()
                if r in ("user", "human"):
                    role = "user"
                elif r in ("assistant", "model"):
                    role = "assistant"
                if role:
                    raw_text, tool_tags = extract_content_and_tools(
                        obj.get("content") or msg.get("content") or obj.get("text") or ""
                    )
                    for tc in (obj.get("tool_calls") or msg.get("tool_calls") or []):
                        if isinstance(tc, dict):
                            fn = tc.get("function") if isinstance(tc.get("function"), dict) else tc
                            raw_a = fn.get("arguments") if "arguments" in fn else (fn.get("args") if "args" in fn else fn.get("input"))
                            ts = format_tool_call(str(fn.get("name") or ""), raw_a)
                            if ts:
                                tool_tags.append(ts)
                    m = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", raw_text, flags=re.S)
                    if m:
                        raw_text = m.group(1)

            if role and (raw_text or tool_tags):
                cleaned = redact_and_clean(raw_text, 450 if role == "user" else 320)
                if cleaned.lower().startswith("# agents.md instructions"):
                    continue
                if tool_tags:
                    joined_tools = " ".join(tool_tags[:4])
                    cleaned = f"{cleaned} {joined_tools}".strip() if cleaned else joined_tools
                if cleaned:
                    # Merge consecutive tool-only assistant actions to keep turn count tight
                    if (
                        role == "assistant"
                        and not raw_text.strip()
                        and turns
                        and turns[-1][0] == "assistant"
                        and turns[-1][1].startswith("[tool:")
                        and len(turns[-1][1]) < 260
                    ):
                        turns[-1] = ("assistant", f"{turns[-1][1]} {cleaned}")
                    else:
                        turns.append((role, cleaned))
    if max_read_bytes > 0 and not title:
        title = extract_tail_title(path)
    return title, turns


def cmd_list(tool_filter: str, limit: int, extra_dirs, include_subagents: bool = False):
    if tool_filter and tool_filter.lower() not in VALID_TOOLS:
        print(f"[error] Unknown --tool '{tool_filter}'. Valid: {', '.join(VALID_TOOLS)}", file=sys.stderr)
        sys.exit(2)

    roots = discover_roots(extra_dirs)
    entries = []
    unparsed_notes = []

    for tool, paths in roots.items():
        if tool_filter and tool_filter.lower() != tool:
            continue
        for root in paths:
            pattern = "transcript.jsonl" if tool == "antigravity" else "*.jsonl"
            matched = 0
            try:
                for jf in root.rglob(pattern):
                    try:
                        if not jf.is_file():
                            continue
                        st = jf.stat()
                    except OSError:
                        continue
                    if st.st_size < 200:
                        continue
                    matched += 1
                    entries.append((st.st_mtime, st.st_size, tool, jf))
            except OSError:
                continue

            if matched == 0:
                if tool == "dsh":
                    zcnt = sum(1 for f in root.rglob("*.zstd") if f.is_file())
                    if zcnt:
                        unparsed_notes.append(
                            f"- `dsh`: detected {zcnt} compressed `.zstd` session file(s) in `{root}` (not parsed directly by stdlib)."
                        )
                elif tool == "codebuddy" and root.name.lower() == "history":
                    jcnt = sum(1 for f in root.rglob("*.json") if f.is_file())
                    if jcnt:
                        unparsed_notes.append(
                            f"- `codebuddy` IDE: detected {jcnt} `.json` history file(s) in `{root}` (proprietary IDE JSON, not JSONL)."
                        )

    entries.sort(key=lambda x: x[0], reverse=True)
    shown = 0
    skipped_subagents = 0
    for mtime, sz, tool, jf in entries:
        if shown >= limit:
            break
        ts = dt.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
        fast_cap = 256_000 if sz > 2 * 1024 * 1024 else 0
        title, turns = parse_jsonl_turns(jf, max_read_bytes=fast_cap)
        first_user = next((t for r, t in turns if r == "user"), "")
        if tool == "antigravity" and not include_subagents and not first_user and not title:
            skipped_subagents += 1
            continue
        shown += 1
        turn_label = f"{len(turns):3d}+" if fast_cap else f"{len(turns):3d} "
        preview = title or redact_and_clean(first_user, 90) or "(no text preview)"
        print(f"[{tool:11s}] {ts} | {turn_label} turns | {sz // 1024:5d} KB | {preview}")
        print(f"              {jf}")
    if skipped_subagents:
        print(f"  (skipped {skipped_subagents} subagent/background transcript(s) without user turns; pass --include-subagents to show)")

    if not tool_filter or tool_filter.lower() == "codex":
        sq_rows = list_codex_sqlite_threads(limit=min(limit, 5))
        if sq_rows:
            print("\n# Codex SQLite Thread Index (read-only)")
            for db_path, tid, title, ts in sq_rows:
                print(f"- `{tid}` | {ts} | {title or '(untitled)'} ({Path(db_path).name})")

    if unparsed_notes:
        print("\n# Non-JSONL Session Stores Detected (not auto-parsed)")
        for note in unparsed_notes:
            print(note)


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
    parser.add_argument(
        "--tool",
        default="",
        help=f"Filter by tool name ({', '.join(VALID_TOOLS)})",
    )
    parser.add_argument("--extra-dir", action="append", default=[], help="Additional session root directory to scan")
    parser.add_argument("--limit", type=int, default=10, help="Max sessions to list (default: 10)")
    parser.add_argument(
        "--include-subagents",
        action="store_true",
        help="Include internal subagent transcripts that have no user input turns",
    )
    parser.add_argument("--file", default="", help="Specific .jsonl session file to extract a redacted digest from")
    parser.add_argument("--max-turns", type=int, default=20, help="Max turns to show in digest (default: 20)")
    args = parser.parse_args()

    if args.file:
        cmd_extract(Path(args.file), max(4, args.max_turns))
    else:
        cmd_list(args.tool, max(1, args.limit), args.extra_dir, include_subagents=args.include_subagents)


if __name__ == "__main__":
    main()
