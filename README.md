# LEANE — Extended Formal Lean for AI Data Protocols, Tool Calls & Prompts

[![Website](https://img.shields.io/badge/site-leane.xerj.org-ffc400?style=flat-square)](https://leane.xerj.org/)
[![MIME](https://img.shields.io/badge/MIME-text%2Fvnd.leane-14532d?style=flat-square)](https://leane.xerj.org/spec)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue?style=flat-square)](LICENSE)

**LEANE** (*Lean Extended*) takes the clean, brace-free line syntax and explicit proof-witness accountability of formal proof assistants (`req` / `inv` / `flow` + `by ast` / `by test:<name>` / `sorry`) and extends them into a universal, BPE-tokenizer-native data format for **AI API Protocols**, **MCP / Tool Calls**, and **LLM Prompts**.

- **Website & Interactive Playground:** [https://leane.xerj.org/](https://leane.xerj.org/)
- **Benchmarks:** [https://leane.xerj.org/benchmarks](https://leane.xerj.org/benchmarks) (`-93.3%` polyglot wire `o200k`, `0.0%` BPE escape drift vs `47.5%` on JSON `\n`, `-61.0%` OpenAI tool schemas, `-75.6%` end-to-end coding agent tokens in `rflx v4.7.0`)
- **Zero-Dependency SDKs:** `sdk/js` (`leane`), `sdk/py` (`leane`), `sdk/rs` (`leane`), `sdk/go` (`github.com/xerj-team/leane/sdk/go`)
- **Spec & Converters:** `ctx`, `in <dir/>`, `in <col>=<val>`, `sum`, `cols <c>[=default]`, `ok` + verbatim lines, `no`, `weak`, `mode`, `pitfall`, `req`/`inv`/`flow` (`by ...` / `sorry`), `#` comments; converters for JSON, JSONL, CSV, TSV, YAML, XML, OpenAI/MCP Schemas & Tool Calls.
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

Tabular / SQL / CSV wire (beats Pretty JSON `-85.4%`, TOON `-49%`, CSV `-47%`, TSV `-23%`):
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
