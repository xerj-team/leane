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


def _explain_mode_label(raw: str) -> str:
    s = str(raw or "").strip()
    if s.startswith("schema | "):
        return f"Tool schema for {s[9:].strip()}"
    if s.startswith("tool_call | "):
        return f"Tool call for {s[12:].strip()}"
    return s


def _explain_witness_label(witness: str) -> str:
    w = str(witness or "").strip()
    if w in ("sorry", "by sorry"):
        return "unproved (sorry)"
    if w == "by ast":
        return "verified by AST"
    if w == "by schema":
        return "verified by schema"
    if w == "by manual":
        return "manual check"
    if w.startswith("by test:"):
        return f'verified by test "{w[8:]}"'
    if w.startswith("by proof:"):
        return f'verified by proof "{w[9:]}"'
    return w or "missing witness"


def _clean_audit_predicate(audit: Any) -> str:
    s = str(audit.body or "")
    if " : " in s:
        s = s.split(" : ", 1)[1]
    if audit.witness:
        s = re.sub(rf"(?:\s*\|\s*)?{re.escape(audit.witness)}\s*$", "", s)
    return s.strip()


def to_text(wire: str, *, max_lines_per_record: int | None = None) -> str:
    """Deterministically format any LEANE wire payload into structured human-readable plain text."""
    src = "" if wire is None else str(wire)
    if not src.strip():
        return ""

    doc = decode(src)
    raw_lines = src.replace("\r\n", "\n").split("\n")
    sections: list[str] = []

    if doc.modes:
        sections.append("Mode: " + "; ".join(_explain_mode_label(m) for m in doc.modes))
    if doc.ctx:
        sections.append("Context:\n" + "\n".join(f"  * {c['prefix']}: {c['note']}" for c in doc.ctx))
    if doc.summaries:
        sections.append("Summary:\n" + "\n".join(f"  * {s}" for s in doc.summaries))

    row_recs = [r for r in doc.records if r.kind == "row"]
    item_recs = [r for r in doc.records if r.kind != "row"]

    if row_recs:
        row_lines: list[str] = []
        for idx, r in enumerate(row_recs, 1):
            entries = list((r.meta or {}).items())
            if not entries:
                row_lines.append(f"  {idx}. {r.resolved_loc}")
            else:
                primary_key, primary_val = next(
                    ((k, v) for k, v in entries if str(v) == r.resolved_loc),
                    entries[0],
                )
                rest = ", ".join(f"{k}={v}" for k, v in entries if k != primary_key)
                row_lines.append(f"  {idx}. {primary_val}" + (f": {rest}" if rest else ""))
        sections.append(f"Rows ({len(row_recs)}):\n" + "\n".join(row_lines))

    if item_recs:
        item_lines: list[str] = []
        for idx, r in enumerate(item_recs, 1):
            raw_line = raw_lines[r.line - 1] if 0 < r.line <= len(raw_lines) else ""
            if r.kind == "call":
                fn_name = r.resolved_loc[5:] if r.resolved_loc.startswith("tool.") else r.resolved_loc
                call_id = (r.meta or {}).get("call_id")
                args = [f"{k}={v}" for k, v in (r.meta or {}).items() if k != "call_id"]
                arg_txt = ", ".join(args) if args else (r.note or "no arguments")
                id_txt = f" ({call_id})" if call_id else ""
                item_lines.append(f'  {idx}. Call tool "{fn_name}"{id_txt}: {arg_txt}')
                continue

            req_m = re.match(r"^ok\s+\S+\s*:\s*([A-Za-z0-9_|]+)\s+(required|optional)\b", raw_line)
            if req_m:
                ty, req_tag = req_m.groups()
                note_sfx = f": {r.note}" if r.note else ""
                item_lines.append(f'  {idx}. Parameter "{r.resolved_loc}" ({ty}, {req_tag}){note_sfx}')
                continue

            quals: list[str] = []
            display_loc = r.resolved_loc
            range_m = re.match(r"^ok\s+\S+:(\d+-\d+)\b", raw_line)
            if range_m:
                if display_loc.endswith(f":{range_m.group(1)}"):
                    display_loc = display_loc[: -(len(range_m.group(1)) + 1)]
                quals.append(f"lines {range_m.group(1)}")
            elif r.lines:
                quals.append(f"line {r.lines[0]}" if len(r.lines) == 1 else "lines " + ", ".join(str(n) for n in r.lines))
            elif r.line_spec:
                quals.append(f"ref {r.line_spec}")
            if r.kind:
                quals.append(r.kind)
            if r.score is not None:
                score_str = f"{r.score:g}"
                quals.append(f"score {score_str}")
            if "weak" in (r.flags or []):
                quals.append("low relevance / partial")
            for fl in r.flags or []:
                if fl != "weak":
                    quals.append(fl)

            qual_txt = f" ({', '.join(quals)})" if quals else ""
            note_txt = f": {r.note}" if r.note else ""
            entry = f"  {idx}. {display_loc}{qual_txt}{note_txt}"

            if r.passage:
                limit = max_lines_per_record if (max_lines_per_record and max_lines_per_record > 0) else len(r.passage)
                body_lines: list[str] = []
                for ln in r.passage[:limit]:
                    lm = re.match(r"^(\d+)\t(.*)$", ln)
                    body_lines.append(f"     {lm.group(1)}: {lm.group(2)}" if lm else f"     {ln}")
                if len(r.passage) > limit:
                    body_lines.append(f"     ... (+{len(r.passage) - limit} more lines)")
                entry += "\n" + "\n".join(body_lines)
            item_lines.append(entry)
        sections.append(f"Items ({len(item_recs)}):\n" + "\n".join(item_lines))

    if doc.abstentions:
        sections.append(
            "Abstentions:\n"
            + "\n".join(f'  * No results for "{a["query"]}" (reason: {a["reason"]})' for a in doc.abstentions)
        )

    if doc.warnings:
        warn_lines: list[str] = []
        for w in doc.warnings:
            prefix = f"Warning on {w['path']}: " if w.get("path") else ""
            fix_txt = f" (fix: {w['fix']})" if w.get("fix") else ""
            warn_lines.append(f"  * {prefix}{w['reason']}{fix_txt}")
        sections.append("Warnings & Constraints:\n" + "\n".join(warn_lines))

    if doc.audits:
        label_map = {"req": "Requirement", "inv": "Invariant", "flow": "Flow"}
        verified = sum(1 for a in doc.audits if not a.sorry)
        unproved = len(doc.audits) - verified
        audit_lines = []
        for a in doc.audits:
            kind_lbl = label_map.get(a.kind, a.kind)
            pred = _clean_audit_predicate(a)
            pred_txt = f": {pred}" if pred else ""
            audit_lines.append(f'  * {kind_lbl} "{a.name}"{pred_txt} [{_explain_witness_label(a.witness)}]')
        sections.append(f"Checks ({verified} verified, {unproved} unproved):\n" + "\n".join(audit_lines))

    if doc.errors:
        sections.append("Parse Errors:\n" + "\n".join(f"  * {e}" for e in doc.errors))

    return "\n\n".join(sections)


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
