use dscompare_core::{progress_tail, snapshot, unique_folder, validate_settings, Job};
use serde_json::{json, Value};
use std::fs;
use std::process::{Command, Stdio};

#[test]
fn match_python_engine_limits_before_starting_a_worker() {
    assert!(validate_settings(&json!({"tolerance":1, "density":25000, "maxSolids":50000})).is_ok());
    for (field, invalid) in [
        ("tolerance", 1.00001),
        ("density", 25001.),
        ("maxSolids", 50001.),
        ("maxSolids", 1.5),
    ] {
        assert!(
            validate_settings(&json!({(field):invalid})).is_err(),
            "{field}={invalid}"
        );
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
        let valid = |input: &str| {
            input
                .lines()
                .rev()
                .filter_map(|s| serde_json::from_str::<Value>(s).ok())
                .take(count)
                .collect::<Vec<_>>()
        };
        assert_eq!(
            valid(&progress_tail::read(&path, count).unwrap()),
            valid(&full)
        );
    }
    fs::remove_file(path).unwrap();
}

#[test]
fn completed_job_uses_last_100_valid_events_and_committed_report() {
    let folder = unique_folder(&std::env::temp_dir()).unwrap();
    let history = (0..180)
        .map(|i| {
            format!(
                "{}\r\n!\n",
                json!({"tekst":format!("Bryła {i}"), "note":"ą".repeat(i)})
            )
        })
        .collect::<String>()
        + "{\"tekst\":";
    fs::write(folder.join("_POSTEP_V37.jsonl"), history).unwrap();
    fs::write(folder.join("PODSUMOWANIE.json"), r#"{"count":91}"#).unwrap();
    let mut child = Command::new(std::env::current_exe().unwrap())
        .arg("--list")
        .stdout(Stdio::null())
        .spawn()
        .unwrap();
    assert!(child.wait().unwrap().success());
    let mut job = Job {
        id: "worker".into(),
        folder,
        child,
        cancelled: false,
        answered: None,
    };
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

#[test]
fn invalid_requests_create_no_output_directories() {
    use dscompare_core::{start, Request, Runtime};
    let root = unique_folder(&std::env::temp_dir()).unwrap();
    let out = root.join("reports");
    let file = root.join("model.step");
    fs::write(&file, "fixture").unwrap();
    let model = file.to_string_lossy().to_string();
    let runtime = Runtime::default();
    for (mode, files, settings) in [
        ("mass", vec![], json!({})),
        ("compare", vec![model.clone()], json!({})),
        (
            "compare",
            vec![model.clone(); 2],
            json!({"palette":{"SAME":"#Z00000"}}),
        ),
        ("compare", vec![model.clone(); 2], json!({"schema":"old"})),
        ("mass", vec![model.clone()], json!({"density":-1})),
        ("mass", vec![model.clone(); 501], json!({})),
        ("mass", vec!["nonexistent.step".to_string()], json!({})),
    ] {
        let r = Request {
            mode: mode.into(),
            files,
            settings,
        };
        assert!(start(&runtime, r, vec!["missing-dscompare-engine".into()], &out).is_err());
        assert!(!out.exists());
    }
    fs::remove_dir_all(root).unwrap();
}

#[test]
fn mass_file_limits_match_the_worker_and_preview_numbering() {
    use dscompare_core::{artifact, worker_args, Request, Runtime};
    let root = unique_folder(&std::env::temp_dir()).unwrap();
    let file = root.join("Łącznik.STP");
    fs::write(&file, "file").unwrap();
    let runtime = Runtime::default();
    runtime.roots.lock().unwrap().push(root.clone());
    for (number, expected) in [(0, false), (1, true), (500, true), (501, false)] {
        let name = format!("MASA_3D_{number}.html");
        fs::write(root.join(&name), "preview").unwrap();
        assert_eq!(artifact(&runtime, &root, &name).is_ok(), expected);
    }
    let mut r = Request {
        mode: "mass".into(),
        files: vec![file.to_string_lossy().into_owned(); 500],
        settings: json!({"massPreview":false}),
    };
    let args = worker_args(&r, &root).unwrap();
    assert!(args.contains(&"--no-preview".into()));
    assert_eq!(&args[0..3], &["--worker", "mass", "--output"]);
    let list = root.join("inputs.json");
    let original = fs::read(&list).unwrap();
    assert_eq!(
        serde_json::from_slice::<Vec<String>>(&original).unwrap(),
        r.files
    );
    r.files.push(r.files[0].clone());
    assert!(worker_args(&r, &root).is_err());
    assert_eq!(fs::read(&list).unwrap(), original);
    fs::remove_dir_all(root).unwrap();
}
