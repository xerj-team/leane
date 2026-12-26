"""Core LEANE v1.0 wire encoder and streaming line parser."""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import re
from typing import Any, Iterable, Iterator

_AUDIT_WITNESS_RE = re.compile(r"\b(by\s+(?:ast|schema|manual|test:\S+|proof:\S+|sorry)|sorry)\s*$")
_LINE_SPEC_RE = re.compile(r"^p?\d+(,\d+)*$")
_KNOWN_FLAGS = frozenset({"weak", "archived", "truncated", "cached"})


def _strip_ctrl(val: Any) -> str:
    return re.sub(r"[\x00-\x1f\x7f]+", " ", str("" if val is None else val)).strip()


def _split_dir(loc: str) -> str:
    idx = loc.rfind("/")
    return loc[: idx + 1] if idx > 0 else ""


@dataclass
class LeaneRecord:
    loc: str
    lines: list[int] = field(default_factory=list)
    line_spec: str = ""
    resolved_loc: str = ""
    kind: str = ""
    score: float | None = None
    flags: list[str] = field(default_factory=list)
    weak: bool = False
    meta: dict[str, Any] = field(default_factory=dict)
    note: str = ""
    text: str = ""
    passage: list[str] = field(default_factory=list)
    line: int = 0


@dataclass
class LeaneAudit:
    kind: str
    name: str
    body: str
    witness: str
    sorry: bool
    line: int


@dataclass
class LeaneDocument:
    ctx: list[dict[str, Any]] = field(default_factory=list)
    records: list[LeaneRecord] = field(default_factory=list)
    abstentions: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)
    modes: list[str] = field(default_factory=list)
    audits: list[LeaneAudit] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def no(query: str, reason: str = "zero-hits") -> str:
    q = _strip_ctrl(query).replace("\\", "\\\\").replace('"', '\\"')
    return f'no "{q}" : {_strip_ctrl(reason) or "zero-hits"}'


def weak(reason: str, path: str = "", fix: str = "") -> str:
    head = f"weak {_strip_ctrl(path)} : {_strip_ctrl(reason)}" if path else f"weak {_strip_ctrl(reason)}"
    return f"{head} | fix: {_strip_ctrl(fix)}" if fix else head


def encode(
    records: Iterable[LeaneRecord | dict[str, Any]],
    *,
    query: str = "query",
    reason: str = "zero-hits",
    mode: str = "",
    ctx: dict[str, str] | None = None,
    weak_note: str = "",
    fix_cmd: str = "",
    factor_dirs: bool = True,
) -> str:
    items = list(records)
    if not items:
        lines = [no(query, reason)]
        if weak_note:
            lines.append(weak(weak_note, fix=fix_cmd))
        if mode:
            lines.append(f"mode {_strip_ctrl(mode)}")
        return "\n".join(lines)

    recs = [
        r if isinstance(r, LeaneRecord) else LeaneRecord(
            loc=str(r.get("loc") or r.get("path") or r.get("id") or f"item_{i + 1}"),
            lines=[int(x) for x in (r.get("lines") or [])],
            kind=str(r.get("kind") or ""),
            score=float(r["score"]) if isinstance(r.get("score"), (int, float)) else None,
            flags=[str(f) for f in (r.get("flags") or [])],
            weak=bool(r.get("weak")),
            meta=dict(r.get("meta") or {}),
            note=str(r.get("note") or ""),
            text=str(r.get("text") or ""),
        )
        for i, r in enumerate(items)
    ]

    out: list[str] = []
    if ctx:
        seen: set[str] = set()
        for k, v in ctx.items():
            d = k if k.endswith("/") else f"{k}/"
            if d not in seen:
                seen.add(d)
                out.append(f"ctx {_strip_ctrl(d)} : {_strip_ctrl(v)[:200]}")

    scores = [r.score for r in recs if r.score is not None]
    top = max(scores) if scores else 1.0
    dirs = [_split_dir(r.loc) for r in recs]
    active_dir = ""

    for i, r in enumerate(recs):
        d = dirs[i] if factor_dirs else ""
        next_same = i + 1 < len(dirs) and dirs[i + 1] == d
        prev_same = i > 0 and dirs[i - 1] == d
        if d and len(d) >= 3 and d != active_dir and (next_same or prev_same):
            out.append(f"in {d}")
            active_dir = d
        elif not d and active_dir:
            out.append("in .")
            active_dir = ""

        loc = r.loc[len(active_dir) :] if active_dir and r.loc.startswith(active_dir) else r.loc
        if r.lines:
            loc += ":" + ",".join(str(n) for n in r.lines)

        is_weak = bool(r.weak or (r.score is not None and top > 0 and r.score < 0.5 * top))
        flags = list(dict.fromkeys([*r.flags, *(["weak"] if is_weak else [])]))
        hdr = f"ok {loc}"
        if r.kind:
            hdr += f" : {_strip_ctrl(r.kind)}"
        if r.score is not None:
            hdr += f" #{r.score:.4g}" if abs(r.score) >= 1 else f" #{r.score:.2f}"
        for fl in flags:
            hdr += f" {_strip_ctrl(fl)}"

        notes = [f"{_strip_ctrl(mk)}={_strip_ctrl(mv)}" for mk, mv in r.meta.items() if mv not in (None, "")]
        if r.note:
            notes.append(_strip_ctrl(r.note))
        if notes:
            hdr += " | " + " ".join(notes)
        out.append(hdr)

        if r.text:
            raw_lines = r.text.replace("\r\n", "\n").split("\n")
            cap = max(1, math.ceil(len(raw_lines) / 4)) if is_weak else len(raw_lines)
            out.extend(" " + ln for ln in raw_lines[:cap])

    if weak_note:
        out.append(weak(weak_note, fix=fix_cmd))
    if mode:
        out.append(f"mode {_strip_ctrl(mode)}")
    return "\n".join(out)


def decode(wire: str) -> LeaneDocument:
    doc = LeaneDocument()
    active_dir = ""
    current: LeaneRecord | None = None

    for idx, raw in enumerate(wire.replace("\r\n", "\n").split("\n"), 1):
        if not raw:
            continue
        if raw.startswith(" "):
            if current is None:
                doc.errors.append(f"L{idx}: orphan verbatim line without preceding 'ok'")
                continue
            current.passage.append(raw[1:])
            continue

        current = None
        if raw.startswith("ctx "):
            sep = raw.find(" : ", 4)
            if sep < 0:
                doc.errors.append(f"L{idx}: malformed ctx line")
            else:
                doc.ctx.append({"prefix": raw[4:sep], "note": raw[sep + 3 :], "line": idx})
        elif raw.startswith("in "):
            d = raw[3:].strip()
            active_dir = "" if d == "." else (d if d.endswith("/") else f"{d}/")
        elif raw.startswith("ok "):
            body = raw[3:]
            note = ""
            if " | " in body:
                body, note = body.split(" | ", 1)
                note = note.strip()
            parts = body.strip().split()
            loc_tok = parts.pop(0) if parts else ""
            loc_only, line_spec, nums = loc_tok, "", []
            if ":" in loc_tok:
                head, tail = loc_tok.rsplit(":", 1)
                if _LINE_SPEC_RE.match(tail):
                    loc_only, line_spec = head, tail
                    nums = [int(p[1:] if p.startswith(("p", "P")) else p) for p in tail.split(",")]
            resolved = loc_only if ("/" in loc_only or not active_dir) else active_dir + loc_only

            kind, score, flags = "", None, []
            it = iter(parts)
            for tok in it:
                if tok == ":":
                    kind = next(it, "")
                elif tok.startswith("#"):
                    try:
                        score = float(tok[1:])
                    except ValueError:
                        pass
                elif tok in _KNOWN_FLAGS:
                    flags.append(tok)

            attrs = {}
            if note:
                for p in note.split():
                    if "=" in p:
                        ak, av = p.split("=", 1)
                        attrs[ak] = av

            current = LeaneRecord(
                loc=loc_only,
                lines=nums,
                line_spec=line_spec,
                resolved_loc=resolved,
                kind=kind,
                score=score,
                flags=flags,
                weak="weak" in flags,
                meta=attrs,
                note=note,
                line=idx,
            )
            doc.records.append(current)
        elif raw.startswith("no "):
            m = re.match(r'^no "((?:[^"\\]|\\.)*)"\s*:\s*(.+)$', raw)
            if not m:
                doc.errors.append(f"L{idx}: malformed abstention")
            else:
                q = m.group(1).replace('\\"', '"').replace("\\\\", "\\")
                doc.abstentions.append({"query": q, "reason": m.group(2).strip(), "line": idx})
        elif raw.startswith("weak "):
            rest = raw[5:].strip()
            fix = ""
            if " | fix: " in rest:
                rest, fix = rest.split(" | fix: ", 1)
            if " : " in rest:
                p, rsn = rest.split(" : ", 1)
                doc.warnings.append({"path": p.strip(), "reason": rsn.strip(), "fix": fix.strip(), "line": idx})
            else:
                doc.warnings.append({"reason": rest.strip(), "fix": fix.strip(), "line": idx})
        elif raw.startswith("mode "):
            doc.modes.append(raw[5:].strip())
        elif raw.startswith(("req ", "inv ", "flow ")):
            kind_tok, rest = raw.split(None, 1)
            m = _AUDIT_WITNESS_RE.search(rest)
            if not m:
                doc.errors.append(f"L{idx}: audit line missing valid witness")
            witness = m.group(1) if m else "MISSING"
            name = rest.split(" : ", 1)[0].strip() if " : " in rest else rest
            doc.audits.append(LeaneAudit(kind=kind_tok, name=name, body=rest, witness=witness, sorry=witness.endswith("sorry"), line=idx))
        elif raw.startswith("pitfall "):
            doc.warnings.append({"reason": raw[8:].strip(), "line": idx})
        else:
            doc.errors.append(f"L{idx}: unknown frame {raw[:20]!r}")

    for rec in doc.records:
        if rec.passage:
            rec.text = "\n".join(rec.passage)
    return doc


def iter_parse(chunks: Iterable[str]) -> Iterator[dict[str, str]]:
    """Streaming chunk-safe line parser for LLM tool streams and HTTP responses."""
    buf = ""
    active_dir = ""
    last_loc = ""
    for chunk in chunks:
        buf += chunk
        while "\n" in buf:
            line, buf = buf.split("\n", 1)
            line = line.rstrip("\r")
            if not line:
                continue
            if line.startswith("in "):
                d = line[3:].strip()
                active_dir = "" if d == "." else (d if d.endswith("/") else f"{d}/")
                yield {"kind": "in", "raw": line}
            elif line.startswith("ok "):
                loc = line[3:].strip().split(None, 1)[0].split(":", 1)[0]
                last_loc = loc if ("/" in loc or not active_dir) else active_dir + loc
                yield {"kind": "ok", "raw": line, "resolved_loc": last_loc}
            elif line.startswith(" "):
                yield {"kind": "passage", "raw": line[1:], "resolved_loc": last_loc}
            else:
                last_loc = ""
                yield {"kind": line.split(None, 1)[0], "raw": line}
    if buf.strip():
        tail = buf.rstrip("\r")
        yield {"kind": "passage" if tail.startswith(" ") else tail.split(None, 1)[0], "raw": tail[1:] if tail.startswith(" ") else tail, "resolved_loc": last_loc}
