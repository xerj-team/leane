# LeanE: Extended Lean Data & Proof Protocol for AI

[![Website](https://img.shields.io/badge/site-leane.xerj.org-386ee0?style=flat-square)](https://leane.xerj.org/)
[![MIME](https://img.shields.io/badge/MIME-text%2Fvnd.leane-14532d?style=flat-square)](https://leane.xerj.org/spec)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue?style=flat-square)](LICENSE)

**LeanE** (*Extended Lean*) is a line-based text format for data that AI models read and write: API responses, MCP tool calls, SQL tables, and prompts. It keeps JSON structure with far fewer tokens by combining brace-free Lean 4 scoping (`ctx`, `in`), line-1 tabular summaries (`sum` + `cols=default`), unescaped lines behind one space, and explicit witness annotations (`req` / `inv` / `flow` + `by ast` / `by test:<name>` / `sorry`) across **AI API Protocols**, **MCP / Tool Calls**, and **Executable Prompts**.

- **Website & Interactive Playground:** [https://leane.xerj.org/](https://leane.xerj.org/)
- **Benchmarks:** [https://leane.xerj.org/benchmarks](https://leane.xerj.org/benchmarks) (`14.8x` / `-93.3%` 10-query polyglot wire `o200k`, `0.0%` BPE escape drift vs `47.5%` on JSON `\n`, `2.6x` / `-61.0%` OpenAI tool schemas, `6.8x` / `-85.4%` SQL tables, `4.1x` / `-75.6%` end-to-end coding-agent tokens in `rflx v4.7.0`)
- **Zero-Dependency SDKs:** `sdk/js` (`npm install https://leane.xerj.org/dist/leane-js-1.1.0.tar.gz`, `@xerj/leane`), `sdk/py` (`pip install leane`), `sdk/rs` (`cargo add leane`), `sdk/go` (`go get github.com/xerj-team/leane/sdk/go@v1.1.0`)
- **Spec, Converters & Human Explainer:** `ctx`, `in <dir/>`, `in <col>=<val>`, `sum`, `cols <c>[=default]`, `ok` + verbatim lines, `no`, `weak`, `mode`, `pitfall`, `req`/`inv`/`flow` (`by ...` / `sorry`), `#` comments; converters for JSON, JSONL, CSV, TSV, YAML, XML, OpenAI/MCP Schemas & Tool Calls, plus deterministic `toText` / `leane2text` human explanations.
- **Download Bundles:** `dist/` (`*.tar.gz` + `SHA256SUMS`)

## Quick Example

Code search & formal contract:
```text
ctx src/auth/ : JWT EdDSA verification & revocation blocklist
in src/auth/
ok jwt.rs:42,43,44 : fn #0.94
 pub fn verify_jwt(tok: &str, key: &DecodingKey) -> Result<Claims, AuthErr> {
     let val = Validation::new(Algorithm::EdDSA);
     decode::<Claims>(token, key, &val).map(|d| d.claims)
 }
pitfall Never re-enable Algorithm::HS256 fallback in Validation::new
req task : Enforce jti blocklist check before returning Claims | by test:jwt_revocation
no "verify_ecdsa" : zero-hits
```

Tabular / SQL / CSV wire (6.8x fewer tokens than Pretty JSON at `-85.4%`, `-49.3%` vs TOON, `-47.3%` vs CSV, `-22.7%` vs TSV):
```text
sum 12 rows | status=healthy:11,degraded:1 | p99_ms=14..47 | rps=1200..2465
cols id	status=healthy	p99_ms	rps
in region=us-east-1
 svc_1		14	1200
 svc_2		17	1315
in region=eu-central-1
 svc_10	degraded	41	2235
```

## Run Tests & Examples

```bash
node --test sdk/js/test/leane.test.mjs
python3 -m unittest discover -s sdk/py/tests -v
cargo test --manifest-path sdk/rs/Cargo.toml --offline
node examples/format_showdown.mjs
node examples/mcp_server.mjs --self-test
node examples/openai_anthropic_tools.mjs
python3 examples/fastapi_protocol.py --self-test
```
