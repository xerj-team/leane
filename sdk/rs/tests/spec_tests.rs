use leane::{decode, encode, from_csv, prefers_leane, prompt_contract, Record};

#[test]
fn round_trip_and_weak_quartering() {
    let recs = vec![
        Record {
            loc: "services/billing/webhook.rs",
            lines: &[14, 29],
            kind: Some("fn"),
            score: Some(9.8),
            text: Some("pub fn verify() {\n  sig.starts_with(\"sha256=\")\n}"),
            ..Record::new("")
        },
        Record {
            loc: "services/billing/legacy.rs",
            lines: &[4],
            kind: Some("fn"),
            score: Some(2.0),
            text: Some("l1\nl2\nl3\nl4\nl5"),
            ..Record::new("")
        },
    ];
    let wire = encode(&recs, "webhook", "zero-hits", Some("bm25 | 0.9ms"));
    assert!(wire.contains("in services/billing/\n"));
    assert!(wire.contains("ok webhook.rs:14,29 : fn #9.80\n"));

    let doc = decode(&wire);
    assert!(doc.errors.is_empty());
    assert_eq!(doc.records.len(), 2);
    assert_eq!(doc.records[0].resolved_loc, "services/billing/webhook.rs");
    assert_eq!(doc.records[1].passage.len(), 2);
}

#[test]
fn csv_http_and_prompt_contract() {
    let csv = "id,org,status\ninv_1,acme,past_due\n";
    let wire = from_csv(csv);
    assert!(wire.contains("ok inv_1 : row | org=acme status=past_due"));
    assert!(prefers_leane(Some("text/vnd.leane, application/json"), None));
    assert!(!prefers_leane(Some("application/json"), None));

    let prompt = prompt_contract(
        "surgical fixer",
        &["do not drop const-time check"],
        "Fix verify()",
        &[("src/lib.rs", "pub fn f() {}")],
    );
    assert!(prompt.contains("req task : Fix verify()"));
}
