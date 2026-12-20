use dscompare_core::{progress_tail, validate_settings};
use serde_json::{json, Value};
use std::fs;

#[test]
fn match_python_engine_limits_before_starting_a_worker() {
    assert!(validate_settings(&json!({"density":25000, "maxSolids":50000})).is_ok());
    for (field, invalid) in [("density", 25001.), ("maxSolids", 50001.), ("maxSolids", 1.5)] {
        assert!(validate_settings(&json!({(field):invalid})).is_err(), "{field}={invalid}");
    }
}

#[test]
fn progress_history_keeps_the_last_valid_records_across_block_boundaries() {
    let path = std::env::temp_dir().join(format!("dscompare-history-{}.jsonl", std::process::id()));
    let mut full = String::new();
    for i in 0..250 {
        full.push_str(&json!({"tekst":"ż".repeat(12 + i % 29), "index":i}).to_string());
        full.push_str("\r\nmalformed\n");
    }
    full.push_str(&json!({"tekst":"ą".repeat(12000), "index":250}).to_string());
    full.push_str("\n{\"incomplete\":");
    fs::write(&path, &full).unwrap();
    for count in [0, 1, 2, 20, 100, 500] {
        let valid = |input: &str| input.lines().rev()
            .filter_map(|s| serde_json::from_str::<Value>(s).ok()).take(count).collect::<Vec<_>>();
        assert_eq!(valid(&progress_tail::read(&path, count).unwrap()), valid(&full));
    }
    fs::remove_file(path).unwrap();
}
