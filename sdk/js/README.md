# @xerj/leane (JavaScript / TypeScript SDK)

Zero-dependency JavaScript/TypeScript implementation of **LeanE** (*Extended Lean*) for **AI API Protocols, Tool Calls, SQL/CSV Tables & Prompts** across Node >=18, Deno, Bun, browsers, and Edge Workers.

```bash
npm install @xerj/leane
```

Or run the CLI directly with `npx`:

```bash
cat api_response.json | npx -p @xerj/leane leane json2leane -
```

* Protocol & streaming parser: `encode`, `encodeTable` (`sum` + `cols` + `in col=val`), `decode`, `parseStream`
* Converters & explainers: `fromJson`, `toJson`, `toText`, `fromJsonl`, `fromCsv`, `fromTsv`, `fromYamlSimple`, `fromXmlSimple`, `schemaToLeanePrompt`, `toolCallToLeane`, `formatPromptContract`
* Adapters & CLI: `mcpTextResult`, `openaiToolResult`, `anthropicToolResult`, `httpNegotiate`, CLI `leane {json2leane,leane2json,leane2text,csv2leane,tsv2leane,schema2prompt,lint,bench}`

Docs & Benchmarks: https://leane.xerj.org/
Source: https://github.com/xerj-team/leane
