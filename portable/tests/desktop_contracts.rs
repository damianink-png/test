use dscompare_core::{progress_tail, snapshot, unique_folder, validate_settings, Job};
use serde_json::{json, Value};
use std::fs;
use std::process::{Command, Stdio};

#[test]
fn match_python_engine_limits_before_starting_a_worker() {
    assert!(validate_settings(&json!({"tolerance":1, "density":25000, "maxSolids":50000})).is_ok());
    for (field, invalid) in [("tolerance", 1.00001), ("density", 25001.), ("maxSolids", 50001.), ("maxSolids", 1.5)] {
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

#[test]
fn completed_job_uses_last_100_valid_events_and_committed_report() {
    let folder = unique_folder(&std::env::temp_dir()).unwrap();
    let history = (0..180)
        .map(|i| format!("{}\r\n!\n", json!({"tekst":format!("Bryła {i}"), "note":"ą".repeat(i)})))
        .collect::<String>() + "{\"tekst\":";
    fs::write(folder.join("_POSTEP_V37.jsonl"), history).unwrap();
    fs::write(folder.join("PODSUMOWANIE.json"), r#"{"count":91}"#).unwrap();
    let mut child = Command::new(std::env::current_exe().unwrap())
        .arg("--list")
        .stdout(Stdio::null())
        .spawn().unwrap();
    assert!(child.wait().unwrap().success());
    let mut job = Job { id:"worker".into(), folder, child, cancelled:false, answered:None };
    let incomplete = snapshot(&mut job).unwrap();
    assert!(incomplete.error.is_some() && incomplete.summary.is_none());
    fs::write(job.folder.join("_WYNIK_V37.json"), r#"{"ok":true}"#).unwrap();
    let finished = snapshot(&mut job).unwrap();
    assert!(!finished.running && finished.error.is_none());
    assert_eq!(finished.summary.unwrap()["count"], 91);
    assert_eq!(finished.progress.unwrap()["tekst"], "Bryła 179");
    let expected = (80..180).map(|i| format!("Bryła {i}")).collect::<Vec<_>>();
    assert_eq!(finished.events, expected);
    fs::remove_dir_all(&job.folder).unwrap();
}
