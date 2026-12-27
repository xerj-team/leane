---
title: Meet LeanE: Extended Lean as API & Data Protocol (Up to 14.8x Fewer Tokens)
description: LeanE (Extended Lean) is a line-based text data format for AI with semantic context, line-1 summaries, explicit by/sorry witness annotations, up to 14.8x fewer tokens, and 0.0% BPE escape drift.
canonical: https://leane.xerj.org/
updated: 2026-12-26
---

# Meet LeanE (`text/vnd.leane`): Extended Lean as API & Data Protocol for AI

**LeanE** (**Extended Lean**) is a JSON-like line-based text protocol for data that AI models read and write: API responses, SQL tables, streaming logs, tool schemas, and prompts. It keeps JSON structure with far fewer tokens using Lean 4 scoping (`ctx`, `in`), dataset summaries (`sum`, `cols`), unescaped payloads behind one space, and explicit `by` / `sorry` witness annotations, cutting 10-query polyglot search wires **14.8x** (`13,350 -> 901`), SQL tables **6.8x** (`68 vs 465`), tool schemas **2.6x** (`83 vs 213`), and coding agent tokens **4.1x** (`+152.7%` solves/min) at **0.0%** BPE escape drift.

## Dedicated Pages
- Overview & 5 Interactive Use Cases: `https://leane.xerj.org/`
- Benchmarks (Showdown, XERJ rc107, rflx v4.7.0 Arena): `https://leane.xerj.org/benchmarks`
- Live Converter & 15%-100% Stream Slicer: `https://leane.xerj.org/playground`
- Cross-Platform SDKs (PyPI, crates.io, Go, JS/TS, CLI) & README: `https://leane.xerj.org/sdks`
- Interactive Data Protocol Examples: `https://leane.xerj.org/examples`
- Formal Line Grammar & Witness Spec: `https://leane.xerj.org/spec`

## What LeanE Adds on Top of Lean 4
LeanE is a data transfer format (not a standalone programming language) built from Lean 4 scoping, typed signatures, and `by <witness>` / `sorry` annotations, extended for AI payloads:
- **Code, Search & RAG (`ctx`, `in`, `ok`, `no`, `weak`)**: `ctx dir/ : role` states module semantics once; `in dir/` hoists repeating paths; `ok file:lines : kind #score` keeps lines unescaped behind one space (`0.0%` BPE escape drift); `no` makes zero hits explicit; `weak` marks low-scoring tail hits (below 50% of the top score).
- **SQL, CSV & Telemetry Tables (`sum`, `cols=default`, `in col=val`)**: Line-1 `sum` declares row counts, category counts, and numeric bounds; `cols` hoists modal defaults (`status=healthy`) so matching cells stay empty; `in col=val` hoists repeating partition keys (**6.8x** fewer tokens than JSON, `-49.3%` vs TOON, `-47.3%` vs CSV, `-22.7%` vs TSV).
- **MCP Schemas & Tool Calls (`mode`, flat `ok tool.arg`)**: Replaces nested JSON Schema trees (`-61.0%` tokens) with 1-line-per-parameter `ok` specs and flat `tool` call frames.
- **Prompts & Explicit Audits (` 42\t`, `pitfall`, `req`/`inv`/`flow` + `by`/`sorry`)**: Adds execution `mode` directives, column-1 line anchors (` 42\t`), `pitfall` guardrails (`-28.6%` vs XML), and lintable `by test:...` / `by ast` / `sorry` annotations (`4/4` unproven catches vs `0/4`).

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
- PyPI (`pip install leane`), crates.io (`cargo add leane`), Go (`go get github.com/xerj-team/leane/sdk/go@v1.1.0`), JS (`npm install https://leane.xerj.org/dist/leane-js-1.1.0.tar.gz`), plus deterministic `toText` (`leane2text`) human explainer
- Tarballs + `SHA256SUMS`: `/dist/leane-{js,py,rs,go,examples}-1.1.0.tar.gz`
