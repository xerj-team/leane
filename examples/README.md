# LEANE v1.0 Runnable Examples

LEANE formats **both** wires where LLM systems waste tokens and break under truncation:

1. **AI API Protocols & Tool Calls** (`text/vnd.leane`) — REST responses, MCP `tools/call` results, OpenAI `role="tool"` / Anthropic `tool_result` envelopes, RAG retrieval hits, SQL/analytics rows, and streaming telemetry.
2. **AI Prompts & Formal Contracts** (`prompt-contract/1.0`) — System context, file-grounded RAG snippets, compact tool parameter schemas (replaces verbose JSON Schema blocks), pitfalls, and Lean-style `req`/`inv`/`flow` invariants with explicit witnesses (`by test:...`, `by proof:...`, `sorry`).

## Files

| Example | Purpose | Run |
| :--- | :--- | :--- |
| [format_showdown.mjs](format_showdown.mjs) | Reproducible comparison of Pretty JSON, Compact JSON, JSONL, YAML, XML, Markdown, TOON, TSON, CSV, TSV vs LEANE across bytes, estimated tokens, escaping tax, and truncation survival | `node examples/format_showdown.mjs` |
| [mcp_server.mjs](mcp_server.mjs) | Zero-dependency Model Context Protocol (`tools/list`, `tools/call`) stdio server emitting `leane/1.0` | `node examples/mcp_server.mjs --self-test` |
| [mcp_client_config.json](mcp_client_config.json) | Drop-in `.mcp.json` / `claude_desktop_config.json` / Cursor MCP client entry | Client config |
| [openai_anthropic_tools.mjs](openai_anthropic_tools.mjs) | Converts OpenAI/Anthropic schemas, tool calls, tool results, and verified prompt contracts | `node examples/openai_anthropic_tools.mjs` |
| [fastapi_protocol.py](fastapi_protocol.py) | HTTP `Accept: text/vnd.leane` vs `application/json` content-negotiation server + ASGI adapter | `python3 examples/fastapi_protocol.py --self-test` |
| [prompt_engineering.md](prompt_engineering.md) | Prompt-engineering patterns replacing JSON/XML/Markdown prompt envelopes with LEANE contracts | Read & adapt |
| [api_payload_sample.json](api_payload_sample.json) | Canonical multi-file API payload used by the showdown & server examples | Data fixture |
| [prompt_schema_sample.json](prompt_schema_sample.json) | Canonical OpenAI/MCP tool JSON Schema for `schema2prompt` conversion | Data fixture |
