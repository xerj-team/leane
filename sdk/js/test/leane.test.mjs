import assert from "node:assert/strict";
import test from "node:test";
import {
  encode, encodeTable, decode, parseStream, fromJson, toJson, toText, fromJsonl,
  fromCsv, fromTsv, fromYamlSimple, fromXmlSimple, schemaToLeanePrompt,
  formatPromptContract, toolCallToLeane, openaiToolResult,
  anthropicToolResult, httpNegotiate, mcpTextResult, sliceTruncationBenchmark,
} from "../src/index.mjs";

test("encode/decode factors dirs and preserves verbatim unescaped lines", () => {
  const wire = encode([
    { loc: "src/api/auth.rs", lines: [14, 29], kind: "fn", score: 9.8, text: 'if sig == "sha256="\n  return true;' },
    { loc: "src/api/users.rs", lines: [42], kind: "fn", score: 4.1, text: "line1\nline2\nline3\nline4\nline5" },
  ], { ctx: { "src/api": "auth endpoints" }, mode: "bm25 | 0.8ms" });

  assert.match(wire, /^ctx src\/api\/ : auth endpoints/m);
  assert.match(wire, /^in src\/api\//m);
  assert.match(wire, /^ok auth\.rs:14,29 : fn #9\.8/m);
  assert.match(wire, /^ok users\.rs:42 : fn #4\.1 weak/m);
  // Weak hit quartering caps 5 lines -> ceil(5/4) = 2 lines
  const decoded = decode(wire);
  assert.equal(decoded.errors.length, 0);
  assert.equal(decoded.records.length, 2);
  assert.equal(decoded.records[0].resolvedLoc, "src/api/auth.rs");
  assert.deepEqual(decoded.records[0].lines, [14, 29]);
  assert.equal(decoded.records[0].passage[0], 'if sig == "sha256="');
  assert.equal(decoded.records[1].passage.length, 2);
});

test("streaming parser handles arbitrary byte splits cleanly", async () => {
  const wire = encode([
    { loc: "a/b.py", lines: [1], text: "def f():\n    return 1" },
    { loc: "a/c.py", lines: [9], text: "x = 2" },
  ]);
  async function* chunks() {
    for (let i = 0; i < wire.length; i += 7) yield wire.slice(i, i + 7);
  }
  const seen = [];
  for await (const frame of parseStream(chunks())) seen.push(frame);
  assert.ok(seen.some(f => f.kind === "ok" && f.resolvedLoc === "a/b.py"));
  assert.ok(seen.some(f => f.kind === "passage" && f.raw === "    return 1"));
  assert.ok(seen.some(f => f.kind === "ok" && f.resolvedLoc === "a/c.py"));

  const tblStream = [];
  const tbl = fromCsv("id,region,status\ns1,us,ok\ns2,us,ok\ns3,us,ok\ns4,eu,err\ns5,eu,ok\ns6,eu,ok");
  for await (const frame of parseStream([tbl.slice(0, 20), tbl.slice(20)])) tblStream.push(frame);
  assert.ok(tblStream.some(f => f.kind === "cols"));
  assert.equal(tblStream.filter(f => f.kind === "row").length, 6);
});

test("JSON, JSONL, CSV, YAML, and OpenAPI Schema converters work end-to-end", () => {
  const sampleJson = JSON.stringify({
    mode: "sql",
    took_ms: 2.4,
    rows: [
      { id: "inv_1", path: "db/invoices/inv_1", status: "past_due", usd: 420 },
      { id: "inv_2", path: "db/invoices/inv_2", status: "open", usd: 180 },
    ],
  });
  const leane = fromJson(sampleJson);
  const back = toJson(leane);
  assert.equal(back.records.length, 2);
  assert.equal(back.records[0].attrs.status, "past_due");

  const jsonl = '{"id":"a","msg":"hi"}\n{"id":"b","msg":"ok"}';
  assert.match(fromJsonl(jsonl), /^ok a[\s\S]*\n hi\nok b/m);

  const csv = 'id,region,status,p99_ms\nsvc_1,us-east-1,healthy,14\nsvc_2,us-east-1,healthy,17\nsvc_3,us-east-1,healthy,18\nsvc_4,eu-central-1,degraded,42\nsvc_5,eu-central-1,healthy,19\nsvc_6,eu-central-1,healthy,21';
  const csvWire = fromCsv(csv);
  assert.match(csvWire, /^sum 6 rows/m);
  assert.match(csvWire, /^cols id\tstatus=healthy\tp99_ms/m);
  assert.match(csvWire, /^in region=us-east-1/m);
  const csvBack = decode(csvWire);
  assert.equal(csvBack.errors.length, 0);
  assert.equal(csvBack.summaries.length, 1);
  assert.equal(csvBack.records.length, 6);
  assert.equal(csvBack.records[0].attrs.region, "us-east-1");
  assert.equal(csvBack.records[0].attrs.status, "healthy");
  assert.equal(csvBack.records[3].attrs.status, "degraded");
  assert.equal(decode(fromTsv(csv.replace(/,/g, "\t"))).records.length, 6);

  const yaml = "- path: app/a.py\n  kind: fn\n- path: app/b.py\n  kind: class";
  assert.match(fromYamlSimple(yaml), /in app\/\nok a\.py : fn\nok b\.py : class/);

  const prompt = schemaToLeanePrompt({
    description: "Search repository symbols",
    required: ["query"],
    properties: {
      query: { type: "string", description: "Symbol or question" },
      limit: { type: "integer", default: 10 },
    },
  }, "search_code");
  assert.match(prompt, /ok search_code\.query : string required/);
  assert.match(prompt, /ok search_code\.limit : integer optional \| default=10/);

  const contract = formatPromptContract({
    role: "exact patcher",
    task: "Fix hmac timing check",
    pitfalls: ["use constant_time_eq"],
    files: [{ path: "auth.rs", text: "fn ok() {}" }],
  });
  assert.match(contract, /^mode batch \| exact patcher/m);
  assert.match(contract, /req task : Fix hmac timing check/);
});

test("HTTP negotiation, MCP adapter, and truncation resilience", () => {
  assert.equal(httpNegotiate("text/vnd.leane, application/json", null), "leane");
  assert.equal(httpNegotiate("application/json", "leane"), "leane");
  assert.equal(httpNegotiate("application/json", null), "json");

  const mcp = mcpTextResult([{ loc: "f.py", lines: [3], text: "x = 1" }]);
  assert.equal(mcp._meta.format, "leane/1.0");

  const xmlWire = fromXmlSimple('<search><hit path="src/a.rs" lines="10" score="0.9"><body>fn ok() {}</body></hit></search>');
  assert.match(xmlWire, /^ok src\/a\.rs:10 #0\.9\n fn ok\(\) \{\}/m);

  const tcWire = toolCallToLeane({ id: "call_1", function: { name: "code_search", arguments: '{"query":"jwt","limit":4}' } });
  assert.match(tcWire, /ok tool\.code_search : call \| call_id=call_1 query=jwt limit=4/);
  assert.equal(openaiToolResult("call_1", [{ loc: "x.rs", text: "ok" }]).role, "tool");
  assert.equal(anthropicToolResult("tu_1", [{ loc: "x.rs", text: "ok" }]).type, "tool_result");

  const longJson = JSON.stringify({
    hits: Array.from({ length: 12 }, (_, i) => ({ path: `pkg/mod_${i}.py`, lines: [i + 1], snippet: `def fn_${i}():\n    return ${i}` })),
  }, null, 2);
  const longLeane = fromJson(longJson);
  const jBench = sliceTruncationBenchmark(longJson, "json");
  const lBench = sliceTruncationBenchmark(longLeane, "leane");
  assert.equal(jBench[0].valid, false);
  assert.equal(lBench[0].valid, true);
  assert.ok(lBench[0].recoveredRecords > 0);
});

test("toText deterministically explains code, tables, schemas, tool calls, and audits", () => {
  const wire = [
    "mode batch | 2 hits",
    "ctx src/auth/ : JWT verification",
    "in src/auth/",
    "ok jwt.rs:42-43 : fn #0.94",
    " 42\tpub fn verify_jwt() {}",
    " 43\tlet ok = true;",
    'no "verify_ecdsa" : zero-hits',
    "pitfall Never re-enable HS256",
    "req jwt_valid : check jti blocklist | by test:jwt_revocation",
    "flow refresh : rotate_token | sorry",
  ].join("\n");
  const txt = toText(wire);
  assert.match(txt, /Mode: batch \| 2 hits/);
  assert.match(txt, /src\/auth\/: JWT verification/);
  assert.match(txt, /1\. src\/auth\/jwt\.rs \(lines 42-43, fn, score 0\.94\)/);
  assert.match(txt, /42: pub fn verify_jwt\(\) \{\}/);
  assert.match(txt, /No results for "verify_ecdsa" \(reason: zero-hits\)/);
  assert.match(txt, /Never re-enable HS256/);
  assert.match(txt, /Checks \(1 verified, 1 unproved\):/);
  assert.match(txt, /Requirement "jwt_valid": check jti blocklist \[verified by test "jwt_revocation"\]/);
  assert.match(txt, /Flow "refresh": rotate_token \[unproved \(sorry\)\]/);

  const tblTxt = toText(fromCsv("id,region,status,p99_ms\nsvc_1,us-east,healthy,14\nsvc_2,us-east,healthy,17\nsvc_3,us-east,healthy,19\nsvc_4,eu-west,degraded,42\nsvc_5,eu-west,healthy,20\nsvc_6,eu-west,healthy,21"));
  assert.match(tblTxt, /Rows \(6\):/);
  assert.match(tblTxt, /1\. svc_1: region=us-east, status=healthy, p99_ms=14/);
  assert.match(tblTxt, /4\. svc_4: region=eu-west, status=degraded, p99_ms=42/);

  const callTxt = toText(toolCallToLeane({ id: "call_1", function: { name: "code_search", arguments: '{"query":"jwt","limit":4}' } }));
  assert.match(callTxt, /Call tool "code_search" \(call_1\): query=jwt, limit=4/);

  const schTxt = toText(schemaToLeanePrompt({ required: ["query"], properties: { query: { type: "string", description: "Search term" } } }, "code_search"));
  assert.match(schTxt, /Mode: Tool schema for code_search/);
  assert.match(schTxt, /Parameter "code_search\.query" \(string, required\): Search term/);
});

test("fromJson preserves arbitrary user objects and generic named arrays cleanly", () => {
  const usersWire = fromJson(JSON.stringify({
    users: [
      { id: "u_1", name: "Alice", role: "admin", plan: "pro" },
      { id: "u_2", name: "Bob", role: "member", plan: "pro" },
      { id: "u_3", name: "Carol", role: "member", plan: "pro" },
    ],
  }));
  assert.match(usersWire, /^sum 3 rows/m);
  assert.match(usersWire, /^cols id\tname\trole=member/m);
  assert.match(usersWire, /^in plan=pro/m);

  const cfgWire = fromJson(JSON.stringify({
    service: "billing",
    limits: { rpm: 1200, burst: 50 },
    tags: ["payments", "pci"],
  }));
  const decoded = decode(cfgWire);
  assert.equal(decoded.errors.length, 0);
  assert.ok(decoded.records.some(r => r.resolvedLoc === "service" && r.note === "billing"));
  assert.ok(decoded.records.some(r => r.resolvedLoc === "limits" && r.attrs.rpm === "1200"));
  assert.ok(decoded.records.some(r => r.resolvedLoc === "tags" && r.note === "payments, pci"));
});
