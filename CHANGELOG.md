# Changelog

All notable changes to **pdfspine** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

pdfspine is an Apache-2.0-licensed, pure-Rust reimplementation of PyMuPDF
(`fitz`) with PyO3 Python bindings. It is **alpha / pre-1.0**: the core is
feature-complete, but the public API and on-disk formats may still change.

## [Unreleased]

## [0.12.2] — 2026-11-03

### Added

- `Page.to_markdown` / `Document.to_markdown` / `Document.save_markdown`
  take `reading_order="auto" | "engine" | "coords" | "layout"` and
  `layout_options` (pdfspine extension). `"engine"` is the 0.12.1 XY-cut
  order (`sort=False`), `"coords"` the 0.12.0 `(y0, x0)` re-sort
  (`sort=True`), `"layout"` reads by `Page.find_layout` regions (ONNX
  PP-DocLayout; `layout_options` are `OnnxOptions` fields, `ocr_if_no_text`
  defaulting to `False`) with four rules: (1) each line goes to the
  smallest region holding its center, and a line whose smallest region is
  `abandon` (headers, footers, page numbers) is dropped; (2) regions are
  ordered by recursive XY-cut over their boxes, not by the model's
  `read_order`; (3) lines keep engine order inside a region; a title region
  never joins its neighbours (adjacent titles stay apart) while a wrapped
  title inside one region is one heading; (4) lines in
  no region form one pseudo-block per engine-block run, placed after the
  region of the previous claimed line in engine order (page top if none).
  `title`-region lines are headings: the font-size level if any, else 1
  (`doc_title`) or the bold-heading level (`paragraph_title`). `"auto"`
  (the default) uses `"layout"` and falls back to `"engine"` only on
  `PdfUnsupportedError` from `find_layout` (runtime or model missing);
  `Document.to_markdown` probes once per call. Explicit `"layout"` never
  falls back.

- `Page.get_text("dict" / "rawdict" / "blocks", reading_order=..., layout_options=...)`
  and `Page.content_blocks(reading_order=..., layout_options=...)` (pdfspine
  extension) expose the same orders at block level; any other `option`
  raises `ValueError`. `None` keeps the `sort` behaviour; when given,
  `"coords"` / `"engine"` mean `sort=True` / `sort=False` and `sort` is
  ignored. In `"layout"` / `"auto"` the blocks follow the layout regions
  with `abandon` lines removed, and each text block carries `layout_region`
  (`int`), `layout_label` (the normalized region label, `"orphan"` for
  lines in no region) and, for title regions, `layout_title` (`doc_title` /
  `paragraph_title`); `blocks` keeps its tuple shape and `TextBlock` gains
  matching optional fields. An `"auto"` fallback is remembered on the
  `Document`, so later `get_text` / `content_blocks` calls skip the probe.

## [0.12.1] — 2026-11-03

### Added

- Fuzzing covers the content, filter and CMap layers: new `fuzz_content`
  (content bytes in a minimal PDF shell → tokenize → interpret → TextPage →
  tables), `fuzz_filters` (every decoder, predictors, chains) and `fuzz_cmap`
  targets, and a daily `fuzz` workflow (`.github/workflows/fuzz.yml`) over all
  six targets with a corpus persisted through `actions/cache` (seeds from
  `fixtures/born`) and `-max_len` large enough for deep nesting; the CI smoke
  passes `-max_len=65536`. The reproducers for the bounds listed under
  Fixed are ordinary `cargo test` regression tests that rebuild their inputs
  in code.

- `Page.get_text_layer_profile()` (pdfspine extension): a tolerant,
  deterministic text-layer check for OCR routing. It returns `text_chars`
  (non-whitespace characters, invisible `Tr 3` text included),
  `image_coverage` (union of image bboxes clipped to the page / page area,
  0..1), `drawing_count`, `garbled_ratio`, `kind` (`"text"` / `"scan"` /
  `"mixed"` / `"garbled"` / `"vector"` / `"blank"`) and `needs_ocr`;
  `"vector"` flags pages whose text
  was outlined to paths (under 20 chars and at least 50 drawings). Unlike the
  strict `is_image_only`, a scanned page carrying a `re W n` clip, a page number or a watermark is still
  reported as needing OCR. `garbled_ratio` is the share of non-whitespace
  characters that cannot be decoded (U+FFFD — what `.notdef` / unmapped
  glyphs extract as — private-use incl. supplementary planes, lone
  surrogates and non-whitespace C0/C1 controls); a page with at
  least 20 characters and a ratio at or above `GARBLED_RATIO_THRESHOLD` (0.3)
  is `"garbled"` and needs OCR — typically a CID font without `/ToUnicode`.
  Thresholds are the module constants
  `TEXT_LAYER_MIN_CHARS` (20), `SCAN_IMAGE_COVERAGE` (0.5),
  `MIXED_MAX_CHARS` (100), `GARBLED_RATIO_THRESHOLD` (0.3) and
  `VECTOR_TEXT_MIN_DRAWINGS` (50) in `pdfspine.document`.

- `Document.get_text_layer_report()` (pdfspine extension): the document-level
  summary of `get_text_layer_profile()` — `pages_total`, `kinds`
  (`{kind: count}`) and the 0-based page indices (as `Page.number`) that
  `needs_ocr`, are `garbled` or are `blank`.

- `Page.to_markdown()` / `Document.to_markdown()` / `save_markdown()` gain
  `table_format="gfm"|"html"` — `"html"` renders detected tables through
  `Table.to_html()`, keeping `rowspan` / `colspan` — and
  `ocr="never"|"auto"` with `ocr_dpi=150`: `"auto"` renders a page whose
  text layer `needs_ocr` from `get_textpage_ocr(engine="paddle")`, which
  replaces the native text layer (mixed pages are not merged); OCR errors
  propagate. The defaults keep the previous output.

### Changed

- **`to_markdown()` follows the engine's column-aware reading order.** It read
  `get_text("dict", sort=True)`, whose PyMuPDF-compatible `(y0, x0)` block
  re-sort interleaves the columns of multi-column pages row by row; it now
  reads `sort=False` (the XY-cut order). Single-column output is unchanged;
  on the local fixtures 13 of 43 pages change, every one only in paragraph
  order, and on 240 three-column Federal Register pages no page loses or
  gains a character (Markdown markup aside).

### Fixed

- **Scanned pages with inherited `/Resources` are classified image-only.** The
  image-only classifier read `/Resources` from the raw page leaf only, so a
  scan whose resources sit on the parent `/Pages` node (ISO 32000-1 §7.7.3.4)
  reported `Page.is_image_only == False` and skipped the native-raster
  `get_pixmap` fast path. The classifier now falls back to the guarded
  page-tree inheritance walk.
- **`Page.get_pixmap(dpi=D)` returns the page canvas on scanned (image-only)
  pages.** The single-image fast path resampled the embedded image's own raster
  by `D/72` alone, so a page whose scan is itself 200 dpi came back
  `native_px × D/72` — a constant 200/72 (≈2.78×) oversize, growing with the
  embedded resolution, and `dpi=72` returned the raw scan instead of the page
  box. The fast path now re-bases the raster onto the page CropBox
  (`cropbox_pt / native_px`) before the requested scale applies, and steps aside
  to the full renderer when the image does not share the CropBox aspect ratio —
  a cropped or letterboxed placement this uniform-resample path cannot express.
  Regression:
  `image_only_single_image_render_uses_page_canvas`,
  `image_only_non_filling_image_uses_page_canvas`
  (`crates/pdf-api/tests/m7_facade.rs`); the multi-strip page-canvas case was
  already covered.

- **Deep syntactic nesting no longer overflows the stack.** The object parser
  and the content-stream tokenizer descended once per `[` / `<<`, so ~20 000
  `[` in an object body (`DocumentStore` open / object load) or ~100 000 in a
  content stream (`get_text`, rendering, …) aborted the whole process with a
  stack overflow — something no `catch_unwind` (ADR 0006) can contain. Array /
  dictionary (and folded `N G obj`) nesting is now capped at `Limits::max_recursion_depth` (256, the
  pinned PRD §9.6.2 default that already documented "dict/array nesting"):
  past it the object parser returns `LimitExceeded(RecursionDepth)` (the object
  is unreadable, the rest of the document still opens; `Parser::with_max_depth`
  overrides the cap), and the content tokenizer skips the over-deep operand,
  records a `NestingTooDeep` token issue (`content_nesting_too_deep` in
  `Page.get_paint_profile()` diagnostics) and keeps interpreting. Other
  content-driven recursion is bounded as well: self-referencing / shared
  stitching functions (`/FunctionType 3`, depth 16 and 4096 definitions per
  function), shared `/VE` visibility expressions (1024 nodes), Type 1
  `callsubr` (64 levels) and `seac` (4 levels) in the renderer, the XY-cut
  region partition (64 levels), and outline, name-tree and number-tree walks
  (`get_toc`, `Document.outline`, named destinations, embedded files, page
  labels), which now visit each node once — a self-referencing outline item
  used to expand into ~2^200 entries.

- **Extreme text-state / CTM values no longer panic or allocate gigabytes in
  layout.** The column-gutter histogram sized its bin vector from the page's
  glyph extent, which content controls: `1e30 Tz` (or a `Tm` / font size of
  similar magnitude) panicked with `capacity overflow`, `1e8 Tz` allocated
  ~60 MB per page, and a glyph placed at x ≈ −2·10⁹ allocated ~8 GB. The
  histogram is now capped at 65 536 one-point bins (wider regions get
  proportionally wider bins; ISO 32000 pages are at most 14 400 pt wide) and
  is filled through a difference array (O(glyphs + bins) however wide a glyph
  is), and a non-finite extent disables gutter detection. The two quadratic
  layout passes are bounded too: baseline clustering switches from its exact
  first-match scan to nearest-cluster matching after 2·10⁹ comparisons, and
  super/subscript reattachment stops after 10⁹ steps — both far above any real
  page, so ordinary pages are laid out exactly as before.

- **Form XObject fan-out is bounded by a per-page work budget.** The Form
  cycle guard only stopped cycles, not shared forms: a 2 KB file whose forms
  each call the next one 10 times grew 10× per level (7 levels: 7.6 s and
  807 MB for one page; 8 levels: ~10× that). Interpretation now draws on a
  per-page budget, `Limits::max_page_content_ops` (default 25,000,000 content
  tokens — ~80 MB of decoded page content — with each Form XObject / Type 3
  glyph-procedure invocation costing an extra
  `Limits::CONTENT_INVOCATION_COST` = 64) and
  `Limits::max_page_content_items` (default 5,000,000 glyphs + paths +
  images). When either runs out the page's interpretation stops, keeps what it
  produced, and sets the new `InterpretResult::truncated` flag. The budget is
  fresh for every page; rendering shares one budget between the page content
  and the Type 3 glyph procedures it replays (new
  `ContentInterpreter::run_page_render_budgeted` /
  `pdf_text::interpret_page_render_budgeted` / `pdf_text::ContentBudget`),
  `Page.get_paint_profile()` charges the same budget (diagnostic
  `content_work_budget_exceeded`), and the image-only-page check behind
  `get_pixmap` follows at most 4096 `Do`s. The busiest fixture page uses
  under 1 % of either budget; the 7-level file now stops after ~1.5 s with
  300 000 glyphs, and deeper fan-out costs no more.

- **Lattice table detection no longer explodes on rulings that never close a
  cell.** `find_tables()` (default `lines` strategy) searched every corner ×
  bottom × right candidate against every edge — O(N⁵) for N rules: N long
  vertical rules plus N short horizontal rules that never meet them took 3.1 s
  at N = 120 and ~1.5–2 minutes at N = 240, for zero tables (chart grids,
  scales and barcodes look like this); it now takes ~1 ms. Each grid line
  now gets a sorted reach index and only real intersections are visited; the
  result — cells and their order — is identical to the exhaustive search
  (checked against it on random rule sets and on every fixture page), at
  near-linear cost. A work bound of
  2·10⁷ candidate checks remains as a backstop: past it the page reports no
  `lines` tables (that strategy never falls back to text clustering) and the
  new `TableFinder::lattice_abandoned` flag is set.

- **`Limits::max_file_size`, `max_total_decompressed` and `max_decode_ratio`
  are enforced.** They were declared (PRD §9.6.2) but never checked; only the
  1 GiB single-stream cap was. Opening a file larger than `max_file_size`
  (4 GiB) now fails with `LimitExceeded(FileSize)`.
  `DocumentStore::decode_stream` charges the first decode of every distinct non-image stream against
  `max_total_decompressed` (4 GiB; repeat decodes of the same stream are free,
  image XObjects are exempt — see the field docs) and fails past it with
  `LimitExceeded(TotalDecompressed)`. Flate and LZW check `max_decode_ratio`
  (200:1) incrementally, and the whole filter chain is checked after each
  step, but only once the output passes `Limits::decode_ratio_floor()` — a
  quarter of `max_decompressed_stream`, 256 MiB by default — because real
  streams are routinely more compressible than 200:1 (a fixture form carries a
  25 MB stream at 320:1). Python raises `PdfLimitError` for all three.

- **Text and table extraction no longer surface Rust panics as
  `PanicException`.** `get_text`, `get_textpage`, `search_for` and
  `find_tables` contain a panic raised while interpreting or laying out
  malformed content at the `pdf-api` boundary (ADR 0006, now extended to text
  and tables) and raise `PdfUnsupportedError` (an `Exception`) instead of
  PyO3's `PanicException` (a `BaseException` that `except Exception` misses).
  New fallible Rust entry points `pdf_api::try_textpage`, `try_get_text`,
  `try_search` and `try_page_find_tables`; the infallible ones are unchanged.
  This cannot contain a stack overflow (an abort) — that is what the nesting
  caps above are for.

## [0.12.0] — 2026-10-03

### Added

- Page rendering (`get_pixmap`, `DisplayList`) implements PDF transparency:
  transparency-group Form XObjects are composited as a whole with the `ca`,
  blend mode and soft mask in effect at `Do` (alpha / blend / mask reset
  inside the group, `/BBox` clip, `/I` isolated groups); ExtGState soft masks
  (`/SMask` `/Luminosity` and `/Alpha`, with `/BC` backdrop and `/TR`
  transfer) apply to later paints until `Q` or `/SMask /None`; and all 16
  `/BM` blend modes apply to fills, strokes, text, images and shadings.
  Non-isolated groups that need their own layer are composited as isolated,
  and knockout groups as non-knockout. SVG export wraps translucent groups in
  `<g opacity>`; `ReplayDevice` reports the new `blend_mode`, `soft_mask`,
  `begin_group` and `end_group` state events.

- `Pixmap` can now write JPEG natively, with no Pillow dependency:
  `tobytes("jpg"/"jpeg", jpg_quality=95)` and
  `save(filename, output=None, jpg_quality=95)` match the PyMuPDF signatures,
  and `save` also infers JPEG from a `.jpg`/`.jpeg` extension.
  `pil_tobytes("JPEG")` and `pil_save` use the same encoder and accept a
  Pillow-style `quality=` (default 75, Pillow's default). Quality is clamped
  to 1–100. As in PyMuPDF, a pixmap with alpha raises (here
  `PdfUnsupportedError`) rather than silently dropping alpha. CMYK is
  converted to RGB before encoding, where MuPDF writes a CMYK JPEG; see
  `docs/pymupdf-compat-findings.md`.

- **Table-structure evaluation harness** — `conformance/gt/eval_tables.py`
  scores `find_tables` against gold cell structure on three metrics: GriTS
  Top/Con (`grits.py`), **TEDS-Struct** (Zhang-Shasha tree edit distance over
  the `<table>/<tr>/<td colspan rowspan>` tree, text ignored) and a
  **cell-alignment F1** (predicted vs gold cells matched one-to-one at
  IoU ≥ 0.5), the latter two new in `conformance/gt/table_metrics.py`. It runs
  in `--mode e2e` (whole pipeline) or `--mode gold-crop` (gold bbox handed
  straight to the structure stage — the apples-to-apples mode the ADR 0002
  decision gate requires), takes `--backend lines|text|onnx|tatr`, `--jobs`,
  `--oracle-fitz` and a `--baseline` delta table. `OnnxOptions` gains
  **`skip_layout`** so the ONNX backend can score a supplied `clip=` without
  running layout detection. `conformance/gt/corpus-finance/` documents how to
  add hand-annotated financial pages (`.gold.json` / `.gold.html`, a fixed shape
  tag vocabulary, and a `draft-gold` bootstrap that pre-fills a draft from
  pdfspine's own output); a 40-page recommended subset of the FinTabNet.c slice
  ships as `seed-subset.json`. Baselines in `docs/BENCHMARKS.md` §3 and
  `conformance/gt/GT-REPORT-tables-eval.md`: the ONNX backend reaches GriTS_Con
  **0.766** / TEDS-Struct **0.836** on the structure stage but only **0.371**
  cell-alignment F1, while the heuristic `lines`/`text` strategies stay at
  fitz parity (~0.045) because FinTabNet is borderless. `tables_diff.py` now
  also rebuilds cells from fitz's row/cell bbox grid — fitz exposes neither
  `spans` nor `to_html`, so every fitz table previously reached a cell-level
  scorer as an empty prediction.

- **ONNX table cell post-processing.** `find_tables(backend="onnx")` and
  `get_layout_html()` now clean up SLANet-plus cells with four geometric
  rules, each behind its own `OnnxOptions` switch. Two are on by default:
  `merge_symbol_columns` folds a column holding only `$`-style symbols into
  its right neighbour (`%`-style into its left), so `$ 1,234` is one cell, and
  `strip_dot_leaders` removes `. . . .` / `......` leader tokens from cell
  text. Two are opt-in because they cost more than they gain over the 150-page
  FinTabNet.c set: `band_word_assignment` (row-band × column-band word
  assignment, which keeps a wrapped row label out of the row above) and
  `verify_spans` (splits a `rowspan` / `colspan` whose covered bands hold
  their own words). Over FinTabNet.c the defaults move GriTS_Top
  0.782 → 0.794 and GriTS_Con 0.692 → 0.736; the master switch
  `vision_options={"cell_postprocess": False}` turns the whole stage off and
  restores the previous overlap → centre → nearest-box assignment.
  `ONNX-016`–`ONNX-020`.

- **pdf-typeset**: `ParagraphConnection::with_dash(on, off)` /
  `with_space(space)` (plus `dash()` / `space()`) add opt-in, caller-resolved
  dashed separators and nonzero separator-to-text clearance. Dash pairs follow
  `ParagraphBorder::with_dash` (emitted-number/f32 validation, butt caps,
  phase zero per segment); space behaves like a top-border space and is
  counted once in measurement, page-fit reservation, painting and cursor
  advance, unscaled by autofit. Invalid values return
  `ConnectionReason::InvalidSeparatorDash` / `InvalidSeparatorSpace`. Defaults
  are unchanged; all 12 generated typeset PDFs are byte-identical.

### Fixed

- `Page.get_pixmap()` (render fallback path), `DisplayList.get_pixmap()` and
  `Page.get_svg_image()` now convert a Rust panic raised while rendering (e.g.
  inside tiny-skia rasterization or ttf-parser font parsing) into
  `PdfUnsupportedError` instead of letting an uncatchable
  `pyo3_runtime.PanicException` escape to Python (ADR 0006).


- Images, stencil image masks and `sh` shadings now honor the clip path
  (previously unclipped: square corners on rounded image frames, and a
  shading could cover the whole page). Axis-aligned rectangular clips are
  pixel-snapped outward, as in MuPDF and PDFium, so content placed exactly
  inside one shows no anti-aliased seam.
- Text now honors the fill alpha `ca`. On the USGS fact-sheet poster
  (`usgs-fs20183024.pdf`) translucent boxes, feathered shadows, the washed-out
  background photo and the rounded photo frame now match PDFium (page 1 mean
  pixel difference 67 → 11 levels at 144 dpi).
- *Originally versioned as 0.11.3 (2026-09-25), which was never tagged or
  published; folded into 0.12.0:*
  - Text extraction from Type0 fonts with no `/ToUnicode` whose `/Encoding` is
    `Identity-H` / `Identity-V` (or an embedded CMap) now falls back to the
    bundled CID→Unicode table of the Adobe CJK collection named by the
    descendant's `/CIDSystemInfo` (`Adobe-GB1`, `Adobe-CNS1`, `Adobe-Japan1`,
    `Adobe-Korea1`), matching MuPDF. Previously these glyphs came out as U+FFFD
    (e.g. ~74% of the characters in HK annual reports set in MHeiHK).
    `/ToUnicode` and bundled predefined `Uni…-UCS2` encodings keep precedence;
    `Adobe-KR` and unbundled legacy CMaps (e.g. `ETen-B5-H`) are unchanged.
  - The bundled CJK CID→Unicode tables now resolve a CID shared by a CJK
    Radicals Supplement code point and a unified ideograph to the ideograph
    (e.g. Adobe-CNS1 月 / 角 / 骨 were extracted as ⺝ / ⻆ / ⻣; 44 Adobe-Japan1
    CIDs likewise). This also affects the `Uni…-UCS2` predefined encodings.

### Changed

- Python 3.11 is now supported: `Requires-Python` is lowered from `>=3.12` to
  `>=3.11`, matching the `cp311-abi3` wheel tag that was already published. The
  one 3.12-only construct in the package (PEP 695 `type` aliases in the private
  table-slot module) is rewritten with `typing.TypeAlias`, and CI now runs the
  pytest matrix on CPython 3.11 as well; release builds and smoke tests run on
  3.11, the oldest supported interpreter.

- ONNX layout: when the layout model gives no `read_order` (PP-DocLayout-L),
  blocks are now ordered by a recursive XY-cut instead of the full-width-band
  + two-column rule, so three-or-more-column pages and mid-page column changes
  read correctly; two-column output is unchanged (differential check over
  3000 random two-column pages). PP-DocLayoutV3 `read_order` still takes
  precedence. New cases `ONNX-022`–`ONNX-024`.

### Security

- **`deny.toml` ignores RUSTSEC-2026-0319** (`anymap2` unmaintained, no
  vulnerability): it is only a transitive dependency of `liquid-core`, i.e. the
  build-only `tract-linalg` liquid-template build script, and never enters the
  runtime artifact. To be removed once tract drops liquid/anymap2 or ocrspine
  bumps tract.

## [0.11.2] — 2026-09-24

### Fixed

- `Page.find_tables()` (and the other table, Markdown and typeset float sorts)
  no longer risk a Rust panic ("comparison function does not correctly
  implement a total order") when a coordinate is NaN: the remaining
  `partial_cmp` sort comparators now use `total_cmp` (ADR 0006). Output for
  finite input is unchanged.

## [0.11.1] — 2026-09-23

### Fixed

- `engine="paddle"` OCR could abort the calling thread with an uncatchable
  Rust panic ("comparison function does not correctly implement a total
  order") on pages with many text boxes of uneven height. `ocrspine` is bumped
  to `041958a`, whose reading-order sort is now a strict total order; the
  PaddleOCR adapter additionally converts any engine panic into
  `PdfUnsupportedError` and drops words with non-finite geometry, and
  `find_image_tables` sorts words with `total_cmp`.
- OCR docstrings and README: the default wheel already ships the PaddleOCR
  engine and models (no `pdfspine[ocr]` extra needed), and `get_layout_html()`
  falls back to OCR on pages without a text layer when `ocr_if_no_text` is set
  (the default).

## [0.11.0] — 2026-09-19

### Added

- `Page.get_paint_profile()` returns an immutable, versioned audit of content
  operators and selected page/Form resources. It uses checked inherited
  resources and fails closed on malformed content, unresolved references,
  unsupported paint/state, images, transparency, optional content and parser
  recovery instead of treating omitted rendering as complete.

## [0.10.0] — 2026-09-18

### Added

- `Table.slots` and `Table.origin_cells`, with typed `TableSlot` / `TableCell`
  values, distinguish present, blank, unavailable and continuation slots across
  native, TATR and ONNX backends. Every continuation identifies its unique
  origin, including blank merged cells; existing `extract()` / `cells` values
  remain compatible.

## [0.9.1] — 2026-09-16

### Packaging

- The `test` extra now declares `Pillow` and `numpy`, which the optional
  image and table-evaluation tests import.
- Vendored sources are checked out byte-exact (`vendor/** -text`) so the
  supply-chain checksum verification holds on Windows checkouts that enable
  `core.autocrlf`.

### CI

- The pytest matrix and the unified quality-gate job install the optional
  image dependencies, so optional-feature tests run instead of erroring.

## [0.9.0] — 2026-09-15

### Fixed

- HTML export (`get_text("html")`): image placeholders no longer block mouse
  selection of the text beneath them (`pointer-events:none`).
- **sdist packaging.** The source distribution retains the complete vendored
  source tree so builds from sdist no longer fail on missing files.

### Explicit paragraph connections

- Added a checked-only Rust `ParagraphConnections` overlay and four additive
  `try_*_with_connections` methods returning typed `LayoutError`. Explicit solid
  incoming separators share measurement and page-fit reservation, preserving
  each paragraph's side style. Existing `ParaProps`, checked return types and
  empty-overlay behavior remain unchanged. Paths are revalidated per call;
  bounded variable-page behavior and unsupported inputs are documented in
  `docs/typeset-paragraph-connections.md`. No OOXML presence policy or consumer
  default is added.

### Caller-resolved paragraph dash pairs

- Added validated on/off lengths to Rust `ParagraphBorder` with phase-zero butt
  strokes restarted per edge and page fragment. Dash style participates in
  sibling grouping; existing solid bytes, layout extents and autofit dimensions
  are preserved. Automatic OOXML patterns and `between` remain separate work.

### Documentation validation baselines

- Separated the current local API catalog from published v0.8.0 coverage and
  linked the named signed-spacing full gate. Later evaluator checks are shown
  as targeted validation; historical release-gate records remain unchanged.

### TableFormer evaluation adapter

- Added explicit fixed-model fast/accurate raw-structure goldcrop experiments,
  with native-word assignment, bounded lossless invalid-cell diagnostics and
  runtime/model provenance. Production table extraction defaults are unchanged.
  Two single-crop offline readiness checks are not accuracy or human acceptance.

### FinTabNet cropped-page evaluation

- Goldcrop evaluation validates original source-page extent proof before model
  startup, allowing matching unrotated cropped pages without translating their
  already-relative annotation coordinates. Missing or inconsistent proof still
  fails explicitly. Production backends, source annotations and review status
  are unchanged; diagnostic reports remain separate from human acceptance.

### Rust typesetting signed spacing

- Added `CharacterSpacing::resolved_signed` without changing the existing
  nonnegative constructor or zero/positive-only layout. Four checked Typesetter
  layout/measure methods return typed font-dependent spacing diagnostics;
  legacy methods report `SignedSpacingFallback` and preserve text with a
  paragraph-local zero-gap fallback. Signed layouts separate advance-cell
  extents from pen movement; this is not outline shaping or automatic OOXML
  condensation policy. No consumer or Python fitz API change.

### Table evaluation infrastructure

- Added detector-free gold-crop TSR evaluation for TATR and ONNX with native
  words, OCR disabled, explicit crop coordinates and actual model-role provenance.
  Strict final-cell diagnostics preserve invalid predictions for quality scoring;
  assembler failures remain execution errors. Public extraction defaults are
  unchanged. Single development-page offline readiness is verified, without a
  benchmark score, model choice or human-gold acceptance claim.

- Added explicit evaluator backend/options, runtime/model provenance and versioned
  worker validation, plus strict cell span/content F1. Missing inputs and draft
  review status prevent official scores; invalid predicted topology is counted
  as quality failure while execution/protocol errors invalidate the run.
- Added deterministic 40-page / 60-table financial annotation drafts with source
  hashes and unreviewed human-review ledgers. Historical source-annotation scoring
  remains explicit. No model comparison, human gold, production backend change,
  TEDS implementation or ADR acceptance is included.

### OCR benchmark acceptance notes

- Document the four `AI` → `Al` cases as accepted remaining OCR quality misses
  and correct the claim of identical Arial glyphs to visual confusion. Recognition,
  models, ground truth, raw predictions and the 0.9899 Latin score are unchanged.

### Resolved script run placement

- `pdf-typeset` adds optional validated `ResolvedScriptPlacement` on `RunStyle`:
  caller-resolved glyph scale and upward-positive point baseline shift preserve
  nominal line struts while placing smaller script glyphs. Shared flow, table,
  textbox and border measurement includes effective overflow; Exact keeps normal
  text baselines. Decorations/links follow the shifted glyphs and autoshrink
  scales the offset once. None/identity retain default output. No automatic
  OOXML script policy, consumer mapping or global lineGap change is introduced.

### Replay devices

- Added `ReplayDevice(callback)`, immutable `ReplayEvent`, and typed
  `for_textpage` / `for_pixmap` targets for `Page.run` and `DisplayList.run`.
  These are pdfspine extensions, not native FzDevice2 handle compatibility.
  Events retain frozen resources with lazy font/image bytes; callback exceptions
  stop replay. Typed targets commit atomically and reject concurrent conflicts.
- RGB/RGBA targets draw over existing straight-alpha samples with the existing
  renderer, preserving unchanged bytes, DPI, origin and exported old views.
  Area conservatively selects whole operations rather than clipping pixels.
  See `docs/replay-callback-contract.md` for lifecycle and resource-error limits.
  Catalog coverage is 703/769 (91.4%), with zero deferred and 66 out-of-scope.

### Solid paragraph borders

- `pdf-typeset` paragraphs can carry validated solid RGB edges with individual
  spacing. Borders participate in measurement and pagination, join matching
  siblings and repeat on page fragments in flow, text boxes and cells. The
  default remains borderless; `between` and non-solid styles are not represented.

### DisplayList resource revisions

- Display lists capture resource state before recording, so later edits to
  indirect soft masks, Indexed palettes and ICC device-alternate metadata do not
  alter their raster. Source close remains supported; ordinary Page rendering is
  unchanged. Source bytes and immutable xref tables are shared, while pending
  edits, authentication and layer state are captured with independent caches.
- Unreleased Rust API change: `page_get_displaylist` and
  `page_get_displaylist_with_annots` now return `Result<DisplayList>`; callers
  must propagate or handle snapshot errors. Python signatures are unchanged.
  Replay callbacks are provided by the separate addition above.

### Dynamic subset font names

- Added `Tools.set_subset_fontnames(on=None)`: truthy values enable original
  subset names in DICT/RAWDICT/JSON/RAWJSON and texttrace, including already
  created Page, DisplayList and extended TextPages after source edits or close.
  Resetting False restores the original span grouping; HTML/XML/plain text and
  layout remain unchanged. None queries and all successful calls return bool.
- Raw font names are shared per recorded font and retained per character.
  This adds creation/storage cost even while the display option is disabled.
  The optional display mode splits existing spans by raw name and preserves
  accurate character/device geometry. Later split spans expose unavailable
  source `text_matrix`/`ctm` as None/null; Rust `DictSpan` now represents those
  two fields as `Option<MatrixTuple>`. Default False still emits the same tuples.

### Glyph mask rendering

- Specialize partial byte-mask coverage in a provenance-checked, BSD-licensed
  tiny-skia 0.11.4 vendor. Pixel output is unchanged on the validated samples;
  repeated single-machine benchmarks show lower first-glyph render cost.
  See `conformance/BENCH.md` for statistics and background-load limitations.
  Larger rendering hotspots remain open.

### Page font registration

- `Page.insert_font` registers Core14 or a complete standalone glyf TrueType
  font without adding page content. Existing exact resource names are reused
  before source validation; inherited/shared resources remain isolated.
- `insert_text` and `insert_textbox` reuse registered encodings and PDF widths,
  including after save/reopen. Distinct Unicode characters sharing a glyph retain
  distinct CIDs and ToUnicode mappings. New CFF/CFF2/collection fonts and nondefault
  simple/vertical/encoding modes raise `PdfUnsupportedError` before mutation.

### Pixmap warping

- Added `Pixmap.warp` with bilinear quad mapping, correct pixel-center sampling,
  independent alpha-bearing Gray/RGB/CMYK pixels, inherited DPI, local source
  coordinates, edge clamping and checked allocation. Zero output dimensions are
  supported; nonfinite, nonconvex and degenerate quads are rejected.
- The usable method intentionally fixes upstream wrapper conversion failure and
  uses standard interpolation instead of native phase/weight anomalies. Existing
  page rendering is unchanged; see the compatibility behavior record.

### Annotation appearance text

- `Annot.get_textbox(rect, textpage=None)` now extracts the annotation's own
  visible appearance text with character-bbox overlap in rotated page coordinates.
  AP-local resources, state selection and Matrix placement are respected; the
  AP BBox positions text without clipping it. Appearance text ignores graphics
  scissors (including explicit clips and nested Form bounds) before the query.
  Supplied prebuilt text pages raise
  `ValueError`, matching the observed PyMuPDF 1.28.2 limitation. Existing
  `Annot.get_textpage` and `Annot.get_text` retain their page-region behavior.

### Annotation IDs

- `TOOLS.set_annot_stem(stem=None)` now queries or sets the shared prefix used
  by new annotation/widget IDs, with per-page smallest-gap numbering and valid
  Unicode PDF strings. Existing IDs remain unchanged. Strings are truncated to
  50 Unicode characters; non-string values other than `None` are rejected.
- Corrected `Annot.info`: `id` reads `/NM`, while `name` reads the icon `/Name`.
  The legacy `set_info(name=...)` extension still writes the ID; `load_annot(id)`
  uses that ID. Popup appends and widget registration now share the creation lock
  so concurrent creation does not lose page annotations or AcroForm fields.

### Changed

- **Render cost cleanup.** Glyph caches retain rasterized masks without copying
  coverage bytes and avoid duplicate lookups; clip intersection uses equivalent
  integer arithmetic. A 35-document, eight-round comparison observed a small
  median reduction with overlapping round ranges; rendered pixels are unchanged.
  Major glyph/JPEG 2000 performance work remains open (see `conformance/BENCH.md`).

### Fixed

- `Page.get_displaylist(annots=True)` now records visible annotation/widget
  appearances for text and raster replay; `annots=False` excludes them. This
  fixes the prior DisplayList annotation omission without changing direct
  `Page.get_pixmap`. Existing raster resource dependencies remain unchanged.

- **PMC caption and dropped-initial reading order.** Wide image captions stay
  together after surrounding columns, using original text blocks and preserving
  existing body order. Large paragraph initials rejoin their first line without
  interleaving the following rows. Ambiguous caption boundaries and adjacent
  large heading letters retain their existing handling. PMC reading-order mean
  reaches 0.9605; PMC212689 improves from 0.7456 to 0.7495.

- **OCG Intent visibility.** Layers with mismatched intent are hidden when the
  active configuration supplies a non-empty Intent, including name/array and
  All-wildcard handling. Explicit empty OCG intent remains distinct from its
  default View intent; reported layer-panel state is unchanged.
- **Adobe RGB JPEG rendering.** Three-component Adobe APP14 images now decode
  as RGB instead of being skipped after a premature CMYK classification. This
  restores the scanned strips in govdocs1-00074. Multi-image pages bypass the
  single-image fast path, retaining the full page bounds and every strip.
  Native CMYK and explicit
  `/Decode` handling retain their existing behavior.
- **Fragmented running headers.** Isolated top-of-page text split at tiny false
  column gutters now recovers a complete structured header line after body
  ordering. Original glyph provenance, independent page numbers, real narrow
  columns, and all body/footnote ordering are preserved. Federal Register header
  fragmentation falls from 247 to 82 pages in the evaluation corpus.
- **SECCI label/value reading order.** Repeated aligned field placeholders now
  keep each complete label beside its value instead of reading the entire left
  column before all values. Multiline cells, adjacent labels, and plain answers
  inside an established form retain row order regardless of column paint order.
  Detection is conservative: ordinary sparse prose retains column order;
  numeric citations and empty checkboxes do not trigger form detection.
- **Reading order below full-width titles.** A shared paragraph gap no longer
  splits a continuous two-column body into stacked bands when the title blocks
  the initial column cut. Compatible adjacent body bands retain whole-column
  order; headings, spanning captions, and changes in column structure retain
  their section boundaries. Fixes the recital interleave on the Greek, German,
  and Polish `32013R0575` cover pages, with no text added or removed.

### Documentation

- Add a repository development guide covering the workspace, gate/environment
  setup and family routing.
- Define the v0.8.0 pinned git baseline and upgrade policy for Rust consumers
  of `pdf-api`, `pdf-typeset` and `pdf-fonts`, retaining `publish = false`.

## [0.8.0] — 2026-09-10

### Added

- `Page.extend_textpage(tpage, flags=0, matrix=None)` atomically appends text and
  optional images to an existing `TextPage`, preserving its identity, bounds and
  prior content order. New content uses the supplied affine transform and target
  clipping; each segment retains its flags and owned image resources. Invalid
  matrix inputs fail without modifying the target.

- **Solid paragraph shading.** `pdf-typeset` supports optional solid backgrounds
  in flowing paragraphs, text boxes and table cells. Matching adjacent backgrounds
  cover intervening spacing within a page; text positions and pagination stay
  unchanged. The default remains unshaded.
- **Nonnegative character spacing.** `RunStyle` accepts validated finite
  `CharacterSpacing`, default zero. Measured advances drive wrapping/alignment,
  decoration/link widths and textbox scaling, with combining-mark preservation
  during tracking. Negative and nonfinite values return typed errors. Condensed
  spacing, scripts, paragraph borders/pattern fills and `lineGap` remain open.


- `DisplayList.get_textpage(flags=3)` returns a public `TextPage` backed by
  recorded text, resolved font names and independently owned image resources.
  Text extraction survives source edits/closure and respects creation flags;
  encoded image payloads decode lazily. API parity is 696/769 (90.5%); seven
  deferred symbols remain.

- **ONNX vision backend for `find_tables` (opt-in, torch-free).**
  `page.find_tables(strategy="vision", backend="onnx", vision_options=…)` detects
  table regions with **PP-DocLayout** and each region's cell structure with
  **SLANet-plus** — both Apache-2.0 (PaddleOCR / PaddleX upstream, ONNX-exported by
  RapidAI). As with the existing TATR backend the models only decide *where* the
  cells are; cell **text always comes from the PDF's native text layer**, never
  OCR. It runs on the `onnxruntime` Python package (no PyTorch): the new
  **`pdfspine[onnx]`** extra pulls `onnxruntime>=1.17`, `numpy>=1.26` and `Pillow`
  (also folded into `[all]`). The ONNX weights are **not** bundled in the wheel —
  they resolve from the `PDFSPINE_ONNX_MODELS` directory or explicit `layout_model`
  / `table_model` paths, and a missing weight or runtime raises `PdfUnsupportedError`
  with the download / install hint. `find_tables` defaults are unchanged
  (`strategy="lines"`; the vision default backend stays `"tatr"`), so existing
  callers are unaffected; the ONNX path returns the same `TableFinder` / `Table`
  surface (`table.source == "onnx"`).
- **Whole-page layout and semantic-HTML extraction** (pdfspine-original extension,
  outside the fitz-compat surface; `COMPAT.toml` unchanged). Two new `Page` methods
  on the same ONNX backend: `Page.find_layout(**vision_options)` returns the page's
  layout blocks in reading order as `pdfspine.LayoutBlock` (`bbox`, `label`,
  `score`, `raw_label`; the detector's classes are normalized onto pdfspine's ten
  canonical layout labels), and `Page.get_layout_html(**vision_options)` renders the
  page as semantic HTML (`<h2>` / `<p>` / `<table>` with `rowspan` / `colspan`,
  `<figure>` placeholders, and unclaimed words appended as `<pre class="unclaimed">`).
  The tunables live in the frozen `pdfspine.OnnxOptions` dataclass; both value types
  are re-exported at the top level. The default detector is **PP-DocLayoutV3**
  (800×800, per-box reading order), with **PP-DocLayout-L** as a faster optional
  variant (`layout_variant="pp_doclayout_l"`); `providers="auto"` selects CUDA when
  the installed `onnxruntime` offers it and CPU otherwise (never CoreML). The
  backend is new and opt-in, and its accuracy is **not yet benchmarked against a
  ground-truth corpus** (an initial by-eye baseline only).
- `markdown_to_pdf()` now writes clickable **link annotations** (`links=True`,
  default): `[text](https://…)`, `<autolinks>` and `<user@host>` become `/Link`
  annotations with a URI action; `[text](#anchor)` becomes a GoTo destination
  at the target heading's page and top edge (GitHub-style heading slugs,
  `{#id}` heading attributes, percent-encoded fragments; unresolved anchors
  get no annotation).
- `markdown_to_pdf()` now writes the heading hierarchy as the PDF **outline**
  (`toc=True`, default): `Document.get_toc()` reads it back; level jumps such
  as `#` → `###` are normalized to one step per nesting. Both passes reuse the
  `pdf-edit` `insert_link` / `set_toc` writers; a document without links or
  headings (or with both switches off) produces byte-identical output.
- **Layout-preserving text extraction.** `get_text("layout")` and its tunable
  form `Page.get_text_layout()` regroup words into visual lines with a *y
  tolerance* (jitter cannot chain lines) and paint them onto a character grid so
  columns survive as space padding, `pdftotext -layout` style. A
  pdfspine-original extension, outside the fitz-compat surface (`COMPAT.toml`
  unchanged).
- **`pdf-typeset`: PowerPoint-style font-independent line spacing.**
  `LineHeightRule::{FontMetrics, FontIndependent}` plus
  `Typesetter::set_line_height_rule()` / `line_height_rule()`: under
  `FontIndependent` a line is 1.2 × the largest font size on it with the
  baseline 1.0 em below the line top (the PowerPoint rule LibreOffice Impress
  emulates for ppt/pptx), engine-wide — flow, text boxes, table cells and the
  measure API agree. The default (`FontMetrics`, real face metrics) is
  byte-for-byte unchanged. LibreOffice-oracle SSIM of the pptx sample fixture
  0.92 → 0.98 (docx unchanged at 0.98). Crate-level Rust API consumed by
  docspine / pptspine; outside the fitz-compat surface (`COMPAT.toml`
  unchanged).
- **PDF → Markdown export.** `Page.to_markdown()`, `Document.to_markdown()` and
  `Document.save_markdown()` render a page or a whole document as Markdown for
  RAG / LLM pipelines: headings from font-size clustering, lists, GFM tables via
  `find_tables`, inline emphasis, and optional image placeholders. A
  pdfspine-original extension, outside the fitz-compat surface (`COMPAT.toml`
  unchanged); this is the PDF → Markdown direction, the reverse of the existing
  `markdown_to_pdf`.
- **Optional-content (OCG) layer-object surface on `Document`.** Seven
  PyMuPDF-compatible methods land: `get_layers()` (the alternate `/OCProperties
  /Configs` configurations, excluding the default `/D`), `add_layer(name,
  creator=None, on=None)` (append a `/Configs` entry with `/BaseState /OFF` +
  the given `/ON` OCGs), `switch_layer(config, as_default=0)` (select a
  configuration for rendering / text extraction in memory, or rewrite `/D` and
  drop `/Configs` when `as_default` is set), `set_layer_ui_config(number,
  action=0)` (set / toggle / clear a `layer_ui_configs()` row in memory,
  honouring `/RBGroups` radio siblings), `get_oc(xref)` (the `/OC` xref of an
  image / form XObject), `get_ocmd(xref)` (`{"xref", "ocgs", "policy", "ve"}`),
  and `set_ocmd(xref=0, ocgs=None, policy=None, ve=None)` (create or fully
  replace an OCMD, returning its xref).
- **Rendering and text extraction now honour optional content.** The shared
  content interpreter keeps an in-memory layer view (selected configuration +
  panel overrides) and applies it to both paths: XObjects whose `/OC` is hidden
  are skipped, and `/OC /name BDC … EMC` marked-content sections that are hidden
  emit no glyphs / images / paths / shadings. OCMDs are evaluated per ISO
  32000-1 (`/OCGs` + `/P` policies AnyOn / AllOn / AnyOff / AllOff, with `/VE`
  expressions taking precedence when present).
- This moves the `Document` group to **136 / 150** implemented and lifts overall
  PyMuPDF-symbol coverage from **687 → 694** of **769** (deferred 16 → 9).
- **`oc=` on the content writers.** `Page.insert_text` / `insert_textbox` /
  `insert_image` / `show_pdf_page`, `Shape.finish` / `insert_text` /
  `insert_textbox`, `TextWriter.write_text`, the `Page.write_text` fast path and
  every `Page.draw_*` one-shot accept `oc=` (the xref of an OCG or OCMD), as in
  PyMuPDF. Text and vector chunks are wrapped in `q` / `/OC /MCn BDC` … `EMC` /
  `Q` with the `/MCn` key registered under the page's `/Resources /Properties`
  (smallest free index, reused for the same xref); images and placed pages put
  `/OC` on the XObject instead. A non-OCG/OCMD xref raises
  `ValueError("bad optional content: 'oc'")`, a nonexistent one
  `RuntimeError("bad xref")`; nothing is written on failure. Rust:
  `pdf_edit::TextOptions.oc`, `Shape::finish(.., oc)`, `insert_image_jpeg` /
  `insert_image_rgb(.., oc)`, `show_pdf_page(.., oc)`.
- **Optional-content usage dictionaries are evaluated.** Rendering and text
  extraction now honour an OCG's `/Usage /View /ViewState` (`/OFF` hides it
  unconditionally, even over a layer-panel override ON) and the active
  configuration's `/AS` usage-application entries (`/Event /View`, `/Category`
  containing `/View`): a listed OCG with `/ViewState /ON` is shown even when the
  configuration turns it OFF. `/Print` / `/Export` usage is ignored, and
  `get_ocgs()` / `layer_ui_configs()` / `ocg_state()` keep reporting the
  configuration state only, as PyMuPDF does. That `/AS` promotion is a
  deliberate divergence from MuPDF / PyMuPDF, which ignore `/AS` and hide the
  OCG (ISO 32000-1 §8.11.4.4; registered with the `/VE` / AllOn / AnyOff
  divergences in `docs/pymupdf-compat-findings.md`).
### Fixed

- **Line-level column-gutter splitting only happens when whitespace covers the
  gutter valley.** `detect_page_gutters` now returns the valley band
  `{lo, hi}` and `split_on_gutter` cuts a baseline run at it only when the
  run's own blank gap spans at least 0.8 of the valley width, so a merged
  `L1 + R1` line still splits into columns but a full-width running header
  whose ordinary inter-word spaces are far narrower than the valley is left
  whole (the large-font `is_heading` guard is unchanged). On govinfo Federal
  Register this cuts running-header fragmentation 530 → 247 pages and
  misplacement 64 → 24 / 2492 across the two reading-order changes (D4 alone:
  367 → 247 fragmented, 30 → 24 misplaced; both still above fitz's 0). Header
  words the old split broke apart (`JOURNAL OF CLIMATE` → `O F`) are intact
  again; a read-only multiset check over the 49 changed pages confirmed zero
  text gained or lost. New test `layout_e2e_006`.
- `Page.remove_rotation()` no longer raises `PdfUnsupportedError` on a rotated
  page that carries form widgets (it assigned the read-only `Widget.rect`).
  Widgets are rewritten through their annotation handle, and every annotation
  `/Rect` now moves by the content derotation matrix in PDF user space (the
  y-down PyMuPDF inverse was being applied to y-up rects, throwing 90°/270°
  annotations and links off the page; links were also transformed twice); a
  single-stream `/AP /N` gets its `/Matrix` composed with the same matrix so
  the appearance follows the content. Widget `/Rect` now matches PyMuPDF 1.28
  for 0°/90°/180° (PyMuPDF itself writes an off-page rect at 270°).
- **`apply_redactions()` kept the `'` and `"` operator semantics.** The content
  rewriter re-emitted both text-showing operators as a bare `TJ`, dropping the
  implicit `T*` line advance and, for `"`, the `aw` / `ac` word- and
  char-spacing operands, so on a page typeset with them every surviving line
  after the first `'` / `"` was drawn on the previous baseline with the wrong
  spacing (a fidelity defect, not a leak). Each `'` now expands to an explicit
  `T*` and each `"` to `aw Tw ac Tc T*` ahead of the rewritten (or dropped)
  show, on the mapped and the verbatim-font paths alike; surviving words match
  real PyMuPDF's redaction within 0.5 pt.
- `Page.get_text(..., clip=)` now honours `clip` in every Rust-backed mode
  (`text`, `dict`, `rawdict`, `words`, `blocks`, `json`, `rawjson`) and so does
  `Page.get_textpage(clip=)` / `Annot.get_text`: the `TextPage` is built clipped
  the way PyMuPDF does it — a character is kept when its bbox overlaps the clip,
  block / line / span geometry and numbering are rebuilt from the kept
  characters, `width`/`height` are the clip's, image blocks are cut to the
  overlap. As in PyMuPDF a supplied `textpage=` wins over `clip=`, `html` /
  `xhtml` / `xml` always cover the whole page, and `search_for(clip=)` no longer
  reports a needle that straddles the clip edge. Previously the clip was
  ignored and running headers survived a clipped extraction.
- **PaddleOCR Latin accuracy 0.839 → 0.990** (CJK 0.989 → 0.993, speed unchanged)
  on the 16-scan CJK+Latin benchmark (`docs/BENCHMARKS.md` §6) by pinning
  `ocrspine` `e810a9c`: the recognizer right-padded each height-48 crop to its
  64 px width bucket with black, which normalizes to `-1.0` and reads as ink to
  the CRNN (the BiLSTM then garbled the tail of Latin lines: `A1938` → `A19w`);
  it now pads with mid-gray (≈`0.0` after normalization, as PaddleOCR's
  `resize_norm_img` does). pdfspine only bridges `Pixmap → ocrspine`, so the
  change is the `rev` bump in `crates/pdf-ocr/Cargo.toml`; the clean-scan Latin
  test that was a strict `xfail` is now a plain regression assertion.
- **`layer_ui_configs()` parity fixes:** each row now carries `number` = its row
  index (PyMuPDF semantics), `/RBGroups` members report a `"radiobox"` type, and
  label rows report `locked: True`.

### Changed

- **Text block order under `sort=False` now follows page geometry, not
  content-stream paint order.** `get_text` in every mode (`text` / `dict` /
  `rawdict` / `json` / `rawjson` / `blocks`) and the reading-order `number`
  now emit text blocks by a geometric recursive XY-cut — bands top-to-bottom,
  columns left-to-right, a legal column cut always taking priority over a
  horizontal band cut, and a full-width spanning band split into rows so a
  running header sinks to the top of its columns and a footer to the bottom.
  All regions are atomic; they are no longer ordered by `seq`, and painting
  order survives only between same-baseline fragments **inside a single block**
  (region-internal line order still follows `seq`; that remaining step was
  measured and deferred). This is a **deliberate divergence** from PyMuPDF,
  whose default `get_text` keeps content-stream paint order with no geometric
  reordering (registered in `docs/pymupdf-compat-findings.md`); it keeps
  columns contiguous on multi-column, flipped-CTM and row-major-painted pages
  where paint order scrambles the reading order. Clean 7-document PMC order
  holds at 0.9600 (fitz 0.9605); EUR-Lex 40 rises to lev 0.9375 / order 0.9777
  (29 documents up, 3 down by ≤ 0.005); born-digital stays bit-identical.
  Tests: `readorder_009..012` added; `PYTEXT-010` now asserts
  `Right < Left < Bottom`, `PYTEXT-018` and `PYOCG-047` follow the geometric
  order; `partition_spanning`, `cut_spanning`, `regions_are_side_by_side`,
  `order_groups`, `root_column_cut` were removed and `cut_lines` no longer
  returns a bool. Design and the full 300-document attribution live in
  `docs/reading-order-root-cause.md`.
- **`get_ocgs()` / `layer_ui_configs()` / `ocg_state()` now report the active
  layer view** — the in-memory selected configuration + panel overrides —
  matching PyMuPDF's in-memory state, instead of only the on-disk default.
- **Conformance: the frozen 300-document corpus-diff manifest is usable again.**
  `32e6232` rewrote `fixtures/typeset/typeset-lo-slide.pdf`, so
  `conformance/corpus-diff/build_corpus.py --manifest` hard-failed on its stale
  sha256/size (1/300). `build_corpus.py` gained an explicit
  `--manifest OLD --refresh-stale --freeze NEW` path that re-hashes only the
  stale entries, keeps their old values as `previous_sha256` / `previous_size`,
  and writes a superseding manifest whose top-level `supersedes` names the old
  file and fingerprint. `glyph-geometry-2026-09-05b-manifest.json` is that
  derivative (fingerprint `6c7126de…`, 299 entries byte-identical); the original
  `…-2026-09-05-manifest.json` (fingerprint `87804b5a…`) is kept verbatim as the
  corpus the committed summary and the C–G reports refer to.

### Performance

- **Page rendering is faster on text- and clip-heavy pages, with byte-identical
  output.** Each distinct glyph's anti-aliased coverage mask is now rasterized once
  per page and blitted for every repeat (53–88% of glyph rasterizations on
  text-heavy pages were exact repeats), and the `q` / `Q` clip stack holds the
  device-size clip mask behind an `Arc` with copy-on-write, so a `save` that never
  modifies the clip no longer clones the whole buffer (≈136 MB of per-page mask
  clones removed on one 82-save page). Pixel output is unchanged.
- **`get_text("dict"/"rawdict")` geometry costs much less memory and time.** The
  0.7.0 glyph-geometry fields carried a large `rawdict` overhead (0.7.0 measured
  +49% retained peak RSS and +66% streamed time versus the pre-geometry baseline on
  the 118-page EUR-Lex sample). Sharing geometry floats per span, interning the dict
  keys, untracking the plain-float geometry tuples from CPython's cyclic GC, and
  building the tree straight from the `TextPage` model cut that to **+14.7% RSS /
  +45% time** (430.7 → 331.5 MiB) with byte-identical output (0 differences over the
  frozen 300-document text/dict/rawdict manifest).


## [0.7.1] — 2026-09-05

### Changed

- **Documentation-only release; PDF processing behavior is unchanged.**
  Synchronize the GitHub README and PyPI project description with the 0.7.0
  glyph-geometry fields, rendered versus declared font sizes, supported Python
  versions and wheel platforms, and current build requirements.
- State the dated text benchmark's aggregate mean differences precisely, retain
  the historical 0.7.0 release-gate counts, and mark the TATR quick-start call
  as optional.
- Clarify which corpus baseline manifests and aggregate summaries are tracked,
  and repair the coordinate-space tables in the English text-extraction guide
  and bundled Chinese API reference.

## [0.7.0] — 2026-09-05

### Added

- **Full glyph rendering geometry through `get_text`.** Structured spans
  (`dict`, `rawdict`, `json`, `rawjson`) expose `declared_size` (the original
  `Tf` operand), `rendered_size`, the device-space render `matrix`, source
  `text_matrix` and `ctm`, baseline `dir`, rotation-aware `quad`, and painting
  order `seq`. Raw characters expose `matrix`, `quad`, `rendered_size`, `seq`,
  and `synthetic`; lines add reading-order `number` and painting-order `seq`,
  and text blocks add `seq`.
- Reproducible corpus, ground-truth, performance, span-boundary, and size-parity
  reports with a trackable 300-document manifest in `conformance/`.

### Changed

- **Structured `span["size"]` now reports rendered font size**, matching the
  `sqrt(abs(det(matrix)))` rule, instead of the declared `Tf` operand. For
  example, `1 Tf` with a 12× text matrix now reports `size == rendered_size ==
  12.0` and `declared_size == 1.0`. Consumers needing the old structured value
  should use `declared_size`. HTML, XHTML, XML font-size attributes, and
  `get_texttrace()` retain their existing declared-size semantics. Span-level
  rendered size represents the first glyph; per-character `rendered_size`
  preserves variation within a span.
- **Visual span boundaries account for affine geometry and baseline changes.**
  Materially different transforms or baselines now split spans, while small
  within-span variation is tolerated. Text, words, and flattened character
  geometry are preserved on the fixed 1,887-page corpus. Some alphabetic and
  leader-dot runs consequently cross additional span boundaries.
- **XML character quads now carry the true glyph corners**, including rotated
  and sheared parallelograms, instead of axis-aligned bounding-box corners.

### Fixed

- SVG glyphs use their actual text rendering matrix, correcting scale and
  orientation under text matrices, CTMs, and horizontal scaling.
- Two-column correlation tables are read row by row.
- Rawdict conversion shares immutable keys and numeric values to reduce the
  memory cost of the expanded geometry without sharing mutable containers.
  Geometry remains unconditional: the measured optimized rawdict path still
  costs about 59% more streamed time and 49% more retained peak RSS than the
  pre-geometry baseline on the documented 118-page sample.

## [0.6.1] — 2026-09-03

### Fixed

- **Words split apart inside a tracked run.** The word-gap test now measures
  the part of the gap that `Tc` (and, on a space glyph, `Tw`) does *not*
  explain, instead of the raw distance between glyph cells. On a line laid out
  with letter-spacing, the tracking is already accounted for, so only the extra
  displacement from a `TJ` kern or an explicit move can open a word boundary.
  Every glyph carries the `Tc`/`Tw` share of its own advance as a user-space
  vector through `Tm · CTM`, so the correction stays exact under rotation,
  skew, `Tz` and vertical writing. On the 33 `0.1499 Tc` pages of the EUR-Lex
  32006L0112 corpus this keeps 61 words whole that PyMuPDF 1.27.2 breaks
  (`property`, `services`, `Definition`, `systems`, `Simplification`,
  `arrangements`, `transport`, …) with no regression in the other direction.
- **A synthesized word space now carries the cell it stands for** — the rect
  spanning the gap between the two glyphs — rather than a zero-width rect at
  the following glyph's origin. `get_text("rawdict")` and `get_text("words")`
  consumers that measure spaces see the same geometry as PyMuPDF.

### Changed

- **The line-level letter-spacing heuristic is gone.** Word gaps are now
  decided per glyph pair from the text state, with no statistics gathered over
  the line. The old mask inferred "this line is tracked" from the median
  measured gap, which misfired on pages that merely use large `TJ` kerns and
  no `Tc` at all — table-of-contents pages came back as
  `Originandscopeofrightofdeduction`. Against PyMuPDF over 300 documents /
  1885 pages, over-splits are unchanged at 334 while under-splits drop from
  394 to 332 (176 → 160 alphabetic).

### Added

- **`TEXT_INHIBIT_SPACES` is implemented.** The flag was exported but had no
  consumer; `get_text(..., flags=pdfspine.TEXT_INHIBIT_SPACES)` now suppresses
  synthesized word spaces and returns only whitespace that the content stream
  actually paints.

## [0.6.0] — 2026-09-02

### Added

- **Optional TATR (Table Transformer) vision table backend.**
  `page.find_tables(strategy="vision", backend="tatr", vision_options=...)`
  detects table regions and structure with Microsoft Table Transformer
  (pinned detection + v1.1-all structure checkpoints). The models only
  predict regions and structure; cell text always comes from pdfspine's
  native word coordinates (built-in OCR only when the page has no text
  layer). `Table` gains `confidence`, `source`, `text_source` and `metadata`
  properties. Ships in the new `[tatr]` extra (Pillow / torch / transformers,
  CPython 3.12–3.14 with OS/arch markers) — `[all]` now includes it; a bare
  install stays ML-free and `import pdfspine` never loads torch. The vendored
  MIT structure post-processing (microsoft/table-transformer @ 16d124f) is
  recorded in `THIRD-PARTY-NOTICES.md`. `conformance/gt/tables_diff.py` gains
  `--strategy vision` with detector P/R/F1 and GriTS (`TATR-001..009`).
- **Glyph-width fallback chain for simple fonts without `/Widths`** (`pdf-fonts`
  mapper, built once at font load): an embedded `/FontFile2` / `/FontFile3`
  program's `hmtx` / charstring advances → Core-14 AFM (now also covering
  WinAnsi 0x80–0x9F high punctuation, StandardEncoding quote glyphs, `fi` /
  `fl`, floating accents) → a `/Flags`-chosen standard substitute
  (FixedPitch → Courier, Serif → Times, else Helvetica; Bold / Italic from
  ForceBold / StemV / ItalicAngle / name) → `/MissingWidth`. Previously any
  non-Core-14 font without `/Widths` got zero-width cells, so per-glyph or
  per-word positioning read as word gaps or line breaks
  (`e x t r a c t i o n`, `Company’ s`). Truncated `/Widths` are deliberately
  not repaired (PyMuPDF parity). `WIDTHS-005..011`, `WORDS-019..022`.

### Fixed

- **Words and text now segment from the same source.** `get_text("words")`
  ran a second, purely spatial split with no letter-spacing awareness, so
  tracked headings (`0.15 Tc`, `3 Tc`) came back as one-letter words while
  `text` / `dict` / `blocks` kept them whole — 893 words-only over-splits in
  the 300-PDF differential. Word boundaries are now by construction identical
  to `to_text` split on whitespace (`WORDS-007..009`).
- **FontDescriptor `/Ascent` / `/Descent` sign normalised and degenerate
  cells rejected** (aligned with MuPDF): real corpora write `/Descent 250`,
  which halved the glyph cell, halved the word-gap threshold and synthesised
  spaces inside mildly kerned words; `rawdict` also reported a positive
  descender. A cell shorter than 0.5 × size falls through to `/FontBBox` and
  then the (800, −200) defaults (`TRM-005..009`, `WORDS-010`).
- **Word-gap threshold keyed on device-space font size instead of cell
  height** (`0.15 × size`, matching MuPDF's `SPACE_DIST`; was `0.2 ×` cell
  height, which collapsed to 0.1 × size for legal short cells like
  `/Ascent 500 /Descent 0`) (`WORDS-011..013`).
- **Letter-spacing mask only suppresses word gaps inside genuinely tracked
  runs.** Dot leaders (`. . . .`) and repeated punctuation no longer set the
  line's median gap, so TOC lines keep their real word gaps
  (`Originandscopeofrightofdeduction` → words); tracking at or above the
  word-gap threshold (EUR-Lex body text `0.15 Tc`) keeps kern-loosened pairs
  inside the word (`transpor t` → `transport`) (`WORDS-014..018`).
- **Never break a line between touching glyphs at a column gutter.** A gutter
  cut now requires real along-axis whitespace, so a one-string title painted
  across a table's columns is no longer shredded one character per line
  (`LIM\nITE\nD`, `Sche\ndule C`, `Mortalit\ny`); genuine two-column bodies
  still split column-major (`LAYOUT-E2E-003..005`).
- **Type3 `/FontMatrix` applied to glyph widths and vertical metrics** (ISO
  32000-1 §9.6.5). pdfTeX bitmap fonts (`FontMatrix [0.01204 …]`) had every
  cell 12× too narrow, turning `text extraction` into a line break or
  letter-by-letter words; a descriptor-less Type3 now derives its cell from
  its own `/FontBBox` (`WIDTHS-012..015`, `TRM-010/011`, `WORDS-023..025`).
- **Phantom whitespace glyphs dropped.** Word-generated letterheads paint
  empty paragraphs as `( ) Tj` on their own baselines; when such a space
  joined a neighbouring line and landed inside a word (`United Stat es`,
  `Washington ,`) it is now discarded unless it was painted in sequence with
  the line — real spaces, kerned-back footnote markers (`( 1 )`) and
  `-0.8 Tc` / `-1.5 Tw` spaces are untouched (`WORDS-026..028`).
- **Encrypted documents: authenticate before building the page list.** The
  page tree was computed eagerly before the empty-password auto-auth, so
  `/Pages` inside an object stream failed to decrypt, the reader silently fell
  back to an object-number scan and `doc[0]` returned the wrong physical page
  (page count still matched). Verified on 446 real-world reports: 94 shifted
  documents → 0, one 0-page document restored to its 14 pages
  (`DOC-CRYPT-004`).
- **PyMuPDF text-extraction parity pass** (b6c027a): `get_text("blocks")`
  segments blocks by baseline step (> 1.5 × effective size starts a block;
  dense table rows stay together) instead of returning page-sized blocks;
  Form XObjects start with the default text state and honour the inherited
  clip; rectangular clips drop boundary padding spaces; transformed-text
  baseline tolerance is measured in device space; `get_text("text",
  sort=True)` now really orders lines by (y, x) (`COMPAT-BLOCK-001..010`,
  `COMPAT-LINE-*`, `COMPAT-CLIP-SPACE-001..005`, `INTERP-FORM-006`,
  `PYTEXT-010`).
- `DOC-CRYPT-001/003` and `CONTENT-BLOCKS-002` re-pinned to the PyMuPDF
  semantics above; clippy / ruff-format drift from b6c027a resolved.

Corpus differential (300 PDFs / 1885 pages, PyMuPDF 1.27.2 oracle): word
over-splits relative to PyMuPDF fell from 1800 to 334 (pure-alpha 1187 → 83)
and under-splits from 1452 to 394; the remaining under-splits are dominated
by cases where PyMuPDF itself breaks a tracked word (`transpor t`) and
pdfspine deliberately keeps it whole. On the 30-document real-corpus
conformance report (`conformance/REPORT.md`), full-document Levenshtein
similarity vs PyMuPDF rose from mean 0.919 / median 0.938 to mean 0.961 /
median 0.993.

### Changed

- **Empty-user-password documents are authenticated on open** (PyMuPDF
  behaviour): `is_encrypted` stays `True`, but `needs_pass` is now `False`
  right after `open()` and `authenticate("")` is no longer required before
  reading pages.
- **Word-gap threshold is `0.15 × device font size`** (was `0.2 ×` cell
  height). Downstream code that tuned around the old, more conservative
  threshold may see additional (correct) word breaks on widely kerned runs.
- **`get_text("words")` is now whitespace-only segmentation** of the laid-out
  line; a run that `text` joins as one word is never split by `words`.
- **Tracked runs keep kern-loosened pairs together** even where PyMuPDF splits
  them (`transport` vs PyMuPDF `transpor t`): whole words win over strict
  oracle parity for this one case.
- `get_text("blocks")` granularity now follows PyMuPDF's line/paragraph
  blocks (see Fixed); consumers that relied on the old page-sized blocks
  will see many more, smaller blocks.
- Fonts without `/Widths` now measure by substitute or embedded metrics
  instead of `/MissingWidth` (default 0): `rawdict` / `words` bboxes for such
  fonts widen from zero-width cells to real advances.

### Security

- **tract bumped to 0.21.17 (`Cargo.lock` only) for RUSTSEC-2026-0217** —
  integer overflow in `tract-nnef`'s NNEF tensor parser (out-of-bounds read
  on model load), reachable through `tract-onnx` ← `ocrspine` ← `pdf-ocr`.
- **`deny.toml` ignores RUSTSEC-2026-0009** (`time` 0.3.41 stack-exhaustion
  DoS): the tract 0.21.16+ bump pins `time < 0.3.42` as a *build-only*
  dependency of `tract-linalg` (liquid templates in its build script); it
  never enters the runtime artifact. The ignore is to be removed once ocrspine
  moves to tract 0.22+.

## [0.5.0] — 2026-07-30

### Changed

- **Breaking: Python floor raised to 3.12.** `requires-python` is now
  `>=3.12` (previously `>=3.11`); CPython 3.11 is no longer a supported
  install target. The extension module still builds against the abi3-py311
  stable ABI (unchanged binary interface) — only the supported interpreter
  floor changed.

### Fixed

- **Table cell text follows visual order for mixed-style spans.**
  `Table.extract()` and `Table.to_markdown()` sorted a cell's words by exact
  bbox-center *y* before *x*, so spans sharing one visual line but differing in
  font size or baseline offset (a raised `New` badge, a lowered `*`) leaked
  their sub-point center differences into the order — e.g.
  `* (Group) Leading Organizational Resilience New` exported as
  `New (Group) Leading Organizational Resilience *`. Cell words are now grouped
  into visual lines by vertical proximity and re-sorted by *x* within each line
  (the grouping `Table.to_html()` already used), so all three exports agree on
  word order (`TABLES-REGR-005`).

### Added

- **Typed page-content API (pdfspine-original extension, not part of the
  fitz-compat surface / COMPAT.toml).** Four new `Page` methods return frozen
  dataclass value objects (new module `pdfspine.models`, re-exported at the
  top level) instead of raw dicts:
  - **`Page.content_blocks(sort=True)`** — the `get_text("dict", sort=...)`
    block sequence as `tuple[TextBlock | ImageBlock, ...]`, same order; image
    blocks keep the original encoded bytes + extension untouched (no OCR, no
    re-encoding; `image=None` when the payload is unavailable).
  - **`Page.link_annotations()`** — the external-URI subset of `get_links()`
    as `tuple[LinkAnnotation, ...]` (`uri` + `from` rect); GoTo/named links
    and malformed entries are skipped, never raising. Named
    `link_annotations` because `Page.links()` is the PyMuPDF-compatible
    `Link` iterator, which is unchanged.
  - **`Page.text_in_rect(rect, *, sort="visual")`** — visually ordered text
    of the spans whose bbox center lies inside `rect`: lines regrouped by
    y-band and ordered `(y0, x0)`, spans ordered by `x0`, a single space
    inserted on a clear horizontal gap, whitespace compressed.
  - **`Page.filled_rectangles(include_white=False)`** — the rectangular fill
    paths of `get_drawings()` (type `"f"`/`"fs"`, all items `("re", Rect)`)
    as `tuple[FilledRectangle, ...]` with the fill color; white fills dropped
    by default.

## [0.4.1] — 2026-07-20

### Added

- **Browser-ready HTML export.** New `Document.to_html()` combines each page's
  `Page.get_text("html")` fragment, in order, into a complete UTF-8 HTML5
  document. The safely escaped title falls back from PDF metadata to the input
  filename and then `PDF document`. `Document.save_html(path)` accepts
  `str` / `os.PathLike`, writes the same document as UTF-8, and follows the
  existing save convention by returning `None`.
- **Parity long-tail — four pure-Python symbols promoted from `deferred` to
  `implemented` (COMPAT.toml).** All expressible over existing pdfspine infra,
  each pinned against the PyMuPDF oracle (`python/tests/test_longtail13.py`):
  - **`Page.remove_rotation`** — bakes `/Rotate` into the content stream as a
    `cm` prefix, swaps the media box for 90°/270°, resets rotation to 0 and
    rewrites annotation / link / widget rects; returns the inverse derotation
    matrix (the identity when already upright). Derotation matrices and page
    geometry match fitz exactly for 0/90/180/270.
  - **`Page.refresh`** — re-syncs the page handle in place via `reload_page`
    (no-op for a parentless page).
  - **`Page.write_text`** — renders one or more `TextWriter` objects onto a
    page (direct draw for a single writer; `show_pdf_page` compose otherwise).
  - **`Document.insert_file`** — inserts an image / PDF source (Pixmap /
    Document / bytes / path) via the `image_to_pdf` + `insert_pdf` pipeline;
    genuinely non-image, non-PDF input raises `PdfUnsupportedError`.
  - COMPAT coverage 88.7% → 89.2% (`deferred` 21 → 17).
- **`Document.FormFonts`** — PyMuPDF read-only property returning the font
  resource key names in `/AcroForm /DR /Font` (e.g. `"Helv"`, without the
  leading slash); an empty / missing dict on a valid PDF → `[]`. Reads only, never
  creates. Promoted from `deferred` to `implemented`, pinned against the oracle in
  `python/tests/test_longtail14.py`. COMPAT coverage → 89.3% (`deferred` 17 → 16).

## [0.4.0] — 2026-07-13

### Added

- **Tab-stop advance in `pdf-typeset` (§10 TS-9 / docspine C-9).** A `\t` now
  advances the pen to the next tab stop instead of collapsing to a single
  space; the interval is Word's `defaultTabStop` (0.5 inch default) and is
  configurable via `Typesetter::set_tab_interval`. Post-tab text lands on the
  stop within 1 pt; justify never widens a tab; auto table-column measurement
  accounts for tab advances.
- **Public text-measurement API in `pdf-typeset` (§10 TS-10).** New
  `Typesetter::measure_blocks(blocks, width, wrap)` and
  `Typesetter::measure_text_box(spec)` report, without emitting a PDF, the
  laid-out line metrics (`LineMetrics { ascent, descent, height }`) plus total
  content height and natural width (`Measurement`) at a fixed width. They share
  the exact measure → wrap → line-box path the emitters run, so the reported
  height equals what `layout_text_box` / box-mode `layout_flow` actually lay
  out — pinned by tests. Unblocks consumer-side sizing: pptspine autofit,
  tables grown to content, docspine cell vertical alignment. The new
  `Measurement` / `LineMetrics` types are `#[non_exhaustive]`.
- **Table cell vertical anchoring in `pdf-typeset` (§10 TS-11).**
  `TableCell` gains `v_align: VAnchor` (default `Top`): a cell's content is
  offset within the finalized, content-driven row height for `Middle` / `Bottom`
  anchoring (docx `tcPr` `vAlign` / pptx cell `anchor`). Anchoring runs after
  the row height is fixed, so it never interferes with content-driven row
  growth.
- **Run-level hyperlinks in `pdf-typeset` (§10 TS-11).** `RunStyle` gains
  `link: Option<String>` (a target URI). The engine accumulates each linked
  run's real laid-out rectangles from the existing flow / text-box layout path
  and emits them as page `/Link` annotations (`/A << /S /URI >>`, borderless).
  Adjacent same-URI fragments merge into one rectangle per line; a run that
  wraps across lines yields one rectangle per line. Links ride the same
  translate / group-transform pipeline, so they land on the real glyphs inside
  boxed and table-cell text. A new `Op::Link` op carries the hot-zones.

### Fixed

- **Encryption read semantics now match PyMuPDF exactly (5 deviations, PRD-NEXT
  §5; re-adjudicated vs the pinned PyMuPDF 1.24.14 oracle).** For an encrypted
  `Document`: `is_encrypted` now means "still locked" (encrypted **and** not yet
  authenticated) and flips to `False` after the empty-password auto-auth or a
  successful `authenticate` — it is no longer permanently truthy just because a
  `/Encrypt` dict is present; `needs_pass` is now the stateless "empty password
  does not unlock" predicate (stays truthy after a real-password authenticate,
  like MuPDF `pdf_needs_password`); `permissions` returns `0` while locked (the
  `/P` flags once unlocked, `-4` unencrypted) instead of the raw `/P`;
  `metadata` returns `None` while locked instead of a decrypted-garbage dict;
  and `metadata["encryption"]` now carries the cipher suffix
  (`"Standard V2 R3 128-bit RC4"`, `"Standard V5 R6 256-bit AES"`) with the
  key-length correct for AES-256. Shaped at the PyMuPDF-compat boundary; the
  lower-level pdf-core/pdf-api explicit-auth Rust contract is unchanged.

## [0.3.0] — 2026-07-04

### Added

- **Shared PDF typesetting engine `pdf-typeset` (workspace crate; Phase A
  complete).** A deterministic, pure-Rust rich-text layout engine living in
  this repo (`crates/pdf-typeset`, with glyph-subsetting extensions in
  `pdf-fonts`): rich-text input model, fontdb-backed system-font resolution
  with a CJK substitution table, TTC face selection, usage-based TrueType
  glyph subsetting, flow layout with text boxes and preset geometry, glyph
  clipping, `srcRect` image cropping, `AtLeast` line spacing, list-label
  extensions, structured degradation warnings (`Custom` kinds), and a
  conformance test gate. It powers the sibling packages' faithful document
  exports — **pptspine 0.2.0 `.pptx → PDF`** and **docspine 0.2.0
  `.docx → PDF`** — which consume it as a pinned git dependency. The engine is
  workspace-internal: the `pdfspine` Python wheel surface is unchanged by this
  release (`markdown_to_pdf()` keeps its own `pdf-markdown` layout path).

## [0.2.0] — 2026-07-02

### Added

- **Markdown → PDF: new top-level `pdfspine.markdown_to_pdf()` (pdfspine
  original extension).** Renders CommonMark + GFM (tables, strikethrough, task
  lists) to a new PDF `Document` through a self-authored, deterministic
  pure-Rust layout engine (new `pdf-markdown` crate; `pulldown-cmark` parses,
  layout and drawing are in-house). This is **not** PyMuPDF's
  `Story` / `insert_htmlbox` HTML-CSS engine and is not part of the fitz-compat
  surface (`COMPAT.toml` does not list it). Covers headings H1–H6, paragraphs
  with bold / italic / inline-code / links (blue text, no annotation in v1),
  nested ordered / unordered / task lists, nested blockquotes, fenced code
  blocks (grey background, Courier), horizontal rules, GFM tables (measured
  column widths, bold header, row-by-row cross-page pagination) and images
  from local paths / `data:` URIs (JPEG passthrough, other formats decoded;
  **no network access ever**). Accepts Markdown text or a
  `.md` / `.markdown` / `.txt` / suffix-less file path (the file's parent
  becomes the image base directory). Options: page size (default A4), margins
  (default 72 pt), body font size (default 11 pt), `font=` (user TTF/OTF
  replacing body + headings) and `cjk_font=` (per-character fallback — without
  it CJK renders as `?`, see the docs); user fonts are embedded once,
  usage-subset. Deterministic: same input + options → identical PDF bytes.

## [0.0.6] — 2026-06-25

### Changed

- **Coordinate basis unified MediaBox → CropBox (corrective breaking).** The
  `page_transform` basis for the digital-text, vector and `get_drawings`
  channels (and, transitively, the line-strategy table finder) is now the
  **CropBox** instead of the MediaBox. On pages where `CropBox ≠ MediaBox` the
  device coordinates of digital text / vector paths / drawings / tables now share
  a single origin with the already-CropBox-based render, SVG and OCR channels,
  eliminating the cross-channel spatial offset. This is a **corrective breaking
  change** for the (uncommon) `CropBox ≠ MediaBox` pages only: extracted digital-
  text device coordinates there shift from a MediaBox basis to a CropBox basis, so
  any downstream consumer that relied on the old MediaBox-based coordinates must
  be updated. Pages with `CropBox == MediaBox` (the overwhelming majority) are
  byte-for-byte unaffected (`cropbox()` returns the MediaBox when `/CropBox` is
  absent). `get_cdrawings` keeps its raw user-space output unchanged.

### Packaging

- OCR models are no longer embedded in the `pdfspine` wheel: the ~28 MB PP-OCRv5
  ONNX weights now ship in the shared `ocrspine-models` data distribution, pulled
  in as a runtime dependency. `pip install pdfspine` still bundles OCR out of the
  box (the models are resolved automatically) while the wheel shrinks by ~28 MB.
  `ocrspine-models` must be published on PyPI before the first `pdfspine` release
  that depends on it.

### Tests

- Added cross-layer alignment tests on `CropBox ≠ MediaBox` pages, each with a
  negative control: digital-text device bbox vs render pixel position share a
  zero-crop-offset origin; `get_drawings` and `find_tables` device coordinates are
  pinned to the same CropBox origin; plus an API round-trip test
  (`derotation_matrix` exactly inverts the extracted bbox, including with
  `/Rotate`). Adjusted the `COORD-ROT-MEDIABOX` case to `COORD-ROT-CROPBOX`
  (CropBox origin baked into the transform).

## [0.1.0] — 2026-06-21

The first public release. The local/dev workspace version is `0.0.0`; the
published wheel's version is set from the `v0.1.0` git tag at build time.

### Added

- **PDF core (`pdf-core`):** lexer/tokenizer, object model and serializer;
  stream filters, predictors and a decode dispatcher; xref machinery with a
  lazy-access `DocumentStore`; malformed-PDF repair/reconstruction; PDF writer
  with full and incremental save, object-edit ChangeSets and garbage collection;
  page tree with a `Document`/`Page` facade.
- **Encryption (`pdf-crypto`):** Standard Security Handler read for revisions
  R2–R6; encrypted-write support.
- **Fonts (`pdf-fonts`):** font mapping (code → Unicode, code → width),
  Core-14 AFM widths, and predefined CJK CMaps for CID → Unicode extraction.
- **Text (`pdf-text`):** content-stream interpreter producing positioned glyphs,
  layout reconstruction into a PyMuPDF-shaped `TextPage`, `get_text` serializers
  with `TEXTFLAGS`, search, inventory, UAX#9 bidi reordering for RTL/Arabic, and
  Kangxi-radical CJK folding for compatibility ideographs.
- **Editing (`pdf-edit`):** content insertion with font embedding, the
  annotation family with `/AP` appearance streams, AcroForm forms and the
  `Widget` API, destructive multi-surface redaction, `get_drawings`, page
  operations, `insert_pdf` merge, metadata/TOC/links/PageLabels, and embedded
  files with scrub/bake.
- **Images (`pdf-image`):** DCT / CCITT / JBIG2 / JPX image-XObject decoders,
  `Pixmap`, `get_pixmap`, `extract_image`, an image-document loader and
  `convert_to_pdf`.
- **Rendering (`pdf-render`):** vector path rasterization (fill/stroke/clip/
  blend) on a `Canvas`, text glyph rendering (ttf-parser outlines via
  tiny-skia, including Type3 CharProc recursion and bare-CFF / CID-keyed CFF
  parsing), image compositing, axial/radial shadings, full-page rendering to
  `get_pixmap` via a `DisplayList`, and standalone SVG export. Indexed /
  Separation / DeviceN colorspaces and `/Decode` arrays render (pixel-exact vs
  fitz on synthetic cases).
- **Tables & layers:** `find_tables` (line and text strategies) with merged-cell
  detection and `Table.to_html()`; Optional Content Groups (OCG / layers)
  read and write.
- **OCR (`pdf-ocr`):** a pluggable `OcrEngine` with a Tesseract adapter and a
  pure-Rust PaddleOCR engine (PP-OCRv5 via `tract`, with embedded models),
  Python-selectable, feeding an end-to-end searchable-sandwich PDF pipeline.
  Includes a CJK-scan accuracy benchmark and rotated-text detection.
- **Python API & compat:** PyO3 bindings, module-level constants and helper
  functions, and an **opt-in** `fitz`/`pymupdf` compatibility shim — importable
  as `import pdfspine.fitz as fitz`, or registered under the global `fitz` /
  `pymupdf` names via `pdfspine.install_fitz_shim()`. A default install is
  collision-safe and does not claim the global names.
- **CLI:** `pdfspine info / text / render / merge / split / pages / images / toc`.
- **Conformance harness:** an objective ground-truth accuracy harness
  (`conformance/gt/`) scoring pdfspine vs fitz vs pdfminer against shipped
  ground truth, plus rendering, table-extraction, CJK, multilingual (EUR-Lex),
  GovInfo domain-breadth and GovDocs1 robustness differentials. The `COMPAT.toml`
  disposition matrix and `compat-symbol-guard` track API parity (currently
  **88.7%**, 682 / 769 of the PyMuPDF 1.24 public API implemented and tested;
  21 deferred, 66 out-of-scope).
- **API parity push (+29 symbols to 88.7%):** a
  Page/Document/Annot/Widget/Shape/TextPage batch added +29 PyMuPDF symbols
  (84.7% → 88.4%), then `Font.buffer` / `Font.glyph_bbox` backed by the real
  `/FontFile*` program (Font class 22/23) brought parity to **88.7%**
  (682/769). See `PARITY.md`.
- **Font fallback & embedded programs:** non-embedded standard-14 fonts now fall
  back to the OFL Liberation families (no more blank body text), and embedded
  **Type1** programs (`/FontFile`, PFB/PFA) rasterize via their charstrings.
- **Full API reference:** the complete public surface is documented via
  mkdocstrings (307/307 symbols).
- **OCR distribution:** the published `pdfspine` wheel compiles OCR in but embeds
  **no models** (lean base wheel); the ~16 MB PP-OCRv5 models ship as a separate
  `pdfspine-ocr-models` data distribution pulled in by the `[ocr]` extra
  (`pip install pdfspine[ocr]`), resolved offline at runtime via
  `PDFSPINE_OCR_MODELS` → companion → in-repo dev fallback (no download).

### Changed

- Renamed the project from `oxide-pdf` (originally `oxipdf`) to **pdfspine**,
  joining the `spine` family of framework-free backend engines.
- Made the `fitz` / `pymupdf` shim opt-in so a default install coexists with a
  real PyMuPDF rather than claiming the global import names.
- Release posture: pdfspine is Python-first; the Rust crates are reserved on
  crates.io only and ship with `publish = false`.

### Fixed

- **Multi-column reading order** — verified at fitz parity against fresh ground
  truth: born-digital column corpus `order` 0.996 (jaccard 0.965, dead-even with
  fitz) and PMC scientific corpus `order` 0.965 mean / 0.995 median (fitz
  0.975 / 0.997). See `docs/BENCHMARKS.md`.
- UAX#9 bidi reordering for RTL lines — Arabic text extraction is now
  byte-perfect and beats fitz on RTL.
- Resolved CID-keyed CFF glyphs via charset (un-blanked CIDFontType0C text).
- Corrected CCITT / JBIG2 1-bpc polarity (un-inverted scanned pages).
- Replaced committed absolute paths under the pre-rename
  `/workspace/pypdf` working tree with repo-relative references so the
  conformance harness resolves corpora after the folder rename.

### Performance

- Cached font programs by `ObjRef`, making rendering ~1.74× faster; open is
  ~1.26× and text extraction ~2.75× faster than fitz in the bundled benchmark.
- OCR `recognize()` runs its per-box loop with a rayon `par_iter` (indexed
  collect → byte-identical output): **3.49× faster** on a 42-box page (16 cores,
  2858 ms → 819 ms). `rayon` is a feature-gated (`paddle-ocr`) optional dep and
  is not in the lean base wheel.

[Unreleased]: https://github.com/VoldemortGin/pdfspine/compare/v0.12.0...HEAD
[0.12.0]: https://github.com/VoldemortGin/pdfspine/compare/v0.11.2...v0.12.0
[0.11.2]: https://github.com/VoldemortGin/pdfspine/compare/v0.11.1...v0.11.2
[0.11.1]: https://github.com/VoldemortGin/pdfspine/compare/v0.11.0...v0.11.1
[0.11.0]: https://github.com/VoldemortGin/pdfspine/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/VoldemortGin/pdfspine/compare/v0.9.1...v0.10.0
[0.9.1]: https://github.com/VoldemortGin/pdfspine/compare/v0.9.0...v0.9.1
[0.9.0]: https://github.com/VoldemortGin/pdfspine/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/VoldemortGin/pdfspine/compare/v0.7.1...v0.8.0
[0.7.1]: https://github.com/VoldemortGin/pdfspine/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/VoldemortGin/pdfspine/compare/v0.6.1...v0.7.0
[0.6.1]: https://github.com/VoldemortGin/pdfspine/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/VoldemortGin/pdfspine/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/VoldemortGin/pdfspine/compare/v0.4.1...v0.5.0
[0.4.1]: https://github.com/VoldemortGin/pdfspine/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/VoldemortGin/pdfspine/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/VoldemortGin/pdfspine/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/VoldemortGin/pdfspine/compare/v0.1.2...v0.2.0
[0.0.6]: https://github.com/VoldemortGin/pdfspine/compare/v0.0.5...v0.0.6
[0.1.0]: https://github.com/VoldemortGin/pdfspine/releases/tag/v0.1.0
