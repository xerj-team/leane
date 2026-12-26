#!/usr/bin/env node
import fs from "node:fs";
import {
  fromJson, toJson, toText, fromJsonl, fromCsv, fromTsv, fromYamlSimple, fromXmlSimple,
  schemaToLeanePrompt, decode, estimateTokens, sliceTruncationBenchmark,
} from "../src/index.mjs";

const [cmd, file, extra] = process.argv.slice(2);
if (!cmd || cmd === "-h" || cmd === "--help") {
  console.log(`leane CLI v1.1.0 (@xerj/leane)
Usage:
  leane json2leane [file|-]     Convert JSON response array/object to LEANE
  leane leane2json [file|-]     Decode LEANE stream to JSON AST
  leane leane2text [file|-]     Deterministically render LEANE to human-readable text
  leane jsonl2leane [file|-]    Convert NDJSON/JSONL to LEANE
  leane csv2leane [file|-]      Convert CSV table to LEANE (with summary + cols + partition hoisting)
  leane tsv2leane [file|-]      Convert TSV table to LEANE
  leane yaml2leane [file|-]     Convert list YAML to LEANE
  leane xml2leane [file|-]      Convert XML hits/rows/files to LEANE
  leane schema2prompt [file|-] [name] Compile JSON Schema / OpenAPI tool params to LEANE prompt
  leane lint [file|-]           Validate LEANE syntax and sorry witnesses
  leane bench [file|-]          Measure wire tokens and 25/50/75% truncation recovery`);
  process.exit(0);
}

const input = fs.readFileSync(file && file !== "-" ? file : 0, "utf8");

switch (cmd) {
  case "json2leane":
    console.log(fromJson(input));
    break;
  case "leane2json":
    console.log(JSON.stringify(toJson(input), null, 2));
    break;
  case "leane2text":
    console.log(toText(input));
    break;
  case "jsonl2leane":
    console.log(fromJsonl(input));
    break;
  case "csv2leane":
    console.log(fromCsv(input));
    break;
  case "tsv2leane":
    console.log(fromTsv(input));
    break;
  case "yaml2leane":
    console.log(fromYamlSimple(input));
    break;
  case "xml2leane":
    console.log(fromXmlSimple(input));
    break;
  case "schema2prompt":
    console.log(schemaToLeanePrompt(JSON.parse(input), extra || "tool"));
    break;
  case "lint": {
    const doc = decode(input);
    console.log(JSON.stringify({ ok: doc.errors.length === 0, summary: { records: doc.records.length, audits: doc.audits.length, errors: doc.errors } }, null, 2));
    process.exit(doc.errors.length ? 1 : 0);
  }
  case "bench": {
    const leaneOut = fromJson(input);
    const jt = estimateTokens(input, "json");
    const lt = estimateTokens(leaneOut, "leane");
    const pct = Math.round((1 - lt / Math.max(1, jt)) * 1000) / 10;
    console.log(JSON.stringify({
      jsonBytes: input.length, leaneBytes: leaneOut.length,
      jsonEstTokens: jt, leaneEstTokens: lt, tokenSavingsPct: pct,
      jsonTruncation: sliceTruncationBenchmark(input, "json"),
      leaneTruncation: sliceTruncationBenchmark(leaneOut, "leane"),
    }, null, 2));
    break;
  }
  default:
    console.error(`Unknown command: ${cmd}`);
    process.exit(2);
}
