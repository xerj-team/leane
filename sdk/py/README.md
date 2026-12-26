# leane (Python SDK)

Zero-dependency Python implementation of **LEANE** (*Lean Extended*) for **AI API Protocols, Tool Calls, SQL/CSV Tables & Prompts**:
- Protocol & streaming parser: `encode`, `encode_table` (`sum` + `cols` + `in col=val`), `decode`, `iter_parse`
- Bidirectional converters: `from_json`, `to_json`, `from_jsonl`, `from_csv`, `from_tsv`, `from_yaml_simple`, `from_xml_simple`, `schema_to_prompt`, `tool_call_to_leane`, `format_prompt_contract`
- HTTP & Tool adapters: `starlette_or_json_response` (`Accept: text/vnd.leane`), `http_negotiate`, `mcp_text_result`, `openai_tool_result`, `anthropic_tool_result`
- Built-in CLI (`python3 -m leane --help`)
