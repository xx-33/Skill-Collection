#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Zero-dependency LLM API / Relay health & capability prober (Python stdlib only).

Reads API key from --api-key or API_KEY environment variable, never writes keys
to disk, and probes sequentially with minimal max_tokens to protect user quota.

Usage:
  API_KEY="sk-..." python probe_relay.py \
    --base-url "https://api.example.com/v1" \
    --models "deepseek-chat,gpt-4o-mini" \
    --check-stream --check-tools
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request


TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def mask_key(k: str) -> str:
    if not k:
        return "(empty)"
    if len(k) <= 8:
        return "***"
    return f"{k[:4]}***{k[-4:]}"


def normalize_base_url(url: str) -> str:
    u = (url or "").strip().rstrip("/")
    for suffix in ("/chat/completions", "/responses", "/messages", "/models"):
        if u.endswith(suffix):
            u = u[: -len(suffix)].rstrip("/")
    return u


def http_json(url: str, headers: dict, payload=None, timeout: int = 20):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            ms = int((time.perf_counter() - t0) * 1000)
            return resp.status, ms, raw
    except urllib.error.HTTPError as e:
        ms = int((time.perf_counter() - t0) * 1000)
        body = ""
        try:
            body = e.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        return e.code, ms, body
    except Exception as e:
        ms = int((time.perf_counter() - t0) * 1000)
        return 0, ms, f"{type(e).__name__}: {e}"


def probe_stream(url: str, headers: dict, payload: dict, timeout: int = 20):
    p = dict(payload)
    p["stream"] = True
    req = urllib.request.Request(url, data=json.dumps(p).encode("utf-8"), headers=headers, method="POST")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            chunks = 0
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if line.startswith("data:"):
                    chunks += 1
                    if chunks >= 2 or "[DONE]" in line:
                        break
            ms = int((time.perf_counter() - t0) * 1000)
            return resp.status == 200 and chunks > 0, f"HTTP {resp.status} ({ms}ms, {chunks} SSE events)"
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}"
    except Exception as e:
        return False, type(e).__name__


def list_models(base_url: str, headers: dict, timeout: int):
    url = base_url + "/models"
    code, ms, raw = http_json(url, headers, None, timeout=timeout)
    if code != 200:
        return code, ms, [], raw[:180]
    try:
        obj = json.loads(raw)
        ids = [str(m.get("id") or "") for m in (obj.get("data") or []) if isinstance(m, dict) and m.get("id")]
        return code, ms, ids, ""
    except Exception as e:
        return code, ms, [], f"JSON parse error: {e}"


def main():
    parser = argparse.ArgumentParser(description="Low-cost LLM API / relay health & capability diagnostic tool.")
    parser.add_argument("--base-url", required=True, help="API Base URL (e.g. https://api.example.com/v1)")
    parser.add_argument("--api-key", default="", help="API key (prefer setting API_KEY env var instead)")
    parser.add_argument("--protocol", choices=["openai", "anthropic"], default="openai", help="Protocol format (default: openai)")
    parser.add_argument("--models", default="", help="Comma-separated model IDs to test (if omitted, lists /models only)")
    parser.add_argument("--list-limit", type=int, default=30, help="Max models to print from /models (default: 30)")
    parser.add_argument("--check-stream", action="store_true", help="Verify SSE streaming support")
    parser.add_argument("--check-tools", action="store_true", help="Verify function/tool calling support")
    parser.add_argument("--check-thinking", action="store_true", help="Check reasoning_effort acceptance / reasoning output")
    parser.add_argument("--check-vision", action="store_true", help="Check multimodal image_url acceptance (1x1 PNG)")
    parser.add_argument("--timeout", type=int, default=20, help="Per-request timeout in seconds (default: 20)")
    args = parser.parse_args()

    api_key = (args.api_key or os.environ.get("API_KEY") or "").strip()
    if not api_key:
        print("[error] Missing API key. Pass --api-key or set the API_KEY environment variable.", file=sys.stderr)
        sys.exit(1)

    base_url = normalize_base_url(args.base_url)
    print(f"# LLM Relay Doctor Report")
    print(f"- Base URL: `{base_url}`")
    print(f"- Protocol: `{args.protocol}`")
    print(f"- API Key:  `{mask_key(api_key)}`")
    print()

    if args.protocol == "anthropic":
        headers = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "User-Agent": "llm-relay-doctor/1.0",
        }
        chat_url = base_url + "/messages"
    else:
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "llm-relay-doctor/1.0",
        }
        chat_url = base_url + "/chat/completions"

    # 1. Discover /models
    m_code, m_ms, m_ids, m_err = list_models(base_url, headers, args.timeout)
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
    if not models_to_test:
        return

    print("## 2. Per-Model Capability Matrix")
    print("| Model | Basic | Latency | Returned Model | Stream | Tools | Thinking | Vision | Notes |")
    print("| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |")

    for model in models_to_test:
        if args.protocol == "anthropic":
            base_payload = {
                "model": model,
                "max_tokens": 4,
                "messages": [{"role": "user", "content": "hi"}],
            }
        else:
            base_payload = {
                "model": model,
                "max_tokens": 4,
                "messages": [{"role": "user", "content": "hi"}],
            }

        code, ms, raw = http_json(chat_url, headers, base_payload, timeout=args.timeout)
        returned_model = "-"
        note = ""
        if code == 200:
            basic = "PASS"
            try:
                j = json.loads(raw)
                returned_model = str(j.get("model") or "-")
            except Exception:
                note = "non-JSON 200"
        else:
            basic = f"FAIL ({code})"
            note = " ".join(raw.split())[:80]

        stream_res = "-"
        tools_res = "-"
        think_res = "-"
        vision_res = "-"

        if code == 200:
            if args.check_stream:
                ok, info = probe_stream(chat_url, headers, base_payload, timeout=args.timeout)
                stream_res = "PASS" if ok else f"FAIL ({info})"

            if args.check_tools and args.protocol == "openai":
                tp = {
                    "model": model,
                    "max_tokens": 24,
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
                tc, _, traw = http_json(chat_url, headers, tp, timeout=args.timeout)
                if tc == 200:
                    tools_res = "PASS (called)" if "tool_calls" in traw else "ACCEPTED"
                else:
                    tools_res = f"FAIL ({tc})"

            if args.check_thinking and args.protocol == "openai":
                thp = {
                    "model": model,
                    "max_tokens": 32,
                    "reasoning_effort": "low",
                    "messages": [{"role": "user", "content": "What is 17*19?"}],
                }
                hc, _, hraw = http_json(chat_url, headers, thp, timeout=args.timeout)
                if hc == 200:
                    has_r = ("reasoning_content" in hraw) or ('"reasoning"' in hraw)
                    think_res = "PASS (reasoning)" if has_r else "ACCEPTED"
                else:
                    think_res = f"REJECT ({hc})"

            if args.check_vision and args.protocol == "openai":
                vp = {
                    "model": model,
                    "max_tokens": 8,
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
                vc, _, _ = http_json(chat_url, headers, vp, timeout=args.timeout)
                vision_res = "PASS" if vc == 200 else f"FAIL ({vc})"

        print(
            f"| `{model}` | {basic} | {ms}ms | `{returned_model}` | {stream_res} | {tools_res} | {think_res} | {vision_res} | {note} |"
        )
        if code in (401, 403):
            print("\nStopped early due to authentication/authorization failure (HTTP 401/403).")
            break


if __name__ == "__main__":
    main()
