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
	Note        string
	Text        string
	Passage     []string
}

type Document struct {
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
	curIdx := -1
	lineNo := 0
	for sc.Scan() {
		lineNo++
		raw := sc.Text()
		if raw == "" {
			continue
		}
		if strings.HasPrefix(raw, " ") {
			if curIdx < 0 {
				doc.Errors = append(doc.Errors, fmt.Sprintf("L%d: orphan passage line", lineNo))
				continue
			}
			doc.Records[curIdx].Passage = append(doc.Records[curIdx].Passage, raw[1:])
			continue
		}
		curIdx = -1
		switch {
		case strings.HasPrefix(raw, "in "):
			d := strings.TrimSpace(raw[3:])
			if d == "." {
				activeDir = ""
			} else if strings.HasSuffix(d, "/") {
				activeDir = d
			} else {
				activeDir = d + "/"
			}
		case strings.HasPrefix(raw, "ok "):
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
	headers := rows[0]
	var recs []Record
	for _, row := range rows[1:] {
		var meta []string
		for i := 1; i < len(row) && i < len(headers); i++ {
			if row[i] != "" {
				meta = append(meta, fmt.Sprintf("%s=%s", strings.TrimSpace(headers[i]), row[i]))
			}
		}
		recs = append(recs, Record{Loc: row[0], Kind: "row", Note: strings.Join(meta, " ")})
	}
	return Encode(recs, "", "", fmt.Sprintf("csv | %d rows", len(recs))), nil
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
