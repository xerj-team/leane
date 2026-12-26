//! Zero-dependency LEANE v1.0 wire protocol and prompt formatting crate.
//! Designed for both AI API responses (MCP/REST/SQL/CI) and prompt engineering.

use std::fmt::Write;

#[derive(Debug, Clone, PartialEq)]
pub struct Record<'a> {
    pub loc: &'a str,
    pub lines: &'a [u32],
    pub kind: Option<&'a str>,
    pub score: Option<f32>,
    pub weak: bool,
    pub flags: &'a [&'a str],
    pub note: Option<&'a str>,
    pub text: Option<&'a str>,
}

impl<'a> Record<'a> {
    pub fn new(loc: &'a str) -> Self {
        Self {
            loc,
            lines: &[],
            kind: None,
            score: None,
            weak: false,
            flags: &[],
            note: None,
            text: None,
        }
    }
}

#[derive(Debug, Clone, PartialEq)]
pub struct DecodedRecord {
    pub loc: String,
    pub resolved_loc: String,
    pub lines: Vec<u32>,
    pub kind: Option<String>,
    pub score: Option<f64>,
    pub flags: Vec<String>,
    pub note: Option<String>,
    pub passage: Vec<String>,
    pub line: usize,
}

#[derive(Debug, Clone, PartialEq)]
pub struct Abstention {
    pub query: String,
    pub reason: String,
    pub line: usize,
}

#[derive(Debug, Clone, PartialEq)]
pub struct WarningLine {
    pub path: Option<String>,
    pub reason: String,
    pub fix: Option<String>,
    pub line: usize,
}

#[derive(Debug, Clone, PartialEq)]
pub struct AuditLine {
    pub kind: String,
    pub name: String,
    pub witness: String,
    pub sorry: bool,
    pub line: usize,
}

#[derive(Debug, Default, Clone, PartialEq)]
pub struct Document {
    pub ctx: Vec<(String, String, usize)>,
    pub records: Vec<DecodedRecord>,
    pub abstentions: Vec<Abstention>,
    pub warnings: Vec<WarningLine>,
    pub modes: Vec<String>,
    pub audits: Vec<AuditLine>,
    pub errors: Vec<String>,
}

fn split_dir(loc: &str) -> &str {
    loc.rfind('/').map(|i| &loc[..=i]).unwrap_or("")
}

/// Format an empty-result abstention frame (`no "<query>" : <reason>`).
pub fn no(query: &str, reason: &str) -> String {
    let q = query
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .replace('\\', "\\\\")
        .replace('"', "\\\"");
    let r = if reason.trim().is_empty() {
        "zero-hits"
    } else {
        reason.trim()
    };
    format!("no \"{q}\" : {r}")
}

/// Format a `weak ... | fix: ...` caveat frame.
pub fn weak_note(path: Option<&str>, reason: &str, fix: Option<&str>) -> String {
    let mut s = match path {
        Some(p) if !p.trim().is_empty() => format!("weak {} : {}", p.trim(), reason.trim()),
        _ => format!("weak {}", reason.trim()),
    };
    if let Some(cmd) = fix.filter(|c| !c.trim().is_empty()) {
        let _ = write!(s, " | fix: {}", cmd.trim());
    }
    s
}

/// Encode slice of records into directory-factored LEANE v1.0 wire text.
pub fn encode(records: &[Record<'_>], query: &str, reason: &str, mode: Option<&str>) -> String {
    if records.is_empty() {
        let mut out = no(query, reason);
        if let Some(m) = mode.filter(|m| !m.trim().is_empty()) {
            let _ = write!(out, "\nmode {}", m.trim());
        }
        return out;
    }

    let top = records
        .iter()
        .filter_map(|r| r.score)
        .fold(0.0_f32, f32::max);
    let mut out = String::new();
    let mut active_dir = "";

    for (i, r) in records.iter().enumerate() {
        let d = split_dir(r.loc);
        let next_same = records
            .get(i + 1)
            .is_some_and(|nxt| split_dir(nxt.loc) == d);
        let prev_same = i > 0 && split_dir(records[i - 1].loc) == d;

        if d.len() >= 3 && d != active_dir && (next_same || prev_same) {
            let _ = writeln!(out, "in {d}");
            active_dir = d;
        } else if d.is_empty() && !active_dir.is_empty() {
            out.push_str("in .\n");
            active_dir = "";
        }

        let name = if !active_dir.is_empty() && r.loc.starts_with(active_dir) {
            &r.loc[active_dir.len()..]
        } else {
            r.loc
        };

        let _ = write!(out, "ok {name}");
        if !r.lines.is_empty() {
            out.push(':');
            for (j, l) in r.lines.iter().enumerate() {
                if j > 0 {
                    out.push(',');
                }
                let _ = write!(out, "{l}");
            }
        }
        if let Some(k) = r.kind.filter(|k| !k.trim().is_empty()) {
            let _ = write!(out, " : {}", k.trim());
        }
        if let Some(s) = r.score {
            let _ = write!(out, " #{s:.2}");
        }
        let is_weak = r.weak || r.score.is_some_and(|s| top > 0.0 && s < top * 0.5);
        for fl in r.flags {
            let _ = write!(out, " {fl}");
        }
        if is_weak && !r.flags.contains(&"weak") {
            out.push_str(" weak");
        }
        if let Some(n) = r.note.filter(|n| !n.trim().is_empty()) {
            let _ = write!(out, " | {}", n.trim());
        }
        out.push('\n');

        if let Some(txt) = r.text.filter(|t| !t.is_empty()) {
            let raw_lines: Vec<&str> = txt.lines().collect();
            let cap = if is_weak {
                raw_lines.len().div_ceil(4).max(1)
            } else {
                raw_lines.len()
            };
            for ln in raw_lines.into_iter().take(cap) {
                out.push(' ');
                out.push_str(ln);
                out.push('\n');
            }
        }
    }

    if let Some(m) = mode.filter(|m| !m.trim().is_empty()) {
        let _ = writeln!(out, "mode {}", m.trim());
    }
    out.trim_end_matches('\n').to_string()
}

/// Deterministic line-by-line decoder tolerant of hard prefix truncation.
pub fn decode(wire: &str) -> Document {
    let mut doc = Document::default();
    let mut active_dir = String::new();
    let mut has_current = false;

    for (idx, raw) in wire.lines().enumerate() {
        let line_no = idx + 1;
        if raw.is_empty() {
            continue;
        }
        if let Some(rest) = raw.strip_prefix(' ') {
            if !has_current {
                doc.errors
                    .push(format!("L{line_no}: passage line without preceding ok"));
                continue;
            }
            if let Some(last) = doc.records.last_mut() {
                last.passage.push(rest.to_string());
            }
            continue;
        }

        has_current = false;
        if let Some(rest) = raw.strip_prefix("ctx ") {
            if let Some((p, n)) = rest.split_once(" : ") {
                doc.ctx.push((p.to_string(), n.to_string(), line_no));
            } else {
                doc.errors.push(format!("L{line_no}: malformed ctx line"));
            }
        } else if let Some(rest) = raw.strip_prefix("in ") {
            let d = rest.trim();
            active_dir = if d == "." {
                String::new()
            } else if d.ends_with('/') {
                d.to_string()
            } else {
                format!("{d}/")
            };
        } else if let Some(rest) = raw.strip_prefix("ok ") {
            let (body, note) = match rest.split_once(" | ") {
                Some((b, n)) => (b, Some(n.trim().to_string())),
                None => (rest, None),
            };
            let mut toks = body.split_whitespace();
            let loc_spec = toks.next().unwrap_or("");
            let (loc, lines) = match loc_spec.rsplit_once(':') {
                Some((h, tail))
                    if !tail.is_empty()
                        && tail
                            .trim_start_matches('p')
                            .split(',')
                            .all(|s| !s.is_empty() && s.chars().all(|c| c.is_ascii_digit())) =>
                {
                    let parsed = tail
                        .split(',')
                        .filter_map(|s| s.trim_start_matches('p').parse::<u32>().ok())
                        .collect();
                    (h.to_string(), parsed)
                }
                _ => (loc_spec.to_string(), Vec::new()),
            };
            let resolved_loc = if loc.contains('/') || active_dir.is_empty() {
                loc.clone()
            } else {
                format!("{active_dir}{loc}")
            };

            let mut kind = None;
            let mut score = None;
            let mut flags = Vec::new();
            while let Some(tok) = toks.next() {
                if tok == ":" {
                    kind = toks.next().map(ToString::to_string);
                } else if let Some(num) = tok.strip_prefix('#') {
                    score = num.parse::<f64>().ok();
                } else if matches!(tok, "weak" | "archived" | "truncated" | "cached") {
                    flags.push(tok.to_string());
                }
            }
            doc.records.push(DecodedRecord {
                loc,
                resolved_loc,
                lines,
                kind,
                score,
                flags,
                note,
                passage: Vec::new(),
                line: line_no,
            });
            has_current = true;
        } else if let Some(rest) = raw.strip_prefix("no ") {
            if let Some((q, r)) = rest.strip_prefix('"').and_then(|s| s.split_once("\" : ")) {
                doc.abstentions.push(Abstention {
                    query: q.replace("\\\"", "\"").replace("\\\\", "\\"),
                    reason: r.trim().to_string(),
                    line: line_no,
                });
            } else {
                doc.errors.push(format!("L{line_no}: malformed no line"));
            }
        } else if let Some(rest) = raw.strip_prefix("weak ") {
            let (head, fix) = match rest.split_once(" | fix: ") {
                Some((h, f)) => (h.trim(), Some(f.trim().to_string())),
                None => (rest.trim(), None),
            };
            let (path, reason) = match head.split_once(" : ") {
                Some((p, r)) => (Some(p.trim().to_string()), r.trim().to_string()),
                None => (None, head.to_string()),
            };
            doc.warnings.push(WarningLine {
                path,
                reason,
                fix,
                line: line_no,
            });
        } else if let Some(rest) = raw.strip_prefix("mode ") {
            doc.modes.push(rest.trim().to_string());
        } else if let Some(rest) = raw.strip_prefix("pitfall ") {
            doc.warnings.push(WarningLine {
                path: None,
                reason: rest.trim().to_string(),
                fix: None,
                line: line_no,
            });
        } else if raw.starts_with("req ") || raw.starts_with("inv ") || raw.starts_with("flow ") {
            let (kind, rest) = raw.split_once(' ').unwrap_or((raw, ""));
            let name = rest
                .split_once(" : ")
                .map_or(rest, |(n, _)| n)
                .trim()
                .to_string();
            let witness = rest
                .rsplit_once(" by ")
                .map(|(_, w)| format!("by {}", w.trim()))
                .or_else(|| rest.trim_end().ends_with("sorry").then(|| "sorry".into()))
                .unwrap_or_else(|| "MISSING".into());
            let valid = witness == "sorry"
                || matches!(witness.as_str(), "by ast" | "by schema" | "by manual" | "by sorry")
                || witness.starts_with("by test:")
                || witness.starts_with("by proof:");
            if !valid {
                doc.errors
                    .push(format!("L{line_no}: audit proposition missing witness"));
            }
            doc.audits.push(AuditLine {
                kind: kind.to_string(),
                name,
                sorry: witness.ends_with("sorry"),
                witness,
                line: line_no,
            });
        } else {
            doc.errors.push(format!("L{line_no}: unknown frame"));
        }
    }
    doc
}

/// Convert a simple CSV table (header row + comma-separated rows) into LEANE v1.0.
pub fn from_csv(csv_text: &str) -> String {
    let mut lines = csv_text.lines().filter(|l| !l.trim().is_empty());
    let Some(header_line) = lines.next() else {
        return no("csv", "scope-empty");
    };
    let headers: Vec<&str> = header_line.split(',').map(str::trim).collect();
    let mut out = String::new();
    let mut rows = 0usize;
    for raw in lines {
        rows += 1;
        let cols: Vec<&str> = raw.split(',').map(str::trim).collect();
        let loc = cols.first().copied().filter(|s| !s.is_empty()).unwrap_or("row");
        let kv: Vec<String> = headers
            .iter()
            .enumerate()
            .skip(1)
            .filter_map(|(i, h)| cols.get(i).filter(|v| !v.is_empty()).map(|v| format!("{h}={v}")))
            .collect();
        if kv.is_empty() {
            let _ = writeln!(out, "ok {loc} : row");
        } else {
            let _ = writeln!(out, "ok {loc} : row | {}", kv.join(" "));
        }
    }
    let _ = write!(out, "mode csv | {rows} rows");
    out
}

/// Content-negotiate HTTP `Accept` header (`text/vnd.leane` -> true).
pub fn prefers_leane(accept_header: Option<&str>, query_format: Option<&str>) -> bool {
    if let Some(q) = query_format {
        return q.eq_ignore_ascii_case("leane");
    }
    accept_header.is_some_and(|a| {
        let low = a.to_ascii_lowercase();
        low.contains("text/vnd.leane") || low.contains("application/leane")
    })
}

/// Build a zero-overhead LEANE prompt contract combining role, context, pitfalls, and code.
pub fn prompt_contract(role: &str, pitfalls: &[&str], task: &str, files: &[(&str, &str)]) -> String {
    let mut out = format!("mode batch | {role}\n");
    for (rel, body) in files {
        let line_cnt = body.lines().count().max(1);
        let _ = writeln!(out, "ok {rel}:1-{line_cnt}");
        for (i, ln) in body.lines().enumerate() {
            let _ = writeln!(out, " {}\t{ln}", i + 1);
        }
    }
    for p in pitfalls {
        let _ = writeln!(out, "pitfall {p}");
    }
    let _ = write!(out, "req task : {task}");
    out
}
