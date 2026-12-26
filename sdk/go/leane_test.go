package leane

import (
	"strings"
	"testing"
)

func TestEncodeAndDecode(t *testing.T) {
	sc := 9.5
	wire := Encode([]Record{
		{Loc: "svc/auth/jwt.go", Lines: []int{12, 34}, Kind: "fn", Score: &sc, Text: "func Verify() bool {\n\treturn true\n}"},
		{Loc: "svc/auth/rate.go", Lines: []int{8}, Kind: "fn", Text: "const maxReq = 100"},
	}, "verify", "zero-hits", "api | 1.1ms")

	if !strings.Contains(wire, "in svc/auth/\n") {
		t.Fatalf("expected dir factoring, got:\n%s", wire)
	}
	doc := DecodeReader(strings.NewReader(wire))
	if len(doc.Errors) != 0 || len(doc.Records) != 2 {
		t.Fatalf("unexpected decode result: %+v", doc)
	}
	if doc.Records[0].ResolvedLoc != "svc/auth/jwt.go" {
		t.Fatalf("unexpected resolved loc: %s", doc.Records[0].ResolvedLoc)
	}
}

func TestToText(t *testing.T) {
	wire := strings.Join([]string{
		"mode batch | 1 hit",
		"ctx svc/auth/ : JWT verification",
		"in svc/auth/",
		"ok jwt.go:12,34 : fn #9.50",
		" 12\tfunc Verify() bool { return true }",
		"req jwt_valid : enforce exp | by test:jwt_exp",
	}, "\n")
	txt := ToText(wire)
	for _, want := range []string{
		"Mode: batch | 1 hit",
		"svc/auth/: JWT verification",
		"1. svc/auth/jwt.go",
		"12: func Verify() bool { return true }",
		`Requirement "jwt_valid": enforce exp [verified by test "jwt_exp"]`,
	} {
		if !strings.Contains(txt, want) {
			t.Fatalf("expected %q in ToText output:\n%s", want, txt)
		}
	}
}
