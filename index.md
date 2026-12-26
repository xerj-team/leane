---
title: LEANE — Lean Extended Format for AI Protocols, Tool Calls, Tables & Prompts
description: Plain-line Lean Extended notation replacing JSON across AI APIs, MCP tool calls, SQL tables (-85.4%), tool schemas (-61%), and witness-checked prompts.
canonical: https://leane.xerj.org/
updated: 2026-12-26
---

# LEANE (`text/vnd.leane`) — Lean Extended for AI

**LEANE** (**Lean Extended**) replaces JSON wherever AI systems exchange source code, search results, tool calls, schemas, or tabular records. Rooted in Lean 4's blockless syntax, `namespace` scoping, and `by <witness>` / `sorry` accountability—structures that frontier LLMs are extensively trained on—every frame sits on a column-1 line without closing braces or escaped `\n` / `\"` sequences.

## Dedicated Pages
- Overview & Top 5 Use Cases: `https://leane.xerj.org/`
- Benchmarks (Showdown, XERJ rc107, rflx v4.7.0 Arena): `https://leane.xerj.org/benchmarks`
- Live Converter & 15%-100% Stream Slicer: `https://leane.xerj.org/playground`
- Cross-Platform SDKs (JS, Python, Rust, Go, CLI): `https://leane.xerj.org/sdks`
- Runnable MCP, Tool Calls & HTTP Examples: `https://leane.xerj.org/examples`
- Formal Line Grammar & Witness Spec: `https://leane.xerj.org/spec`

## Why Lean -> LEANE?
- **From Lean `namespace` -> `ctx` & `in`**: Hoists directory paths (`in src/auth/`) and repeating partition columns (`in region=us-east-1`) once instead of repeating keys on every hit.
- **From Lean `def : Type` -> `ok` + Leading Space**: Places `ok file:lines : kind #score` ahead of verbatim lines behind one space (`0.0%` BPE escape drift vs `47.5%` on JSON `\n`).
- **Tabular Extension (`sum` + `cols=default`)**: Adds top aggregate summary (`sum 12 rows | status=healthy:11,degraded:1`) and schema defaults (`cols id\tstatus=healthy\tp99_ms\trps`) leaving default cells blank—beating Pretty JSON (`-85.4%`), TOON (`-49%`), CSV (`-47%`), and raw TSV (`-23%`).
- **Search Abstention & Budgeting (`no` + `weak`)**: Replaces silent empty `[]` with `no "query" : zero-hits` and auto-quarters `<50%` top score passages.
- **Formal Audits (`req`, `inv`, `flow` + `by <witness>` / `sorry`)**: Enforces real proof/test references (`by test:...`, `by ast`, `by proof:...`) or flags unproven `sorry` gaps.

## Format Showdown Summary (`node examples/format_showdown.mjs`)
- **Code Search API (4 hits)**: Pretty JSON `1,376 B / 395 estTok` -> LEANE `817 B (-40.6%) / 196 estTok (-50.4%)`, `0` escapes vs `4`, `3/4` vs `0/4` intact at 75% cut.
- **SQL Telemetry (12 rows)**: Pretty JSON `1,392 B / 465 estTok` -> TOON `134 estTok` -> TSON `130 estTok` -> CSV `129 estTok` -> TSV `88 estTok` -> LEANE (`sum`+`cols`+`in`) `355 B (-74.5%) / 68 estTok (-85.4%)`.
- **OpenAI/MCP Tool Schema**: Pretty JSON Schema `949 B / 213 estTok` -> LEANE Schema Prompt `516 B (-45.6%) / 83 estTok (-61.0%)`.
- **Prompt Contract vs XML**: XML `876 B / 213 estTok` -> LEANE Contract `730 B (-16.7%) / 152 estTok (-28.6%)`.

## Verified Benchmark Suites
- **XERJ `rc107`**: 10-query polyglot (`o200k`) `13,350 -> 901` tokens (**-93.3%**); 16x10 gate `5,785 -> 686` (**-88.1%**, `16/16`); BPE newline split `47.5% -> 0.0%` (`0/61`); 6-task security H2H `-21.6%` wire / `-17.9%` out / `4 vs 5` turns / `4/4 vs 0/4` `sorry` catches.
- **`rflx v4.7.0` Tomography Arena**: RFLX Native Starter 3 `-77.8%` (`217,124 -> 48,187`), 8-task Domains `-75.6%` (`675,735 -> 164,738`, `7/8 -> 8/8`, `+152.7%` solves/min), 4-task Verify `-76.3%` (`342,953 -> 81,186`, `4/4`, `+151.6%`); Antigravity `-54.5%` / `-33.0%`; OpenCode `-27.6%`; Codex `-19.3%`.

## SDKs & Bundles (`/dist/`)
- Repository: `https://github.com/xerj-team/leane`
- Unscoped package name across npm / PyPI / crates.io: `leane` (Go: `github.com/xerj-team/leane/sdk/go`)
- Tarballs + `SHA256SUMS`: `/dist/leane-{js,py,rs,go,examples}-1.0.0.tar.gz`
