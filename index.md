---
title: LEANE — Extended Formal Lean for AI Data Protocols, Tool Calls & Prompts
description: Tokenizer-native wire + prompt standard (-93.3% wire tokens, 0.0% BPE escape split) with zero-dependency JS, Python, Rust, and Go SDKs.
canonical: https://leane.xerj.org/
updated: 2026-12-26
---

# LEANE v1.0 (`text/vnd.leane`) — Extended Formal Lean for AI

**What is LEANE?**  
LEANE = **Extended Formal Lean**: it extends the clean brace-free notation and strict witness accountability (`req` / `inv` / `flow` + `by ast | by test:<name> | by proof:<id> | sorry`) from formal theorem provers into an AI wire and tool-calling format:
1. **AI Data & HTTP Protocol** (`text/vnd.leane`): search results, SQL rows, RAG context slices, zero-hit abstentions (`no`), namespace hoisting (`in <dir/>`).
2. **Tool Calls & Schemas**: single-line OpenAI/Anthropic/MCP tool parameter contracts (`-61%` tokens), incoming `tool_call` envelopes, and streaming `tools/call` outputs.
3. **Formal Prompt Contracts**: line-numbered source slices (` 42\tcode`), explicit constraints (`pitfall`), and verifiable postconditions.

## Site Pages
- Overview: `/`
- Benchmarks: `/benchmarks`
- Live Converter & Slicer: `/playground`
- Cross-Platform SDKs & Converters: `/sdks`
- MCP, Tool Calls & API Examples: `/examples`
- Formal Grammar Spec: `/spec`

## Format Showdown Summary (`node examples/format_showdown.mjs`)
- **Code Search API (4 hits)**: Pretty JSON `1,376 B / 395 estTok` -> LEANE `817 B (-40.6%) / 196 estTok (-50.4%)`, `0` escapes vs `4`, `3/4` vs `0/4` intact at 75% cut.
- **SQL Telemetry (12 rows)**: Pretty JSON `1,392 B / 465 estTok` -> TOON `134 estTok` -> TSON `130 estTok` -> CSV `129 estTok` -> TSV `88 estTok` -> LEANE (`sum`+`cols`+`in`) `355 B (-74.5%) / 68 estTok (-85.4%)`.
- **OpenAI/MCP Tool Schema**: Pretty JSON Schema `949 B / 213 estTok` -> LEANE Schema Prompt `516 B (-45.6%) / 83 estTok (-61.0%)`.
- **Prompt Contract vs XML**: XML `876 B / 213 estTok` -> LEANE Contract `730 B (-16.7%) / 152 estTok (-28.6%)`.

## Verified Benchmark Suites
- **XERJ `rc107`**: 10-query polyglot (`o200k`) `13,350 -> 901` tokens (**-93.3%**); 16x10 gate `5,785 -> 686` (**-88.1%**, `16/16`); BPE newline split `47.5% -> 0.0%` (`0/61`); 6-task security H2H `-21.6%` wire / `-17.9%` out / `4 vs 5` turns / `4/4 vs 0/4` `sorry` catches.
- **`rflx v4.7.0` Tomography Arena**: RFLX Native Starter 3 `-77.8%` (`217,124 -> 48,187`), 8-task Domains `-75.6%` (`675,735 -> 164,738`, `7/8 -> 8/8`, `+152.7%` solves/min), 4-task Verify `-76.3%` (`342,953 -> 81,186`, `4/4`, `+151.6%`); Antigravity `-54.5%` / `-33.0%`; OpenCode `-27.6%`; Codex `-19.3%`.
