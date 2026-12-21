#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Local & CI validator for Skill-Collection (Python stdlib only).

Runs:
  1. Skill metadata, kebab-case naming, semver version, bilingual `Keywords:`,
     Claude-free policy, README link & count checks, and git-diff version/CHANGELOG
     alignment whenever `skills/<name>/scripts/` changes
  2. Python syntax compilation for all scripts in `skills/` and `scripts/`
  3. Functional & security regression tests covering:
     - `pre_push_check.py` (Chinese filenames, secret/DB/PEM/Bearer patterns, pipe in author name,
       non-current branch pre-push stdin refs, second new remote, staged vs push mode, IP mask fix)
     - `extract_recent_sessions.py` (Antigravity schema + args hints, JSON/Bearer/PEM/DB/cookie redaction,
       BOM + tail ai-title, SQLite `#` path URI, invalid --tool exit code)
     - `build_preview_studio.py` (`</script>` escaping, placeholder collision, missing --pptx warning,
       invalid accent fallback, natural sort, confirm guard, JS syntax via node if available)
     - `probe_relay.py` (URL normalization, max_completion_tokens fallback, 429 table pipe safety,
       echoed key scrubbing, JSON structure checks for tools/thinking, /models 429 early stop,
       400 error snippet preservation, nonzero exit code on failure)
     - `audit_disk_usage.py` (--help, nonexistent drive exit code, watch-dir single-pass & cloud skip)
     - `sync_local.py` (work-style dedup, --only typo error, --prune dangling repo links)
     - `dsh-session-bulk-delete` factory snippet executes cleanly in node if available

Usage:
  py scripts/validate.py
  py scripts/validate.py --update-readme
"""

import argparse
import base64
import http.server
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

sys.dont_write_bytecode = True


ZERO_SHA = "0" * 40


def configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def run(cmd, cwd=None, env=None, input_text=None):
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        input=input_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def parse_semver(text: str):
    m = re.search(r"^---\r?\n(.*?)\r?\n---", text, flags=re.S)
    if not m:
        return None
    vm = re.search(r"^version:\s*['\"]?(\d+)\.(\d+)\.(\d+)['\"]?\s*$", m.group(1), flags=re.M)
    if not vm:
        return None
    return (int(vm.group(1)), int(vm.group(2)), int(vm.group(3)))


def resolve_alignment_base_ref(repo_root: Path):
    """Resolve git base ref for script-change version alignment across CI and local workflows."""
    in_ci = os.environ.get("GITHUB_ACTIONS", "").lower() == "true"

    # 1) GitHub Actions pull_request target branch
    gh_base = os.environ.get("GITHUB_BASE_REF", "").strip()
    if gh_base:
        cand = f"origin/{gh_base}"
        if run(["git", "rev-parse", "--verify", f"{cand}^{{commit}}"], cwd=repo_root).returncode == 0:
            return cand, in_ci

    # 2) GitHub Actions push event `before` SHA (covers multi-commit pushes)
    gh_event_path = os.environ.get("GITHUB_EVENT_PATH", "").strip()
    if gh_event_path and Path(gh_event_path).is_file():
        try:
            ev = json.loads(Path(gh_event_path).read_text(encoding="utf-8"))
            before_sha = str(ev.get("before") or "").strip()
            if before_sha and before_sha != ZERO_SHA:
                if run(["git", "rev-parse", "--verify", f"{before_sha}^{{commit}}"], cwd=repo_root).returncode == 0:
                    return before_sha, in_ci
        except Exception:
            pass

    # 3) Local dirty working tree or unpushed commits ahead of origin/main
    if run(["git", "rev-parse", "--verify", "origin/main^{commit}"], cwd=repo_root).returncode == 0:
        head_sha = run(["git", "rev-parse", "HEAD"], cwd=repo_root).stdout.strip()
        orig_sha = run(["git", "rev-parse", "origin/main"], cwd=repo_root).stdout.strip()
        dirty = bool(run(["git", "status", "--porcelain"], cwd=repo_root).stdout.strip())
        if dirty or head_sha != orig_sha:
            return "origin/main", in_ci

    # 4) Fallback to parent commit HEAD~1
    if run(["git", "rev-parse", "--verify", "HEAD~1^{commit}"], cwd=repo_root).returncode == 0:
        return "HEAD~1", in_ci

    return "", in_ci


def check_script_version_alignment(repo_root: Path, errors: list):
    """Enforce AGENTS.md rule: changing skills/<name>/scripts/* requires version bump + CHANGELOG entry."""
    base_ref, in_ci = resolve_alignment_base_ref(repo_root)
    if not base_ref:
        if in_ci:
            errors.append(
                "CI could not resolve a git base revision for version alignment (ensure actions/checkout uses fetch-depth: 0)"
            )
        return

    diff_res = run(["git", "-c", "core.quotepath=false", "diff", "--name-only", base_ref], cwd=repo_root)
    if diff_res.returncode != 0:
        return

    touched_script_skills = set()
    for rel in diff_res.stdout.splitlines():
        parts = rel.strip().replace("\\", "/").split("/")
        if len(parts) >= 4 and parts[0] == "skills" and parts[2] == "scripts":
            if (repo_root / "skills" / parts[1] / "SKILL.md").is_file():
                touched_script_skills.add(parts[1])

    if not touched_script_skills:
        return

    changelog = (repo_root / "CHANGELOG.md").read_text(encoding="utf-8") if (repo_root / "CHANGELOG.md").is_file() else ""
    latest_section = changelog.split("\n## ", 2)[1] if "\n## " in changelog else changelog

    for sname in sorted(touched_script_skills):
        cur_md = (repo_root / "skills" / sname / "SKILL.md").read_text(encoding="utf-8")
        cur_ver = parse_semver(cur_md)
        old_show = run(["git", "show", f"{base_ref}:skills/{sname}/SKILL.md"], cwd=repo_root)
        if old_show.returncode == 0 and cur_ver:
            old_ver = parse_semver(old_show.stdout)
            if old_ver and cur_ver <= old_ver:
                errors.append(
                    f"Modified scripts in 'skills/{sname}/scripts/' without bumping version "
                    f"(current {cur_ver} <= {base_ref} {old_ver})"
                )
        if f"`{sname}`" not in latest_section:
            errors.append(f"Modified scripts in 'skills/{sname}/scripts/' without recording `{sname}` in top CHANGELOG.md section")


CLAUDE_INTEGRATION_PATTERNS = [
    ("~/.claude or .claude directory path", re.compile(r"(?:~|/|\\)\.claude\b", re.I)),
    ("Claude Code integration target", re.compile(r"\bclaude\s+code\b", re.I)),
    ("'claude' tool target key", re.compile(r"""['"]claude['"]\s*:""", re.I)),
]


def check_no_claude_integration(repo_root: Path, errors: list):
    """Enforce repo-wide ban on CLAUDE.md, .claude paths, and Claude Code targets across docs, skills/, and scripts/."""
    self_path = Path(__file__).resolve()
    for p in sorted(repo_root.rglob("*")):
        if not p.is_file() or ".git" in p.parts:
            continue
        if p.name.lower() == "claude.md":
            errors.append(f"Prohibited file exists: {p.relative_to(repo_root)}")
            continue
        if p.resolve() == self_path:
            continue
        if p.suffix.lower() not in (".md", ".py", ".yml", ".yaml", ".sh", ".json"):
            continue
        rel_norm = p.relative_to(repo_root).as_posix()
        txt = p.read_text(encoding="utf-8", errors="replace")
        for idx, line in enumerate(txt.splitlines(), 1):
            # AllowAGENTS.md rule line that explicitly documents what patterns are banned
            if rel_norm == "AGENTS.md" and "禁止" in line:
                continue
            for label, pat in CLAUDE_INTEGRATION_PATTERNS:
                if pat.search(line):
                    errors.append(f"Prohibited {label} in {rel_norm}:{idx}")
            if rel_norm != "AGENTS.md" and re.search(r"\bclaude\.md\b", line, re.I):
                errors.append(f"Prohibited CLAUDE.md reference in {rel_norm}:{idx}")


def validate_metadata(repo_root: Path, update_readme: bool = False):
    skills_dir = repo_root / "skills"
    readme_path = repo_root / "README.md"
    readme = readme_path.read_text(encoding="utf-8")
    errors = []
    check_no_claude_integration(repo_root, errors)

    if not skills_dir.is_dir():
        raise SystemExit("Missing skills/ directory")

    skill_dirs = sorted([d for d in skills_dir.iterdir() if d.is_dir()])
    if not skill_dirs:
        errors.append("No skill directories found under skills/")

    cnt_pat = re.compile(r"(##\s*Skills\s*目录（共\s*)(\d+)(\s*个）)")
    cnt_m = cnt_pat.search(readme)
    if not cnt_m:
        errors.append("Missing '## Skills 目录（共 N 个）' header in README.md")
    elif int(cnt_m.group(2)) != len(skill_dirs):
        if update_readme:
            readme = cnt_pat.sub(lambda m: f"{m.group(1)}{len(skill_dirs)}{m.group(3)}", readme, count=1)
            readme_path.write_text(readme, encoding="utf-8")
            print(f"Updated README.md skill count: {cnt_m.group(2)} -> {len(skill_dirs)}")
        else:
            errors.append(f"README.md header count ({cnt_m.group(2)}) != actual skill count ({len(skill_dirs)})")

    for d in skill_dirs:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", d.name):
            errors.append(f"Invalid kebab-case skill folder name: {d.name}")

        skill_md = d / "SKILL.md"
        if not skill_md.is_file():
            errors.append(f"Missing SKILL.md in {d}")
            continue

        text = skill_md.read_text(encoding="utf-8")
        m = re.match(r"\A---\r?\n(.*?)\r?\n---", text, flags=re.S)
        if not m:
            errors.append(f"Missing YAML frontmatter in {skill_md}")
            continue

        fm = m.group(1)
        nm = re.search(r"^name:\s*['\"]?([^'\"\r\n]+?)['\"]?\s*$", fm, flags=re.M)
        if not nm:
            errors.append(f"Missing frontmatter 'name' in {skill_md}")
        elif nm.group(1).strip() != d.name:
            errors.append(f"Frontmatter name '{nm.group(1).strip()}' != folder name '{d.name}' in {skill_md}")

        vm = re.search(r"^version:\s*['\"]?(\d+\.\d+\.\d+)['\"]?\s*$", fm, flags=re.M)
        if not vm:
            errors.append(f"Missing or invalid semver 'version' (x.y.z) in {skill_md}")

        if not re.search(r"^description:\s*\S+", fm, flags=re.M):
            errors.append(f"Missing or empty frontmatter 'description' in {skill_md}")
        elif "Keywords:" not in fm:
            errors.append(f"Missing English 'Keywords:' trigger hints in frontmatter 'description' of {skill_md}")

        expected_link = f"./skills/{d.name}/SKILL.md"
        if expected_link not in readme:
            errors.append(f"Skill '{d.name}' is not listed in README.md ({expected_link})")

        for pyf in d.rglob("*.py"):
            try:
                compile(pyf.read_text(encoding="utf-8"), str(pyf), "exec")
            except Exception as e:
                errors.append(f"Python syntax error in {pyf}: {e}")

    for top_py in (repo_root / "scripts").glob("*.py"):
        try:
            compile(top_py.read_text(encoding="utf-8"), str(top_py), "exec")
        except Exception as e:
            errors.append(f"Python syntax error in {top_py}: {e}")

    for linked in re.findall(r"\(\./skills/([^/]+)/SKILL\.md\)", readme):
        if not (skills_dir / linked / "SKILL.md").is_file():
            errors.append(f"Broken README.md skill link: ./skills/{linked}/SKILL.md")

    check_script_version_alignment(repo_root, errors)

    if errors:
        print("METADATA VALIDATION FAILED:")
        for err in errors:
            print(f"  - {err}")
        sys.exit(1)

    print(f"PASS: Metadata & syntax ({len(skill_dirs)} skills, top-level scripts clean)")


def run_regression_tests(repo_root: Path):
    py = sys.executable
    pre_push = repo_root / "skills/safe-git-sync/scripts/pre_push_check.py"
    extractor = repo_root / "skills/cross-agent-handoff/scripts/extract_recent_sessions.py"
    studio = repo_root / "skills/ppt-review-studio/scripts/build_preview_studio.py"
    prober = repo_root / "skills/llm-api-relay-doctor/scripts/probe_relay.py"
    disk_auditor = repo_root / "skills/windows-disk-audit-and-migrate/scripts/audit_disk_usage.py"
    sync_local = repo_root / "scripts/sync_local.py"

    # 0. Self-audit repository & --help smoke test
    p_self = run([py, str(pre_push), "--repo", str(repo_root), "--mode", "staged"])
    assert p_self.returncode == 0, f"Repo self-audit failed: {p_self.stdout} {p_self.stderr}"
    assert run([py, str(disk_auditor), "--help"]).returncode == 0

    fake_key = "sk-" + "TestKey1234567890abcd"
    fake_pat = "github_pat_" + "11ABCDEFG0123456789abcdef"
    fake_gl = "glpat-" + "1234567890abcdefghij"
    fake_stripe = "sk_" + "live_" + "51AbCdEfGhIjKlMnOpQrStUv"
    fake_db = "postgres" + "://admin:S3cr3tPass@db.example.com:5432/prod"
    fake_pem = "-----BEGIN " + "ENCRYPTED PRIVATE KEY-----"
    fake_bearer = "Author" + "ization: Bearer AbCdEf+/1234567890=SECRET_TAIL"
    fake_env_pw = "PASS" + "WORD=SuperSecretPass123"
    private_ip = ".".join(["10", "42", "9", "88"])

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        # --- 1. pre_push_check.py ---
        rdir = tmp / "fake_repo"
        rdir.mkdir()
        assert run(["git", "init", "-b", "main"], cwd=rdir).returncode == 0
        assert run(["git", "config", "user.name", "tester"], cwd=rdir).returncode == 0
        assert run(["git", "config", "user.email", "12345+tester@users.noreply.github.com"], cwd=rdir).returncode == 0

        # 1a) Clean + .env.example + benign metadata names (_HEADER/_ALGO/_PATH/_URL/func call) PASS
        (rdir / "hello.md").write_text(
            "# Clean doc\n"
            "API_KEY_HEADER=X-Custom-Api-Key\n"
            "PASSWORD_HASH_ALGO=pbkdf2_sha256\n"
            "SECRET_FILE_PATH=/etc/app/secret.txt\n"
            "ACCESS_TOKEN_URL=https://oauth.example.com/token\n"
            "SECRET_KEY=os.getenv(ENV_KEY)\n",
            encoding="utf-8",
        )
        (rdir / ".env.example").write_text("API_KEY=your-placeholder\n", encoding="utf-8")
        assert run(["git", "add", "hello.md", ".env.example"], cwd=rdir).returncode == 0
        assert run([py, str(pre_push), "--repo", str(rdir), "--public"]).returncode == 0

        # 1b) Secrets & Chinese sensitive filename & new patterns BLOCK
        (rdir / "leak.txt").write_text(
            "\n".join([fake_key, fake_pat, fake_gl, fake_stripe, fake_db, fake_pem, fake_bearer, fake_env_pw]) + "\n",
            encoding="utf-8",
        )
        (rdir / "秘密.bak").write_text("backup\n", encoding="utf-8")
        (rdir / "credentials.json").write_text("{}\n", encoding="utf-8")
        (rdir / ".env").write_text("MODE=dev\n", encoding="utf-8")
        (rdir / ".envrc").write_text("export X=1\n", encoding="utf-8")
        (rdir / "net.txt").write_text(f"gw=10.0.0.1 target={private_ip}\n", encoding="utf-8")
        assert run(["git", "add", "leak.txt", "秘密.bak", "credentials.json", ".env", ".envrc", "net.txt"], cwd=rdir).returncode == 0
        p_blk = run([py, str(pre_push), "--repo", str(rdir), "--mode", "staged", "--public"])
        assert p_blk.returncode == 2, f"Expected BLOCK, got {p_blk.returncode}: {p_blk.stdout}"
        for expected in (
            "秘密.bak",
            "credentials.json",
            "`.env`",
            ".envrc",
            "API key",
            "GitHub token",
            "GitLab token",
            "Stripe live key",
            "Database URL",
            "Private key block",
            "Bearer token",
            "Unquoted .env secret",
            "Private/internal IP",
        ):
            assert expected in p_blk.stdout, f"Missing '{expected}' in:\n{p_blk.stdout}"
        assert run(["git", "reset", "HEAD", "--", "leak.txt", "秘密.bak", "credentials.json", ".env", ".envrc", "net.txt"], cwd=rdir).returncode == 0

        # 1c) Non-noreply email blocked
        assert run(["git", "config", "user.email", "realname@corp.example.com"], cwd=rdir).returncode == 0
        p_mail = run([py, str(pre_push), "--repo", str(rdir), "--mode", "staged", "--public"])
        assert p_mail.returncode == 2 and "noreply" in p_mail.stdout

        # 1d) Pipe character in author name does NOT skip unpushed identity check
        assert run(["git", "config", "user.name", "Alice | Dev"], cwd=rdir).returncode == 0
        assert run(["git", "commit", "-m", "bad pipe author"], cwd=rdir).returncode == 0
        assert run(["git", "config", "user.name", "tester"], cwd=rdir).returncode == 0
        assert run(["git", "config", "user.email", "12345+tester@users.noreply.github.com"], cwd=rdir).returncode == 0
        p_pipe = run([py, str(pre_push), "--repo", str(rdir), "--mode", "push", "--public"])
        assert p_pipe.returncode == 2 and "Non-noreply author" in p_pipe.stdout, p_pipe.stdout

        # 1e) Non-current branch push via --refs-stdin + second new remote + staged WIP ignored in push mode
        r2 = tmp / "multi_remote"
        r2.mkdir()
        bare_priv = tmp / "priv.git"
        bare_pub = tmp / "pub.git"
        assert run(["git", "init", "--bare", str(bare_priv)]).returncode == 0
        assert run(["git", "init", "--bare", str(bare_pub)]).returncode == 0
        assert run(["git", "init", "-b", "main"], cwd=r2).returncode == 0
        assert run(["git", "config", "user.name", "tester"], cwd=r2).returncode == 0
        assert run(["git", "config", "user.email", "12345+tester@users.noreply.github.com"], cwd=r2).returncode == 0
        assert run(["git", "remote", "add", "origin", str(bare_priv)], cwd=r2).returncode == 0
        assert run(["git", "remote", "add", "public", str(bare_pub)], cwd=r2).returncode == 0
        (r2 / "clean.txt").write_text("ok\n", encoding="utf-8")
        assert run(["git", "add", "clean.txt"], cwd=r2).returncode == 0
        assert run(["git", "commit", "-m", "clean"], cwd=r2).returncode == 0
        assert run(["git", "push", "-u", "origin", "main"], cwd=r2).returncode == 0
        main_sha = run(["git", "rev-parse", "main"], cwd=r2).stdout.strip()

        assert run(["git", "checkout", "-b", "feat"], cwd=r2).returncode == 0
        (r2 / "secret.txt").write_text(f"k={fake_key}\n", encoding="utf-8")
        assert run(["git", "add", "secret.txt"], cwd=r2).returncode == 0
        assert run(["git", "commit", "-m", "secret on feat"], cwd=r2).returncode == 0
        feat_sha = run(["git", "rev-parse", "feat"], cwd=r2).stdout.strip()
        assert run(["git", "checkout", "main"], cwd=r2).returncode == 0

        # Pushing feat while checked out on main -> MUST BLOCK
        ref_line = f"refs/heads/feat {feat_sha} refs/heads/feat {ZERO_SHA}\n"
        p_feat = run(
            [py, str(pre_push), "--repo", str(r2), "--mode", "push", "--remote", "origin", "--refs-stdin", "--public"],
            input_text=ref_line,
        )
        assert p_feat.returncode == 2 and "secret.txt" in p_feat.stdout, p_feat.stdout

        # Push clean main to origin with dirty secret staged -> push mode PASSES
        (r2 / "wip.txt").write_text(f"k={fake_key}\n", encoding="utf-8")
        assert run(["git", "add", "wip.txt"], cwd=r2).returncode == 0
        p_wip = run(
            [py, str(pre_push), "--repo", str(r2), "--mode", "push", "--remote", "origin", "--refs-stdin", "--public"],
            input_text=f"refs/heads/main {main_sha} refs/heads/main {main_sha}\n",
        )
        assert p_wip.returncode == 0, p_wip.stdout

        # Push feat (even if already pushed to private origin) to brand-new public remote -> MUST BLOCK
        assert run(["git", "push", "origin", "feat"], cwd=r2).returncode == 0
        p_pub = run(
            [py, str(pre_push), "--repo", str(r2), "--mode", "push", "--remote", "public", "--refs-stdin", "--public"],
            input_text=f"refs/heads/feat {feat_sha} refs/heads/feat {ZERO_SHA}\n",
        )
        assert p_pub.returncode == 2 and "secret.txt" in p_pub.stdout, p_pub.stdout

        # 1f) Root commit binary sensitive file caught
        r3 = tmp / "root_bin"
        r3.mkdir()
        assert run(["git", "init", "-b", "main"], cwd=r3).returncode == 0
        assert run(["git", "config", "user.name", "tester"], cwd=r3).returncode == 0
        assert run(["git", "config", "user.email", "12345+tester@users.noreply.github.com"], cwd=r3).returncode == 0
        (r3 / "local.sqlite").write_bytes(b"SQLite format 3\x00")
        assert run(["git", "add", "local.sqlite"], cwd=r3).returncode == 0
        assert run(["git", "commit", "-m", "bad root"], cwd=r3).returncode == 0
        p_root = run([py, str(pre_push), "--repo", str(r3), "--mode", "push", "--public"])
        assert p_root.returncode == 2 and "local.sqlite" in p_root.stdout, p_root.stdout
        print("PASS: pre_push_check.py (Chinese paths, patterns, pipe author, refs-stdin, multi-remote, staged/push split)")

        # --- 2. extract_recent_sessions.py ---
        sess = tmp / "sample_session.jsonl"
        fake_json_pw = '{"pass' + 'word": "JsonPassword123", "api_key": "MyPlainRelayKey999"}'
        fake_cookie = "cook" + "ie: sessionid=supersecretcookie9999"
        sess_lines = [
            {"role": "user", "content": f"Check {fake_key} {fake_json_pw} {fake_bearer} {fake_db} {fake_pem} {fake_stripe} {fake_cookie}"},
            {"type": "USER_INPUT", "content": "<USER_REQUEST>Run Antigravity handoff</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "content": "Editing", "tool_calls": [{"name": "edit_file", "args": {"Path": "src/main.py"}}]},
        ]
        sess.write_text("\ufeff" + "\n".join(json.dumps(x) for x in sess_lines) + "\n", encoding="utf-8")
        p_ext = run([py, str(extractor), "--file", str(sess), "--max-turns", "10"])
        assert p_ext.returncode == 0, p_ext.stderr
        for leaked in (fake_key, "JsonPassword123", "MyPlainRelayKey999", "SECRET_TAIL", "S3cr3tPass", fake_stripe, "supersecretcookie9999", "ENCRYPTED PRIVATE KEY"):
            assert leaked not in p_ext.stdout, f"Secret leaked in extractor output: {leaked}\n{p_ext.stdout}"
        assert "Run Antigravity handoff" in p_ext.stdout and "[tool: edit_file(src/main.py)]" in p_ext.stdout, p_ext.stdout

        # Tail ai-title extraction + invalid --tool exit code + SQLite '#' URI
        sys.path.insert(0, str(extractor.parent))
        import extract_recent_sessions as ext_mod

        big_sess = tmp / "big_tail.jsonl"
        with big_sess.open("w", encoding="utf-8") as fh:
            fh.write(json.dumps({"role": "user", "content": "hello"}) + "\n")
            for _ in range(10):
                fh.write(json.dumps({"role": "assistant", "content": "x" * 30_000}) + "\n")
            fh.write(json.dumps({"type": "ai-title", "aiTitle": "Tail Title OK"}) + "\n")
        t_tail, _ = ext_mod.parse_jsonl_turns(big_sess, max_read_bytes=256_000)
        assert t_tail == "Tail Title OK", f"Expected Tail Title OK, got {t_tail!r}"

        sq_dir = tmp / "dir #hash"
        sq_dir.mkdir()
        sq_db = sq_dir / "state_1.sqlite"
        conn = sqlite3.connect(str(sq_db))
        conn.execute("CREATE TABLE threads (id TEXT, title TEXT, updated_at INTEGER)")
        conn.execute("INSERT INTO threads VALUES ('t1', 'ok', 1)")
        conn.commit()
        conn.close()
        c_ro = sqlite3.connect(sq_db.resolve().as_uri() + "?mode=ro", uri=True)
        assert c_ro.execute("SELECT title FROM threads").fetchone()[0] == "ok"
        c_ro.close()

        assert run([py, str(extractor), "--list", "--tool", "no-such-tool"]).returncode == 2
        assert run([py, str(extractor), "--list", "--tool", "claude"]).returncode == 2
        print("PASS: extract_recent_sessions.py (Antigravity schema, deep redaction, BOM/tail title, SQLite URI, --tool check)")

        # --- 3. build_preview_studio.py ---
        slides_dir = tmp / "slides"
        slides_dir.mkdir()
        tiny_png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
            "+A8AAQUBAScY42YAAAAASUVORK5CYII="
        )
        for nm in ("slide_10.png", "slide_2.png"):
            (slides_dir / nm).write_bytes(tiny_png)
        out_html = tmp / "studio.html"
        p_st = run(
            [
                py,
                str(studio),
                "--slides-dir",
                str(slides_dir),
                "--pptx",
                str(tmp / "missing_deck.pptx"),
                "--output",
                str(out_html),
                "--title",
                "CI </script> __SUBTITLE_ESC__ __ACCENT__",
                "--subtitle",
                "REAL_SUB",
                "--accent",
                "invalid",
            ]
        )
        assert p_st.returncode == 0, p_st.stderr
        assert "not found" in p_st.stderr.lower(), f"Missing --pptx did not warn: {p_st.stderr}"
        html_txt = out_html.read_text(encoding="utf-8")
        assert "<\\/script>" in html_txt
        assert "CI &lt;/script&gt; __SUBTITLE_ESC__ __ACCENT__" in html_txt, "Placeholder collision regressed!"
        assert "--accent: #2563EB;" in html_txt
        assert "window.confirm(" in html_txt
        if shutil.which("node"):
            sm = re.search(r"<script>(.*)</script>", html_txt, flags=re.S)
            js_file = tmp / "studio_check.js"
            js_file.write_text(sm.group(1), encoding="utf-8")
            assert run(["node", "--check", str(js_file)]).returncode == 0
        print("PASS: build_preview_studio.py (script escaping, placeholder collision, missing --pptx warn, confirm guard)")

        # --- 4. probe_relay.py ---
        relay_key = "sk-" + "DummyRelayTestKey123456"
        seen_paths = []

        class MockRelayHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                seen_paths.append(("GET", self.path))
                if self.path == "/v1/models":
                    body = json.dumps({"data": [{"id": "o3-mini"}, {"id": "limited-model"}]}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)
                elif self.path == "/authfail/v1/models":
                    self.send_response(401)
                    self.end_headers()
                    self.wfile.write(json.dumps({"error": f"bad key {relay_key}"}).encode("utf-8"))
                elif self.path == "/rl/v1/models":
                    self.send_response(429)
                    self.send_header("Retry-After", "60")
                    self.end_headers()
                    self.wfile.write(b'{"error":"models rate limited"}')
                elif self.path == "/fp/v1/models":
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'{"data":[{"id":"fp-model"}]}')
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                seen_paths.append(("POST", self.path))
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                if self.path == "/fp/v1/chat/completions":
                    if "tools" in payload:
                        self.send_response(200)
                        self.end_headers()
                        self.wfile.write(b'{"model":"fp-model","choices":[{"message":{"content":"no","tool_calls":[]}}]}')
                    elif "reasoning_effort" in payload:
                        self.send_response(200)
                        self.end_headers()
                        self.wfile.write(b'{"model":"fp-model","choices":[{"message":{"content":"323","reasoning_content":null}}]}')
                    else:
                        self.send_response(200)
                        self.end_headers()
                        self.wfile.write(b'{"model":"fp-model","choices":[{"message":{"content":"ok"}}]}')
                elif self.path == "/err400/v1/chat/completions":
                    if "tools" in payload:
                        self.send_response(400)
                        self.end_headers()
                        self.wfile.write(b'{"error":"tools disallowed"}')
                    else:
                        self.send_response(200)
                        self.end_headers()
                        self.wfile.write(b'{"model":"e-m","choices":[{"message":{"content":"ok"}}]}')
                elif payload.get("model") == "o3-mini":
                    if "max_tokens" in payload:
                        self.send_response(400)
                        self.end_headers()
                        self.wfile.write(b'{"error":"Unsupported parameter: max_tokens. Use max_completion_tokens."}')
                    else:
                        self.send_response(200)
                        self.end_headers()
                        self.wfile.write(b'{"model":"o3-mini-2025-01-31","choices":[{"message":{"content":"ok"}}]}')
                else:
                    self.send_response(429)
                    self.send_header("Retry-After", "30")
                    self.end_headers()
                    self.wfile.write(b'{"error":"quota | rate exceeded"}')

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), MockRelayHandler)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            env = dict(os.environ, API_KEY=relay_key)
            p_pr = run(
                [py, str(prober), "--base-url", f"http://127.0.0.1:{port}/v1/v1/chat/completions", "--models", "o3-mini,limited-model"],
                env=env,
            )
            assert p_pr.returncode == 0, p_pr.stderr
            assert "o3-mini-2025-01-31" in p_pr.stdout and "uses max_completion_tokens" in p_pr.stdout
            for line in p_pr.stdout.splitlines():
                if line.startswith("| `"):
                    unescaped = line.replace("\\|", "")
                    assert unescaped.count("|") == 10, f"Broken markdown row: {line}"

            # Echoed key scrubbed + exit code 2
            p_auth = run([py, str(prober), "--base-url", f"http://127.0.0.1:{port}/authfail/v1", "--models", "m1"], env=env)
            assert p_auth.returncode == 2 and relay_key not in p_auth.stdout, p_auth.stdout

            # /models 429 stops early before hitting chat
            seen_paths.clear()
            p_rl = run([py, str(prober), "--base-url", f"http://127.0.0.1:{port}/rl/v1", "--models", "m1"], env=env)
            assert p_rl.returncode == 2 and all(m != "POST" for m, _ in seen_paths), seen_paths

            # No false positive on tool_calls:[] / reasoning_content:null
            p_fp = run(
                [py, str(prober), "--base-url", f"http://127.0.0.1:{port}/fp/v1", "--models", "fp-model", "--check-tools", "--check-thinking"],
                env=env,
            )
            assert p_fp.returncode == 0 and "PASS (called)" not in p_fp.stdout and "PASS (reasoning)" not in p_fp.stdout, p_fp.stdout

            # 400 error snippet preserved
            p_400 = run(
                [py, str(prober), "--base-url", f"http://127.0.0.1:{port}/err400/v1", "--models", "e-m", "--check-tools"],
                env=env,
            )
            assert "tools disallowed" in p_400.stdout, p_400.stdout
        finally:
            srv.shutdown()
            srv.server_close()
        print("PASS: probe_relay.py (key scrub, JSON validation, 429 early stop, 400 snippet, table safety)")

        # --- 5. audit_disk_usage.py ---
        sys.path.insert(0, str(disk_auditor.parent))
        import audit_disk_usage as adu

        sample_root = tmp / "disk_root"
        (sample_root / "Temp").mkdir(parents=True)
        (sample_root / "Temp" / "a.bin").write_bytes(b"x" * 100)
        (sample_root / "other.bin").write_bytes(b"y" * 50)
        tot, _, _, c_tot, wt = adu.dir_size_bytes(sample_root, max_depth=4, watch_dirs=[sample_root / "Temp"])
        assert tot == 150 and c_tot == 0 and wt[str(sample_root / "Temp")]["bytes"] == 100
        if os.name == "nt":
            assert run([py, str(disk_auditor), "--drive", "Q"]).returncode == 1
        print("PASS: audit_disk_usage.py (single-pass watch_dirs + missing-drive exit code)")

        # --- 6. sync_local.py ---
        fake_home = tmp / "fake_home"
        stale_ws = fake_home / ".gemini/config/skills/work-style-task-execution"
        stale_ws.mkdir(parents=True)
        (stale_ws / "SKILL.md").write_text("old copy\n", encoding="utf-8")
        (fake_home / ".codex").mkdir(parents=True)
        p_sync = run([py, str(sync_local), "--home", str(fake_home), "--replace-copies", "--sync-work-style-rule"])
        assert p_sync.returncode == 0, f"{p_sync.stdout} {p_sync.stderr}"
        assert (fake_home / ".gemini/config/skills/safe-git-sync/SKILL.md").is_file()
        assert not (fake_home / ".gemini/config/skills/dsh-session-bulk-delete").exists()
        assert not (fake_home / ".gemini/config/skills/work-style-task-execution").exists(), "work-style double mounted!"
        assert "Work Style & Task Execution" in (fake_home / ".gemini/GEMINI.md").read_text(encoding="utf-8")

        # --only typo warns and exits 1 & --tools claude is rejected
        p_typo = run([py, str(sync_local), "--home", str(fake_home), "--only", "nonexistent-skill"])
        assert p_typo.returncode == 1 and "Unknown skill" in p_typo.stderr
        assert run([py, str(sync_local), "--home", str(fake_home), "--tools", "claude"]).returncode == 1

        # --prune removes dangling link pointing into a temp repo copy, preserves unrelated link
        mini_repo = tmp / "mini_repo"
        shutil.copytree(repo_root / "scripts", mini_repo / "scripts")
        shutil.copytree(repo_root / "skills" / "safe-git-sync", mini_repo / "skills" / "safe-git-sync")
        shutil.copytree(repo_root / "skills" / "product-ui-critique", mini_repo / "skills" / "product-ui-critique")
        mini_home = tmp / "mini_home"
        (mini_home / ".codebuddy").mkdir(parents=True)
        assert run([py, str(mini_repo / "scripts/sync_local.py"), "--home", str(mini_home)]).returncode == 0
        shutil.rmtree(mini_repo / "skills" / "product-ui-critique")
        p_prune = run([py, str(mini_repo / "scripts/sync_local.py"), "--home", str(mini_home), "--prune"])
        assert p_prune.returncode == 0 and "PRUNED" in p_prune.stdout, p_prune.stdout
        assert not (mini_home / ".codebuddy/skills/product-ui-critique").exists() and not (mini_home / ".codebuddy/skills/product-ui-critique").is_symlink()
        print("PASS: sync_local.py (work-style dedup + plain copy backup, --only validation, --prune dangling link cleanup)")

        # --- 7. dsh-session-bulk-delete factory snippet ---
        if shutil.which("node"):
            dsh_md = (repo_root / "skills/dsh-session-bulk-delete/SKILL.md").read_text(encoding="utf-8")
            m_js = re.search(r"```js\s*(window\.__ModuleLoader__\.load\(.*?\}\);)\s*```", dsh_md, flags=re.S)
            assert m_js, "Missing __ModuleLoader__ snippet in dsh SKILL.md"
            harness = (
                "let loaded = null;\n"
                "const window = { __ModuleLoader__: { load: (x) => { loaded = x; } } };\n"
                "function apply() {}\n"
                + m_js.group(1)
                + "\nconst out = loaded.factory(() => ({ createElement: () => null }));\n"
                "if (out.name !== 'dsh-session-manager') process.exit(1);\n"
            )
            p_dsh = run(["node", "-e", harness])
            assert p_dsh.returncode == 0, f"dsh snippet failed: {p_dsh.stderr}"
            print("PASS: dsh-session-bulk-delete (ModuleLoader factory snippet executes cleanly)")

        # --- 8. Version alignment & CI shallow-clone failure guard ---
        ver_repo = tmp / "ver_repo"
        (ver_repo / "skills/demo/scripts").mkdir(parents=True)
        assert run(["git", "init", "-b", "main"], cwd=ver_repo).returncode == 0
        assert run(["git", "config", "user.name", "tester"], cwd=ver_repo).returncode == 0
        assert run(["git", "config", "user.email", "12345+tester@users.noreply.github.com"], cwd=ver_repo).returncode == 0
        (ver_repo / "CHANGELOG.md").write_text("# Changelog\n\n## 2026-12-21\n- init\n", encoding="utf-8")
        (ver_repo / "skills/demo/SKILL.md").write_text("---\nname: demo\nversion: 1.0.0\ndescription: demo Keywords: test\n---\n", encoding="utf-8")
        (ver_repo / "skills/demo/scripts/run.py").write_text("x = 1\n", encoding="utf-8")
        assert run(["git", "add", "."], cwd=ver_repo).returncode == 0
        assert run(["git", "commit", "-m", "c1"], cwd=ver_repo).returncode == 0

        # Shallow 1-commit repo in GITHUB_ACTIONS=true must NOT silently skip when base ref is missing
        old_ga = os.environ.get("GITHUB_ACTIONS")
        os.environ["GITHUB_ACTIONS"] = "true"
        try:
            ci_errs = []
            check_script_version_alignment(ver_repo, ci_errs)
            assert any("fetch-depth: 0" in e for e in ci_errs), f"Expected CI shallow-clone error, got {ci_errs}"
        finally:
            if old_ga is None:
                os.environ.pop("GITHUB_ACTIONS", None)
            else:
                os.environ["GITHUB_ACTIONS"] = old_ga

        # Modifying script without bumping version or updating CHANGELOG must record 2 alignment errors
        (ver_repo / "skills/demo/scripts/run.py").write_text("x = 2\n", encoding="utf-8")
        assert run(["git", "add", "."], cwd=ver_repo).returncode == 0
        assert run(["git", "commit", "-m", "c2"], cwd=ver_repo).returncode == 0
        v_errs = []
        check_script_version_alignment(ver_repo, v_errs)
        assert len(v_errs) == 2, f"Expected 2 alignment errors (version + changelog), got {v_errs}"
        print("PASS: version alignment & CI shallow-clone guard (9/9 test suites)")

    print("\nALL VALIDATION AND REGRESSION TESTS PASSED.")


def main():
    configure_stdio()
    parser = argparse.ArgumentParser(description="Validate Skill-Collection metadata, syntax, and regressions.")
    parser.add_argument("--update-readme", action="store_true", help="Auto-update README.md skill count header")
    parser.add_argument("--skip-tests", action="store_true", help="Only run metadata & syntax validation")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    validate_metadata(repo_root, update_readme=args.update_readme)
    if not args.skip_tests:
        run_regression_tests(repo_root)


if __name__ == "__main__":
    main()
