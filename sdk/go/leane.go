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
}

type Document struct {
	Summaries   []string
	Records     []Record
	Abstentions []string
	Warnings    []string
	Modes       []string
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
			rec := Record{Loc: loc, ResolvedLoc: resolved, Note: note}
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
		case strings.HasPrefix(raw, "no "):
			doc.Abstentions = append(doc.Abstentions, raw[3:])
		case strings.HasPrefix(raw, "weak "):
			doc.Warnings = append(doc.Warnings, raw[5:])
		case strings.HasPrefix(raw, "mode "):
			doc.Modes = append(doc.Modes, strings.TrimSpace(raw[5:]))
		}
	}
	return doc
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
