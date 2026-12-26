# Prompt Engineering with LEANE

Most prompt engineering still packages code, schemas, rules, and context inside **JSON objects, Markdown triple-fences, or XML tags (`<file>`, `<rules>`, `<schema>`)**:

- **XML tags** repeat closing tags (`</file>`, `</instructions>`), trigger token variance on attributes, and give no line-by-line numbering for faithful editing.
- **JSON in system prompts** forces double escaping (`\n`, `\"`) inside example snippets and tool schemas, burning tokens and degrading copy accuracy.
- **Markdown triple-fences** waste 6 to 12 separator tokens per snippet, collapse line numbers unless injected ad-hoc, and offer no standard way to tag signal confidence (`weak`), pitfalls, or required postconditions (`inv`).

## The LEANE Prompt Contract Pattern

Replace ad-hoc XML/JSON/Markdown prompt wrappers with five flat LEANE directives:

```text
mode batch | edit once, compile once, verify invariants
ctx src/auth/ : JWT EdDSA verification & revocation blocklist
ok jwt.rs:42-45 : fn #0.94
 42	pub fn verify_jwt(token: &str, key: &DecodingKey) -> Result<Claims, AuthErr> {
 43	    let mut val = Validation::new(Algorithm::EdDSA);
 44	    decode::<Claims>(token, key, &val).map(|d| d.claims)
 45	}
pitfall Never re-enable Algorithm::HS256 fallback in Validation::new
req task : Enforce jti blocklist check before returning Claims
inv jwt.rs:42-45 | claims -> !revoked
```

### Why LLMs Follow LEANE Prompts More Reliably

1. **Zero closing brackets or closing XML tags**: the LLM spends attention on content rather than bracket-matching across 10,000 tokens.
2. **Line numbers sit immediately at column 1**: ` 42\t` gives an anchor token directly adjacent to each statement, eliminating off-by-one patch errors.
3. **Explicit trust boundaries (`#0.94`, `weak`)**: weaker or stale context stays inspectable instead of silently equal-weighted against authoritative files.
4. **Compact tool schemas (`schema2prompt`)**: turn verbose OpenAI/MCP JSON Schemas into 1-line-per-parameter `ok tool.param : type required | enum=... default=...` contracts, cutting tool-definition tokens 2.6x (-61.0%).

## Programmatic Generation

JavaScript:
```js
import { formatPromptContract, schemaToLeanePrompt } from "leane";
```

Python:
```python
from leane import format_prompt_contract, schema_to_prompt
```
