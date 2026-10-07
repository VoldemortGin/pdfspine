use std::process::{Command, Stdio};

#[test]
fn status_protocol_returns_json() {
    let binary = &std::env::var("CARGO_BIN_EXE_pdf-ocr-worker").expect("worker binary");
    let mut child = Command::new(binary)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .expect("worker should start");
    use std::io::Write;
    child
        .stdin
        .take()
        .unwrap()
        .write_all(
            br#"{"id":1,"op":"status"}
"#,
        )
        .unwrap();
    let output = child.wait_with_output().unwrap();
    let first = String::from_utf8_lossy(&output.stdout)
        .lines()
        .next()
        .unwrap_or_default()
        .to_owned();
    let value: serde_json::Value = serde_json::from_str(&first).expect("valid worker response");
    assert_eq!(value["id"], 1);
    assert_eq!(value["ok"], true);
}

#[test]
fn malformed_request_returns_bounded_error() {
    let binary = std::env::var("CARGO_BIN_EXE_pdf-ocr-worker").expect("worker binary");
    let mut child = Command::new(binary)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .expect("worker should start");
    use std::io::Write;
    child
        .stdin
        .take()
        .unwrap()
        .write_all(b"not-json\n")
        .unwrap();
    let output = child.wait_with_output().unwrap();
    let first = String::from_utf8_lossy(&output.stdout).to_string();
    let value: serde_json::Value = serde_json::from_str(first.lines().next().unwrap()).unwrap();
    assert_eq!(value["ok"], false);
    assert!(value["error"].as_str().unwrap().len() < 512);
}
