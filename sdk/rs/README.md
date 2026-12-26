# leane

Zero-dependency Rust crate for **LeanE** (*Extended Lean*): an API and data protocol built on Lean 4 syntax for **AI APIs, MCP Tool Calls, SQL/CSV Tables & Executable Prompts**.

* Homepage & Playground: [leane.xerj.org](https://leane.xerj.org/)
* Benchmarks & Spec: [leane.xerj.org/benchmarks](https://leane.xerj.org/benchmarks), [leane.xerj.org/spec](https://leane.xerj.org/spec)
* Repository: [github.com/xerj-team/leane](https://github.com/xerj-team/leane)

## Install

```bash
cargo add leane
```

Or add to `Cargo.toml`:

```toml
[dependencies]
leane = "1.1.0"
```

## Features
* Zero external crate dependencies (pure Rust `std`)
* Wire encoder, streaming parser, and human explainer: `encode`, `decode`, `to_text`, `Record`, `Document`, directory hoisting (`in dir/`), weak quartering, and `sorry` / `by` audit extraction
* CSV wire converter (`from_csv`) with `sum`, `cols=default`, and `in col=val` partition hoisting
* HTTP content negotiation (`prefers_leane` for `Accept: text/vnd.leane`) and formal prompt contracts (`prompt_contract`)
