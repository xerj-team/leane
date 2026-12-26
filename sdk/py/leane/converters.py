"""Converters between JSON / JSONL / CSV / YAML / JSON-Schema Prompts and LEANE v1.0."""
from __future__ import annotations

import csv
import io
import json
import re
from typing import Any

from .codec import LeaneRecord, decode, encode, encode_table

_RESERVED = frozenset({
    "path", "file", "doc", "table", "id", "name",
    "line", "lines", "page", "kind", "type", "level",
    "score", "weak", "archived", "truncated", "cached",
    "flags", "content", "snippet", "text", "output", "msg", "body", "note",
})


def _to_record(item: Any, idx: int) -> LeaneRecord:
    if not isinstance(item, dict):
        return LeaneRecord(loc=f"item_{idx + 1}", note=str(item))
    loc = str(item.get("path") or item.get("file") or item.get("doc") or item.get("table") or item.get("id") or item.get("name") or f"item_{idx + 1}")
    lines: list[int] = []
    if isinstance(item.get("lines"), list):
        lines = [int(x) for x in item["lines"] if isinstance(x, (int, float))]
    elif item.get("line") is not None:
        lines = [int(item["line"])]
    elif item.get("page") is not None:
        loc = f"{loc}:p{item['page']}"
    meta = {k: v for k, v in item.items() if k not in _RESERVED and isinstance(v, (str, int, float, bool))}
    flags = [str(f) for f in (item.get("flags") or [])]
    for f in ("archived", "truncated", "cached"):
        if item.get(f):
            flags.append(f)
    text = item.get("content") or item.get("snippet") or item.get("text") or item.get("output") or item.get("msg") or item.get("body") or ""
    return LeaneRecord(
        loc=loc,
        lines=lines,
        kind=str(item.get("kind") or item.get("type") or item.get("level") or ""),
        score=float(item["score"]) if isinstance(item.get("score"), (int, float)) else None,
        flags=flags,
        weak=bool(item.get("weak")),
        meta=meta,
        note=str(item.get("note") or ""),
        text=str(text) if text else "",
    )


def from_json(payload: str | Any, **opts: Any) -> str:
    obj = json.loads(payload) if isinstance(payload, str) else payload
    items = obj if isinstance(obj, list) else (
        obj.get("hits") or obj.get("results") or obj.get("rows") or obj.get("items") or obj.get("events") or obj.get("chunks") or obj.get("failures") or ([obj] if isinstance(obj, dict) else [])
    ) if isinstance(obj, dict) else [obj]
    if isinstance(obj, dict):
        if "mode" not in opts and (obj.get("mode") or obj.get("took_ms") is not None):
            parts = [str(obj.get("mode") or "api")]
            if obj.get("took_ms") is not None:
                parts.append(f"{obj['took_ms']}ms")
            opts["mode"] = " | ".join(parts)
        if "query" not in opts and obj.get("query"):
            opts["query"] = str(obj["query"])
        if "weak_note" not in opts and isinstance(obj.get("warnings"), list) and obj["warnings"]:
            opts["weak_note"] = "; ".join(str(w) for w in obj["warnings"])
    recs = [_to_record(x, i) for i, x in enumerate(items or [])]
    can_table = (
        not opts.pop("force_ok", False)
        and isinstance(items, list)
        and len(items) >= 3
        and all(
            isinstance(x, dict)
            and x.get("score") is None
            and not any(k in x for k in ("text", "body", "snippet", "content", "lines", "line", "path", "file"))
            for x in items
        )
    )
    if can_table:
        return encode_table(items, **opts)
    return encode(recs, **opts)


def to_json(wire: str) -> dict[str, Any]:
    doc = decode(wire)
    out: dict[str, Any] = {
        "format": "leane/1.0",
        "ctx": doc.ctx,
        **({"summaries": doc.summaries} if doc.summaries else {}),
        "records": [
            {
                "path": r.resolved_loc,
                **({"lines": r.lines} if r.lines else {}),
                **({"page": r.line_spec} if r.line_spec and not r.lines else {}),
                **({"kind": r.kind} if r.kind else {}),
                **({"score": r.score} if r.score is not None else {}),
                **({"flags": r.flags} if r.flags else {}),
                **({"attrs": r.meta} if r.meta else {}),
                **({"note": r.note} if r.note and not r.meta else {}),
                **({"text": r.text} if r.text else {}),
            }
            for r in doc.records
        ],
    }
    if doc.abstentions:
        out["abstentions"] = doc.abstentions
    if doc.warnings:
        out["warnings"] = doc.warnings
    if doc.audits:
        out["audits"] = [a.__dict__ for a in doc.audits]
    if doc.modes:
        out["mode"] = doc.modes[-1]
    if doc.errors:
        out["errors"] = doc.errors
    return out


def from_jsonl(jsonl: str, **opts: Any) -> str:
    items = [json.loads(line) for line in jsonl.splitlines() if line.strip()]
    return from_json(items, **opts)


def from_csv(csv_text: str, *, id_col: str | None = None, **opts: Any) -> str:
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    objs: list[dict[str, Any]] = []
    for row in reader:
        if id_col and id_col in row:
            reordered = {id_col: row[id_col], **{k: v for k, v in row.items() if k != id_col}}
            objs.append(reordered)
        else:
            objs.append(dict(row))
    if not objs:
        return encode([], query=opts.get("query", "csv"), reason="scope-empty")
    return encode_table(objs, **opts)


def from_tsv(tsv_text: str, **opts: Any) -> str:
    lines = [ln for ln in tsv_text.replace("\r\n", "\n").split("\n") if ln.strip()]
    if len(lines) < 2:
        return encode([], query=opts.get("query", "tsv"), reason="scope-empty")
    headers = [h.strip() for h in lines[0].split("\t")]
    objs = []
    for ln in lines[1:]:
        cols = ln.split("\t")
        objs.append({h: cols[i] if i < len(cols) else "" for i, h in enumerate(headers)})
    return encode_table(objs, **opts)


def from_yaml_simple(yaml_text: str, **opts: Any) -> str:
    items: list[dict[str, str]] = []
    cur: dict[str, str] | None = None
    for raw in yaml_text.splitlines():
        line = re.sub(r"\s+#.*$", "", raw)
        if not line.strip():
            continue
        if re.match(r"^\s*-\s+", line):
            if cur is not None:
                items.append(cur)
            cur = {}
            rest = re.sub(r"^\s*-\s+", "", line)
            if ":" in rest:
                k, v = rest.split(":", 1)
                cur[k.strip()] = v.strip().strip("\"'")
        elif cur is not None and re.match(r"^\s+\S+:", line):
            k, v = line.split(":", 1)
            cur[k.strip()] = v.strip().strip("\"'")
    if cur is not None:
        items.append(cur)
    opts.setdefault("mode", f"yaml | {len(items)} items")
    return from_json(items, **opts)


def schema_to_prompt(schema: dict[str, Any], tool_name: str = "tool") -> str:
    props = schema.get("properties") or {}
    req = set(schema.get("required") or [])
    out = [f"mode schema | {tool_name}"]
    if schema.get("description"):
        out.append(f"ctx {tool_name}/ : {str(schema['description']).strip()[:200]}")
    for k, spec in props.items():
        ty = "|".join(spec["type"]) if isinstance(spec.get("type"), list) else str(spec.get("type") or "any")
        tag = "required" if k in req else "optional"
        extras: list[str] = []
        if spec.get("enum"):
            extras.append("enum=" + "|".join(str(v) for v in spec["enum"]))
        if "default" in spec:
            extras.append("default=" + json.dumps(spec["default"]))
        if spec.get("description"):
            extras.append(str(spec["description"]).strip())
        out.append(f"ok {tool_name}.{k} : {ty} {tag}" + (" | " + " ".join(extras) if extras else ""))
    return "\n".join(out)


def from_xml_simple(xml_text: str, **opts: Any) -> str:
    import html
    import xml.etree.ElementTree as ET

    src = str(xml_text or "").strip()
    if not src:
        return encode([], query=opts.get("query", "xml"), reason="scope-empty")
    root = ET.fromstring(src)
    targets = ("hit", "item", "row", "record", "file", "entry", "doc")
    nodes = [el for el in root.iter() if el.tag.lower() in targets]
    if not nodes:
        nodes = list(root)
    recs: list[LeaneRecord] = []
    for el in nodes:
        obj: dict[str, Any] = dict(el.attrib)
        body = ""
        for ch in el:
            tag = ch.tag.lower()
            val = html.unescape((ch.text or "").strip())
            if tag in ("body", "snippet", "text", "content", "msg", "code"):
                body = html.unescape((ch.text or "").strip("\r\n"))
            elif val:
                obj[ch.tag] = val
        if body:
            obj["text"] = body
        elif not obj and (el.text or "").strip():
            obj["text"] = html.unescape((el.text or "").strip())
        if isinstance(obj.get("score"), str):
            try:
                obj["score"] = float(obj["score"])
            except ValueError:
                pass
        if isinstance(obj.get("lines"), str):
            obj["lines"] = [int(p) for p in obj["lines"].split(",") if p.strip().isdigit()]
        recs.append(_to_record(obj, len(recs)))
    mode = opts.pop("mode", f"xml | {len(recs)} items")
    return encode(recs, mode=mode, **opts)


def tool_call_to_leane(call_obj: dict[str, Any]) -> str:
    fn_obj = call_obj.get("function") if isinstance(call_obj.get("function"), dict) else call_obj
    name = str(fn_obj.get("name") or "tool").strip()
    raw_args = fn_obj.get("arguments") if "arguments" in fn_obj else fn_obj.get("input", {})
    if isinstance(raw_args, str):
        try:
            raw_args = json.loads(raw_args)
        except Exception:
            raw_args = {"raw": raw_args}
    meta: dict[str, Any] = {}
    if call_obj.get("id"):
        meta["call_id"] = str(call_obj["id"]).strip()
    if isinstance(raw_args, dict):
        for k, v in raw_args.items():
            meta[k] = json.dumps(v) if isinstance(v, (dict, list)) else v
    return encode([LeaneRecord(loc=f"tool.{name}", kind="call", meta=meta)], mode=f"tool_call | {name}")


def format_prompt_contract(
    task: str,
    *,
    mode: str = "batch",
    role: str = "",
    ctx: list[str] | None = None,
    pitfalls: list[str] | None = None,
    witness: str = "by manual",
    files: list[dict[str, Any]] | None = None,
) -> str:
    out = [f"mode {mode}" + (f" | {role}" if role else "")]
    for c in ctx or []:
        out.append(f"ctx scope/ : {c.strip()[:200]}")
    for f in files or []:
        raw_lines = str(f.get("text") or "").replace("\r\n", "\n").split("\n")
        start = int(f.get("start_line") or 1)
        out.append(f"ok {f['path']}:{start}-{start + len(raw_lines) - 1}")
        out.extend(f" {start + i}\t{ln}" for i, ln in enumerate(raw_lines))
    for p in pitfalls or []:
        out.append(f"pitfall {p.strip()}")
    out.append(f"req task : {task.strip()} | {witness.strip()}")
    return "\n".join(out)


def estimate_tokens(text: str, mode: str = "leane") -> int:
    if not text.strip():
        return 0
    parts = re.findall(r'[A-Za-z_][A-Za-z0-9_]*|\d+|\\n|\\"|[^\sA-Za-z0-9_]', text)
    return max(1, round(len(parts) * (0.92 if mode == "json" else 0.78)))


def slice_truncation_benchmark(payload: str, wire_format: str) -> list[dict[str, Any]]:
    results = []
    for pct in (25, 50, 75, 100):
        n = max(1, len(payload) * pct // 100)
        sl = payload[:n]
        if wire_format == "json":
            try:
                parsed = json.loads(sl)
                arr = parsed if isinstance(parsed, list) else (parsed.get("hits") or parsed.get("records") or [parsed])
                results.append({"pct": pct, "bytes": n, "valid": True, "recovered_records": len(arr)})
            except Exception:
                results.append({"pct": pct, "bytes": n, "valid": False, "recovered_records": 0})
        else:
            complete = sl if pct == 100 else (sl[: sl.rfind("\n")] if "\n" in sl else "")
            doc = decode(complete)
            results.append({"pct": pct, "bytes": n, "valid": len(doc.errors) == 0, "recovered_records": len(doc.records)})
    return results
