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
    pub attrs: std::collections::BTreeMap<String, String>,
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
    pub summaries: Vec<String>,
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
    let mut active_cols: Option<Vec<(String, Option<String>)>> = None;
    let mut active_part: Option<(String, String)> = None;
    let mut has_current = false;

    for (idx, raw) in wire.lines().enumerate() {
        let line_no = idx + 1;
        if raw.is_empty() || raw.starts_with('#') {
            continue;
        }
        if let Some(rest) = raw.strip_prefix(' ') {
            if has_current {
                if let Some(last) = doc.records.last_mut() {
                    last.passage.push(rest.to_string());
                }
                continue;
            }
            if let Some(cols) = active_cols.as_ref() {
                let parts: Vec<&str> = rest.split('\t').collect();
                let mut attrs = std::collections::BTreeMap::new();
                if let Some((pk, pv)) = active_part.as_ref() {
                    attrs.insert(pk.clone(), pv.clone());
                }
                for (ci, (cname, cdef)) in cols.iter().enumerate() {
                    let cell = parts.get(ci).copied().unwrap_or("");
                    let val = if !cell.is_empty() {
                        cell.to_string()
                    } else if let Some(d) = cdef {
                        d.clone()
                    } else {
                        String::new()
                    };
                    if !val.is_empty() {
                        attrs.insert(cname.clone(), val);
                    }
                }
                let loc = cols
                    .first()
                    .and_then(|(k, _)| attrs.get(k))
                    .cloned()
                    .unwrap_or_else(|| format!("row_{}", doc.records.len() + 1));
                doc.records.push(DecodedRecord {
                    loc: loc.clone(),
                    resolved_loc: loc,
                    lines: Vec::new(),
                    kind: Some("row".into()),
                    score: None,
                    flags: Vec::new(),
                    attrs,
                    note: None,
                    passage: Vec::new(),
                    line: line_no,
                });
                continue;
            }
            doc.errors
                .push(format!("L{line_no}: passage line without preceding ok or cols"));
            continue;
        }

        has_current = false;
        if let Some(rest) = raw.strip_prefix("ctx ") {
            active_cols = None;
            active_part = None;
            if let Some((p, n)) = rest.split_once(" : ") {
                doc.ctx.push((p.to_string(), n.to_string(), line_no));
            } else {
                doc.errors.push(format!("L{line_no}: malformed ctx line"));
            }
        } else if let Some(rest) = raw.strip_prefix("sum ") {
            doc.summaries.push(rest.trim().to_string());
        } else if let Some(rest) = raw.strip_prefix("cols ") {
            active_part = None;
            let parsed_cols = rest
                .split('\t')
                .map(str::trim)
                .filter(|c| !c.is_empty())
                .map(|c| match c.split_once('=') {
                    Some((k, v)) => (k.to_string(), Some(v.to_string())),
                    None => (c.to_string(), None),
                })
                .collect();
            active_cols = Some(parsed_cols);
        } else if let Some(rest) = raw.strip_prefix("in ") {
            let d = rest.trim();
            if active_cols.is_some() && d.contains('=') && !d.ends_with('/') {
                if let Some((pk, pv)) = d.split_once('=') {
                    active_part = Some((pk.to_string(), pv.to_string()));
                }
            } else {
                active_cols = None;
                active_part = None;
                active_dir = if d == "." {
                    String::new()
                } else if d.ends_with('/') {
                    d.to_string()
                } else {
                    format!("{d}/")
                };
            }
        } else if let Some(rest) = raw.strip_prefix("ok ") {
            active_cols = None;
            active_part = None;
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
            let mut attrs = std::collections::BTreeMap::new();
            if let Some(ref n) = note {
                for piece in n.split_whitespace() {
                    if let Some((ak, av)) = piece.split_once('=') {
                        attrs.insert(ak.to_string(), av.to_string());
                    }
                }
            }
            doc.records.push(DecodedRecord {
                loc,
                resolved_loc,
                lines,
                kind,
                score,
                flags,
                attrs,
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

/// Convert a CSV table (header row + comma-separated rows) into compact LEANE tabular wire (`sum` + `cols` + `in col=val` + TSV rows).
pub fn from_csv(csv_text: &str) -> String {
    let mut lines = csv_text.lines().filter(|l| !l.trim().is_empty());
    let Some(header_line) = lines.next() else {
        return no("csv", "scope-empty");
    };
    let headers: Vec<String> = header_line.split(',').map(|h| h.trim().to_string()).collect();
    let rows: Vec<Vec<String>> = lines
        .map(|raw| {
            let parts: Vec<String> = raw.split(',').map(|c| c.trim().to_string()).collect();
            (0..headers.len())
                .map(|i| parts.get(i).cloned().unwrap_or_default())
                .collect()
        })
        .collect();
    if rows.is_empty() {
        return no("csv", "scope-empty");
    }

    let n = rows.len();
    // Pick optional partition column when adjacent consecutive runs save net bytes
    let mut part_col: Option<usize> = None;
    if n >= 3 {
        let mut best_gain = 0usize;
        for ci in 1..headers.len() {
            if rows.iter().any(|r| r[ci].is_empty() || r[ci].contains('/')) {
                continue;
            }
            let mut runs = 1usize;
            let mut hdr_bytes = 4 + headers[ci].len() + rows[0][ci].len() + 1;
            for i in 1..n {
                if rows[i][ci] != rows[i - 1][ci] {
                    runs += 1;
                    hdr_bytes += 4 + headers[ci].len() + rows[i][ci].len() + 1;
                }
            }
            if runs * 2 >= n {
                continue;
            }
            let cell_bytes: usize = rows.iter().map(|r| r[ci].len() + 1).sum::<usize>() + headers[ci].len() + 1;
            if cell_bytes > hdr_bytes + 4 && cell_bytes - hdr_bytes > best_gain {
                best_gain = cell_bytes - hdr_bytes;
                part_col = Some(ci);
            }
        }
    }

    let mut defaults: Vec<Option<String>> = vec![None; headers.len()];
    let mut sum_bits: Vec<String> = Vec::new();
    for ci in 1..headers.len() {
        let mut counts: std::collections::BTreeMap<&str, usize> = std::collections::BTreeMap::new();
        let mut all_num = true;
        let mut min_n = f64::INFINITY;
        let mut max_n = f64::NEG_INFINITY;
        let mut non_empty = 0usize;
        for r in &rows {
            let v = r[ci].as_str();
            if !v.is_empty() {
                non_empty += 1;
                *counts.entry(v).or_insert(0) += 1;
                if let Ok(num) = v.parse::<f64>() {
                    min_n = min_n.min(num);
                    max_n = max_n.max(num);
                } else {
                    all_num = false;
                }
            }
        }
        if non_empty == n && !all_num && counts.len() <= 3 && part_col != Some(ci) {
            let dist: Vec<String> = counts.iter().map(|(k, v)| format!("{k}:{v}")).collect();
            sum_bits.push(format!("{}={}", headers[ci], dist.join(",")));
        } else if non_empty == n && all_num && (max_n - min_n).abs() > f64::EPSILON {
            let lo = if min_n.fract() == 0.0 { format!("{}", min_n as i64) } else { format!("{min_n}") };
            let hi = if max_n.fract() == 0.0 { format!("{}", max_n as i64) } else { format!("{max_n}") };
            sum_bits.push(format!("{}={lo}..{hi}", headers[ci]));
        }
        if non_empty == n && part_col != Some(ci) && !headers[ci].contains('=') {
            if let Some((&best_v, &best_c)) = counts.iter().max_by_key(|a| a.1) {
                if best_c * 10 >= n * 6 && best_v.len() >= 2 && best_c >= 2 {
                    defaults[ci] = Some(best_v.to_string());
                }
            }
        }
    }

    let mut out = String::new();
    if n >= 2 {
        if sum_bits.is_empty() {
            let _ = writeln!(out, "sum {n} rows");
        } else {
            let _ = writeln!(out, "sum {n} rows | {}", sum_bits.join(" | "));
        }
    }
    let active_cols: Vec<usize> = (0..headers.len()).filter(|&ci| part_col != Some(ci)).collect();
    let hdr_cells: Vec<String> = active_cols
        .iter()
        .map(|&ci| match &defaults[ci] {
            Some(def) => format!("{}={def}", headers[ci]),
            None => headers[ci].clone(),
        })
        .collect();
    let _ = writeln!(out, "cols {}", hdr_cells.join("\t"));

    let mut cur_part: Option<&str> = None;
    for r in &rows {
        if let Some(pc) = part_col {
            if cur_part != Some(r[pc].as_str()) {
                let _ = writeln!(out, "in {}={}", headers[pc], r[pc]);
                cur_part = Some(r[pc].as_str());
            }
        }
        let cells: Vec<&str> = active_cols
            .iter()
            .map(|&ci| match defaults[ci].as_deref() {
                Some(def) if def == r[ci] => "",
                _ => r[ci].as_str(),
            })
            .collect();
        let _ = writeln!(out, " {}", cells.join("\t"));
    }
    out.trim_end_matches('\n').to_string()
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

fn explain_mode_label(raw: &str) -> String {
    let s = raw.trim();
    if let Some(rest) = s.strip_prefix("schema | ") {
        return format!("Tool schema for {}", rest.trim());
    }
    if let Some(rest) = s.strip_prefix("tool_call | ") {
        return format!("Tool call for {}", rest.trim());
    }
    s.to_string()
}

fn explain_witness_label(witness: &str) -> String {
    let w = witness.trim();
    match w {
        "sorry" | "by sorry" => "unproved (sorry)".to_string(),
        "by ast" => "verified by AST".to_string(),
        "by schema" => "verified by schema".to_string(),
        "by manual" => "manual check".to_string(),
        _ if w.starts_with("by test:") => format!("verified by test \"{}\"", &w[8..]),
        _ if w.starts_with("by proof:") => format!("verified by proof \"{}\"", &w[9..]),
        "" => "missing witness".to_string(),
        _ => w.to_string(),
    }
}

fn extract_audit_predicate(raw_line: &str, witness: &str) -> String {
    let mut s = raw_line
        .split_once(" : ")
        .map_or("", |(_, tail)| tail)
        .trim()
        .to_string();
    if !witness.is_empty() {
        let piped = format!("| {witness}");
        if let Some(stripped) = s.strip_suffix(&piped) {
            s = stripped.trim().to_string();
        } else if let Some(stripped) = s.strip_suffix(witness) {
            s = stripped.trim_end_matches('|').trim().to_string();
        }
    }
    s
}

fn parse_schema_param_line(raw_line: &str) -> Option<(&str, &str)> {
    let rest = raw_line.strip_prefix("ok ")?;
    let body = rest.split(" | ").next().unwrap_or(rest);
    let after_colon = body.split_once(" : ")?.1.trim();
    let mut parts = after_colon.split_whitespace();
    let ty = parts.next()?;
    let req = parts.next()?;
    if req == "required" || req == "optional" {
        Some((ty, req))
    } else {
        None
    }
}

fn extract_ok_range(raw_line: &str) -> Option<&str> {
    let tok = raw_line.strip_prefix("ok ")?.split_whitespace().next()?;
    let (_, tail) = tok.rsplit_once(':')?;
    let (a, b) = tail.split_once('-')?;
    if !a.is_empty() && !b.is_empty() && a.chars().all(|c| c.is_ascii_digit()) && b.chars().all(|c| c.is_ascii_digit()) {
        Some(tail)
    } else {
        None
    }
}

fn collect_col_order(raw_lines: &[&str]) -> Vec<String> {
    let mut cols = Vec::new();
    let mut part_cols = Vec::new();
    let mut saw_cols = false;
    for raw in raw_lines {
        if let Some(rest) = raw.strip_prefix("cols ") {
            if !saw_cols {
                saw_cols = true;
                for c in rest.split('\t').map(str::trim).filter(|c| !c.is_empty()) {
                    let name = c.split_once('=').map_or(c, |(k, _)| k);
                    if !cols.iter().any(|x| x == name) {
                        cols.push(name.to_string());
                    }
                }
            }
        } else if saw_cols && raw.starts_with("in ") {
            let arg = raw[3..].trim();
            if let Some((pk, _)) = arg.split_once('=') {
                if !arg.ends_with('/') && !part_cols.iter().any(|x| x == pk) {
                    part_cols.push(pk.to_string());
                }
            }
        }
    }
    let mut ordered = Vec::new();
    if let Some(first) = cols.first() {
        ordered.push(first.clone());
    }
    for p in part_cols {
        if !ordered.iter().any(|x| x == &p) {
            ordered.push(p);
        }
    }
    for c in cols.into_iter().skip(1) {
        if !ordered.iter().any(|x| x == &c) {
            ordered.push(c);
        }
    }
    ordered
}

/// Deterministically format any LEANE wire payload into structured human-readable plain text.
pub fn to_text(wire: &str) -> String {
    if wire.trim().is_empty() {
        return String::new();
    }
    let doc = decode(wire);
    let raw_lines: Vec<&str> = wire.lines().collect();
    let col_order = collect_col_order(&raw_lines);
    let mut sections: Vec<String> = Vec::new();

    if !doc.modes.is_empty() {
        let lbls: Vec<String> = doc.modes.iter().map(|m| explain_mode_label(m)).collect();
        sections.push(format!("Mode: {}", lbls.join("; ")));
    }
    if !doc.ctx.is_empty() {
        let mut s = String::from("Context:\n");
        for (i, (prefix, note, _)) in doc.ctx.iter().enumerate() {
            if i > 0 {
                s.push('\n');
            }
            let _ = write!(s, "  * {prefix}: {note}");
        }
        sections.push(s);
    }
    if !doc.summaries.is_empty() {
        let mut s = String::from("Summary:\n");
        for (i, sum) in doc.summaries.iter().enumerate() {
            if i > 0 {
                s.push('\n');
            }
            let _ = write!(s, "  * {sum}");
        }
        sections.push(s);
    }

    let row_recs: Vec<&DecodedRecord> = doc.records.iter().filter(|r| r.kind.as_deref() == Some("row")).collect();
    let item_recs: Vec<&DecodedRecord> = doc.records.iter().filter(|r| r.kind.as_deref() != Some("row")).collect();

    if !row_recs.is_empty() {
        let mut s = format!("Rows ({}):\n", row_recs.len());
        for (i, r) in row_recs.iter().enumerate() {
            if i > 0 {
                s.push('\n');
            }
            let mut pairs: Vec<(&str, &str)> = Vec::new();
            for col in &col_order {
                if let Some(v) = r.attrs.get(col) {
                    pairs.push((col.as_str(), v.as_str()));
                }
            }
            for (k, v) in &r.attrs {
                if !pairs.iter().any(|(pk, _)| pk == &k.as_str()) {
                    pairs.push((k.as_str(), v.as_str()));
                }
            }
            if let Some((_, first_v)) = pairs.first() {
                let rest: Vec<String> = pairs.iter().skip(1).map(|(k, v)| format!("{k}={v}")).collect();
                if rest.is_empty() {
                    let _ = write!(s, "  {}. {first_v}", i + 1);
                } else {
                    let _ = write!(s, "  {}. {first_v}: {}", i + 1, rest.join(", "));
                }
            } else {
                let _ = write!(s, "  {}. {}", i + 1, r.resolved_loc);
            }
        }
        sections.push(s);
    }

    if !item_recs.is_empty() {
        let mut s = format!("Items ({}):\n", item_recs.len());
        for (i, r) in item_recs.iter().enumerate() {
            if i > 0 {
                s.push('\n');
            }
            let raw_line = raw_lines.get(r.line.saturating_sub(1)).copied().unwrap_or("");
            if r.kind.as_deref() == Some("call") {
                let fn_name = r.resolved_loc.strip_prefix("tool.").unwrap_or(&r.resolved_loc);
                let call_id = r.attrs.get("call_id").map(|id| format!(" ({id})")).unwrap_or_default();
                let mut args = Vec::new();
                if let Some(n) = &r.note {
                    for tok in n.split_whitespace() {
                        if let Some((ak, av)) = tok.split_once('=') {
                            if ak != "call_id" {
                                args.push(format!("{ak}={av}"));
                            }
                        }
                    }
                }
                let arg_txt = if args.is_empty() {
                    r.note.clone().unwrap_or_else(|| "no arguments".to_string())
                } else {
                    args.join(", ")
                };
                let _ = write!(s, "  {}. Call tool \"{fn_name}\"{call_id}: {arg_txt}", i + 1);
                continue;
            }

            if let Some((ty, req_tag)) = parse_schema_param_line(raw_line) {
                let note_sfx = r.note.as_ref().map(|n| format!(": {n}")).unwrap_or_default();
                let _ = write!(s, "  {}. Parameter \"{}\" ({ty}, {req_tag}){note_sfx}", i + 1, r.resolved_loc);
                continue;
            }

            let mut quals = Vec::new();
            let mut display_loc = r.resolved_loc.as_str();
            if let Some(rng) = extract_ok_range(raw_line) {
                if let Some(stripped) = display_loc.strip_suffix(&format!(":{rng}")) {
                    display_loc = stripped;
                }
                quals.push(format!("lines {rng}"));
            } else if !r.lines.is_empty() {
                if r.lines.len() == 1 {
                    quals.push(format!("line {}", r.lines[0]));
                } else {
                    let ls: Vec<String> = r.lines.iter().map(ToString::to_string).collect();
                    quals.push(format!("lines {}", ls.join(", ")));
                }
            }
            if let Some(k) = &r.kind {
                quals.push(k.clone());
            }
            if let Some(sc) = r.score {
                let formatted = format!("{sc:.4}").trim_end_matches('0').trim_end_matches('.').to_string();
                quals.push(format!("score {formatted}"));
            }
            if r.flags.iter().any(|f| f == "weak") {
                quals.push("low relevance / partial".to_string());
            }
            for fl in &r.flags {
                if fl != "weak" {
                    quals.push(fl.clone());
                }
            }
            let qual_txt = if quals.is_empty() {
                String::new()
            } else {
                format!(" ({})", quals.join(", "))
            };
            let note_txt = r.note.as_ref().map(|n| format!(": {n}")).unwrap_or_default();
            let _ = write!(s, "  {}. {display_loc}{qual_txt}{note_txt}", i + 1);
            for pl in &r.passage {
                if let Some((num, code)) = pl.split_once('\t') {
                    if !num.is_empty() && num.chars().all(|c| c.is_ascii_digit()) {
                        let _ = write!(s, "\n     {num}: {code}");
                        continue;
                    }
                }
                let _ = write!(s, "\n     {pl}");
            }
        }
        sections.push(s);
    }

    if !doc.abstentions.is_empty() {
        let mut s = String::from("Abstentions:\n");
        for (i, a) in doc.abstentions.iter().enumerate() {
            if i > 0 {
                s.push('\n');
            }
            let _ = write!(s, "  * No results for \"{}\" (reason: {})", a.query, a.reason);
        }
        sections.push(s);
    }

    if !doc.warnings.is_empty() {
        let mut s = String::from("Warnings & Constraints:\n");
        for (i, w) in doc.warnings.iter().enumerate() {
            if i > 0 {
                s.push('\n');
            }
            let prefix = w.path.as_ref().map(|p| format!("Warning on {p}: ")).unwrap_or_default();
            let fix = w.fix.as_ref().map(|f| format!(" (fix: {f})")).unwrap_or_default();
            let _ = write!(s, "  * {prefix}{}{fix}", w.reason);
        }
        sections.push(s);
    }

    if !doc.audits.is_empty() {
        let verified = doc.audits.iter().filter(|a| !a.sorry).count();
        let unproved = doc.audits.len() - verified;
        let mut s = format!("Checks ({verified} verified, {unproved} unproved):\n");
        for (i, a) in doc.audits.iter().enumerate() {
            if i > 0 {
                s.push('\n');
            }
            let kind_lbl = match a.kind.as_str() {
                "req" => "Requirement",
                "inv" => "Invariant",
                "flow" => "Flow",
                other => other,
            };
            let raw_line = raw_lines.get(a.line.saturating_sub(1)).copied().unwrap_or("");
            let pred = extract_audit_predicate(raw_line, &a.witness);
            let pred_txt = if pred.is_empty() { String::new() } else { format!(": {pred}") };
            let _ = write!(
                s,
                "  * {kind_lbl} \"{}\"{pred_txt} [{}]",
                a.name,
                explain_witness_label(&a.witness)
            );
        }
        sections.push(s);
    }

    if !doc.errors.is_empty() {
        let mut s = String::from("Parse Errors:\n");
        for (i, e) in doc.errors.iter().enumerate() {
            if i > 0 {
                s.push('\n');
            }
            let _ = write!(s, "  * {e}");
        }
        sections.push(s);
    }

    sections.join("\n\n")
}
