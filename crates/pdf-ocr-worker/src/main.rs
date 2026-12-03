use pdf_api::{
    document_pdfocr_bytes, get_text, image_to_pdf, page_textpage_ocr, Document, TextOutput,
};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::fs;
use std::io::{self, BufRead, Write};
use std::path::{Path, PathBuf};

const REVISION: &str = "pdfspine-ocr-worker-v1";
const MAX_INPUT_BYTES: u64 = 100 * 1024 * 1024;
const MAX_PAGES: usize = 200;
const MIN_DPI: u32 = 72;
const MAX_DPI: u32 = 300;
const MAX_TEXT_CHARS: usize = 200_000;

#[derive(Debug, Deserialize)]
struct Request {
    id: Value,
    op: String,
    #[serde(default)]
    params: Value,
}

#[derive(Debug, Serialize)]
struct Response {
    id: Value,
    ok: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    result: Option<Value>,
    #[serde(skip_serializing_if = "Option::is_none")]
    error: Option<String>,
}

fn response(id: Value, result: Result<Value, String>) -> Response {
    match result {
        Ok(value) => Response {
            id,
            ok: true,
            result: Some(value),
            error: None,
        },
        Err(error) => Response {
            id,
            ok: false,
            result: None,
            error: Some(error),
        },
    }
}

fn main() {
    let stdin = io::stdin();
    let mut stdout = io::BufWriter::new(io::stdout().lock());
    for line in stdin.lock().lines() {
        let line = match line {
            Ok(line) if line.len() <= 1_048_576 => line,
            Ok(_) => {
                let _ = writeln!(io::stderr(), "request exceeds JSON line limit");
                continue;
            }
            Err(error) => {
                let _ = writeln!(io::stderr(), "stdin error: {error}");
                break;
            }
        };
        let parsed = serde_json::from_str::<Request>(&line);
        let out = match parsed {
            Ok(request) => {
                let id = request.id.clone();
                response(id, dispatch(&request))
            }
            Err(error) => Response {
                id: Value::Null,
                ok: false,
                result: None,
                error: Some(format!("malformed request: {error}")),
            },
        };
        if serde_json::to_writer(&mut stdout, &out).is_err() || writeln!(stdout).is_err() {
            break;
        }
        let _ = stdout.flush();
    }
}

fn dispatch(request: &Request) -> Result<Value, String> {
    match request.op.as_str() {
        "status" => Ok(json!({"revision": REVISION, "ocrReady": true, "engine": "paddle"})),
        "cancel" => {
            Ok(json!({"cancelled": false, "reason": "no interruptible operation is active"}))
        }
        "ocr_image" => ocr_image(&request.params),
        "ocr_pdf" => ocr_pdf(&request.params),
        "make_searchable_pdf" => make_searchable_pdf(&request.params),
        other => Err(format!("unsupported operation: {other}")),
    }
}

fn path_param(params: &Value, key: &str) -> Result<PathBuf, String> {
    let value = params
        .get(key)
        .and_then(Value::as_str)
        .ok_or_else(|| format!("missing string parameter: {key}"))?;
    if value.is_empty() {
        return Err(format!("empty path parameter: {key}"));
    }
    Ok(PathBuf::from(value))
}

fn checked_input(path: &Path) -> Result<Vec<u8>, String> {
    let metadata = fs::metadata(path).map_err(|e| format!("cannot access input: {e}"))?;
    if !metadata.is_file() {
        return Err("input is not a file".into());
    }
    if metadata.len() > MAX_INPUT_BYTES {
        return Err(format!("input exceeds {} bytes", MAX_INPUT_BYTES));
    }
    fs::read(path).map_err(|e| format!("cannot read input: {e}"))
}

fn options(params: &Value) -> Result<(String, u32), String> {
    let language = params
        .get("language")
        .and_then(Value::as_str)
        .unwrap_or("chi_sim+eng")
        .to_owned();
    if language.len() > 64 {
        return Err("language is too long".into());
    }
    let dpi = params.get("dpi").and_then(Value::as_u64).unwrap_or(150) as u32;
    if !(MIN_DPI..=MAX_DPI).contains(&dpi) {
        return Err(format!("dpi must be between {MIN_DPI} and {MAX_DPI}"));
    }
    Ok((language, dpi))
}

fn text_for_page(page: &pdf_api::Page, language: &str, dpi: u32) -> Result<String, String> {
    let text_page =
        page_textpage_ocr(page, language, dpi, true, None, "paddle").map_err(|e| e.to_string())?;
    match get_text(page, "text", None, Some(&text_page)) {
        TextOutput::Text(text) => Ok(text),
        _ => Err("OCR returned an unsupported text representation".into()),
    }
}

fn ocr_image(params: &Value) -> Result<Value, String> {
    let path = path_param(params, "path")?;
    let bytes = checked_input(&path)?;
    let pdf = image_to_pdf(&bytes).map_err(|e| e.to_string())?;
    let doc = Document::open_bytes(pdf).map_err(|e| e.to_string())?;
    let page = doc.load_page(0).map_err(|e| e.to_string())?;
    let (language, dpi) = options(params)?;
    let text = text_for_page(&page, &language, dpi)?;
    if text.chars().count() > MAX_TEXT_CHARS {
        return Err("OCR text exceeds output limit".into());
    }
    Ok(json!({"text": text, "pages": 1}))
}

fn ocr_pdf(params: &Value) -> Result<Value, String> {
    let path = path_param(params, "path")?;
    let _ = checked_input(&path)?;
    let doc = Document::open(path).map_err(|e| e.to_string())?;
    let count = doc.page_count();
    if count > MAX_PAGES {
        return Err(format!("PDF exceeds {MAX_PAGES} pages"));
    }
    let (language, dpi) = options(params)?;
    let mut text = String::new();
    for page in doc.pages() {
        text.push_str(&text_for_page(&page, &language, dpi)?);
        text.push('\n');
        if text.chars().count() > MAX_TEXT_CHARS {
            return Err("OCR text exceeds output limit".into());
        }
    }
    Ok(json!({"text": text, "pages": count}))
}

fn make_searchable_pdf(params: &Value) -> Result<Value, String> {
    let path = path_param(params, "path")?;
    let output = path_param(params, "output_path")?;
    if path == output {
        return Err("output_path must differ from input path".into());
    }
    let _ = checked_input(&path)?;
    let (language, dpi) = options(params)?;
    let doc = Document::open(path).map_err(|e| e.to_string())?;
    if doc.page_count() > MAX_PAGES {
        return Err(format!("PDF exceeds {MAX_PAGES} pages"));
    }
    let bytes = document_pdfocr_bytes(doc.store(), &language, dpi, None, "paddle")
        .map_err(|e| e.to_string())?;
    if bytes.len() as u64 > MAX_INPUT_BYTES * 2 {
        return Err("output PDF exceeds size limit".into());
    }
    fs::write(&output, &bytes).map_err(|e| format!("cannot write output: {e}"))?;
    Ok(json!({"path": output, "bytes": bytes.len()}))
}
