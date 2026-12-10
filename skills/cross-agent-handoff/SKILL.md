---
name: cross-agent-handoff
version: 1.0.0
description: >-
  Read-only cross-agent session discovery, context extraction, and structured
  task handoff across AI coding tools (Codex, Claude Code, Antigravity,
  CodeBuddy, WorkBuddy, Cursor, etc.). Use this skill whenever the user asks to
  read another AI tool's recent chat history and continue/take over an
  unfinished task, diagnose what another agent did wrong, or generate a clean
  handoff brief before switching models or hitting quota limits. Skip when
  staying within the same conversation with no external session history involved.
---

# Cross-Agent Handoff (Seamless Multi-Tool Task Takeover)

When a user hits a quota limit, encounters a stuck agent, or switches to a
stronger model in another AI tool, never read raw multi-megabyte session logs
into the context window. Instead, **discover → stream-extract → verify actual
workspace state → produce a compact Handoff Brief → resume cleanly**.

## Core Guardrails

1. **Strictly read-only on foreign session stores**: never modify, repair, or
   delete another agent's database, JSONL log, or state files during handoff.
2. **Never dump raw logs into context**: session JSONL files frequently contain
   megabytes of tool stdout, file snapshots, and base64 images. Always stream
   and filter with a local script first.
3. **Auto-redact secrets**: mask any API keys, tokens, or credentials matching
   common secret prefixes before summarizing.
4. **Trust disk over chat claims**: after reading what the previous agent
   *claimed* it did, always verify actual workspace files (`git status`,
   `git diff`, file timestamps) before continuing.

## Workflow

### Step 1: Locate Target Tool's Recent Sessions

Check standard user-home paths **and resolve symlinks / Windows junctions**
(users often migrate large `.codex`, `.codebuddy`, `.workbuddy`, or `.gemini`
folders to secondary drives):

| Tool | Common Local Session Locations |
| :--- | :--- |
| **Codex (OpenAI)** | `~/.codex/sessions/**/*.jsonl`, `~/.codex/archived_sessions/`, `~/.codex/state_*.sqlite` (`threads` table) |
| **Claude Code** | `~/.claude/projects/**/*.jsonl` |
| **Antigravity** | `~/.gemini/antigravity/brain/<uuid>/.system_generated/logs/transcript.jsonl` |
| **CodeBuddy (CLI / IDE)** | `~/.codebuddy/projects/**/*.jsonl`, `%LOCALAPPDATA%/CodeBuddyExtension/Data/*/CodeBuddyIDE/*/history/` |
| **WorkBuddy** | `~/.workbuddy/projects/**/*.jsonl` |
| **Generic / Migrated** | Follow junction targets (`os.path.realpath`) or ask user for the migrated data root if not in `~` |

Use the bundled read-only helper script [extract_recent_sessions.py](./scripts/extract_recent_sessions.py)
to list recent sessions and extract a compact transcript of the matching session:

```bash
# 1) List the 10 most recent sessions across detected tools (or filter by --tool)
python scripts/extract_recent_sessions.py --list --tool codex --limit 10

# 2) Extract a clean, redacted digest of a specific session file (last 20 turns)
python scripts/extract_recent_sessions.py --file "/path/to/session.jsonl" --max-turns 20
```

### Step 2: Reconstruct Ground Truth (Chat + Workspace Cross-Check)

Extract only the high-signal turns (user goals, key decisions, final assistant
conclusions, error tracebacks, and modified file paths), then immediately
cross-check against the live workspace:
- Run `git status --short` / `git diff --stat` (or inspect file modification
  times if not a Git repo).
- Flag any mismatch where the previous agent claimed a fix or test passed, yet
  the file on disk does not match or has regressions.

### Step 3: Output a Compact Handoff Brief Before Acting

Present a concise 5-part Handoff Brief (10–20 lines max) before writing code:
1. **Original Goal**: what the user is actually trying to achieve.
2. **Completed & Verified**: changes confirmed on disk and working.
3. **Broken / Unfinished / Regressions**: exact failure points or rough spots
   left by the previous agent.
4. **Active Constraints**: user preferences, environment quirks, or files that
   must not be touched.
5. **Immediate Next Step**: the exact first action to take now.

If the user explicitly instructed "take over and finish it now", proceed right
into execution after printing the brief; if they asked to inspect/evaluate
first, pause for confirmation.

### Step 4: Outbound Handoff (Before Leaving a Session)

When the user asks to prepare a handoff for another tool or teammate, write a
clean markdown file (e.g., `HANDOFF.md` in scratch/workspace) containing the
same 5 sections plus exact build/test commands and absolute file paths, with
all secrets redacted.
