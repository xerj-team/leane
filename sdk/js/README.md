# leane (JavaScript / TypeScript SDK)

Zero-dependency JavaScript/TypeScript implementation of **LEANE** (*Lean Extended*) for **AI API Protocols, Tool Calls, SQL/CSV Tables & Prompts** across Node, Deno, Bun, browsers, and Edge Workers.

```bash
npm install leane
```

- Protocol & streaming parser: `encode`, `encodeTable` (`sum` + `cols` + `in col=val`), `decode`, `parseStream`
- Converters: `fromJson`, `toJson`, `fromJsonl`, `fromCsv`, `fromTsv`, `fromYamlSimple`, `fromXmlSimple`, `schemaToLeanePrompt`, `toolCallToLeane`, `formatPromptContract`
- Adapters & CLI: `mcpTextResult`, `openaiToolResult`, `anthropicToolResult`, `httpNegotiate`, CLI `leane {json2leane,csv2leane,tsv2leane,schema2prompt,lint,bench}`

Docs & Benchmarks: https://leane.xerj.org/
Source: https://github.com/xerj-team/leane
