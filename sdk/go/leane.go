// Package leane provides a zero-dependency LEANE v1.0 wire & prompt encoder,
// streaming scanner parser, CSV/JSON helpers, and HTTP Accept negotiator.
package leane

import (
	"bufio"
	"encoding/csv"
	"encoding/json"
	"fmt"
	"io"
	"math"
	"net/http"
	"strconv"
	"strings"
)

type Record struct {
	Loc         string
	ResolvedLoc string
	Lines       []int
	Kind        string
	Score       *float64
	Weak        bool
	Flags       []string
	Attrs       map[string]string
	Note        string
	Text        string
	Passage     []string
	Line        int
}

type CtxLine struct {
	Prefix string
	Note   string
	Line   int
}

type AuditLine struct {
	Kind    string
	Name    string
	Body    string
	Witness string
	Sorry   bool
	Line    int
}

type Document struct {
	Ctx         []CtxLine
	Summaries   []string
	Records     []Record
	Abstentions []string
	Warnings    []string
	Modes       []string
	Audits      []AuditLine
	Errors      []string
}

func splitDir(loc string) string {
	idx := strings.LastIndex(loc, "/")
	if idx > 0 {
		return loc[:idx+1]
	}
	return ""
}

func Encode(records []Record, query, reason, mode string) string {
	if len(records) == 0 {
		q := strings.ReplaceAll(strings.ReplaceAll(query, "\\", "\\\\"), `"`, `\"`)
		if reason == "" {
			reason = "zero-hits"
		}
		out := fmt.Sprintf("no %q : %s", strings.TrimSpace(q), reason)
		if mode != "" {
			out += "\nmode " + mode
		}
		return out
	}

	top := 0.0
	for _, r := range records {
		if r.Score != nil && *r.Score > top {
			top = *r.Score
		}
	}

	var b strings.Builder
	activeDir := ""
	for i, r := range records {
		d := splitDir(r.Loc)
		nextSame := i+1 < len(records) && splitDir(records[i+1].Loc) == d
		prevSame := i > 0 && splitDir(records[i-1].Loc) == d
		if len(d) >= 3 && d != activeDir && (nextSame || prevSame) {
			fmt.Fprintf(&b, "in %s\n", d)
			activeDir = d
		} else if d == "" && activeDir != "" {
			b.WriteString("in .\n")
			activeDir = ""
		}

		loc := strings.TrimPrefix(r.Loc, activeDir)
		if len(r.Lines) > 0 {
			ls := make([]string, len(r.Lines))
			for j, n := range r.Lines {
				ls[j] = strconv.Itoa(n)
			}
			loc += ":" + strings.Join(ls, ",")
		}
		isWeak := r.Weak || (r.Score != nil && top > 0 && *r.Score < 0.5*top)
		fmt.Fprintf(&b, "ok %s", loc)
		if r.Kind != "" {
			fmt.Fprintf(&b, " : %s", r.Kind)
		}
		if r.Score != nil {
			fmt.Fprintf(&b, " #%.2f", *r.Score)
		}
		if isWeak {
			b.WriteString(" weak")
		}
		if r.Note != "" {
			fmt.Fprintf(&b, " | %s", r.Note)
		}
		b.WriteByte('\n')

		if r.Text != "" {
			lines := strings.Split(strings.ReplaceAll(r.Text, "\r\n", "\n"), "\n")
			capN := len(lines)
			if isWeak {
				capN = int(math.Ceil(float64(len(lines)) / 4.0))
				if capN < 1 {
					capN = 1
				}
			}
			for _, ln := range lines[:capN] {
				b.WriteByte(' ')
				b.WriteString(ln)
				b.WriteByte('\n')
			}
		}
	}
	if mode != "" {
		fmt.Fprintf(&b, "mode %s\n", mode)
	}
	return strings.TrimSuffix(b.String(), "\n")
}

func DecodeReader(r io.Reader) Document {
	var doc Document
	sc := bufio.NewScanner(r)
	activeDir := ""
	type colDef struct {
		name string
		def  string
		has  bool
	}
	var activeCols []colDef
	partKey, partVal := "", ""
	curIdx := -1
	lineNo := 0
	for sc.Scan() {
		lineNo++
		raw := sc.Text()
		if raw == "" || strings.HasPrefix(raw, "#") {
			continue
		}
		if strings.HasPrefix(raw, " ") {
			if curIdx >= 0 {
				doc.Records[curIdx].Passage = append(doc.Records[curIdx].Passage, raw[1:])
				continue
			}
			if len(activeCols) > 0 {
				parts := strings.Split(raw[1:], "\t")
				attrs := map[string]string{}
				if partKey != "" {
					attrs[partKey] = partVal
				}
				for ci, col := range activeCols {
					val := ""
					if ci < len(parts) && parts[ci] != "" {
						val = parts[ci]
					} else if col.has {
						val = col.def
					}
					if val != "" {
						attrs[col.name] = val
					}
				}
				loc := attrs[activeCols[0].name]
				if loc == "" {
					loc = fmt.Sprintf("row_%d", len(doc.Records)+1)
				}
				doc.Records = append(doc.Records, Record{Loc: loc, ResolvedLoc: loc, Kind: "row", Attrs: attrs})
				continue
			}
			doc.Errors = append(doc.Errors, fmt.Sprintf("L%d: orphan passage line", lineNo))
			continue
		}
		curIdx = -1
		switch {
		case strings.HasPrefix(raw, "sum "):
			doc.Summaries = append(doc.Summaries, strings.TrimSpace(raw[4:]))
		case strings.HasPrefix(raw, "cols "):
			partKey, partVal = "", ""
			activeCols = nil
			for _, tok := range strings.Split(raw[5:], "\t") {
				tok = strings.TrimSpace(tok)
				if tok == "" {
					continue
				}
				if k, v, ok := strings.Cut(tok, "="); ok {
					activeCols = append(activeCols, colDef{name: k, def: v, has: true})
				} else {
					activeCols = append(activeCols, colDef{name: tok})
				}
			}
		case strings.HasPrefix(raw, "in "):
			d := strings.TrimSpace(raw[3:])
			if len(activeCols) > 0 && strings.Contains(d, "=") && !strings.HasSuffix(d, "/") {
				partKey, partVal, _ = strings.Cut(d, "=")
				continue
			}
			activeCols = nil
			partKey, partVal = "", ""
			if d == "." {
				activeDir = ""
			} else if strings.HasSuffix(d, "/") {
				activeDir = d
			} else {
				activeDir = d + "/"
			}
		case strings.HasPrefix(raw, "ok "):
			activeCols = nil
			partKey, partVal = "", ""
			body := raw[3:]
			note := ""
			if idx := strings.Index(body, " | "); idx >= 0 {
				note = strings.TrimSpace(body[idx+3:])
				body = body[:idx]
			}
			toks := strings.Fields(body)
			loc := ""
			if len(toks) > 0 {
				loc = toks[0]
			}
			resolved := loc
			if !strings.Contains(loc, "/") && activeDir != "" {
				resolved = activeDir + loc
			}
			rec := Record{Loc: loc, ResolvedLoc: resolved, Note: note, Line: lineNo}
			for i := 1; i < len(toks); i++ {
				switch {
				case toks[i] == ":" && i+1 < len(toks):
					rec.Kind = toks[i+1]
					i++
				case strings.HasPrefix(toks[i], "#"):
					if f, err := strconv.ParseFloat(toks[i][1:], 64); err == nil {
						rec.Score = &f
					}
				case toks[i] == "weak":
					rec.Weak = true
					rec.Flags = append(rec.Flags, "weak")
				}
			}
			doc.Records = append(doc.Records, rec)
			curIdx = len(doc.Records) - 1
		case strings.HasPrefix(raw, "ctx "):
			activeCols = nil
			partKey, partVal = "", ""
			if prefix, cnote, ok := strings.Cut(raw[4:], " : "); ok {
				doc.Ctx = append(doc.Ctx, CtxLine{Prefix: prefix, Note: cnote, Line: lineNo})
			} else {
				doc.Errors = append(doc.Errors, fmt.Sprintf("L%d: malformed ctx line", lineNo))
			}
		case strings.HasPrefix(raw, "no "):
			doc.Abstentions = append(doc.Abstentions, raw[3:])
		case strings.HasPrefix(raw, "weak "):
			doc.Warnings = append(doc.Warnings, raw[5:])
		case strings.HasPrefix(raw, "pitfall "):
			doc.Warnings = append(doc.Warnings, strings.TrimSpace(raw[8:]))
		case strings.HasPrefix(raw, "mode "):
			doc.Modes = append(doc.Modes, strings.TrimSpace(raw[5:]))
		case strings.HasPrefix(raw, "req ") || strings.HasPrefix(raw, "inv ") || strings.HasPrefix(raw, "flow "):
			kindTok, rest, _ := strings.Cut(raw, " ")
			rest = strings.TrimSpace(rest)
			name := rest
			if nPart, _, ok := strings.Cut(rest, " : "); ok {
				name = strings.TrimSpace(nPart)
			}
			witness := "MISSING"
			if idx := strings.LastIndex(rest, " by "); idx >= 0 {
				witness = "by " + strings.TrimSpace(rest[idx+4:])
			} else if strings.HasSuffix(strings.TrimSpace(rest), "sorry") {
				witness = "sorry"
			}
			doc.Audits = append(doc.Audits, AuditLine{
				Kind: kindTok, Name: name, Body: rest, Witness: witness, Sorry: strings.HasSuffix(witness, "sorry"), Line: lineNo,
			})
		}
	}
	return doc
}

func explainModeLabel(raw string) string {
	s := strings.TrimSpace(raw)
	if strings.HasPrefix(s, "schema | ") {
		return "Tool schema for " + strings.TrimSpace(s[9:])
	}
	if strings.HasPrefix(s, "tool_call | ") {
		return "Tool call for " + strings.TrimSpace(s[12:])
	}
	return s
}

func explainWitnessLabel(w string) string {
	w = strings.TrimSpace(w)
	switch {
	case w == "sorry" || w == "by sorry":
		return "unproved (sorry)"
	case w == "by ast":
		return "verified by AST"
	case w == "by schema":
		return "verified by schema"
	case w == "by manual":
		return "manual check"
	case strings.HasPrefix(w, "by test:"):
		return fmt.Sprintf(`verified by test "%s"`, w[8:])
	case strings.HasPrefix(w, "by proof:"):
		return fmt.Sprintf(`verified by proof "%s"`, w[9:])
	case w == "":
		return "missing witness"
	default:
		return w
	}
}

func ToText(wire string) string {
	if strings.TrimSpace(wire) == "" {
		return ""
	}
	doc := DecodeReader(strings.NewReader(wire))
	rawLines := strings.Split(strings.ReplaceAll(wire, "\r\n", "\n"), "\n")

	var colOrder []string
	var partCols []string
	sawCols := false
	for _, raw := range rawLines {
		if strings.HasPrefix(raw, "cols ") && !sawCols {
			sawCols = true
			for _, tok := range strings.Split(raw[5:], "\t") {
				tok = strings.TrimSpace(tok)
				if tok == "" {
					continue
				}
				name, _, _ := strings.Cut(tok, "=")
				colOrder = append(colOrder, name)
			}
		} else if sawCols && strings.HasPrefix(raw, "in ") {
			arg := strings.TrimSpace(raw[3:])
			if pk, _, ok := strings.Cut(arg, "="); ok && !strings.HasSuffix(arg, "/") {
				partCols = append(partCols, pk)
			}
		}
	}
	var ordered []string
	if len(colOrder) > 0 {
		ordered = append(ordered, colOrder[0])
		ordered = append(ordered, partCols...)
		ordered = append(ordered, colOrder[1:]...)
	}

	var sections []string
	if len(doc.Modes) > 0 {
		lbls := make([]string, len(doc.Modes))
		for i, m := range doc.Modes {
			lbls[i] = explainModeLabel(m)
		}
		sections = append(sections, "Mode: "+strings.Join(lbls, "; "))
	}
	if len(doc.Ctx) > 0 {
		var b strings.Builder
		b.WriteString("Context:\n")
		for i, c := range doc.Ctx {
			if i > 0 {
				b.WriteByte('\n')
			}
			fmt.Fprintf(&b, "  * %s: %s", c.Prefix, c.Note)
		}
		sections = append(sections, b.String())
	}
	if len(doc.Summaries) > 0 {
		var b strings.Builder
		b.WriteString("Summary:\n")
		for i, sum := range doc.Summaries {
			if i > 0 {
				b.WriteByte('\n')
			}
			fmt.Fprintf(&b, "  * %s", sum)
		}
		sections = append(sections, b.String())
	}

	var rowRecs, itemRecs []Record
	for _, rec := range doc.Records {
		if rec.Kind == "row" {
			rowRecs = append(rowRecs, rec)
		} else {
			itemRecs = append(itemRecs, rec)
		}
	}

	if len(rowRecs) > 0 {
		var b strings.Builder
		fmt.Fprintf(&b, "Rows (%d):\n", len(rowRecs))
		for i, rec := range rowRecs {
			if i > 0 {
				b.WriteByte('\n')
			}
			seen := map[string]bool{}
			var pairs [][2]string
			for _, col := range ordered {
				if v, ok := rec.Attrs[col]; ok && !seen[col] {
					pairs = append(pairs, [2]string{col, v})
					seen[col] = true
				}
			}
			for k, v := range rec.Attrs {
				if !seen[k] {
					pairs = append(pairs, [2]string{k, v})
				}
			}
			if len(pairs) == 0 {
				fmt.Fprintf(&b, "  %d. %s", i+1, rec.ResolvedLoc)
			} else {
				var rest []string
				for _, p := range pairs[1:] {
					rest = append(rest, p[0]+"="+p[1])
				}
				if len(rest) == 0 {
					fmt.Fprintf(&b, "  %d. %s", i+1, pairs[0][1])
				} else {
					fmt.Fprintf(&b, "  %d. %s: %s", i+1, pairs[0][1], strings.Join(rest, ", "))
				}
			}
		}
		sections = append(sections, b.String())
	}

	if len(itemRecs) > 0 {
		var b strings.Builder
		fmt.Fprintf(&b, "Items (%d):\n", len(itemRecs))
		for i, rec := range itemRecs {
			if i > 0 {
				b.WriteByte('\n')
			}
			rawLine := ""
			if rec.Line > 0 && rec.Line <= len(rawLines) {
				rawLine = rawLines[rec.Line-1]
			}
			if rec.Kind == "call" {
				fn := strings.TrimPrefix(rec.ResolvedLoc, "tool.")
				callID := ""
				var args []string
				for _, tok := range strings.Fields(rec.Note) {
					if ak, av, ok := strings.Cut(tok, "="); ok {
						if ak == "call_id" {
							callID = " (" + av + ")"
						} else {
							args = append(args, ak+"="+av)
						}
					}
				}
				argTxt := rec.Note
				if len(args) > 0 {
					argTxt = strings.Join(args, ", ")
				} else if argTxt == "" {
					argTxt = "no arguments"
				}
				fmt.Fprintf(&b, "  %d. Call tool %q%s: %s", i+1, fn, callID, argTxt)
				continue
			}

			bodyOnly := strings.TrimPrefix(rawLine, "ok ")
			if bLeft, _, ok := strings.Cut(bodyOnly, " | "); ok {
				bodyOnly = bLeft
			}
			if _, afterColon, ok := strings.Cut(bodyOnly, " : "); ok {
				toks := strings.Fields(afterColon)
				if len(toks) >= 2 && (toks[1] == "required" || toks[1] == "optional") {
					noteSfx := ""
					if rec.Note != "" {
						noteSfx = ": " + rec.Note
					}
					fmt.Fprintf(&b, "  %d. Parameter %q (%s, %s)%s", i+1, rec.ResolvedLoc, toks[0], toks[1], noteSfx)
					continue
				}
			}

			var quals []string
			displayLoc := rec.ResolvedLoc
			if tok, _, ok := strings.Cut(strings.TrimPrefix(rawLine, "ok "), " "); ok {
				if idx := strings.LastIndex(tok, ":"); idx > 0 {
					linePart := tok[idx+1:]
					displayLoc = strings.TrimSuffix(displayLoc, ":"+linePart)
					if strings.Contains(linePart, ",") || strings.Contains(linePart, "-") {
						quals = append(quals, "lines "+linePart)
					} else {
						quals = append(quals, "line "+linePart)
					}
				}
			}
			if rec.Kind != "" {
				quals = append(quals, rec.Kind)
			}
			if rec.Score != nil {
				quals = append(quals, "score "+strings.TrimRight(strings.TrimRight(fmt.Sprintf("%.4f", *rec.Score), "0"), "."))
			}
			if rec.Weak {
				quals = append(quals, "low relevance / partial")
			}
			qualTxt := ""
			if len(quals) > 0 {
				qualTxt = " (" + strings.Join(quals, ", ") + ")"
			}
			noteTxt := ""
			if rec.Note != "" {
				noteTxt = ": " + rec.Note
			}
			fmt.Fprintf(&b, "  %d. %s%s%s", i+1, displayLoc, qualTxt, noteTxt)
			for _, pl := range rec.Passage {
				if num, code, ok := strings.Cut(pl, "\t"); ok && num != "" {
					fmt.Fprintf(&b, "\n     %s: %s", num, code)
				} else {
					fmt.Fprintf(&b, "\n     %s", pl)
				}
			}
		}
		sections = append(sections, b.String())
	}

	if len(doc.Abstentions) > 0 {
		var b strings.Builder
		b.WriteString("Abstentions:\n")
		for i, a := range doc.Abstentions {
			if i > 0 {
				b.WriteByte('\n')
			}
			if q, rsn, ok := strings.Cut(a, " : "); ok {
				fmt.Fprintf(&b, "  * No results for %s (reason: %s)", q, strings.TrimSpace(rsn))
			} else {
				fmt.Fprintf(&b, "  * %s", a)
			}
		}
		sections = append(sections, b.String())
	}

	if len(doc.Warnings) > 0 {
		var b strings.Builder
		b.WriteString("Warnings & Constraints:\n")
		for i, w := range doc.Warnings {
			if i > 0 {
				b.WriteByte('\n')
			}
			fmt.Fprintf(&b, "  * %s", w)
		}
		sections = append(sections, b.String())
	}

	if len(doc.Audits) > 0 {
		verified := 0
		for _, a := range doc.Audits {
			if !a.Sorry {
				verified++
			}
		}
		var b strings.Builder
		fmt.Fprintf(&b, "Checks (%d verified, %d unproved):\n", verified, len(doc.Audits)-verified)
		for i, a := range doc.Audits {
			if i > 0 {
				b.WriteByte('\n')
			}
			kindLbl := a.Kind
			switch a.Kind {
			case "req":
				kindLbl = "Requirement"
			case "inv":
				kindLbl = "Invariant"
			case "flow":
				kindLbl = "Flow"
			}
			pred := ""
			if _, p, ok := strings.Cut(a.Body, " : "); ok {
				pred = strings.TrimSpace(p)
				if a.Witness != "" {
					pred = strings.TrimSpace(strings.TrimSuffix(pred, a.Witness))
					pred = strings.TrimSpace(strings.TrimSuffix(pred, "|"))
				}
			}
			predTxt := ""
			if pred != "" {
				predTxt = ": " + pred
			}
			fmt.Fprintf(&b, "  * %s %q%s [%s]", kindLbl, a.Name, predTxt, explainWitnessLabel(a.Witness))
		}
		sections = append(sections, b.String())
	}

	if len(doc.Errors) > 0 {
		var b strings.Builder
		b.WriteString("Parse Errors:\n")
		for i, e := range doc.Errors {
			if i > 0 {
				b.WriteByte('\n')
			}
			fmt.Fprintf(&b, "  * %s", e)
		}
		sections = append(sections, b.String())
	}

	return strings.Join(sections, "\n\n")
}

func FromCSV(r io.Reader) (string, error) {
	cr := csv.NewReader(r)
	rows, err := cr.ReadAll()
	if err != nil {
		return "", err
	}
	if len(rows) < 2 {
		return Encode(nil, "csv", "scope-empty", ""), nil
	}
	headers := make([]string, len(rows[0]))
	for i, h := range rows[0] {
		headers[i] = strings.TrimSpace(h)
	}
	data := rows[1:]
	n := len(data)
	defaults := make([]string, len(headers))
	hasDef := make([]bool, len(headers))
	for ci := 1; ci < len(headers); ci++ {
		counts := map[string]int{}
		nonEmpty := 0
		for _, row := range data {
			if ci < len(row) && strings.TrimSpace(row[ci]) != "" {
				nonEmpty++
				counts[strings.TrimSpace(row[ci])]++
			}
		}
		if nonEmpty == n && !strings.Contains(headers[ci], "=") {
			bestK, bestC := "", 0
			for k, c := range counts {
				if c > bestC {
					bestK, bestC = k, c
				}
			}
			if bestC*10 >= n*6 && len(bestK) >= 2 && bestC >= 2 {
				defaults[ci], hasDef[ci] = bestK, true
			}
		}
	}
	var b strings.Builder
	fmt.Fprintf(&b, "sum %d rows\n", n)
	colHdr := make([]string, len(headers))
	for i, h := range headers {
		if hasDef[i] {
			colHdr[i] = h + "=" + defaults[i]
		} else {
			colHdr[i] = h
		}
	}
	fmt.Fprintf(&b, "cols %s\n", strings.Join(colHdr, "\t"))
	for _, row := range data {
		cells := make([]string, len(headers))
		for ci := range headers {
			v := ""
			if ci < len(row) {
				v = strings.TrimSpace(row[ci])
			}
			if hasDef[ci] && v == defaults[ci] {
				v = ""
			}
			cells[ci] = v
		}
		fmt.Fprintf(&b, " %s\n", strings.Join(cells, "\t"))
	}
	return strings.TrimSuffix(b.String(), "\n"), nil
}

func NegotiateHTTP(w http.ResponseWriter, r *http.Request, records []Record, query, mode string) {
	acc := strings.ToLower(r.Header.Get("Accept"))
	q := strings.ToLower(r.URL.Query().Get("format"))
	w.Header().Set("Vary", "Accept")
	if q == "leane" || (q != "json" && (strings.Contains(acc, "text/vnd.leane") || strings.Contains(acc, "application/leane"))) {
		w.Header().Set("Content-Type", "text/vnd.leane; charset=utf-8")
		_, _ = io.WriteString(w, Encode(records, query, "zero-hits", mode))
		return
	}
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	_ = json.NewEncoder(w).Encode(map[string]any{"format": "json", "records": records})
}
