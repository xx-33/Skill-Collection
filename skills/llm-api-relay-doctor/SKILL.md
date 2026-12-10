---
name: llm-api-relay-doctor
version: 1.0.0
description: >-
  Low-cost connectivity, protocol, and capability diagnostics for OpenAI- and
  Anthropic-compatible LLM API endpoints and third-party relays. Use this skill
  whenever the user asks to test an API Base URL and key, list available models,
  verify whether models truly support streaming, tool calling, vision, or
  reasoning/thinking fields, or troubleshoot HTTP 401/403/404/422/429 and TLS
  failures. Skip for general coding tasks unrelated to diagnosing LLM endpoints.
---

# LLM API Relay Doctor

Diagnose any OpenAI-compatible or Anthropic-compatible LLM endpoint or relay
with **minimal token spend**, **zero plaintext secret persistence**, and
**clear, actionable pass/fail tables**.

## Security & Quota Guardrails

1. **Never persist plaintext API keys** in repository files, scripts, or logs.
   Pass keys via environment variables (`API_KEY`) or interactive CLI arguments,
   and always mask them in printed reports (`sk-***abcd`).
2. **Protect user quota**: never flood a relay with high-concurrency probes.
   Test sequentially with `max_tokens=1` (or `max_tokens=16` for tool/thinking
   probes) and stop early on `401` / `403` / `429`.
3. **Respect rate limits**: if HTTP `429` occurs, report the rate-limit headers
   and pause rather than hammering retries.

## Diagnostic Checklist

Run the bundled zero-dependency probe script [probe_relay.py](./scripts/probe_relay.py)
(uses Python stdlib `urllib` only — no `pip install` needed):

```bash
# Linux / macOS
API_KEY="sk-..." python scripts/probe_relay.py \
  --base-url "https://api.example.com/v1" \
  --models "model-a,model-b" \
  --check-stream --check-tools --check-thinking

# Windows PowerShell
$env:API_KEY="sk-..."; python scripts/probe_relay.py `
  --base-url "https://api.example.com/v1" `
  --models "model-a,model-b" `
  --check-stream --check-tools --check-thinking
```

### What Gets Checked
1. **Protocol & URL Normalization**:
   - Distinguishes OpenAI Chat Completions (`/v1/chat/completions`), OpenAI
     Responses (`/v1/responses`), and Anthropic Messages (`/v1/messages`).
   - Detects common misconfigurations (missing `/v1`, duplicated `/v1/v1`,
     trailing `/chat/completions` pasted into a Base URL field).
2. **Model Catalog Discovery (`GET /v1/models`)**:
   - Lists exposed model IDs (truncated cleanly if hundreds exist) and verifies
     exact spelling of requested model names.
3. **Minimal Inference Health (`max_tokens=1`)**:
   - Measures HTTP status, round-trip latency (ms), and returned `model` field
     (useful for detecting silent model aliasing on relays).
4. **Optional Capability Probes (opt-in flags to save quota)**:
   - `--check-stream`: validates real SSE `data: ...` streaming chunks.
   - `--check-tools`: sends a tiny 1-tool schema to verify Function/Tool Calling
     support (many relays advertise a model that silently drops or rejects
     `tools`).
   - `--check-thinking`: checks whether `reasoning_content` / `reasoning` fields
     appear and whether `reasoning_effort` is accepted or returns `400`/`422`.
   - `--check-vision`: sends a tiny 1×1 PNG data URI to confirm multimodal
     `image_url` acceptance.

## Common Error Triage Table

| Symptom / Code | Most Likely Root Cause | Concrete Fix |
| :--- | :--- | :--- |
| `401 Unauthorized` / `USER_INACTIVE` | Invalid/revoked key, wrong auth header (`Bearer` vs `x-api-key`), or disabled relay account | Verify key & provider protocol (`--protocol anthropic` vs `openai`) |
| `404 Not Found` | Base URL missing `/v1` or appended path twice (`/v1/v1/chat/completions`) | Normalize Base URL to `https://<host>/v1` |
| `400` / `422` on `reasoning_effort` or `tools` | Upstream/relay rejects optional parameter | Strip unsupported parameter or disable thinking/tools for that model |
| `429 Too Many Requests` | Rate limit or exhausted balance/quota | Check balance, reduce concurrency, wait 60s before re-testing |
| `SSLError` / `Timeout` / `ConnectionReset` | Local proxy mismatch, unstable relay TLS, or blocked upstream | Test with/without proxy env vars (`HTTP_PROXY`/`HTTPS_PROXY`) |

## Output Format

Always conclude with:
1. **One-line verdict** (usable / partially usable / blocked + root cause).
2. **Compact Markdown result table**: Model | Status | Latency | Actual Returned Model | Stream | Tools | Thinking/Vision | Notes.
3. **Ready-to-paste client config snippet** with the key placeholder `<YOUR_API_KEY>` (never echoing the raw secret).
