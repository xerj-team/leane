# leane (Python SDK)

Zero-dependency Python implementation of **LEANE v1.0** (*Lean Extended*) for **AI API Protocols, Tool Calls, and Prompts**:
- Protocol encoder & streaming line parser (`encode`, `decode`, `iter_parse`)
- Bidirectional converters (`from_json`, `to_json`, `from_jsonl`, `from_csv`, `from_yaml_simple`, `from_xml_simple`, `schema_to_prompt`, `tool_call_to_leane`, `format_prompt_contract`)
- HTTP content negotiation (`Accept: text/vnd.leane`), ASGI/FastAPI helper, OpenAI/Anthropic/MCP tool wrappers
- Built-in CLI (`python3 -m leane --help`)
