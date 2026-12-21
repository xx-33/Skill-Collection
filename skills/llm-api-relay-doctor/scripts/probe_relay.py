#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Zero-dependency LLM API / Relay health & capability prober (Python stdlib only).

Reads API key from API_KEY (or OPENAI_API_KEY / ANTHROPIC_API_KEY) env var,
--api-key-stdin, or --api-key, never writes keys to disk, scrubs echoed keys
from every error message, validates JSON response structures instead of raw
substrings, and probes sequentially with minimal token budgets to protect quota.

Usage:
  API_KEY="your-api-key" py probe_relay.py \
    --base-url "https://api.example.com/v1" \
    --models "deepseek-chat,gpt-4o-mini" \
    --check-stream --check-tools
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "+A8AAQUBAScY42YAAAAASUVORK5CYII="
)

RATE_LIMIT_HEADERS = (
    "retry-after",
    "x-ratelimit-limit-requests",
    "x-ratelimit-remaining-requests",
    "x-ratelimit-reset-requests",
    "x-ratelimit-limit-tokens",
    "x-ratelimit-remaining-tokens",
    "x-ratelimit-reset-tokens",
)


def configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def mask_key(k: str) -> str:
    if not k:
        return "(empty)"
    if len(k) <= 8:
        return "***"
    return f"{k[:4]}***{k[-4:]}"


def scrub_key(text: str, api_key: str) -> str:
    """Redact any echoed plaintext or URL-encoded API key from server/exception messages."""
    out = str(text or "")
    if not api_key:
        return out
    masked = mask_key(api_key)
    out = out.replace(api_key, masked)
    quoted = urllib.parse.quote(api_key, safe="")
    if quoted and quoted != api_key:
        out = out.replace(quoted, masked)
    return out


def sanitize_md_cell(text: str) -> str:
    return " ".join(str(text or "").split()).replace("|", "\\|")


def short_error_snippet(raw: str, api_key: str, limit: int = 60) -> str:
    cleaned = scrub_key(" ".join(str(raw or "").split()), api_key)
    if len(cleaned) > limit:
        return cleaned[: limit - 1] + "…"
    return cleaned


def normalize_base_url(url: str):
    """Normalize Base URL and return (normalized_url, warnings)."""
    warnings = []
    u = (url or "").strip().rstrip("/")
    for suffix in ("/chat/completions", "/responses", "/messages", "/models"):
        if u.endswith(suffix):
            u = u[: -len(suffix)].rstrip("/")
            warnings.append(f"Stripped trailing endpoint suffix `{suffix}`")
    if re.search(r"/v1/v1(?:/|$)", u):
        u = re.sub(r"(/v1)+(?=/|$)", "/v1", u)
        warnings.append("Collapsed duplicated `/v1/v1` segment")
    if not re.search(r"/v\d+(?:alpha|beta)?$", u):
        warnings.append("Base URL has no trailing `/v1` — verify whether this provider expects `/v1`")
    return u, warnings


def extract_rate_limit_info(headers) -> str:
    if not headers:
        return ""
    found = []
    for k, v in headers.items():
        if k.lower() in RATE_LIMIT_HEADERS:
            found.append(f"{k}: {v}")
    return "; ".join(found)


def has_openai_tool_call(raw: str) -> bool:
    try:
        obj = json.loads(raw)
    except Exception:
        return False
    for choice in (obj.get("choices") or []):
        msg = choice.get("message") if isinstance(choice, dict) else None
        if isinstance(msg, dict):
            tc = msg.get("tool_calls")
            if isinstance(tc, list) and len(tc) > 0:
                return True
            if isinstance(msg.get("function_call"), dict) and msg["function_call"].get("name"):
                return True
    return False


def has_openai_reasoning(raw: str) -> bool:
    try:
        obj = json.loads(raw)
    except Exception:
        return False
    for choice in (obj.get("choices") or []):
        msg = choice.get("message") if isinstance(choice, dict) else None
        if isinstance(msg, dict):
            rc = msg.get("reasoning_content")
            if isinstance(rc, str) and rc.strip():
                return True
            rs = msg.get("reasoning")
            if (isinstance(rs, str) and rs.strip()) or (isinstance(rs, (dict, list)) and len(rs) > 0):
                return True
    return False


def has_anthropic_block(raw: str, block_types: tuple) -> bool:
    try:
        obj = json.loads(raw)
    except Exception:
        return False
    for block in (obj.get("content") or []):
        if not isinstance(block, dict):
            continue
        btype = block.get("type")
        if btype == "tool_use" and "tool_use" in block_types:
            return True
        if btype == "thinking" and "thinking" in block_types:
            if isinstance(block.get("thinking"), str) and block["thinking"].strip():
                return True
        if btype == "redacted_thinking" and "redacted_thinking" in block_types:
            if block.get("data"):
                return True
    return False


def http_json(url: str, headers: dict, payload=None, timeout: int = 20):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            ms = int((time.perf_counter() - t0) * 1000)
            return resp.status, ms, raw, dict(resp.headers.items())
    except urllib.error.HTTPError as e:
        ms = int((time.perf_counter() - t0) * 1000)
        body = ""
        try:
            body = e.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        resp_headers = dict(e.headers.items()) if e.headers else {}
        return e.code, ms, body, resp_headers
    except Exception as e:
        ms = int((time.perf_counter() - t0) * 1000)
        return 0, ms, f"{type(e).__name__}: {e}", {}


def probe_stream(url: str, headers: dict, payload: dict, timeout: int = 20):
    p = dict(payload)
    p["stream"] = True
    req = urllib.request.Request(url, data=json.dumps(p).encode("utf-8"), headers=headers, method="POST")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = str(resp.headers.get("Content-Type") or "").lower()
            is_sse_ctype = "text/event-stream" in ctype
            chunks = 0
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if line.startswith("data:"):
                    chunks += 1
                    if chunks >= 2 or "[DONE]" in line:
                        break
            ms = int((time.perf_counter() - t0) * 1000)
            ok = resp.status == 200 and chunks > 0
            ct_note = "" if is_sse_ctype else f", non-SSE Content-Type: {ctype or '(missing)'}"
            return ok, f"HTTP {resp.status} ({ms}ms, {chunks} SSE events{ct_note})", dict(resp.headers.items())
    except urllib.error.HTTPError as e:
        resp_headers = dict(e.headers.items()) if e.headers else {}
        rl = extract_rate_limit_info(resp_headers) if e.code == 429 else ""
        detail = f"HTTP {e.code}" + (f" [{rl}]" if rl else "")
        return False, detail, resp_headers
    except Exception as e:
        return False, type(e).__name__, {}


def list_models(base_url: str, headers: dict, timeout: int, api_key: str):
    url = base_url + "/models"
    code, ms, raw, resp_headers = http_json(url, headers, None, timeout=timeout)
    if code != 200:
        rl = extract_rate_limit_info(resp_headers) if code == 429 else ""
        msg = scrub_key(" ".join(raw.split())[:180], api_key) + (f" [{rl}]" if rl else "")
        return code, ms, [], msg
    try:
        obj = json.loads(raw)
        ids = [str(m.get("id") or "") for m in (obj.get("data") or []) if isinstance(m, dict) and m.get("id")]
        return code, ms, ids, ""
    except Exception as e:
        return code, ms, [], scrub_key(f"JSON parse error: {e}", api_key)


def main():
    configure_stdio()
    parser = argparse.ArgumentParser(description="Low-cost LLM API / relay health & capability diagnostic tool.")
    parser.add_argument("--base-url", required=True, help="API Base URL (e.g. https://api.example.com/v1)")
    parser.add_argument("--api-key", default="", help="API key (avoid shell history; prefer API_KEY env var or --api-key-stdin)")
    parser.add_argument("--api-key-stdin", action="store_true", help="Read API key from stdin (safer than --api-key)")
    parser.add_argument("--protocol", choices=["openai", "anthropic"], default="openai", help="Protocol format (default: openai)")
    parser.add_argument("--models", default="", help="Comma-separated model IDs to test (if omitted, lists /models only)")
    parser.add_argument("--list-limit", type=int, default=30, help="Max models to print from /models (default: 30)")
    parser.add_argument("--check-stream", action="store_true", help="Verify SSE streaming support")
    parser.add_argument("--check-tools", action="store_true", help="Verify function/tool calling support")
    parser.add_argument("--check-thinking", action="store_true", help="Check reasoning_effort / thinking block support")
    parser.add_argument("--check-vision", action="store_true", help="Check multimodal image acceptance (1x1 PNG)")
    parser.add_argument("--user-agent", default="", help="Optional custom HTTP User-Agent (defaults to standard SDK UA to avoid WAF 403)")
    parser.add_argument("--timeout", type=int, default=20, help="Per-request timeout in seconds (default: 20)")
    parser.add_argument("--strict", action="store_true", help="Exit with code 2 if any probed model fails")
    args = parser.parse_args()

    api_key = ""
    if args.api_key_stdin:
        api_key = sys.stdin.readline().strip()
    elif args.api_key:
        print("[warn] --api-key may be recorded in shell history; prefer API_KEY env var or --api-key-stdin.", file=sys.stderr)
        api_key = args.api_key.strip()
    else:
        fallback_env = "ANTHROPIC_API_KEY" if args.protocol == "anthropic" else "OPENAI_API_KEY"
        api_key = (os.environ.get("API_KEY") or os.environ.get(fallback_env) or "").strip()

    if not api_key:
        print("[error] Missing API key. Set API_KEY (or OPENAI_API_KEY/ANTHROPIC_API_KEY), use --api-key-stdin, or pass --api-key.", file=sys.stderr)
        sys.exit(1)

    base_url, url_warnings = normalize_base_url(args.base_url)
    print("# LLM Relay Doctor Report")
    print(f"- Base URL: `{base_url}`")
    print(f"- Protocol: `{args.protocol}`")
    print(f"- API Key:  `{mask_key(api_key)}`")
    for w in url_warnings:
        print(f"- URL Note: {w}")
    print()

    if args.protocol == "anthropic":
        ua = args.user_agent.strip() or "Anthropic/Python 0.45.0"
        headers = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "User-Agent": ua,
        }
        chat_url = base_url + "/messages"
    else:
        ua = args.user_agent.strip() or "OpenAI/Python 1.60.0"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": ua,
        }
        chat_url = base_url + "/chat/completions"

    # 1. Discover /models
    m_code, m_ms, m_ids, m_err = list_models(base_url, headers, args.timeout, api_key)
    if m_code == 200:
        shown = m_ids[: args.list_limit]
        extra = f" (+{len(m_ids) - len(shown)} more)" if len(m_ids) > len(shown) else ""
        print(f"## 1. Model Catalog (`GET /models`: HTTP 200, {m_ms}ms, {len(m_ids)} models)")
        print(", ".join(f"`{x}`" for x in shown) + extra)
    else:
        print(f"## 1. Model Catalog (`GET /models`: HTTP {m_code}, {m_ms}ms)")
        print(f"- Note: `{m_err}`")
    print()

    models_to_test = [m.strip() for m in args.models.split(",") if m.strip()]
    if m_code == 429 or (m_code == 401 and (args.protocol != "anthropic" or not models_to_test)):
        label = "authentication failure (HTTP 401)" if m_code == 401 else "rate limit (HTTP 429)"
        print(f"Stopped early after `GET /models` returned {label}.")
        sys.exit(2)

    if not models_to_test:
        if m_code != 200:
            sys.exit(2)
        return

    print("## 2. Per-Model Capability Matrix")
    print("| Model | Basic | Latency | Returned Model | Stream | Tools | Thinking | Vision | Notes |")
    print("| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |")

    passed_models = 0
    failed_models = 0

    for model in models_to_test:
        token_key = "max_tokens"
        base_payload = {
            "model": model,
            "max_tokens": 1,
            "messages": [{"role": "user", "content": "hi"}],
        }

        code, ms, raw, resp_headers = http_json(chat_url, headers, base_payload, timeout=args.timeout)
        notes = []

        if args.protocol == "openai" and code == 400 and "max_completion_tokens" in raw:
            token_key = "max_completion_tokens"
            base_payload = {
                "model": model,
                "max_completion_tokens": 16,
                "messages": [{"role": "user", "content": "hi"}],
            }
            code, ms, raw, resp_headers = http_json(chat_url, headers, base_payload, timeout=args.timeout)
            if code == 200:
                notes.append("uses max_completion_tokens")

        returned_model = "-"
        if code == 200:
            basic = "PASS"
            passed_models += 1
            try:
                j = json.loads(raw)
                returned_model = str(j.get("model") or "-")
            except Exception:
                notes.append("non-JSON 200")
        else:
            basic = f"FAIL ({code})"
            failed_models += 1
            err_snip = short_error_snippet(raw, api_key, 80)
            if err_snip:
                notes.append(err_snip)
            if code == 429:
                rl = extract_rate_limit_info(resp_headers)
                if rl:
                    notes.append(rl)

        stream_res = "-"
        tools_res = "-"
        think_res = "-"
        vision_res = "-"
        hit_rate_limit = code == 429

        if code == 200:
            if args.check_stream:
                ok, info, _ = probe_stream(chat_url, headers, base_payload, timeout=args.timeout)
                stream_res = "PASS" if ok else f"FAIL ({sanitize_md_cell(info)})"
                if ok and "non-SSE" in info:
                    notes.append("stream lacked text/event-stream")
                if "HTTP 429" in info:
                    hit_rate_limit = True

            if args.check_tools and not hit_rate_limit:
                if args.protocol == "anthropic":
                    tp = {
                        "model": model,
                        "max_tokens": 32,
                        "messages": [{"role": "user", "content": "Call ping tool with value ok."}],
                        "tools": [
                            {
                                "name": "ping",
                                "description": "Return pong",
                                "input_schema": {
                                    "type": "object",
                                    "properties": {"value": {"type": "string"}},
                                    "required": ["value"],
                                },
                            }
                        ],
                    }
                    tc, _, traw, _ = http_json(chat_url, headers, tp, timeout=args.timeout)
                    if tc == 200:
                        tools_res = "PASS (called)" if has_anthropic_block(traw, ("tool_use",)) else "ACCEPTED"
                    else:
                        tools_res = f"FAIL ({tc})"
                        snip = short_error_snippet(traw, api_key, 60)
                        if snip:
                            notes.append(f"tools: {snip}")
                        hit_rate_limit = tc == 429
                else:
                    tp = {
                        "model": model,
                        token_key: 64 if token_key == "max_completion_tokens" else 24,
                        "messages": [{"role": "user", "content": "Call ping tool with value ok."}],
                        "tools": [
                            {
                                "type": "function",
                                "function": {
                                    "name": "ping",
                                    "description": "Return pong",
                                    "parameters": {
                                        "type": "object",
                                        "properties": {"value": {"type": "string"}},
                                        "required": ["value"],
                                    },
                                },
                            }
                        ],
                        "tool_choice": "auto",
                    }
                    tc, _, traw, _ = http_json(chat_url, headers, tp, timeout=args.timeout)
                    if tc == 200:
                        tools_res = "PASS (called)" if has_openai_tool_call(traw) else "ACCEPTED"
                    else:
                        tools_res = f"FAIL ({tc})"
                        snip = short_error_snippet(traw, api_key, 60)
                        if snip:
                            notes.append(f"tools: {snip}")
                        hit_rate_limit = tc == 429

            if args.check_thinking and not hit_rate_limit:
                if args.protocol == "anthropic":
                    thp = {
                        "model": model,
                        "max_tokens": 1040,
                        "thinking": {"type": "enabled", "budget_tokens": 1024},
                        "messages": [{"role": "user", "content": "What is 17*19?"}],
                    }
                    hc, _, hraw, _ = http_json(chat_url, headers, thp, timeout=args.timeout)
                    if hc == 200:
                        think_res = "PASS (thinking)" if has_anthropic_block(hraw, ("thinking", "redacted_thinking")) else "ACCEPTED"
                    else:
                        think_res = f"REJECT ({hc})"
                        snip = short_error_snippet(hraw, api_key, 60)
                        if snip:
                            notes.append(f"thinking: {snip}")
                        hit_rate_limit = hc == 429
                else:
                    thp = {
                        "model": model,
                        token_key: 64 if token_key == "max_completion_tokens" else 32,
                        "reasoning_effort": "low",
                        "messages": [{"role": "user", "content": "What is 17*19?"}],
                    }
                    hc, _, hraw, _ = http_json(chat_url, headers, thp, timeout=args.timeout)
                    if hc == 200:
                        think_res = "PASS (reasoning)" if has_openai_reasoning(hraw) else "ACCEPTED"
                    else:
                        think_res = f"REJECT ({hc})"
                        snip = short_error_snippet(hraw, api_key, 60)
                        if snip:
                            notes.append(f"thinking: {snip}")
                        hit_rate_limit = hc == 429

            if args.check_vision and not hit_rate_limit:
                if args.protocol == "anthropic":
                    vp = {
                        "model": model,
                        "max_tokens": 8,
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": "ok?"},
                                    {
                                        "type": "image",
                                        "source": {
                                            "type": "base64",
                                            "media_type": "image/png",
                                            "data": TINY_PNG_B64,
                                        },
                                    },
                                ],
                            }
                        ],
                    }
                else:
                    vp = {
                        "model": model,
                        token_key: 32 if token_key == "max_completion_tokens" else 8,
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": "ok?"},
                                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{TINY_PNG_B64}"}},
                                ],
                            }
                        ],
                    }
                vc, _, vraw, _ = http_json(chat_url, headers, vp, timeout=args.timeout)
                if vc == 200:
                    vision_res = "PASS"
                else:
                    vision_res = f"FAIL ({vc})"
                    snip = short_error_snippet(vraw, api_key, 60)
                    if snip:
                        notes.append(f"vision: {snip}")
                hit_rate_limit = vc == 429

        print(
            f"| `{sanitize_md_cell(model)}` | {basic} | {ms}ms | `{sanitize_md_cell(returned_model)}` | "
            f"{stream_res} | {tools_res} | {think_res} | {vision_res} | {sanitize_md_cell('; '.join(notes))} |"
        )
        if code in (401, 403):
            print("\nStopped early due to authentication/authorization failure (HTTP 401/403).")
            break
        if hit_rate_limit:
            print("\nStopped early due to rate limit (HTTP 429). Wait before retrying.")
            break

    if passed_models == 0 or (args.strict and failed_models > 0):
        sys.exit(2)


if __name__ == "__main__":
    main()
