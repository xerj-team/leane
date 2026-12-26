"""CLI for converting JSON, JSONL, CSV, YAML, and Schemas to/from LEANE v1.0."""
from __future__ import annotations

import argparse
import json
import sys

from .codec import decode
from .converters import (
    estimate_tokens,
    from_csv,
    from_json,
    from_jsonl,
    from_tsv,
    from_xml_simple,
    from_yaml_simple,
    schema_to_prompt,
    slice_truncation_benchmark,
    to_json,
    to_text,
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="leane", description="LEANE v1.1 converter, linter & human explainer")
    ap.add_argument("cmd", choices=["json2leane", "leane2json", "leane2text", "jsonl2leane", "csv2leane", "tsv2leane", "yaml2leane", "xml2leane", "schema2prompt", "lint", "bench"])
    ap.add_argument("file", nargs="?", default="-")
    ap.add_argument("name", nargs="?", default="tool")
    args = ap.parse_args(argv)
    text = sys.stdin.read() if args.file == "-" else open(args.file, encoding="utf-8").read()

    if args.cmd == "json2leane":
        print(from_json(text))
    elif args.cmd == "leane2json":
        print(json.dumps(to_json(text), indent=2))
    elif args.cmd == "leane2text":
        print(to_text(text))
    elif args.cmd == "jsonl2leane":
        print(from_jsonl(text))
    elif args.cmd == "csv2leane":
        print(from_csv(text))
    elif args.cmd == "tsv2leane":
        print(from_tsv(text))
    elif args.cmd == "yaml2leane":
        print(from_yaml_simple(text))
    elif args.cmd == "xml2leane":
        print(from_xml_simple(text))
    elif args.cmd == "schema2prompt":
        print(schema_to_prompt(json.loads(text), args.name))
    elif args.cmd == "lint":
        doc = decode(text)
        print(json.dumps({"ok": not doc.errors, "records": len(doc.records), "audits": len(doc.audits), "errors": doc.errors}, indent=2))
        return 1 if doc.errors else 0
    elif args.cmd == "bench":
        out = from_json(text)
        jt, lt = estimate_tokens(text, "json"), estimate_tokens(out, "leane")
        print(json.dumps({
            "json_bytes": len(text),
            "leane_bytes": len(out),
            "json_est_tokens": jt,
            "leane_est_tokens": lt,
            "savings_pct": round((1 - lt / max(1, jt)) * 100, 1),
            "json_truncation": slice_truncation_benchmark(text, "json"),
            "leane_truncation": slice_truncation_benchmark(out, "leane"),
        }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
