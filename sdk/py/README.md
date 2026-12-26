# leane

Zero-dependency Python SDK for **LeanE** (*Extended Lean*): an API and data protocol built on Lean 4 syntax for **AI APIs, MCP Tool Calls, SQL/CSV Tables & Executable Prompts**.

- Homepage & Playground: [leane.xerj.org](https://leane.xerj.org/)
- Benchmarks & Spec: [leane.xerj.org/benchmarks](https://leane.xerj.org/benchmarks), [leane.xerj.org/spec](https://leane.xerj.org/spec)
- Repository: [github.com/xerj-team/leane](https://github.com/xerj-team/leane)

## Install

```bash
pip install leane
```

## Features
- Protocol & streaming parser: `encode`, `encode_table` (`sum` + `cols` + `in col=val`), `decode`, `iter_parse`
- Bidirectional converters & human explainer: `from_json`, `to_json`, `to_text`, `from_jsonl`, `from_csv`, `from_tsv`, `from_yaml_simple`, `from_xml_simple`, `schema_to_prompt`, `tool_call_to_leane`, `format_prompt_contract`
- HTTP & Tool adapters: `starlette_or_json_response` (`Accept: text/vnd.leane`), `http_negotiate`, `mcp_text_result`, `openai_tool_result`, `anthropic_tool_result`
- Built-in CLI (`leane leane2text`, `leane --help` or `python3 -m leane --help`)
