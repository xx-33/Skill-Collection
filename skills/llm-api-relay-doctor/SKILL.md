---
name: llm-api-relay-doctor
version: 1.3.1
description: >-
  针对 OpenAI / Anthropic 兼容大模型 API 端点与第三方中转站的低消耗连通性、协议与能力体检。
  适用于用户要求测试 API Base URL 和 Key、列出可用模型、验证模型是否真实支持流式输出、
  Tool Calling、识图或推理/思考链字段，或排查 HTTP 401/403/404/422/429 与 TLS 故障的场景。
  不适用于与诊断 LLM 端点无关的常规编程任务。
  Keywords: test LLM API endpoint, relay health check, verify API key, SSE streaming, tool calling, vision probe.
---

# LLM API 中转站体检医生

以**最低 Token 消耗**、**零明文密钥落盘**和**清晰的通过/失败结论表**，诊断任意 OpenAI 或 Anthropic 兼容的大模型接口与第三方中转站。

## 安全与配额护栏

1. **绝不落盘或回显明文 API Key**：不写进仓库文件、脚本或日志。优先通过环境变量（`API_KEY`，缺失时自动回退 `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`）或 `--api-key-stdin` 传入（避免 `--api-key` 留进 shell 历史）。脚本不仅脱敏报告头部（如 `sk-1***abcd`），还会主动抹除服务端错误响应体与异常文本里回显的完整/URL 编码 Key。
2. **保护用户配额**：严禁高并发轰炸中转站。串行执行最小探测（基础连通性默认 `max_tokens=1`，遇到 OpenAI 推理模型拒绝 `max_tokens` 时自动回退 `max_completion_tokens=16`；Anthropic `--check-thinking` 按官方约束使用 `budget_tokens=1024, max_tokens=1040`）。`GET /models` 返回 `429`（或未指定 `--models` 且返回 `401`）时立即早停；模型请求遇到 `401` / `403` / `429` 立即早停。
3. **尊重限流**：遇到 HTTP `429` 时自动提取并打印 `Retry-After` / `X-RateLimit-*` 响应头并立即早停，而不是反复重试。
4. **可脚本化退出码**：全部模型失败或 `/models` 返回 `401`/`429` 时返回退出码 `2`；附加 `--strict` 时只要有任意模型失败即返回 `2`。

## 诊断流程

运行配套的零依赖探测脚本 [probe_relay.py](./scripts/probe_relay.py)（仅用 Python 标准库 `urllib`，无需 `pip install`；以下 `<SKILL_DIR>` 指当前 `SKILL.md` 所在目录）：

```bash
# Linux / macOS
API_KEY="sk-..." python3 "<SKILL_DIR>/scripts/probe_relay.py" \
  --base-url "https://api.example.com/v1" \
  --models "model-a,model-b" \
  --check-stream --check-tools --check-thinking

# Windows PowerShell（优先用 py 避开 Microsoft Store 占位别名）
$env:API_KEY="sk-..."; py "<SKILL_DIR>/scripts/probe_relay.py" `
  --base-url "https://api.example.com/v1" `
  --models "model-a,model-b" `
  --check-stream --check-tools --check-thinking
```

### 检查项说明
1. **协议与 URL 归一化**：
   - 区分 OpenAI Chat Completions（`/v1/chat/completions`）、OpenAI Responses（`/v1/responses`）与 Anthropic Messages（`/v1/messages`）。
   - 识别常见配置错误（缺少 `/v1`、重复 `/v1/v1`、把末尾 `/chat/completions` 误粘进 Base URL）。
2. **模型目录探测（`GET /v1/models`）**：
   - 列出暴露的模型 ID（数量上百时自动截断），并核验所请求的模型名是否拼写准确。
3. **最小推理连通性（`max_tokens=1`）**：
   - 测量 HTTP 状态码、往返延迟（ms）和响应中实际返回的 `model` 字段（可用于识别中转站静默换壳/别名映射）。
4. **可选能力探测（按需加参数以省额度）**：
   - `--check-stream`：验证真实 SSE `data: ...` 流式分片，并检查 `Content-Type: text/event-stream`。
   - `--check-tools`：发送极小的单工具 schema，解析真实 JSON 结构（`tool_calls` 非空数组 / Anthropic `content[].type == "tool_use"`）防空字段误报；若报 `400`/`422` 会把脱敏后的报错原因写入备注。
   - `--check-thinking`：解析真实 JSON 字段（非空 `reasoning_content`/`reasoning` 或 Anthropic `thinking`/`redacted_thinking` 块）防 `null` 误报，并保留脱敏报错原因。
   - `--check-vision`：发送极小的 1×1 PNG data URI 验证多模态 `image_url` 兼容性，失败时写入脱敏报错原因。

## 常见报错排查表

| 症状 / 状态码 | 最可能原因 | 具体修复 |
| :--- | :--- | :--- |
| `401 Unauthorized` / `USER_INACTIVE` | Key 无效/已吊销、鉴权头错误（`Bearer` vs `x-api-key`）或中转账号被禁用 | 核验 Key 与协议参数（`--protocol anthropic` vs `openai`） |
| `404 Not Found` | Base URL 漏写 `/v1` 或路径重复（`/v1/v1/chat/completions`） | 将 Base URL 归一化为 `https://<host>/v1` |
| 传 `reasoning_effort` 或 `tools` 报 `400` / `422` | 上游/中转拒绝该可选参数 | 移除不支持的参数或对该模型关闭思考/工具调用 |
| `429 Too Many Requests` | 触发限流或余额/额度耗尽 | 检查余额、降低并发、等待 60s 后再试 |
| `SSLError` / `Timeout` / `ConnectionReset` | 本地代理不匹配、中转 TLS 不稳或上游被拦截 | 切换/关闭代理环境变量（`HTTP_PROXY`/`HTTPS_PROXY`）交叉验证 |

## 输出格式

每次结尾必须包含：
1. **一句话结论**（可用 / 部分可用 / 不可用 + 根本原因）。
2. **紧凑 Markdown 结果表**：模型 | 状态 | 延迟 | 实际返回模型 | 流式 | 工具调用 | 思考/识图 | 备注。
3. **可直接粘贴的客户端配置片段**，Key 位置使用占位符 `<YOUR_API_KEY>`（绝不回显明文密钥）。
