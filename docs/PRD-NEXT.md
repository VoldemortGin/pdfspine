# PRD-NEXT — Remaining Work Roadmap (live restart entry)

> **Use this file first when resuming pdfspine.** This top section (§0) is the
> current checkpoint as of **2026-09-10**, rewritten as a from-zero-context
> start-here guide for the next agent. It supersedes the 2026-09-09 checkpoint
> (reading order stage 3 + D4 is now merged) and every earlier snapshot. The
> dated completion records are preserved below under **History**, and the
> original phased roadmap in **§1–§10**; neither overrides this queue.

## 0. Start here (2026-09-10)

### Repository facts

- **Repository:** `/Users/linhan/startup/spine/pdfspine`, branch `main`.
  The reading-order follow-up below started at **`93298af`** (the 2026-09-10
  backlog update); SECCI started at **`3faa62d`**, and the conservative FR
  header increment at **`b0414f7`**, and the PMC float / dropped-initial
  increment at **`9223553`**. Use the log
  for the current post-fix HEAD; clean up only the completed item's branch /
  worktree, preserving other active tasks. Inspect with
  `git -C /Users/linhan/startup/spine/pdfspine log --oneline --first-parent -6`
  and `git -C /Users/linhan/startup/spine/pdfspine worktree list`.
- **Released vs unreleased.** The published release is **`v0.12.2`** (annotated
  tag at commit `da295c5`, 2026-11-03; release run `41770686471`, published via
  PyPI Trusted Publishing / OIDC; on PyPI as `pdfspine` 0.12.2 — **6 files**:
  five cp311-abi3 wheels [macOS x86_64/arm64, manylinux x86_64/aarch64,
  win_amd64] + sdist; plus a GitHub Release `v0.12.2`). Before it,
  **`v0.12.1`** (annotated tag at commit `195b233`, 2026-11-03; release run
  `41616629747`; GitHub Release `v0.12.1`) followed
  **`v0.12.0`** (annotated tag at commit `972e38c`, 2026-10-03; release run
  `37115668323`; GitHub Release `v0.12.0`) folded the never-tagged 0.11.3 CJK
  fix and every post-0.11.2 merge listed under "Published state" below, on top
  of **`v0.11.2`** (annotated
  tag at commit `78a64d6`, 2026-09-24; release run `35970760425`; GitHub
  Release `v0.11.2`), a bug-fix release
  on top of **`v0.11.1`** (tag `4dd50bd`, 2026-09-23; release run
  `35836561369`; GitHub Release `v0.11.1`), which fixed the `engine="paddle"`
  OCR sort panic (`ocrspine` bumped to `041958a`; engine panics become
  `PdfUnsupportedError`), itself on top of **`v0.11.0`** (tag `5a1f22e`,
  2026-09-19; PyPI + tag only, **no GitHub Release**), which added
  `Page.get_paint_profile()`, itself on top of **`v0.10.0`** (tag `f48854b`,
  2026-09-18; GitHub Release `v0.10.0`), which added typed `Table.slots` /
  `Table.origin_cells`. 0.11.2 switches the remaining float sort comparators
  (table, Markdown, typeset) from `partial_cmp` to `total_cmp` (ADR 0006), so a
  NaN coordinate no longer panics the sort; finite-input output is unchanged.
  Coverage is unchanged at 703/769 (91.4%). The earlier **`v0.9.1`** (tag
  `e34de54`, 2026-09-16; release run `35067501343`) was a packaging / CI
  follow-up to **`v0.9.0`** (tag `b0c995f`, 2026-09-15): the `test` extra
  declares `Pillow` and `numpy`,
  vendored sources are checked out byte-exact (`vendor/** -text`) so the
  supply-chain checksum holds on Windows `core.autocrlf` checkouts, and the CI
  pytest matrix + unified quality-gate job install the optional image deps. The
  v0.9.0 base it ships on top of carried the full post-0.8.0 slate:
  `ReplayDevice` + typed `for_textpage`/`for_pixmap` replay targets, `Pixmap.warp`,
  `Page.insert_font`, `Tools.set_subset_fontnames`, annotation appearance-text
  extraction + `set_annot_stem` IDs, DisplayList resource revisions (plus the
  `get_displaylist(annots=True)` appearance fix), glyph mask rendering, the
  `pdf-typeset` paragraph connections / dash pairs / solid borders / signed
  spacing / resolved script placement work, and the reading-order fixes (PMC
  caption + dropped initial, SECCI label/value, fragmented running headers,
  full-width-title columns) plus Adobe RGB JPEG rendering, OCG Intent
  visibility, the documentation validation baselines and the TableFormer /
  FinTabNet evaluation adapters. Each release is captured under its own `CHANGELOG.md`
  heading, from `## [0.12.2] — 2026-11-03` back to the 0.9.0 slate under
  `## [0.9.0] — 2026-09-15`.
- **Published state (baseline `v0.12.2`, checked 2026-11-03).** `main` is at or
  just past the `v0.12.2` baseline (`da295c5`); there is **no `v0.11.3` tag**
  (that version was folded into 0.12.0) and nothing on PyPI beyond 0.12.2.
  - **0.12.2 — published 2026-11-03.** `00708b4` (`to_markdown`
    `reading_order="auto"`: PP-DocLayoutV3 region partition + XY-cut region
    ordering + engine line order inside each region + orphan attachment +
    abandon-region removal; a 24-page complex Chinese layout evaluation scored
    21/3/0 vs engine 18/1/5, recorded in the 2026-11-03 section of
    `docs/reading-order-root-cause.md`), `ccaa955` (release prepare) and
    `da295c5` (the tagged commit: `get_text("dict"/"rawdict"/"blocks")` and
    `content_blocks` accept `reading_order`, with public keys `layout_region`
    / `layout_label` / `layout_title`). Tag `v0.12.2` (`da295c5`, annotated tag
    object `a5ef201`), PyPI upload (6 files, release run `41770686471`) and the
    GitHub Release are done; the published hashes were recorded in a follow-up
    commit after the tag. Coverage is unchanged at 703/769 (91.4%) — the
    additions are pdfspine-own extensions, not PyMuPDF symbols.
  - **0.12.1 — published 2026-11-03.** Two feature/fix batches plus release
    prepare: `511025d` (`classify_page` inherits page-tree `/Resources` in
    image-only classification; new `Page.get_text_layer_profile()`), `3e70030`
    (`to_markdown()` uses the engine reading order with `sort=False`, plus
    `table_format` and `ocr="auto"`; a `garbled` text-layer kind; new
    `Document.get_text_layer_report()`), version preparation `320546c`
    (`Cargo.toml` / `Cargo.lock` / `CHANGELOG.md` at 0.12.1) and the clippy fix
    `195b233` (the tagged commit). Tag `v0.12.1` (`195b233`, annotated tag
    object `8a44350`), PyPI upload (6 files, release run `41616629747`) and the
    GitHub Release are done; the published hashes in this section, `PARITY.md`,
    `docs/index.md` and `docs/validation-baselines.md` were recorded in a
    follow-up commit after the tag. Coverage is unchanged at 703/769 (91.4%).
  - **0.12.0 — published 2026-10-03.** The release-prepare commit
    folds the unreleased 0.11.3 and everything listed below into one release:
    `Cargo.toml` / `Cargo.lock` are at `0.12.0`, `CHANGELOG.md` has
    `## [0.12.0] — 2026-10-03` (the 0.11.3 CJK fix sits under its `### Fixed`;
    the `[0.11.3]` heading is removed, since that version was never tagged), and
    `README.md` names v0.12.0 as published. Tag `v0.12.0` (`972e38c`), PyPI
    upload (6 files, release run `37115668323`) and the GitHub Release are done;
    the published hashes in this section, `PARITY.md`, `docs/index.md` and
    `docs/validation-baselines.md` were recorded in a follow-up commit after
    the tag, as for earlier releases.
  - **0.11.3 — versioned but never released (folded into 0.12.0).** `473553f` (2026-09-25,
    `fix(fonts): map Identity-H CJK CIDs via CIDSystemInfo collection (v0.11.3)`)
    bumped `Cargo.toml` to `0.11.3` and added `## [0.11.3] — 2026-09-25` to
    `CHANGELOG.md`; the tag / PyPI / GitHub Release step has not been done, so
    `README.md` and `docs/index.md` described **v0.11.2** as the published release
    until 0.12.0 shipped; the fix is now part of 0.12.0.
  - **2026-10-02 feature merges (released in 0.12.0).** Dashed / nonzero-space paragraph
    connection separators (`feat/typeset-connection-dash-space`, `05f02b5`) and
    the recursive XY-cut ONNX reading-order fallback
    (`feat/onnx-xycut-reading-order`, `93b3270`); see `CHANGELOG.md`
    `## [Unreleased]`. Both shipped in 0.12.0.
  - **2026-09-26 branch-merge sweep.** Old branches were merged into `main` in one
    pass (merge commits below); their user-visible changes shipped in 0.12.0
    (see `CHANGELOG.md` `## [0.12.0]`; each symbol was absent from `v0.11.2`):
    transparency rendering (groups, soft masks, 16 blend modes) and image / mask /
    shading clip — `1ae7bc6`; native `Pixmap` JPEG output (`jpg_quality`) —
    `9e42eda`; rendering panic containment at `pdf-render` entry points
    (ADR 0006) — `11118f3`; ONNX table cell post-processing
    (`merge_symbol_columns`, `strip_dot_leaders`, `ONNX-016`–`ONNX-020`) —
    `ade2adf`; Python 3.11 support (`requires-python >=3.11`) — `f22893c`;
    table-structure evaluation harness (GriTS / TEDS-Struct / cell-F1,
    `gold-crop` mode, `skip_layout`) — `4e4bd94`, followed by strictness fixes
    `d11a845`, `e5f1f55`, `fe8a0c9`, `6e00275`. History-only merges with no
    shipped change: `d317642` (visual-run), `25b03bf` (inhibit-spaces),
    `afe21a6` (pre-3.12 backup), `7b4f62f` (reading-order stage 3 history),
    `c1b1552` (archived OCG research handoff).
- **Gate.** `./ci.sh` runs `scripts/quality_gate.py`, phases in order
  `rust → extension → python → drift → artifacts`. The `extension` phase
  fingerprints `crates/**`, `vendor/**`, `Cargo.toml`, `Cargo.lock`, `pyproject.toml` and
  `rust-toolchain*` against `.gate/extension.stamp` and runs
  `maturin develop --release` on any mismatch before pytest (opt out with
  `--skip-extension-check` or `PDFSPINE_GATE_SKIP_EXTENSION=1`); the `artifacts`
  phase does a full `maturin build --release`. So after any Rust change the gate
  rebuilds the extension for you — no manual `maturin develop` before pushing.
  The **pre-push hook** (`.githooks/pre-push`, wired via
  `git config core.hooksPath`) runs the whole gate; run it with
  `PATH="$PWD/.venv/bin:$PATH" TMPDIR=/Volumes/ExternalSSD/tmp` and `nohup` it —
  the full release build is slow and has been SIGKILLed under concurrent load.
- **Environment.** `.venv` holds the toolchain the gate expects — `maturin`,
  `ruff` **0.14.14**, `mypy`, `pytest`; the oracle venv **`.venv-oracle`** has
  **PyMuPDF 1.28.2** (`import fitz` there is the real library). `target/` is a
  symlink to `/Volumes/Cargo/target/pdfspine` (`/target` is gitignored); the
  internal disk is tight, so keep temporary build dirs on the external SSD
  (`TMPDIR=/Volumes/ExternalSSD/tmp`).
- **Corpora & scoring assets (gitignored, not in the repo).** Bench / GT corpora
  live in `fixtures/corpus` and `conformance/gt/corpus-*`. The reading-order
  scoring assets (variant wheels, `summarize.py`, `ro_compare.py`, digests,
  `attribution-v1.md`) are in **`/Volumes/ExternalSSD/tmp/ro34/`** (present on
  this machine). **The worktree paths baked into those scripts are stale** —
  repoint them to this main checkout before reuse.
- **Docs status split.** `PRD.md` is the **frozen v1 scope/history** doc and is
  intentionally *not* updated for post-v1 features; its old Deferred markers
  are historical, not current status. This file (`PRD-NEXT.md` §0) is the live
  queue. Per-symbol
  disposition lives only in `COMPAT.toml`, generated from
  `scripts/_compat_catalog.py` — **never hand-edit `COMPAT.toml`**.

### Read in this order

1. **This §0** — the backlog and working rules below, then the **History**
   section for what each recent branch actually changed.
2. `CHANGELOG.md` `## [0.8.0] — 2026-09-10` — the surface shipped in 0.8.0;
   `[Unreleased]` records the subsequent reading-order band fix.
3. `docs/reading-order-root-cause.md`, the **2026-09-09** section (the
   base/V1/V2/V3/V4 variant table, the stage-3 attribution, "阶段 4 数据与放弃
   理由", and "后续该修") — required before touching reading order.
4. `docs/RELEASE-PYPI.md` + `.github/workflows/release.yml` +
   `scripts/release-local.sh` — the real release runbook (backlog item 0).
5. `docs/PRD-NEXT.md` §4–§6 (below) — the P0–P4 task index; of these only the
   **P3-6** table-structure row is still open.
6. `conformance/COVERAGE-REPORT.md`, `conformance/BENCH.md` +
   `conformance/gt/RENDER-REPORT.md`, and `docs/BENCHMARKS.md` §5–§6 — only the
   parts a backlog item cites (render cost, OCR Latin, coverage baseline).
7. `docs/spine-family.md` §7 — cross-repo maintenance rules (see Working rules).

### Next-phase backlog

> Ordered by payoff. Each item is **Goal · Why/evidence · Where · Acceptance ·
> Size (S/M/L)**. One branch per item; merge back `--no-ff`; update this §0 and
> `CHANGELOG.md` as each lands. Nothing already merged (see **History**) is
> repeated here. All numbers below trace to a repo file or a command noted
> inline; re-derive anything marked "verify with `…`".

- [x] **0. Cut release `v0.8.0`.** ✅ **Done (2026-09-10).** Archived
  `[Unreleased]` → `## [0.8.0] — 2026-09-10`, bumped to 0.8.0, and pushed tag
  `v0.8.0` @ `f1f6ab4` (`chore(release): prepare v0.8.0`), which drove
  `.github/workflows/release.yml` (run `34453113446`, green) to build the
  abi3-py311 wheel matrix + sdist and publish to PyPI via the **`PYPI_API_TOKEN`**
  secret — PyPI now shows 0.8.0 (6 files). The GitHub Release was then created by
  hand with `gh release create v0.8.0` attaching the CI artifacts. *Snag & fix:*
  the local pre-push gate PASSED, but it ran >10 min and GitHub dropped the idle
  SSH connection mid-transfer, so the `push` failed; the same already-gated
  commit was re-pushed with `--no-verify`.
  **The next open backlog item is #3.**

- [x] **Cut release `v0.12.2`** — annotated tag `v0.12.2` at `da295c5` (2026-11-03); release run `41770686471` (Trusted Publishing / OIDC); on PyPI (6 files) + GitHub Release `v0.12.2`.
- [x] **Cut release `v0.12.1`** — annotated tag `v0.12.1` at `195b233` (2026-11-03); release run `41616629747` (Trusted Publishing / OIDC); on PyPI (6 files) + GitHub Release `v0.12.1`.
- [x] **Cut release `v0.12.0`** — annotated tag `v0.12.0` at `972e38c` (2026-10-03); release run `37115668323` (Trusted Publishing / OIDC); on PyPI (6 files) + GitHub Release `v0.12.0`.
- [x] **Cut release `v0.11.2`** — annotated tag `v0.11.2` at `78a64d6` (2026-09-24); release run `35970760425` (Trusted Publishing / OIDC); on PyPI (6 files) + GitHub Release `v0.11.2`.

- [x] **Cut release `v0.11.1`** — annotated tag `v0.11.1` at `4dd50bd` (2026-09-23); release run `35836561369` (Trusted Publishing / OIDC); on PyPI (6 files) + GitHub Release `v0.11.1`. (`v0.11.0` at `5a1f22e`, 2026-09-19, shipped to PyPI with a tag but no GitHub Release.)

- [x] **Cut release `v0.9.1`** — annotated tag `v0.9.1` at `e34de54` (2026-09-16); release run `35067501343`; on PyPI (6 files) + GitHub Release `v0.9.1`.

- [x] **Cut release `v0.9.0`** — annotated tag `v0.9.0` at `b0c995f` (2026-09-15); release run `35051374064`; on PyPI (6 files) + GitHub Release `v0.9.0`.

- [x] **1. Reading-order follow-ups — done (2026-09-10, conservative increments).**
  All four sub-items are complete within the scopes below.
  - *Goal:* close the four residual reading-order gaps left after stage 3 + D4.
  - *Why / evidence:* `docs/reading-order-root-cause.md` "后续该修" + the variant
    table. The hard bars are met at HEAD (PMC 7 order 0.9605 vs fitz 0.9605;
    EUR-Lex 40 lev 0.9392 / order 0.9794; FR misplaced 22/2493 vs fitz 64/2517;
    FR fragmented 82 pages vs fitz 0). All four target increments are complete; form/header edge cases and
    ambiguous multi-paragraph captions remain explicit future refinements.
  - *Where:* `crates/pdf-text/src/layout.rs` — `find_column_cut`, `cut_lines`,
    `emit_column_cut` / `SPANNING_BANDS_PARTITION_ROWS`, `group_blocks_columned`,
    `detect_page_gutters` / `split_on_gutter`.
  - *Sub-items, by payoff:*
    1. **Guard the R3/R4 horizontal band cut — done (2026-09-10).**
       The reproduced failure was the fallback `split_y_bands` sweep: a title
       prevented the whole-page column cut, then a shared paragraph gap split
       a continuous two-column body into independently emitted bands. Adjacent
       bands now coalesce only when each and their union have a clean,
       non-nested two-column cut, each side has at least two body-width lines,
       and every line retains its column assignment.
       Titles / spanning captions and incompatible column structures remain
       boundaries; spanning-band and in-region `seq` semantics are unchanged.
       This fixes `32013R0575_EL p0` and the same DE/PL cover-page interleave.
       FR output is unchanged (24 misplaced / 2493 detected header pages,
       247 fragmented; the old 2492 was the historical base/V1 join count).
       Evidence and the final corpus/gate run are in the **2026-09-10** section
       of `docs/reading-order-root-cause.md`.
    2. **SECCI label/value form detection — done (2026-09-10, conservative).**
       Legal column-cut regions with at least two textual bracketed field
       placeholders and repeated label/value baseline alignment now emit
       complete left cells followed by their right values in geometric row
       order, independent of which column was painted first. Value starts also
       separate tightly adjacent labels; multi-line values and visibly empty
       rows are retained. Numeric citations / empty checkboxes and ordinary
       sparse prose do not count as field placeholders. This improves the
       targeted `32008L0048_EL p21–26` / `_BG p22/p24` and corresponding DE/PL
       form pages. Regions with fewer than two placeholders remain unchanged
       (including the upper portion of EL p22); this is not general-purpose
       form inference. EL p26 still groups the address label with following
       empty contact fields, so its address value is not yet immediately after
       the address alone. A future row-boundary refinement must handle these
       residuals without guessing empty rows that have no geometric boundary.
       Final full-document corpus and gate evidence is in the
       **SECCI label/value** section of `docs/reading-order-root-cause.md`.
    3. **D4 isolated header de-fragmentation — done (2026-09-10, conservative).**
       Recover complete same-baseline running-header lines from original glyphs
       after the original line geometry has finished region / XY-cut ordering.
       Only an isolated top horizontal run bridging a body gutter qualifies;
       repeated narrow columns / table starts retain their boundaries. Complete
       painted-character provenance must match before consuming each fragment.
       This fixes the full header on FR-2026-01-07 p62/p67/p88 and reduces
       fragmented pages **247 → 82**, with misplaced **24 → 22**. The remaining
       82 fragmented pages stay unchanged when safe identification fails.
       All 2551 FR pages retain identical bbox/text/relative order for blocks
       with y0 > 60pt; previously exposed cross-column sentence interruptions
       are restored. EUR-Lex 40/3365 pages and the 300-document prefix digest
       are unchanged. Actual GT worker inputs for EUR-Lex/born are byte-identical
       to `secci-final`, so their validated scores are reused rather than claimed
       as a new full GT run; PMC is freshly rescored and unchanged. Full evidence
       and gate results are in the **FR 孤立刊头** section of the root-cause report.
    4. **PMC float captions and dropped initials — done (2026-09-10).**
       Wide image-anchored numbered captions now move as complete original
       blocks after the surrounding prose, without feeding repaired geometry
       back into XY-cut. Style / spacing boundaries exclude page furniture;
       ambiguous neighboring paragraphs reject the entire proposed move.
       A solitary enlarged initial wrapping three aligned rows no longer
       bridges their baselines; its original glyph rejoins the first row,
       retaining explicit spaces and excluding multi-letter large headings.
       PMC 7 order reaches **0.9605**, with **PMC212689 0.7495** (targets
       0.9605 / 0.749). Only this document's p0/p3 change; the other six PMC
       documents keep all scored metrics. The p3 four-block figure caption
       moves intact; pre-existing footer positions are retained, so this does
       not claim literal prose adjacency after removing every kind of float.
       FR 2551 pages and EUR-Lex 3365 pages remain block-identical to their
       latest validated baselines; born six full texts are byte-identical.
       These are conservative geometric rules, not general caption or formula
       semantics. Evidence: **PMC 图注与首字下沉** in the root-cause report.
  - *Stage-4 caveat:* if the in-region geometric line order is retried, add a
    **"no side-by-side columns inside the region" guard first** (two rows at the
    same y with disjoint x → fall back to `seq`); without it V3 broke the
    2-column born docs and PMC (see History; commit `90de9c5` removed, local tag
    `ro-stage4-dropped`).
  - *Acceptance:* each sub-item keeps every hard bar met (PMC order ≥ 0.9600,
    PMC212689 ≥ 0.7456, EUR-Lex lev ≥ 0.9372 / order ≥ 0.9773, born bit-identical,
    FR misplaced ≤ 24) and nets an improvement on its target; new `layout_e2e_*`
    tests; re-score with `/Volumes/ExternalSSD/tmp/ro34/summarize.py <tagA> <tagB>`.
  - *Size:* **L**.

- [x] **2. govdocs1-00074 near-blank render — done (2026-09-10).**
  `pdf-image` now chooses JPEG output from the SOF component count. The header
  probe had temporarily classified three-component Adobe APP14 RGB as CMYK,
  causing decode failure and silently skipped image strips. The public render
  facade now sends multi-image scans to the full-page renderer instead of
  returning only the first native image; a two-strip regression checks page
  bounds and both images at 72/144 dpi. Real p0 SSIM rises
  **0.2654 → 0.9960**. Of the historical 43 render samples, **35** remain on
  disk; the other **34 available outputs are byte-identical**, with no regression.
  Eight historical PDFs are missing and official recovery requests fail TLS;
  this is not a complete 43-document rerun. P1-3's three committed references
  pass (>0.9997). Clean-room codec/render regressions and 273 targeted Rust
  tests passed. Root cause, exact coverage and evidence paths are recorded in
  `conformance/gt/RENDER-REPORT.md` (2026-09-10 update).

- [ ] **3. Render, remaining cost.**
  - *Transparency / image clip landed (2026-09-26, unreleased):* `pdf-render`
    now implements transparency groups, ExtGState soft masks, all 16 blend modes,
    text fill alpha `ca`, and clip-path handling for images, image masks and `sh`
    shadings (merge `1ae7bc6`; panic containment `11118f3`, ADR 0006). This is a
    correctness change, not the cost work below; no timing claim is made and
    **item 3 stays open**. See `CHANGELOG.md` `[Unreleased]`.
  - *Mask coverage increment (2026-09-11, unreleased):* a complete, pinned
    tiny-skia 0.11.4 vendor specializes partial byte-mask blending. All 53
    validated outputs remain byte-identical; per-document ABBA/reverse BAAB
    median ratios are **0.9019 / 0.8962**, sum-of-medians ratios **0.9450 /
    0.9441**. These single-ARM64-machine observations include background
    application activity, not a general speed guarantee. Source provenance,
    inherited git consumption and the audit-base/local-delta distinction are
    documented in ADR 0003. See `conformance/BENCH.md`; **item 3 stays open**.
  - *Small increment landed (2026-09-10):* glyph masks now retain their original
    allocation and cache hits avoid a second lookup; clip coverage uses an
    exhaustively equivalent integer expression. Eight alternating rounds on
    35 available samples measured corpus median **12.0943 → 11.9573 ms** (−1.13%),
    with 30/35 document medians lower and all public-Python output buffers/dimensions
    byte-identical. Two of four adjacent pairs were essentially flat: this is
    a small observed change, not a general/significant speedup. First glyph
    rasterization and J2K remain unresolved; **this item stays open**. See the
    new `conformance/BENCH.md` section, separate from the old 27-document results.
  - *Goal:* shave the last render hot spots, after item 2.
  - *Why / evidence:* first-seen glyph rasterization ≈30% of text pages,
    `into_pixmap` ≈10%, and J2K decode on image pages (render-performance record,
    History; corpus median is already 1.21–1.28× fitz).
  - *Where:* `crates/pdf-render/` (`glyph_cache.rs`, the `into_pixmap` path, the
    J2K decoder). Do this **after item 2** so the two do not collide in
    `pdf-render`.
  - *Acceptance:* measurable median-time drop vs fitz with SSIM bit-identical
    (`conformance/BENCH.md` refreshed); no `into_pixmap` fast path that regresses
    SSIM (one was already measured slower and rejected).
  - *Size:* **L**.

- [x] **4. Deferred APIs — all 9 original items landed.**
  - *Landed:* `DisplayList.get_textpage(flags=3)` returns a usable public
    `TextPage` wrapper from owned semantic/font/image resources; source edits
    and closure do not invalidate text extraction. Paired recording avoids a
    second content parse; encoded image resources decode lazily. `get_displaylist`
    now accepts `annots=1/0` (default includes visible FreeText/widget appearances),
    correcting the former DisplayList annotation omission in both text and replay.
  - *Scope:* only the text resource snapshot is independent. Existing DisplayList
    raster references to live ICC/palette/mask resources are not deep-copied here;
    direct `Page.get_pixmap` is unchanged. See the behavior decision record.
  - *Also landed:* `Page.extend_textpage(tpage, flags=0, matrix=None)` preserves
    the target object, bounds and previous block order while appending a new
    transformed, target-clipped segment. Image placement matrices retain rotation
    and shear; owned per-segment resources survive source closure and avoid
    cross-document image-name collisions. Invalid matrices or unreadable target
    images fail atomically. Ordinary Page-backed targets retain their pre-existing
    image visibility semantics; the older Page creation-flags discrepancy is not
    repaired by this increment. Recorded targets retain exact creation flags.
    `python/tests/test_extend_textpage.py` has 25 focused cases, including numeric
    image/text affine comparisons with local PyMuPDF 1.28.2. A 19-record legacy
    probe retains 13 selected EUR-Lex/FR page block arrays and all six born
    documents' full page text byte-for-byte; it is not a new full-corpus score.
    Final B gate: **1948 Rust / 1292 Python tests**, 66 existing Python skips;
    extension, drift checks and wheel/sdist install smoke all pass. The installed
    wheel also passes an explicit append/transform/duplicate-number smoke.
  - *Also landed:* `TOOLS.set_annot_stem(stem=None)` queries/sets the shared prefix
    for new annotation/widget `/NM` IDs, finding the smallest available per-page
    A/W suffix. Existing IDs survive stem changes and save/reopen; deletion frees
    gaps. Strings truncate to 50 Unicode scalar characters and use valid PDF text;
    non-string inputs are rejected. `Annot.info` now distinguishes ID `/NM` from
    icon `/Name`; legacy `set_info(name=...)` remains an ID-writing extension.
    Annotation/Popup appends and widget Fields registration are serialized across
    these creation paths. Focused validation: 301 pdf-edit tests, 92 Python tests
    (3 existing skips), including 16 new public cases and a live ASCII oracle.
    Final combined five-phase gate: **1953 Rust / 1307 Python tests**, 66 existing
    Python skips; extension, drift and wheel/sdist install smoke pass.
    `Tools.set_subset_fontnames` is not implemented by this increment.
  - *Also landed:* `Annot.get_textbox(rect, textpage=None)` reads only the
    selected visible own appearance, respecting AP-local resources, state,
    Matrix placement and rotated CropBox coordinates. Character bbox overlap
    selects text beyond AP/nested Form bounds and explicit graphics clips;
    this text-only mode does not change page or DisplayList clipping.
    A supplied prebuilt textpage raises
    `ValueError`, matching local PyMuPDF 1.28.2; existing `Annot.get_textpage` /
    `get_text` page-region behavior is unchanged. 20 focused tests plus the
    existing A/B tests pass (74 total). A 19-record legacy probe retains 13
    selected EUR-Lex/FR page block arrays and all six born documents' full text
    byte-for-byte, without new GT scoring. Final Rust/Python gates pass **1953 /
    1326 tests**, with 66 existing Python skips; extension fingerprint
    `cacd5ba28ba4`. Drift and wheel/sdist install smoke also pass.
  - *Also landed:* `Pixmap.warp(quad, width, height)` uses bilinear quad mapping
    and standard premultiplied-channel sampling with correct pixel centers.
    It returns independent alpha-bearing Gray/RGB/CMYK samples, keeps DPI,
    resets origin, clamps edges, and allows zero output dimensions. Invalid
    geometry and excessive allocation are rejected. Public PyMuPDF wrappers fail
    argument conversion locally; metadata comparisons use an explicit native
    adapter, while pixel tests use independent mathematical expectations rather
    than native phase/weight errors. Six new Rust and 16 public Python cases
    cover identity, colors, asymmetric quads, alpha, ownership and limits.
    Related checks: 114 pdf-image tests, 45 Python tests (2 existing skips),
    and workspace clippy with all targets/features pass. Final combined five-phase
    gate passes **1959 Rust / 1341 Python tests**, 66 existing Python skips, plus
    wheel/sdist installation smoke. The installed wheel also passes the explicit
    warp center/metadata smoke. See the behavior record.
  - *Also landed:* `Page.insert_font` registers Core14 and complete standalone
    glyf TrueType fonts without adding Contents. Existing exact resource names
    win before source validation; inherited/shared resources use leaf-local copies.
    Registered `insert_text` and `insert_textbox` reuse actual PDF encoding and
    widths after save/reopen, preserving Unicode aliases through distinct CIDs.
    New CFF/CFF2/collections and nondefault simple/vertical/encoding modes remain
    unsupported and fail before mutation. This does not add shaping or change
    the legacy unregistered-font fallback. Independent review and 21 focused
    public cases pass; seven legacy writing probes retain PDF/block/pixel hashes.
    Final integrated Rust/Python checks pass **1963 / 1361 tests**, with 66
    existing Python skips; final extension fingerprint `125521030a0a`.
    Drift and wheel/sdist installation smoke also pass.
    The same seven legacy probes remain identical with that final extension.
    Evidence: `insert-font-integrated-gate.log` and
    `insert-font-legacy-integrated-final.json` in the external deferred-plan bundle.
  - *Also landed:* `Tools.set_subset_fontnames(on=None)` dynamically restores
    original subset names in DICT/RAWDICT/JSON/RAWJSON and texttrace, including
    existing Page/DL/extended TextPages after source edits/close. False preserves
    canonical layout, grouping and output. The shared display view splits only
    existing spans; later split spans publish unavailable source Tm/CTM as
    None/null (Rust serialized fields are now Option). HTML/XML/plain output is
    unaffected. Independent review, 14 public cases and 3 shared-view cases pass;
    the related Python suite passes 81 cases including live-oracle checks.
    All 665 default-output hashes across 35 documents match the baseline.
    Glyph/Char structs each add 8 bytes. A short 8-round creation probe observes
    median document ratios 1.0100 (Page TP) / 1.00884 (DL+TP), with nonzero RSS
    cost; these are bounded observations, not significance or zero-cost claims.
    See `docs/subset-fontnames-validation.md` for exact baseline identities,
    per-pair spread and memory limits.
  - *Also landed:* DisplayList raster resources are captured before recording,
    including indirect soft masks, palettes and ICC device-alternate metadata.
    Source bytes and read-only xref tables are shared; pending edits and
    authentication/layer state are frozen with independent lazy caches. The
    source may subsequently change or close. Existing dynamic subset-name views
    remain supported. Ordinary Page rendering is unchanged.
    Both Rust `page_get_displaylist` factories now return `Result<DisplayList>`;
    Python signatures stay unchanged. This is an unreleased Rust source change,
    not a callback implementation. See `docs/displaylist-snapshot-validation.md`
    for the regression, ownership contract and measured nonzero costs.
    Final integrated five-phase gate passes **1971 Rust / 1386 Python tests**,
    with 66 existing Python skips; extension fingerprint `53da3cbce469`, drift
    and wheel/sdist installation smoke pass. Eight final Page/DL buffer probes
    remain identical; no additional GT scoring. At that snapshot milestone, the two run APIs remained deferred.
  - *Run completion:* `Page.run` / `DisplayList.run` now replay through immutable
    events and `ReplayDevice(callback)`, `for_textpage` or `for_pixmap`. This is
    an explicit pdfspine extension, not native FzDevice2 handle compatibility.
    Callback exceptions stop immediately; typed targets stage an atomic append or
    RGB/RGBA draw. Area conservatively selects whole operations, not a hard clip;
    unknown bounds are retained, while empty/inverted areas select no paint.
    Frozen resources survive source edits/close. Existing straight-alpha bytes
    are preserved wherever premultiplied pixels remain unchanged. See
    `docs/replay-callback-contract.md` and the three public replay test modules.
    Final candidate: 177 related Rust tests and 174 combined Python tests pass
    (4 empty-parameter deferred-guard skips); 35 available documents × RGB/RGBA at 150 DPI give
    70 byte-identical outputs against ordinary DisplayList rendering. The eight
    missing historical render assets remain outside this coverage.
    Final integration gate: **1996 Rust / 1441 Python tests**, 68 Python skips
    (including empty deferred-parameter guards), matching extension fingerprint
    `b96b546f1127`, drift and both wheel/sdist installation checks pass. The first
    Python run exposed one stale deferred assertion; after replacing it with a
    real callback regression, Python/drift/artifacts passed while the unchanged
    Rust/extension evidence was retained. Both installed artifacts exercise all
    three targets and include the replay module, stub and contract documentation.
    Catalog parity is **703/769 = 91.4%, deferred = 0**, out-of-scope = 66.
    DL accumulation and native device handles are not supported.
  - *Evidence:* `python/tests/test_displaylist_textpage.py` covers flags, invisible
    text, Form resources, source edit/close, CropBox/Rotate, annotations and live
    PyMuPDF 1.28.2 comparisons; Rust tests cover lazy decoding and snapshot bounds.
    Earlier text-snapshot evidence (before subsequent API additions):
    Full five-phase gate passes (1255 Python tests, 66 existing skips). The same
    35 available render inputs retain identical dimensions/full pixel hashes in
    direct Page rendering and `annots=0` DisplayList replay; eight historical
    assets remain unavailable. A short ABBA probe observes explicit DisplayList
    creation median 1.195→1.238 ms (median per-document ratio +5.17%, a different
    statistic); this bounded added snapshot cost is not a significance claim.
  - *Acceptance for each remaining API:* flip only its catalog entry, regenerate
    `COMPAT.toml`, pass the symbol guard and a real PyMuPDF comparison.
  - *Size:* **L** (device-replay remains the bulk).

- [ ] **5. `pdf-typeset` next increments.**
  - *Goal:* docx paragraph borders/shading (`pBdr` / `shd`), `RunStyle`
    superscript / subscript + character spacing, and docx `lineGap` placement.
  - *Why / evidence:* named in the prior queue; the shared engine (§10) is the
    docspine / pptspine faithful-export path and these are its next missing DOCX
    / `RunStyle` features.
  - *Where:* `crates/pdf-typeset/` (confirm Word's `lineGap` behaviour before
    implementing it).
  - *Acceptance:* LibreOffice-oracle SSIM on the docx / pptx fixtures does not
    regress and rises on a new border/shading fixture; new pdf-typeset Rust tests.
  - [x] **Solid paragraph shading** (`09740d7`). `ParaProps.shading` defaults
    to `None`; shared flow/textbox/table-cell layout paints solid fills without
    changing text positions or pagination. Adjacent equal fills with equal
    horizontal indents join their spacing on the same page; isolated paragraphs,
    different fills/indents and page boundaries retain separate backgrounds.
    LO shading SSIM **0.9514 → 0.9868**; four prior engine PDFs byte-identical.
  - [x] **Finite nonnegative character spacing** (`448fb53`). Validated
    `CharacterSpacing` on `RunStyle`, default zero; negative/NaN/Inf values return
    typed errors. Mixed runs, spaces, hard/soft breaks, forced wrapping, tabs,
    decoration/link widths and textbox scaling use measured tracking advances.
    Active tracking preserves base-plus-combining-mark sequences, including CJK
    token and run boundaries; this does not add complete shaping/grapheme support.
    LO +1pt tracking SSIM **0.8631 → 0.9749**; five prior engine PDFs byte-identical.
  - [x] **Solid paragraph borders** (unreleased).
    Optional validated four-edge borders reserve vertical space and repeat on
    page fragments; matching sibling strokes share outer edges while preserving
    each paragraph's side spacing. Default None retains all six prior PDFs
    byte-for-byte. New LO fixture **0.9527 → 0.9836**; previous DOCX/PPTX/shading/
    tracking scores unchanged. This original increment covers solid edges; the
    explicit dashed extension is recorded below.
    See `docs/typeset-paragraph-borders.md`; consumer mappings/pins are unchanged.
  - [x] **Resolved script run placement** (unreleased).
    Optional validated glyph scale and upward-positive point baseline shift keep
    nominal line struts separate from effective glyph geometry. Exact preserves
    normal baselines; shared measurement covers boxes/cells/border page reserves.
    None/identity preserve old bytes. LO DOCX **0.9498 → 0.9637**, PPTX
    **0.8766 → 0.9849**; old seven PDFs unchanged. Caller-resolved geometry only;
    no automatic OOXML policy or consumer migration. See
    `docs/typeset-script-placement.md`.
  - [x] **Caller-resolved signed character spacing** (unreleased).
    The same `CharacterSpacing` field gains a finite `resolved_signed` constructor;
    `new` keeps rejecting negatives. Four `try_*` layout/measure methods diagnose
    unsupported font-dependent advances before returned ops; legacy methods
    report typed warnings and reset affected paragraphs' negative gaps once,
    preserving caller input and ordinary valid text. Signed wrapping/decorators
    cover advance-cell extents, not outline ink bounds. New LO sample
    **0.8903 → 0.9868**; nine prior PDFs byte-identical. See
    `docs/typeset-signed-spacing.md`. No LO saturation/Word policy is inferred.
  - [x] **Caller-resolved paragraph dash pairs** (unreleased).
    `ParagraphBorder::with_dash` validates two positive lengths using actual PDF
    serialization and finite f32-cycle rules. Phase zero/butt restarts per edge
    and page fragment; grouping includes dash identity. Layout/measurement and
    autofit preserve solid-border geometry; all ten prior PDFs remain byte-identical.
    Seven new tests, 217 isolated crate tests, 9/9 readback and 12/12 render pages
    pass; LO 0.9803 is advisory, not Word or endpoint-phase equivalence.
    See `docs/typeset-paragraph-borders.md`; no automatic enum mapping.
    Final source 472a47f passes the complete five-stage gate: **2,034 Rust /
    1,535 Python passed, 68 existing skips**, including both artifact installs.
    Fingerprint/native/log identities are in `docs/validation-baselines.md`.
  - [x] **Caller-resolved solid paragraph connections** (unreleased).
    Additive checked-only overlay with structural paths and typed errors;
    existing model fields and four checked return types remain unchanged.
    Same-page and page-break reservations share line metrics; container clones
    preserve paths. Twelve focused tests, prior 11-PDF byte equality and all
    13 reference pages at 100dpi pass. Implementation `267961b` passes the complete
    five-stage gate: **2,046 Rust / 1,535 Python passed, 68 existing skips**,
    including wheel/sdist installation. Source/fingerprint identities are in
    `docs/validation-baselines.md`; restrictions and real red/green cases are in
    `docs/typeset-paragraph-connections.md`.
  - [x] **Dashed / nonzero-space connection separators (unreleased).**
    Additive `ParagraphConnection::with_dash` / `with_space` builders; typed
    `InvalidSeparatorDash` / `InvalidSeparatorSpace` errors; five focused
    tests; 235 crate tests, clippy and rustdoc green; 12/12 PDFs
    byte-identical, 13/13 SSIM pages, 10/10 readback. See
    `docs/typeset-paragraph-connections.md`.
  - [ ] **Remaining:** other
    non-solid/raw between-border policies and pattern shading,
    automatic signed-spacing/script policy and consumer mappings, and verified
    Word `lineGap` placement.
  - *Increment validation:* LibreOffice 26.8.0.3 at 100 dpi, same renderer:
    existing DOCX/PPTX **0.9822 / 0.9780**, unchanged. These are the current
    comparison baseline, not the historical TS-12 **0.9815 / 0.9777** results.
    Final isolated crate gate: **165 tests**, clippy/fmt/Rustdoc green; independent
    review passed. Final regenerated PDFs match the scored PDFs byte for byte.
    Integrated on the DisplayList snapshot baseline: 165 crate tests, read-back
    4/4 order/F1 = 1, seven-page raster gate, fmt and public-doc coverage pass.
    The two new `.ssimref` files are pdfspine-rendered regression snapshots at
    100 dpi, not independent layout oracles; old references/manifest are unchanged.
    LO improvement evidence remains `conformance/gt/TYPESET-LO-REPORT.md`.
  - *Size:* **M** (remaining scope).

- [ ] **6. Coverage ratchet + Rust branch coverage — baseline established (2026-09-11).**
  - *Goal:* keep the `fail_under` ratchet moving up as measured headroom allows.
  - [x] Combined coverage job emits real Rust branch counters in JSON and LCOV
    using pinned `nightly-2026-04-17` / `cargo-llvm-cov 0.8.5`; tests, debug
    extension and reports share instrumentation. Python-driven binding coverage
    is recorded before/after pytest. Existing nonblocking policy is unchanged.
  - [x] Current named baseline at **74c4c94**: Python **97.408487%** combined,
    Rust **44,919/48,921** lines and **5,774/7,910** branches. One 2,046-test
    Rust run and one full Python run (**1,520/83**) plus 15 existing oracle
    nodes correcting an absent environment path yield **1,535 unique / 68 skips**.
    New production denominators include strict TSR and typeset connections;
    old 97.2680% remains a historical snapshot.
  - *Ratchet:* `fail_under` stays **96** (`floor(97.408487) - 1`); no raise is
    justified this round. No exclusions, new tests or implementation changes
    were introduced to improve the score.
  - *Evidence / acceptance:* `conformance/COVERAGE-REPORT.md` and its linked JSON
    preserve source/binary/profile identities, the initial incomplete-oracle
    report and final supplement. Whole Python drives bindings +3,913 lines /
    +164 branches; the 15-node supplement separately adds 48 Rust lines / 3 branches.
    JSON diagnostics and branch guards precede the unchanged final 96% gate.
  - *Remaining:* future threshold ratchet when supported by the measured floor.
  - *Size:* **S** (remaining scope).

- [x] **7. OCR & supply-chain hygiene — acceptance complete (2026-09-11).**
  - *Goal:* three small pre-existing items.
  - *Why / where:*
    - **Accepted remaining OCR quality miss:** four `AI → Al` cases in
      scan_02/05/09/13 (`docs/BENCHMARKS.md` §6). Current scan_02 reproduces the
      miss on the completed `d05f9df` extension; the prior claim of identical
      Arial glyphs is corrected to visual confusion. Recognition is not fixed:
      true GT/predictions, Latin 0.9899 and `parallel → parall` remain unchanged;
      no runtime/model/heuristic or must-stay-wrong test was added;
    - ocrspine's earlier reported formatting violations were not reproduced by
      its scoped 2026-09-10 `cargo fmt --all --check` (passes). Its dependency
      and model-version documentation was updated separately in `a47ab8d`;
      no OCR source or consumer revision was changed here;
    - **coverage-window advisory implemented (2026-09-10):**
      `scripts/check_vet_trust_windows.py` reads actual `trusted` records and
      `.github/workflows/vet-trust-reminder.yml` runs daily/manual, with focused
      tests on path-filtered PRs. It warns **30 days before** the exclusive
      publication-coverage end and continues advising afterward. The current
      51 records end **2027-09-05**. Reaching that date does not invalidate
      already covered locked dependencies; reminders exit successfully and
      never renew trust or change criteria. Invalid input remains an operational
      error. The OCR quality miss is accepted as documented above.
  - *Acceptance:* the documented accepted-miss branch is satisfied; the
    scheduled coverage-window advisory is implemented. This closes this hygiene
    task, not general OCR accuracy, and does not alter trust coverage or models.
  - *Size:* **S**.

- [x] **8. OCG `/Intent`-mismatch hiding — done (2026-09-10).**
  `OcVisibility::read` applies a dedicated visibility parser when the active
  configuration has a non-empty Intent. OCG absent Intent defaults to View;
  explicit `[]` matches nothing, even configuration All. Name/array intersection
  and All wildcards match real PyMuPDF 1.28.2 on **64 combinations**. Mismatch
  wins over panel ON and AS promotion; reporting APIs retain configuration
  state, and alternate configurations do not inherit default Intent.
  Core/interpreter regressions cover indirect values, OCMD, text, image and
  vector rendering operations. All 860 isolated core/text tests and clippy
  passed. The behavior decision table is updated; original oracle fixtures and
  compiled-Rust comparison are in `/Volumes/ExternalSSD/tmp/ocg-intent/`.

- [ ] **9. Table-structure backend benchmark + ONNX validation (P3-6, proposed).**
  - *TableFormer evaluator increment (2026-09-11):* explicit fast/accurate
    raw-structure goldcrop tracks use fixed Docling IBM Models 4.0.2 and cached
    model/config hashes. Matching, row/column compression and overlap correction
    are disabled; native word assignment reuses the existing geometric rule.
    This is evaluator-only, not a production `find_tables` backend or detector.
    Both variants passed one offline CPU ADBE readiness crop (188 native words,
    128 final cells each, detect=0/recognize=1); counts are not quality scores.
    Validation: 17 dedicated / 132 related tests passed, five existing model
    skips, independent review and lint/docs checks. The HF symlink-directory
    load failure was preserved and fixed with a red/green regression. The
    isolated 38-package hash lock and two readiness records are external evidence;
    no human/ADR acceptance is claimed here. Both fixed raw-structure variants
    subsequently completed the same 40 pages / 60 tables: **eight diagnostic
    tracks now archived**, with TableFormer source 35e5f53 and its later native
    binary explicitly separated from the prior six sources. Independent checks
    confirm all 60 native-word hashes/crop bounds agree with prior TATR per
    variant. Accurate has one upstream inverted-cell-geometry quality failure
    (77 raw / 63 gold, TP0/FP77/FN63); no pipeline failures or input removals.
    Official aggregates remain null, comparable=false, review unreviewed.
  - *Complete diagnostic collection (2026-09-11):* all six native lines/text,
    TATR and ONNX page-e2e / goldcrop tracks processed **40 pages / 60 tables**,
    split into 10 development / 30 evaluation pages. See
    `conformance/gt/TABLE-DIAGNOSTICS-2026-09-11.md` and its exact hash/config
    provenance JSON. Four e2e tracks reuse ec7b199; two goldcrop tracks use
    38cdcba after extent-proof validation. Original failed 14/60 crop runs remain
    evidence. All official aggregates are null, comparable=false and status
    incomplete because input review is still unreviewed. These diagnostics do
    not establish human gold, an untouched holdout or ADR/default acceptance.
  - *Cropped source proof (2026-09-11):* FinTabNet goldcrop now binds the original
    `pdf_full_page_bbox` to each request, accepts only zero-origin visible extents
    agreeing within 0.001 point on unrotated pages, and uses identity coordinates.
    This fixes the first diagnostic run's ADP cropped-page refusal without
    changing gold, detectors or thresholds. Five cropped source geometries and
    before-model rejection cases are tested; real ADP keeps 286 native words,
    integer crop [36,127,1188,1481], detector zero / recognizer one. The original
    two 14/60 failed runs remain evidence; new goldcrop collection is separate.
    Source drafts remain unreviewed and all official scores remain null.
  - *Unreleased infrastructure (2026-09-11):* deterministic financial drafts now
    contain **40 pages / 60 tables** (10 development, 30 evaluation pages),
    annotation-derived HTML/cells and hash-bound review ledgers under
    `conformance/gt/financial-eval/`. All are **unreviewed**; all 150 selection
    candidates were historically exposed. Machine validation is not human gold.
  - *Evaluator phase 1+2:* `conformance/gt/TABLE-EVAL-V2.md` documents explicit
    backend/options and actual runtime/model provenance, versioned worker
    identity, missing-input and invalid-run diagnostics, and `cell_span_f1_v1`.
    Illegal predicted topology contributes zero TP, all raw cells as FP and all
    gold cells as FN; matched-table GriTS is zero without reducing denominators.
    Execution/protocol failures remain invalid runs. Only explicitly identified
    historical FinTabNet.c source annotations retain the legacy review track;
    new drafts require hash/review bindings and remain incomplete, non-comparable
    with null official scores until human review is recorded.
  - *Validation:* 112 related tests passed with five existing live-model skips;
    the final 40-page / 60-table manifest passes real source-hash ingestion and
    synthetic-worker status checks. These are harness checks, not model results.
    Native `find_tables` defaults and production vision algorithms are unchanged.
  - *Evaluator phase 3 complete (2026-09-11):* private TATR/ONNX gold-crop TSR
    adapters and identity-paired worker mode bypass detection, native guidance
    and adaptive expansion. Native words only, OCR disabled; actual integer crop
    origin/rotation/token hashes and used-model provenance are recorded. Strict
    final-cell diagnostics preserve raw invalid predictions; pipeline exceptions
    remain failures. Existing public permissive extraction defaults are unchanged.
    See `conformance/gt/TABLE-TSR.md` for coordinate and safety-budget contracts.
    Validation: **127 related tests / 5 existing model skips**, final full Python
    **1,492 passed / 68 skipped**, Ruff/format and project mypy pass. Rust source
    and binary are unchanged; no new Rust build or coverage collection is claimed.
  - *Offline readiness, not quality:* the same ADBE development crop runs on both
    fixed CPU backends: TATR 107 final cells / ONNX 187, each detect=0 and
    recognize=1. ONNX has only the table session and an intentionally absent layout
    file. No metric, threshold change, winner or human-review completion is inferred
    from these counts. The earlier 97.2680% coverage is a pre-increment baseline.
  - *Still open:* human correction/review, authentic gold-word inputs,
    evaluation-set quality scoring and real backend comparison. No TEDS,
    production TableFormer/alias registry or ADR/default-model decision is claimed.
  - *Goal:* validate the landed ONNX backend and finish the multi-backend seam.
  - *Why / evidence:* `find_tables(strategy="vision", backend="onnx")`
    (PP-DocLayoutV3 + SLANet-plus) landed 2026-09-08 but is **not yet validated
    on an evaluation set**; ADR `docs/adr/0002-table-structure-backends.md` is
    still Proposed; the first real-model baseline
    (`docs/onnx-backend-baseline-2026-09-08.md`) shows numeric-block cropping and
    cell/column-merge as the dominant errors.
  - *Where:* `python/pdfspine/_onnx.py`, `conformance/gt/tables_diff.py`
    (`--gold` / `--strategy`), `docs/onnx-backend-baseline-2026-09-08.md`,
    `docs/adr/0002-table-structure-backends.md`.
  - *Sub-tasks (from P3-6 / the baseline):* build a 30–50-page financial eval set
    with hand-written correct HTML + a TEDS / cell-alignment scorer; add the
    TSR-only gold-crop mode (implemented above); fix cell/column merging (fold `"$"`-only columns,
    assign row-label words by row band, strip dotted-leader tokens) — **landed**
    (ONNX-016 to ONNX-020, merge `ade2adf`, unreleased; see the 2026-09-08 cell
    post-processing note at `docs/PRD-NEXT.md` §4 P3-6); add the
    TableFormer backend + alias registry; then the benchmark report → flip ADR
    0002 to Accepted with the chosen default recorded.
  - *Acceptance:* a committed eval report with GriTS / TEDS numbers per backend
    and the ADR default recorded in its registry table.
  - *Size:* **M–L**.

- [ ] **10. Gate & CI health (context — no action unless CI changes).**
  - The hosted CI job sets **`PDFSPINE_GATE_SKIP_EXTENSION=1`** (`ef7e667`)
    because it installs the package editable with the hosted interpreter before
    calling `./ci.sh`, so the compiled `_core` is already current there and the
    `extension` phase (which refuses to run outside a virtualenv) would otherwise
    fail (the failure `0a27d31` introduced). **Locally the opposite holds:**
    leave the opt-out unset so the gate rebuilds the extension on any Rust
    change. Keep this documented if the CI build steps change.

- [x] **11. Documentation validation baselines — corrected (2026-09-11).**
  README, docs/index and PARITY now distinguish current local 703/769 (91.4%),
  zero deferred, from published v0.8.0 tag f1f6ab4 at 694/769 (90.2%), nine
  deferred. The obsolete current-doc index table and README gate attribution
  are corrected; dated release-history counts are preserved.
  `docs/validation-baselines.md` identifies the local signed-spacing full gate:
  source 0c320dcb / integration e67545f, **2,027 Rust / 1,518 Python passed,
  68 existing skips**, plus fingerprint/binary/log hashes. Later TableFormer
  work passed **132 related / 5 existing skips**, not a new full suite.
  The original instruction to call newer counts a "0.8.0 release gate" is
  corrected: published and unreleased validation are distinct. Acceptance is
  exact catalog/tag agreement, named evidence and linked documentation;
  public-doc coverage remains **318/318**. No Rust build or full gate is
  rerun for this documentation-only correction.

- [x] **12. Repository `CLAUDE.md` — done (2026-09-10).**
  The root guide maps all 13 workspace crates, Python/conformance directories,
  gate phases, extension freshness, Rust/Python/Ruff environment, external
  build paths and family routing. All 16 local links and the manifest/toolchain
  facts were checked; `./ci.sh --help` works. Family-root `CLAUDE.md` is absent
  and is explicitly conditional, not assumed. The file introduces no new
  approval requirement or replacement for user/session instructions.
  This closes pdfspine's missing-file gap; family §6.15 item 7 / G7 status still
  needs the normal canonical-source synchronization in a family-scoped task.

- [x] **13. Family-level upstream decisions — done (2026-09-10).**
  `docs/RELEASE-PYPI.md` §F.3 supports `pdf-api`, `pdf-typeset` and `pdf-fonts`
  as public git dependencies at the same complete **v0.8.0** release rev:
  `f1f6ab4208876b0ba867edd76cc4e5da7ad8add2`. All crates remain
  `publish = false`; Rust 1.96 and existing feature selections are documented.
  The baseline is reproducible, not a promise of forward-compatible 0.x APIs;
  it excludes the subsequent unreleased fixes. First-time Cargo resolution
  requires the relevant network sources or a prepared cache. TOML examples,
  versions and features were checked against the actual tagged manifests.
  Consumer edits, fixture isolation and export/build gates remain family
  §6.15 items 1–2; this completes only pdfspine's upstream decision.

### Working rules for the next agent

- **One branch per backlog item.** Branch off `main`, do the work, merge back
  with **`--no-ff`**, and keep only `main` at the end (delete the branch and any
  worktree).
- **The gate rebuilds the extension for you** after a Rust change (the
  `extension` phase fingerprints the Rust inputs); no manual `maturin develop`
  before pushing.
- **Any branch that touches Python** must pass
  `.venv/bin/python -m ruff format --check python/pdfspine python/tests scripts`
  before push — branches formatted with a different ruff fail the gate (pinned
  ruff is 0.14.14).
- **Do not write into sibling repos.** ocrspine / docspine / pptspine / corespine
  etc. are read-only from here; record needed cross-repo changes (e.g. the 5
  ocrspine `cargo fmt` violations) in `docs/spine-family.md` §6 or that repo's
  issue tracker — never edit them in passing (family rule, `docs/spine-family.md`
  §7).
- **Evidence stays out of the repo.** Scoring wheels, digests and large fixtures
  live on the external SSD (`/Volumes/ExternalSSD/tmp/…`), not in git; the ro34
  scripts' baked-in worktree paths are stale — repoint them to this checkout
  before reuse.
- **Per-symbol disposition** changes go in `scripts/_compat_catalog.py`, then
  regenerate `COMPAT.toml` (`scripts/compat-symbol-guard.py` exit 0). Never
  hand-edit `COMPAT.toml`.
- **After each item lands,** update this §0 and `CHANGELOG.md` `[Unreleased]`.

## History (completed records, newest first)

### Completed 2026-11-03: v0.12.2 published (tag `v0.12.2` at `da295c5`)

- Released `00708b4` + `ccaa955` + `da295c5` as **0.12.2**: release run
  `41770686471` (Trusted Publishing / OIDC), PyPI `pdfspine` 0.12.2 with 6
  files (cp311-abi3 wheels macOS x86_64 / arm64, manylinux x86_64 / aarch64,
  win_amd64, plus sdist), GitHub Release `v0.12.2`. Coverage unchanged at
  703/769 (91.4%). Published hashes recorded in `PARITY.md`, `docs/index.md`,
  `docs/validation-baselines.md` and this file.

### Completed 2026-11-03: v0.12.1 published (tag `v0.12.1` at `195b233`)

- Released `511025d` + `3e70030` + `320546c` + `195b233` as **0.12.1**: release
  run `41616629747` (Trusted Publishing / OIDC), PyPI `pdfspine` 0.12.1 with 6
  files (cp311-abi3 wheels macOS x86_64 / arm64, manylinux x86_64 / aarch64,
  win_amd64, plus sdist), GitHub Release `v0.12.1`. Coverage unchanged at
  703/769 (91.4%). Published hashes recorded in `PARITY.md`, `docs/index.md`,
  `docs/validation-baselines.md` and this file.

### Completed 2026-10-04: resource bounds for content-controlled recursion and work (branch `fix/resource-bounds`, not merged)

- **Why.** A read-only probe found four inputs a few KB long that crash or
  explode existing entry points, none reachable from the then-current fuzz
  targets: ~20k `[` in an object body / ~100k in a content stream (stack
  overflow → process abort), `1e30 Tz` (`capacity overflow` in the gutter
  histogram; a glyph at x ≈ −2·10⁹ hung `build_textpage` with ~2 GB), Form
  XObject fan-out (10× per level; 7 levels 7.6 s / 807 MB) and unclosed
  rulings in lattice table detection (O(N⁵); N = 240 ~1.5–2 min).
- **What landed** (one commit each; details in `CHANGELOG.md` `[Unreleased]`):
  syntactic nesting capped at `Limits::max_recursion_depth` plus bounds on the
  other file-driven recursion (functions, `/VE`, Type 1 subrs / `seac`,
  XY-cut, outline / name / number trees); layout histogram and quadratic
  passes bounded; per-page content work budget
  (`Limits::max_page_content_ops` / `max_page_content_items`, shared with
  Type 3 rendering and the paint profile); indexed lattice search (identical
  cells); `max_file_size` / `max_total_decompressed` / `max_decode_ratio`
  enforced; `fuzz_content` / `fuzz_filters` / `fuzz_cmap` targets and a daily
  fuzz workflow; text / table entry points contain panics (ADR 0006 scope
  extension).
- **Evidence.** For every commit the text, rawjson, render-op stream and
  `lines` / `text` tables of all 7144 local corpus pages (`fixtures/corpus`,
  `conformance/gt/corpus-*`, gitignored) hash identically to `cb336c4`; the
  lattice search is also checked against the exhaustive search on 3000 random
  rule sets. Fuzz targets were only `cargo check`ed (no cargo-fuzz locally).
- **Not done here** (next batch): `pdf-typeset` shading, table cell merging
  and row breaks, ONNX table backend evaluation, worktree / branch cleanup.

### Completed 2026-09-09: reading order stage 3 + D4 (stage 4 measured and dropped) (branch `worktree-agent-ae07f5282e4af72f5`, HEAD `372213a`)

- **Stage 3 — geometric reading order** (`2dcbea5`, `crates/pdf-text/src/layout.rs`).
  `get_text` block order under `sort=False` is now a geometric recursive XY-cut —
  bands top→bottom, columns left→right, a legal column cut always beating a horizontal
  band cut, a full-width spanning band split into rows — with all regions atomic;
  paint order (`seq`) survives only between same-baseline fragments inside one block.
  Five rules (full text in `docs/reading-order-root-cause.md`, "2026-09-09" section):
  R1 `find_column_cut` classifies by the whole gutter valley; R2 `cut_lines` drops
  `prefer_x = xg >= yg` so a legal column cut always wins and it no longer returns a
  bool; R3 `emit_column_cut` splits the spanning band into rows
  (`const SPANNING_BANDS_PARTITION_ROWS = true`; a one-line flip gives the float
  branch); R4 `group_blocks_columned` orders regions by the XY-cut DFS and drops
  `regions_are_side_by_side` / `COLUMN_REGION_OVERLAP_FRAC` / `order_groups` /
  `root_column_cut`; R5 the paint-order-only-within-a-block semantic. This is a
  deliberate divergence from PyMuPDF's paint order
  (`docs/pymupdf-compat-findings.md`, divergence row 4).
- **D4 — Federal Register header de-fragmentation** (branch HEAD `372213a`).
  `detect_page_gutters` returns the valley band `Gutter{lo, hi}`; `split_on_gutter`
  cuts a run at it only when the run's own blank gap spans ≥ 0.8 of the valley width,
  so a merged `L1 + R1` line still splits but a running header whose word spaces are
  far narrower than the valley is left whole (`is_heading` guard unchanged). New test
  `layout_e2e_006`.
- **Numbers** (base = main `72b1d4a`; oracle PyMuPDF 1.28.2; `ro34/summarize.py`):

  | metric | base | V1 (stage 3) | V2 (float) | V3 (+stage 4) | V4 (+D4, HEAD) | fitz |
  |---|---|---|---|---|---|---|
  | PMC 7 order | 0.9600 | 0.9600 | 0.9596 | 0.9357 | 0.9600 | 0.9605 |
  | PMC212689 order | 0.7456 | 0.7456 | 0.7434 | 0.7083 | 0.7456 | 0.7492 |
  | EUR-Lex 40 lev / order | 0.9372 / 0.9773 | 0.9375 / 0.9777 | 0.9357 / 0.9757 | — / 0.9637 | 0.9375 / 0.9777 | 0.9396 / 0.9800 |
  | born 6 order | 1.0000 | 1.0000 | — | 0.49–0.51¹ | 1.0000 | — |
  | FR misplaced / 2492 | 64 | 30 | 436 | 23 | 24 | 64/2517 |
  | FR fragmented pages | 530 | 367 | — | — | 247 | 0 |

  ¹ V3 breaks the two 2-column born docs (`2col-justified` 1.0000 → 0.4947,
  `2col-narrow-gutter` → 0.5116); the rest are unaffected.
- **Tradeoffs.** V1 meets every hard bar, so `SPANNING_BANDS_PARTITION_ROWS = true`
  (V2's float loses on PMC order, PMC212689, EUR-Lex and FR). **V4 = V1 + D4 is the
  branch HEAD; every GT score equals V1's** — D4 only touches FR fragmentation and 49
  header pages (0 permutations; a read-only multiset check confirmed zero text loss).
  **Stage 4 dropped:** the in-region geometric line order turned column-cut-failed
  2-column regions into line-interleave (born / PMC), for only 7 FR pages of gain, so
  commit `90de9c5` was removed from the branch (local tag `ro-stage4-dropped`); a
  retry needs a "no side-by-side columns inside the region" guard first.
- **Stage 3 attribution** (300-document digest, `ro34/attribution-v1.md`): 143 docs /
  1234 pages change = 1005 pure permutations (all benign paint-order fixes / no-column
  geometric reorder; 0 body-column regressions) + 229 re-segmentation pages (zero text
  loss: word- and whitespace-stripped-char multisets equal on 229/229). Only 3 EUR-Lex
  docs regress, all ≤ 0.005 (`32013R0575_EL p0` recital interleave is the one real bug;
  the two SECCI-form cases are a table-recognition gap). FR misplaced 64 → 30 = 38 real
  fixes − 4 new regressions. Follow-ups are queue item 2.
- Docs updated: this file, `docs/reading-order-root-cause.md` (new 2026-09-09
  section), `CHANGELOG.md`, `docs/pymupdf-compat-findings.md` (divergence row 4),
  `docs/guide/text-extraction.md`, `python/pdfspine/_llms/docs/api.md`.
  `HANDOFF-reading-order-3-4.md` retired. Reproduction assets in
  `/Volumes/ExternalSSD/tmp/ro34/` (not committed).
- Gate green on the branch: `cargo fmt --check` / `clippy -D warnings` /
  `test --workspace`, `pytest` 1211 passed, `ruff`.

### Completed 2026-09-08: OCG gaps (branch `feat/ocg-gaps`; `c8170d3` visibility, `3b7e3e5` writers)

- **`oc=` on the content writers** (PyMuPDF parity; the old "queue item 6").
  `Page.insert_text` / `insert_textbox` / `insert_image` / `show_pdf_page`,
  `Shape.finish` / `insert_text` / `insert_textbox`, `TextWriter.write_text`, the
  `Page.write_text` fast path and every `Page.draw_*` one-shot (`line` / `rect` /
  `circle` / `oval` / `bezier` / `polyline` / `curve` / `quad` / `sector` /
  `squiggle` / `zigzag`) accept `oc: int = 0`, the xref of an OCG or OCMD. Text
  and shape chunks are written as `q\n/OC /MCn BDC\n…\nEMC\nQ\n` with the
  `/Resources /Properties` key `MC<i>` at the smallest free index (an existing
  entry for the same xref is reused, as PyMuPDF does); `insert_image` /
  `show_pdf_page` write no BDC and put `/OC` on the XObject dictionary instead.
  `Shape.commit` takes no `oc` (PyMuPDF has none either). A non-OCG/OCMD xref →
  `ValueError("bad optional content: 'oc'")`, a nonexistent one →
  `RuntimeError("bad xref")`; nothing is written on failure. Rust:
  `pdf_edit::TextOptions.oc`, `Shape::finish(.., oc) -> Result<()>`,
  `insert_image_jpeg` / `insert_image_rgb(.., oc)`, `show_pdf_page(.., oc)`,
  `PageContent::add_optional_content`.
- **Usage-application visibility** (`c8170d3`, `crates/pdf-core/src/ocg.rs`).
  `OcVisibility::read` now evaluates the OCG `/Usage /View /ViewState` (`/OFF`
  hides unconditionally, even over a panel override ON — MuPDF parity) and the
  *active* configuration's `/AS` (entries with `/Event /View` whose `/Category`
  contains `/View`: a listed OCG with `/ViewState /ON` is visible even when the
  configuration says OFF). Only the View usage is evaluated; `/Print` /
  `/Export` are ignored. `layer_ui_configs()` / `get_ocgs()` / `ocg_state()`
  keep reporting the configuration ON/OFF state only (PyMuPDF parity).
- **Deliberate divergence (one row):** configuration OFF + `/ViewState /ON` + an
  `/AS` View entry listing the OCG → pdfspine shows it (ISO 32000-1 §8.11.4.4:
  the usage application dictionary sets the state); MuPDF / PyMuPDF hide it
  because MuPDF ignores `/AS` altogether (`pdf-layer.c` carries a FIXME
  admitting it should be handled). Same treatment as the existing `/VE` /
  AllOn / AnyOff divergences (`ocg.rs` "Deliberate divergences" header); all
  three are registered in `docs/pymupdf-compat-findings.md` (附). Every other row
  of the decision table was verified identical against real PyMuPDF 1.27.2.
- **Remaining gap:** `/Intent`-mismatch hiding (MuPDF hides an OCG whose
  `/Intent` does not meet the configuration's, and only when the configuration
  carries a non-empty `/Intent`) is not evaluated.
- Tests: `OCG-WRITE-*` (`crates/pdf-edit/tests/ocg_writers_e2e.rs`),
  `OCG-VIS-USAGE-*` (`crates/pdf-core/tests/ocg_unit.rs`), `PYOCG-039`…`PYOCG-047`
  (`python/tests/test_ocg_layers.py`, incl. live PyMuPDF oracles in both
  directions). Docs: `CHANGELOG.md`, `docs/guide/editing.md` ("Optional content
  (`oc=`)"), `docs/guide/migrating-from-pymupdf.md`,
  `docs/pymupdf-compat-findings.md`, `python/pdfspine/_llms/docs/{api,gotchas}.md`.

### Completed 2026-09-07: `remove_rotation` moves widget / annot rects (branch `fix/remove-rotation`, merged 2026-09-07)

- The Mac Studio WIP commit `9edd635` (cached as `macstudio/ab9e257cbb9ab89c3`,
  on top of `21d636a`) was merged with `main` `9145f9f` (only `CHANGELOG.md`
  conflicted; both entries kept) and finished; `HANDOFF-remove-rotation.md` is
  deleted, its conclusions live in `docs/guide/editing.md` and `DOCPY-037`.
  Closing commit `fc865d6` (`fix(python): let remove_rotation transform widget
  rectangles`), `--no-ff` merge `00b62d9`.
- `Page.remove_rotation()` no longer raises `PdfUnsupportedError` on a rotated
  page with form widgets (it assigned the read-only `Widget.rect`). Root cause of
  the wider bug: `Annot.rect` / `Widget.rect` / `link["from"]` are PDF user space
  (y-up), the content-stream space, while PyMuPDF's are y-down page space; the
  old code applied PyMuPDF's y-down inverse to y-up rects, so 90°/270°
  annotations and links landed off-page and links were transformed twice. Now
  every non-link annotation `/Rect` (widgets included, through `Page.annots()`)
  and every link rect is transformed by the content matrix `mat` exactly once,
  and a single-stream `/AP /N` gets `/Matrix ∘ mat` so the appearance follows
  the content without regeneration; `/MK /R` untouched, return value unchanged.
  Widget `/Rect` matches PyMuPDF 1.28.2 for 0°/90°/180°; PyMuPDF writes an
  off-page rect at 270° (its widgets vanish), pdfspine stays on the page.
- Tests: `DOCPY-037` `rewrites_widget_rects[0/90/180/270]`
  (`test_page_edit_branches.py`); `test_longtail13.py::test_remove_rotation_rewrites_annot_rect`
  now expects `before * ~inv` (the old `before * inv` pinned the off-page bug).
- Risks kept from the handoff: state-dictionary `/AP /N` widgets (real
  checkboxes / radios) only get `/Rect` moved; if `Page.annots()` ever stops
  yielding widgets for PyMuPDF parity, `remove_rotation` needs an explicit
  widget loop via `page.load_annot(widget.xref)`.

### Completed 2026-09-06: `get_text(clip=)` honours the clip (branch `fix/get-text-clip`, merged 2026-09-07 as `5a95731`)

- The WIP branch `17dd57d` (`macstudio/adf6ef49d2e5f6b57`) was merged onto `main`
  `ad00163` and finished; `HANDOFF-clip.md` is deleted. `pdf_text::clip_textpage`
  restricts a built `TextPage` per character (strict bbox overlap, a cut glyph
  kept whole, block / line numbers restart at 0, span / line / block bbox rebuilt
  from the kept chars, image blocks cut to the overlap or dropped, `width` /
  `height` = the clip's); `pdf_api::textpage(page, flags, clip)` applies it, so
  `get_text` in every Rust mode, `get_textpage(clip=)` and `search_for(clip=)`
  see the clipped model. `html` / `xhtml` / `xml` ignore the clip and a supplied
  `textpage=` wins over it, as in PyMuPDF. An empty or inverted clip is *not*
  normalized (MuPDF treats it as empty): nothing is kept and the dict reports
  0 × 0 — measured on real PyMuPDF 1.27.2 (`.venv-oracle`), which the 2026-09-05
  handoff table (1.28.2) had not covered.
- Tests: `SERIAL-CLIP-001..007` (`serialize_unit.rs`), `TEXTPAGE-CLIP-001/002`
  (`textpage_reuse.rs`), `PYTEXT-012..019` (`test_text.py`; 019 is the real-PyMuPDF
  parity check, run with `PYTHONPATH=.venv-oracle/lib/python3.12/site-packages
  .venv/bin/python -m pytest -p pymupdf python/tests/test_text.py -k pytext_019`
  and green). Known, documented divergence: MuPDF tests the glyph *ink* box while
  pdfspine has the glyph cell, so a cell sliver with no ink under a clip edge
  (`bx0 + 0.01`) keeps the glyph here and drops it in fitz.
- No-clip byte identity: text / dict / rawdict / words / blocks digests over every
  local corpus PDF (415 files listed, 318 present and hashed, 7,149 pages — the 77
  `corpus-robustness` and 20 `corpus-eurlex` documents of the frozen 300-manifest
  are not fetched on this machine) are identical before and after the change.
- Exposed by the fix: `Annot.get_text()` / `Annot.get_textpage()` passed the raw
  `Annot.rect` as the clip, but `Annot.rect` (like `Widget.rect` and
  `link["from"]`, see `docs/guide/editing.md`) is PDF user space (y-up)
  while `clip=` is page space (y-down), so once the clip was honoured every
  annotation read an empty region. Both methods now convert the rect through
  `page.transformation_matrix` (`PYTEXT-020`); `Annot.rect` itself is unchanged.
  That user-space convention is now settled on both sides — the `remove_rotation`
  fix merged 2026-09-07 relies on it (see the next record and
  `docs/guide/editing.md`, "Coordinate space of annotation rects"). `DOCPY-030`
  asserted the old accident (a Text-annot icon rect above the text "seeing" it)
  and now asserts the PyMuPDF behaviour.

### Completed 2026-09-06: frozen manifest refreshed (`4e20fb9`, merge `4489aef`)

- `build_corpus.py` gained `--manifest OLD --refresh-stale --freeze NEW`, which
  re-hashes only stale entries and records `previous_sha256` / `previous_size`,
  `supersedes` and `refreshed_utc`. The new
  `conformance/corpus-diff/baselines/glyph-geometry-2026-09-05b-manifest.json`
  (selection `6c7126de…`) differs from the old one in the `typeset-lo-slide.pdf`
  entry only; the old manifest is untouched so the C–G evidence stays verifiable.
- Full 300-document words/text re-run against PyMuPDF 1.28.2: totals identical to
  `glyph-geometry-2026-09-05-summary.json`; 299/300 per-document JSON identical to
  the local post-G cache, the slide fixture differing only in word boxes.

### Completed 2026-09-06: redact keeps `'` and `"` semantics (`3aa558b`, merge `ec798bd`)

- `redact.rs` now emits an explicit `T*` before a rewritten `'` show and
  `aw Tw ac Tc T*` before a rewritten `"` show, on both the mappable-font and the
  verbatim paths. Rust e2e `REDACT-TEXT-010..013` fail on the old code and pass now;
  `PYM4-REDACT-003` checks surviving word boxes against an explicit-operator page
  (PyMuPDF 1.28.2 itself drops the leading when redacting `'`/`"` text, so it cannot
  serve as the oracle for that form). The pre-push gate ran the full workspace tests
  and pytest on the merge.

### Completed 2026-09-05: offline wheel smoke

- `1f82655`: under `--no-index` pip could not resolve `ocrspine-models`; the job now
  installs it first, then `--no-index --find-links dist pdfspine`, and asserts the
  installed version equals the wheel filename. Runs 33970659588 and 33972346887 are
  green on all three platforms.

### Completed 2026-09-05: durable combined coverage

- `55c661c` + `18b7afc`: the coverage job is a combined Rust+Python profile
  (`maturin develop` debug build, merged lcov, `coverage-reports` artifact kept 90
  days, awk guard on the `py-bindings` LH total). Run 33975022511 is green with
  `py-bindings` 2,888/3,468. Codecov was activated on 2026-09-05; run 33975717510
  uploaded both the `rust` and `python` flags. The coverage numbers were superseded
  by the targeted-tests record below.

### Completed 2026-09-05: rawdict geometry cost, Python-object pass

- `13c25f2`: per-span shared geometry floats and interned dict keys; on the 118-page
  EUR-Lex `32006L0112_EN.pdf` retained rawdict RSS 430.7 → 331.5 MiB and streamed
  time 336.3 → 292.4 ms. Superseded by the Rust-side record below.

### Completed 2026-09-05: span anchoring experiment; keep first-glyph

- `fad0bf0` adds `conformance/GLYPH-GEOMETRY-ANCHORING-EXPERIMENT.md`: the 315
  worsening characters are all multi-size spans in two scanned documents; `mode` is
  the only alternative worth revisiting (145 worsened, no metric regresses). No
  product code changed.

### Completed 2026-09-05: docs freshness (`55f4329`, merge `d65b61c`)

- README, `docs/BENCHMARKS.md`, `PARITY.md`, the migration guide, `docs/cli.md` and
  the `_llms` docs no longer carry stale numbers: render SSIM 0.945 → 0.984, the
  "1.74× faster" wording, PARITY body 21 → 16 deferred, the migration guide's
  not-yet-implemented list, and OCR is no longer described as out-of-scope.

### Completed 2026-09-05: cargo-vet converged (`1a85845`; CI blocking in `8badb4d`)

- `1a85845`: 187 → 0 unvetted crates. `cargo vet import` isrg (−24) and zcash (−7);
  `cargo vet trust` for 13 publishers, 51 entries, all already trusted by
  mozilla/bytecodealliance, expiring 2027-09-05; `regenerate exemptions` left 105
  exemptions over 102 crates. Everything lives in `supply-chain/`.
- `8badb4d` makes the CI job blocking; run 34000786220 is the first green run of it.
- Rule: a PR that changes `Cargo.lock` must run `cargo vet` locally and commit
  `supply-chain/`.

### Completed 2026-09-05: markdown_to_pdf links and outline (`be90043`, `1a5a9e7`, merge `8bb7d8a`)

- `links=True` / `toc=True` keywords: URI and mailto link annotations, in-document
  anchors as GoTo (`/XYZ` top), headings → `/Outlines`. A document with no links and
  no headings produces byte-identical output.
- 14 Rust + 4 Python tests (MARKDOWN-TO-PDF-011..014; 014 needs `pytest -p pymupdf`).

### Completed 2026-09-05: RAG export (`5708858`, `df4f08c`, `8ca8f14`, merge `e228833`)

- `Page.get_text("layout")` / `get_text_layout(y_tolerance=3.0)`, `Page.to_markdown()`,
  `Document.to_markdown()` / `save_markdown()` (font-size-clustered headings, lists,
  GFM tables, emphasis, image placeholders). Pure Python (`_layout.py`,
  `_markdown.py`), 51 tests.
- Pre-existing bug found: the Rust side of `get_text(clip=)` does not clip in the
  text/dict modes; the Python layer filters by bbox itself. Queue item 1.

### Completed 2026-09-05: targeted tests from the combined profile (`4149071`, `2b7df16`, `d3ed6fa`, merge `2b316bf`; fmt `84b4974`)

- 295 new tests (Rust 72, Python 223). Combined profile: Rust workspace lines
  86.95% → 90.85%; Python lines 82.04% → 98.71%, branches 63.75% → 95.26%, combined
  78.03% → 97.95%; `fail_under` 77 → 96 (`d3ed6fa`).
- Top-5 files now: `pdf-api/src/lib.rs` 97.21%, `py-bindings/src/lib.rs` 92.30%,
  `type1.rs` 94.96%, `redact.rs` 96.77%, `render.rs` 87.87%.
- Two pre-existing bugs found: `Page.remove_rotation()` raises `PdfUnsupportedError`
  on a rotated page that has widgets (`document.py` around L3428); `redact.rs`
  rewrites the `'` and `"` operators as a bare `TJ`, losing the implicit newline and
  spacing (around L363–385). Both fixed: redact `3aa558b`, `remove_rotation`
  2026-09-07.

### Completed 2026-09-05: reading order stages 1 + 1.5 (`948ebd1`, merge `cc3ebbc`); P3-1r resolved

- Variant (e): stage 1 spanning partition plus stage 1.5 (geometric DFS over the
  regions of X-root pages, regions atomic; Y-root pages byte-identical).
- PMC 7 clean documents: order 0.9391 → **0.9600** (fitz 0.9605), lev 0.7243 →
  0.7439 (fitz 0.7445); PMC212689 order 0.5994 → **0.7456** (fitz 0.7492). govinfo
  FR running-header misplacement 850/2492 pages (34.1%) → **64 (2.6%)**, fitz
  64/2517. EUR-Lex 40: 0.9371/0.9772 → 0.9372/0.9773 (no regression); born 6:
  bit-identical. Frozen 300-document manifest: 42 documents / 285 pages change, 284
  of them pure block permutations plus one footnote band.
- Stage 2, nine black-box probes: PyMuPDF's default `get_text` block order is paint
  order with no geometric reordering, so premise B1 of the root-cause document does
  not hold.
- The "accepted won't-fix" on P3-1r (§4 and §6 below) rested on PMC212688 / PMC176547
  regressing; both are mis-paired corpus entries, so that reasoning is withdrawn.
  P3-1r is resolved by `948ebd1`; the remaining stages 3/4 are queue item 3.

### Completed 2026-09-05: OCR Latin gap root-caused (`14eb86b`, `dd71582`, `0dde2e2`, merge `46ae765`; rev bump `942d3bf`, merge `f3641c9`; ocrspine `e810a9c`)

- Root cause: the ocrspine recognizer padded crops on the right with black
  (normalized −1.0, read as ink). With mid-gray padding Latin goes 0.839 → **0.990**
  (Tesseract 0.988) and CJK 0.989 → **0.993**, speed unchanged. `942d3bf` picks up
  the ocrspine rev; `cargo vet` needed no change.
- The old 0.867 Latin figure in `docs/BENCHMARKS.md` §6 was a PP-OCRv4-era number;
  §6 is re-measured. `test_paddle_clean_scan_latin_is_exact` is now a regression
  assertion; `14eb86b` records raw text and per-token Latin misses in the benchmark.
- Left alone: 5 pre-existing `cargo fmt --check` violations across the ocrspine
  crates (queue item 9). `9f8f60d` formats the new pytest file.

### Completed 2026-09-05: rawdict cost, Rust side (`ef8c3f9`, `7ced70a`, `63c0cf5`, merge `4c6c6fe`)

- The real hot spot was CPython's cyclic GC tracking 4 tuples + 1 dict per glyph
  (16.7% of time) → `PyObject_GC_UnTrack` (`ef8c3f9`). The `DictChar` copy was only
  3–4%, so dict/rawdict now build from the TextPage model directly (`7ced70a`); the
  `rendered_font_size` de-duplication (`63c0cf5`) is below noise.
- Same 118-page document: streamed rawdict 311.4 → 249.5 ms (−19.9%), retained
  378.3 → 265.0 ms (−29.9%). Versus pre-geometry: streamed +45% → **+12.3%**,
  retained +45.8% → **+1.2%**; retained RSS stays +14.0% (structural). 300-document
  digests: 0 differences.
- Rejected: `PyList` preallocation (2–4% slower) and template dicts (slower).

### Completed 2026-09-05: typeset TS-12 line-height rule (`32e6232`, merge `00c94b2`)

- `LineHeightRule::{FontMetrics, FontIndependent}`; the pptx path uses the
  PowerPoint/Impress rule. pptx SSIM against the LibreOffice 26.8 oracle 0.9228 →
  **0.9777**, docx 0.9815 unchanged; the default path is byte-identical; 149
  pdf-typeset tests.
- Side effect: `typeset-lo-slide.pdf` changed, so its sha256/size in the frozen
  300-document manifest is stale (1/300) and `build_corpus.py` hard-fails. Queue
  item 2.

### Completed 2026-09-05: OCG layers (`18c17fb`, `d5699d7`, `b2153a4`, merge `f31a118`)

- All 7 symbols implemented: `get_layers` / `add_layer` / `switch_layer` /
  `set_layer_ui_config` / `get_oc` / `get_ocmd` / `set_ocmd`. Rendering and text
  extraction honour `/OC` on XObjects and BDC/EMC marked-content sections. OCMDs are
  evaluated per ISO 32000-1 (MuPDF 1.28 ignores `/VE` and has AllOn/AnyOff bugs).
- COMPAT: **694/769 = 90.2%**, deferred 16 → 9. `layer_ui_configs()` `number` is now
  the row index (parity fix).
- Known gap (`insert_text` / `insert_image` / `Shape` with `oc=` did not emit
  BDC/EMC) closed 2026-09-08 — see "Completed 2026-09-08: OCG gaps" above.

### Completed 2026-09-05: render performance (`23429fd`, `af728f0`, `2909490`, merge `64ea53d`)

- Per-glyph coverage-mask cache (4×4 sub-pixel phases, `pdf-render/src/glyph_cache.rs`)
  and an `Arc<Mask>` copy-on-write clip. Corpus median 18.0–19.2 ms → 10.9–11.0 ms;
  relative to fitz 1.92–2.00× slower → **1.21–1.28×** (`conformance/BENCH.md`:
  11.40 vs 8.93 ms = 1.28×, M4 Max, fitz 1.28.2); 26/26 documents faster.
- SSIM mean 0.9471 / median 0.9879 bit-identical before and after; per-page within
  ±0.001 (govdocs1-00056 −0.0012 is phase-quantization noise); PNG differences only
  on glyph AA edges. An `into_pixmap` fast path measured slower and was rejected.
- The bench corpus fetched 27/30 (three CDC MMWR files return 403). Pre-existing and
  untouched: govdocs1-00074 renders near-blank (SSIM 0.2654). Queue item 4.

### Coordination notes (2026-09-05)

- The CI coverage job runs `maturin develop` (debug) and the combined lcov is correct
  (run 33975022511: `py-bindings` 2,888/3,468). Codecov is active and ingests both
  the `rust` and `python` flags.
- The `.venv` extension on `main` is rebuilt by the gate itself when the Rust
  inputs change (see the `extension` phase in `scripts/quality_gate.py`); no manual
  `maturin develop --release` is needed before pushing.

### Glyph geometry A–G: complete, do not restart

- **A/B:** public geometry fields, serializers, Python surface, SVG `Trm`, tests,
  and documentation landed; ancestry/rebase validation completed.
- **C:** the frozen hash-verified 300-document manifest covers 1,887 sampled pages;
  baseline/current/F/G have 0/300 extraction JSON differences and unchanged
  word/text projections.
- **D:** the fixed 30-document GT slice is unchanged across revisions. Its EUR-Lex
  component is the historical five-document Greek slice, not the 40-document full
  corpus.
- **E:** rawdict memory was reduced substantially and the remaining time/RSS cost
  was measured rather than described as free.
- **F:** 8,523 span splits across 79 documents; the flattened geometry projection
  remains identical across 6,812,936 characters. The documented alphabetic and
  leader-dot fragmentation is an accepted structural cost.
- **G:** 5,495,174 uniquely matched glyph sizes improve, 308,367 are unchanged,
  and 315 worsen due to the first-glyph span representative; per-character values
  remain correct. The release gate is 1,702 Rust tests and 814 Python tests passed,
  with 63 Python skips.

> **Single source of truth.** Per-symbol disposition lives in **`COMPAT.toml`**, generated from
> `scripts/_compat_catalog.py` (guarded in CI). **Never hand-edit `COMPAT.toml`** — change dispositions in
> the catalog and regenerate.
>
> **Historical completion record — Markdown → PDF original extension (2026-07-02).** See **§9**: a
> brand-new top-level `pdfspine.markdown_to_pdf()`, **NOT** part of the fitz-parity Phases 0–4 above.
> MD-0..MD-4 all landed 2026-07-02 (CJK **Option A**); P3-5 GriTS scored the same day. This note predates
> the public releases; the current restart state and remaining work are in §0.

## 1. Historical product snapshot (verified 2026-06-19)

- **Gate:** 1349 Rust tests + 593 pytest fns floor (locally 658 pytest passed / 1 skipped / 8 xfailed) green ·
  clippy `-D warnings` clean on both lean and OCR variants · 0 real `TODO`/`unimplemented!`/`panic!` in
  `crates/` (4 guarded `unreachable!`) · full 7-job CI matrix over 3 OSes × 4 Pythons + an OIDC
  trusted-publishing `release.yml`. (The only local failures — 3 Rust + 7 pytest OCR tests — stem from a
  broken local tesseract/leptonica install, an env defect, not code; a clean machine still meets the
  1349/593 floors.)
- **API parity (current):** **695 / 769 implemented (90.4%)** — consistent across `COMPAT.toml`, README, and
  PARITY.md. 8 deferred · 66 out-of-scope. The remaining deferred symbols are the long tail (device-replay,
  and a few Type0/Type3 edges).
- **Text extraction:** at fitz parity for **single-column AND multi-column**. The multi-column engine landed
  (06-16 PM) and **P3-2 verified it** (2026-06-20, fresh GT): PMC order **0.965 / 0.995** vs fitz 0.975/0.997,
  born-digital **0.996** vs 1.000 — within 0.000–0.009 per column doc (PMC212687 0.083→0.996, born 2col
  0.549→0.997). CJK / EUR-Lex / GovInfo at parity; Arabic/bidi beats fitz (logical order, UAX#9 reorder). One
  ordering-only residual: PMC212689 (order 0.645, tokens all present) → P3-1r.
- **Rendering (`get_pixmap`):** **SSIM 0.984 mean / 0.989 median** vs fitz (re-measured 2026-06-21 over 46
  docs) — **at/near parity**, up from 0.945 once the render-fidelity fixes landed: **P1-1** Liberation std-14
  (the worst pages were blank non-embedded standard-14 text), **P3-3** Indexed/Separation/DeviceN + `/Decode`,
  **P3-3r** CMYK black point (pure-K → 34,31,31 exact; saturated-CMY still differs, an inherent ICC limit),
  **P4-2** embedded Type1 (eurlex `32006L0112_ES` 0.527→0.993), **P1-1r** Symbol/ZapfDingbats (OFL Noto). No
  page is below 0.92 now (was 3 below 0.72); the new worst-10 are AA/hinting sub-pixel residuals, not missing
  content.
- **OCR:** Tesseract adapter + pure-Rust PaddleOCR (PP-OCRv5 via `tract`) both shipped, Python-selectable,
  scanned→searchable proven end-to-end, beats fitz on CJK. The published `pdfspine` wheel compiles OCR in
  but embeds **no models**; the shared base dependency `ocrspine-models` supplies the weights, so a bare
  `pip install pdfspine` is full-OCR-capable offline and `[ocr]`/`[all]` are compatibility no-ops. Models
  resolve at runtime `PDFSPINE_OCR_MODELS` → shared package → legacy companion → in-repo dev fallback. The
  per-box `recognize()` loop is now **rayon-parallel** (P4-3 done: 3.49× on a 42-box page, byte-identical).
- **Performance:** pdfspine **beats fitz on open (1.26×)** and **text (2.75×)** — the ops users actually
  call; render is 1.74× faster than before but still ~2.3× slower than pypdfium2 (a C engine, not the parity
  target). **All render-perf work is deferred** — see §5 "Deferred for v1".

## 2. Harness (reuse, don't rebuild)

Objective ground-truth + differential harness in `conformance/gt/` (scripts committed; corpora/cache/
`*-results.json` gitignored, regenerable):
- `run_gt.py` — scores pdfspine vs fitz vs pdfminer vs SAME ground truth → `GT-REPORT.md`.
- `score.py` — decomposed metrics (lev/f1/jaccard/order), CJK-aware, NFKC.
- Fetchers: `born_digital.py`, `born_cjk.py`, `born_arabic.py`, `pmc_fetch.py`, `fetch_eurlex.py` (8 langs),
  `fetch_govinfo.py`, `fetch_robustness.py` (GovDocs1/SafeDocs, zip64 range-extraction).
- `tables_diff.py` — find_tables vs fitz (currently fitz-**agreement** only, no gold GT — see Phase 3).
  `render_diff.py` — get_pixmap vs fitz (SSIM).
- Real-corpus differential: `conformance/run_validation.py` + `fetch_corpus.py`.
- **Venvs:** `.venv` (pdfspine wheel) is the engine under test; `.venv-oracle` (real fitz 1.24.14 + pdfminer +
  pypdfium2 + rapidocr) is the GROUND-TRUTH oracle. **In `.venv`, `import fitz` is the pdfspine SHIM** — for
  true correctness always cross-check against `.venv-oracle`. No oracle output is ever committed. **Set up
  (2026-06-20):** `.venv-oracle` holds real PyMuPDF and is the live fitz reference (`.venv-oracle/bin/python`).
  **⚠ Version drift found 2026-07-02:** it now actually holds **1.27.2.3**, not the documented 1.24.14 COMPAT
  baseline (someone upgraded it). For baseline-pinned adjudications, spin a pinned venv:
  `python -m venv <dir> && <dir>/bin/pip install pymupdf==1.24.14` (the 2026-07-02 encryption adjudication
  ran both — identical answers on every probed point).
- **Reproducibility debt — RESOLVED (P0-6 + P0-6r):** committed manifests/reports no longer hard-code
  `/workspace/pypdf`, and `run_gt.py` now resolves each corpus pdf/nxml relative to its manifest dir (falling
  back to the basename beside the manifest), so even the gitignored corpus manifests' stale absolute paths no
  longer break scoring after a rename. (Closed while regenerating the GT reports during P3-2.)

## 3. Correction log — where the previous A–F framing was wrong

This doc used to be organized as priority areas A (OCR) / B (parity) / C (rendering) / D (extraction) /
E (perf) / F (polish) with HIGH/MEDIUM/LOW labels. A code-verified survey found that framing materially
mis-stated the work. The phased plan in §4 replaces it. Key corrections (all carry `file:line` evidence):

| # | Old framing said | Verified reality | Where |
|---|---|---|---|
| C1 | (silent) | **Version hard-pinned `0.0.0`**; no tag→version in `release.yml`. A tagged release ships a `0.0.0` wheel. **Hard blocker.** **✅ FIXED in Phase 0 (P0-1).** | `pyproject.toml:8`, `Cargo.toml:24`, `crates/py-bindings/src/lib.rs:33`, `.github/workflows/release.yml:48` |
| C2 | §7: "always `PdfUnsupportedError`, never `AttributeError`" | **~50 of 56 deferred symbols raise bare `AttributeError`.** `_UNIMPLEMENTED_*` maps cover only 2; the guard never checks runtime behavior. **✅ FIXED in Phase 0 (P0-2)** for the 40 Page/Document deferred symbols; the 5 deferred members on non-subclassable `_core` types then **✅ FIXED in P0-2r** (Rust `__getattr__`). | `python/pdfspine/document.py:37,2276,3700`, `scripts/compat-symbol-guard.py` |
| C3 | §F: Font-program refactor is the keystone that unblocks std-14 rendering | **False.** Renderer builds its own `GlyphFont` from `/FontFile*`; never consults `pdf_fonts::Font`. Std-14 fix = bundle a fallback family (independent). Refactor payoff = +2 API symbols only. | `crates/pdf-render/src/render.rs:497,528`, `crates/pdf-fonts/src/font.rs` |
| C4 | §D: "text already at parity, diminishing returns" | Read as overstated off a **stale 06-16-morning report** (PMC 0.08–0.44, born 0/6); the multi-column engine landed 06-16 PM and **✅ P3-2 verified parity** (2026-06-20; numbers restated 2026-09-04): the 0.965/0.995 PMC order figure was computed over 12 documents, 5 of which are mis-paired — PLoS Biology published one Research Digest *section* PDF that the PMC OA package attaches to every synopsis in it, so those PDFs are a strict superset of their own XML ground truth. Those 5 are now quarantined out of the aggregates (`run_gt.py::pairing_verdict`). Over the 7 clean documents PMC order is **0.939/0.996** vs fitz **0.961/0.996**; 3 of the 4 nominal losses are −0.000, i.e. ties at three decimals. Parity therefore holds on every clean document except PMC212689 (0.599 vs 0.749 → P3-1r). born 0.996 vs fitz. | `conformance/gt/GT-REPORT-pmc.md`, `GT-REPORT-born.md` |
| C5 | (an earlier draft claimed a 648-vs-647 count drift) | **No drift** — that "648" was a `grep` artifact counting the comment legend line. COMPAT body, `[meta]`, README, and PARITY are all consistent at **647 / 84.1%**. No doc-number change needed. | `COMPAT.toml:31`, `README.md:14`, `PARITY.md:40` |
| C6 | 4 symbols listed deferred | `Page.links`, `Page.first_link`, `Document.outline`, `Document.extract_image` are **implemented + live** (missed by `_reconcile_batch34`). Free +4. **✅ FIXED in Phase 0 (P0-3)** — flipped + COMPAT regenerated to 651 / 84.7%. | `python/pdfspine/document.py:1513,1518,3206,3038` |
| C7 | §3.B `convert_to_pdf` = "heavy ops" / stub | Rust impl **finished** (`imagedoc::convert_to_pdf`, `image_to_pdf`); just **unexposed** in py-bindings. Image-input case is a small binding task. | `crates/pdf-image/src/imagedoc.rs:137`, `crates/pdf-api/src/image.rs:206` |
| C8 | §E render-perf TODOs (glyph cache, q/Q clones, rayon, JPEG2000) | Mostly mis-stated: outline-Path **and** ObjRef program caches **exist**; paints split-borrow (only `Canvas::save` clones); `get_pixmap` **already releases the GIL** (cross-page parallelism works today); JPEG2000 is **already a wired codec** (upstream-bound). | `crates/pdf-render/src/render.rs:434,471`, `canvas.rs:173`, `py-bindings/src/lib.rs:1802`, `codecs/jpx.rs` |
| C9 | §C: "synthetic-bold renders heavier than fitz" | **Unsupported** — no embolden code path exists. If anything pdfspine renders *lighter*. | `crates/pdf-render` |
| C10 | (silent) | **3 CI "guard" scripts are always-exit-0 M0 stubs** wired as named green checks (incl. the AGPL/license-provenance gate) — false confidence. **✅ FIXED in Phase 0 (P0-4)** — all 3 now enforce real invariants (proven by canary-and-revert); license provenance is enforced affirmatively via an allowlist instead of a raw GPL byte-scan (which false-positived on real public-domain fixtures). | `scripts/{test-order-guard,catalog-status-guard,manifest-lint}.py`, `.github/workflows/ci.yml:152` |
| C11 | §5: "folder rename = FINAL step" | Folder rename is **done** (cwd is `pdfspine`), but 7 committed files still hard-code `/workspace/pypdf` — harness reproducibility is broken until cleaned. **✅ FIXED in Phase 0 (P0-6)** — committed reports de-absolutized to repo-relative; only the gitignored/regenerable corpus manifests remain (→ P0-6r). | `conformance/gt/corpus-*/manifest.json`, `GT-REPORT-tables.md` |
| C12 | (silent) | **Silent wrong-answers:** `Page.get_text(clip=...)` drops the clip for `text/dict/json/html`; `Font(fontfile=/fontbuffer=)` silently returns Helvetica; `get_textpage_ocr(full=False)` silently does full-page OCR. | `crates/py-bindings/src/lib.rs:1481,4081,1527` |
| C13 | §3.B Pixmap(3) grouped flat | `samples_ptr` / `__array_interface__` are **small** (ride the existing `samples_mv` buffer protocol); only `warp` is medium. | `crates/py-bindings/src/lib.rs:3684,3697` |
| C14 | §E OCR: only "more languages" + "model distribution" | **OCR `recognize()` per-box loop is sequential** — rayon-parallelizing it is the single biggest *absolute-time* OCR speedup (seconds/page), far bigger than any render-perf item. | `crates/pdf-ocr/src/paddle/mod.rs:77` |

## 4. Phased plan

Effort: **S** ≈ hours · **M** ≈ 1–2 days · **L** ≈ multi-day. Each task lists **why · files · effort/impact
· Acceptance** (the green condition that means "done").

### Phase 0 — COMPLETE (2026-06-19) — committed on branch `phase0-blockers` (98a437a; P0-5r in ff6495c)

All six blockers landed and were verified (full §8 suite). Done summary:

- **P0-1 · Version-from-tag** — DONE. `pyproject.toml` `dynamic = ["version"]`; `__version__` resolves via `importlib.metadata` (falls back to `_core.__version__` in a raw tree); new `scripts/set_version_from_tag.py` bumps the workspace `Cargo.toml` + first-party path-dep reqs; `release.yml` gained a tag-guarded set-version step in both the wheels matrix and sdist jobs. Dev tree stays `0.0.0`; a tagged CI build ships the tag (proven with `v9.9.9`, reverted).
- **P0-2 · Deferred → `PdfUnsupportedError`** — DONE for the 40 Page/Document deferred symbols. Catalog now emits `python/pdfspine/_compat_deferred.py` (a self-maintaining `frozenset`, ships in the wheel); `Page/Document.__getattr__` route deferred members through it → `PdfUnsupportedError` with name+hint. Dead `_UNIMPLEMENTED_PAGE['get_pixmap']` removed; new `test_deferred_symbols.py`; `compat-symbol-guard.py` extended with lockstep + runtime checks. **Residual → P0-2r.**
- **P0-3 · Flip 4 + regen COMPAT** — DONE. The 4 flipped deferred→implemented in `_compat_catalog.py`; COMPAT regenerated to **651 / 52 / 66 = 769, coverage 84.7%**; README + PARITY counts refreshed (Document 119/17, Page 92/23). No count drift; the 4 verified live/non-stub via the in-process fitz shim (`.venv-oracle` unavailable — see §2).
- **P0-4 · Real CI guards** — DONE. All three (`test-order-guard`, `catalog-status-guard`, `manifest-lint`) now enforce real invariants, each proven by a canary-and-revert: catalog-guard re-renders COMPAT + baseline in-process and byte-compares; test-order-guard enforces 1:1 between catalog `red` rows and `RED: <ID>` source tags; manifest-lint enforces the affirmative-license allowlist + well-formed sha256 + no stale absolute paths. The raw GPL byte-scan was dropped (false-positived on real public-domain fixtures).
- **P0-5 · OCR wheel-bloat → feature-split** — DONE. `paddle-ocr` is default-OFF across pdf-ocr / pdf-api / py-bindings (`ocr` alias on py-bindings); models load at runtime from `PDFSPINE_OCR_MODELS`/`models/`. Lean default cdylib **6.75 MB** (was 37.1 MB); OCR build 21.4 MB; lean install raises `PdfUnsupportedError` pointing to `pdfspine[ocr]`. **Residual P0-5r — ✅ RESOLVED (see below).**
- **P0-6 · CHANGELOG + stale paths** — DONE. New `CHANGELOG.md` (Keep-a-Changelog + SemVer); `GT-REPORT-tables.md` de-absolutized to repo-relative; `run_gt.py` already resolves repo-root-relative. **Residual → P0-6r.**

**Residuals carried forward:**

- **P0-2r · `_core` PyO3 deferred members raised `AttributeError`** — *Rust-core* — **✅ FIXED (2026-06-21).** A Rust `__getattr__` on Pixmap / DisplayList / Tools makes their 5 deferred members (Pixmap.warp, DisplayList.get_textpage/run, Tools.set_annot_stem/set_subset_fontnames) raise `PdfUnsupportedError` on instance access (not `AttributeError`); xfails flipped to real asserts + a drift guard added. (The deferred set is **5 members**, not the 12 an earlier estimate carried.)
- **P0-5r · OCR publishing — ✅ RESOLVED (2026-06-19, commit `ff6495c`)** — chose **Option A: a model-data companion + the OCR feature compiled into the published wheel**. The published `pdfspine` wheel compiles the `ocr` feature in (via `[tool.maturin] features`) but embeds no models; the ~16 MB models ship as a new `pdfspine-ocr-models` data distribution (`packages/pdfspine-ocr-models/`, hatchling force-include from `crates/pdf-ocr/models` — no git duplication) that the `[ocr]` extra depends on. `document.py` sets `PDFSPINE_OCR_MODELS` from the installed companion for `engine="paddle"`; resolution order PDFSPINE_OCR_MODELS → companion → in-repo dev fallback → clear `PdfUnsupportedError`. `release.yml` publishes both dists via OIDC trusted publishing; `docs/RELEASE-PYPI.md` §D.1 documents the flow.
  - **Current state (supersedes the distribution detail above):** the family now
    uses the shared base dependency `ocrspine-models`. The pdfspine wheel still
    compiles in the engine and embeds no weights; `[ocr]`/`[all]` are compatibility
    no-ops, and legacy `pdfspine-ocr-models` is only a runtime fallback.
- **P0-6r · corpus-path rename-proofing — ✅ DONE.** Fixed on the reader side (the approach the summary table records): `run_gt.py::_resolve_corpus_path` falls back to the pdf's basename next to the manifest, so the gitignored/regenerable corpus manifests (`conformance/gt/corpus-*/manifest.json`) resolve even when they still embed dead pre-rename absolute paths — the harness is rename-proof regardless of what a manifest embeds. (`fetch_corpus.py` itself already emits manifest-relative paths, e.g. `corpus/<file>.pdf`, so no writer change was needed.)

### Phase 1 — COMPLETE (2026-06-19) — committed on `main`

All three pre-launch quality items landed and were verified (full §8 suite; the new accuracy gate green). Done summary:

- **P1-1 · Liberation std-14 fallback fonts** — DONE. Bundled the 12 base-14-covering **Liberation 2.1.5** faces (**SIL OFL 1.1**, ~4.2 MB) under `crates/pdf-fonts/fonts/liberation/`; `render.rs::liberation_substitute` maps standard-14 names (+ Arial/Times New Roman/Courier New aliases, refined by `/FontDescriptor` serif/fixed-pitch/italic/force-bold) to them when a simple font has no embedded `/FontFile*`. Non-embedded Helvetica/Times/Courier body text now renders real glyphs instead of blank (real-page ink coverage +5..+10 pts; a bare `/Helvetica` with no `/FontDescriptor` also covered). `std_widths` stays authoritative for advances. NOTICE + per-dir PROVENANCE + `docs/guide/license.md` carry the OFL provenance. **Residual → P1-1r — ✅ FIXED 2026-06-21** (Symbol/ZapfDingbats now render via bundled OFL Noto fonts).
- **P1-2 · `/Decode [1 0]` ImageMask** — DONE. `draw_image_mask` reads `/Decode` (or inline `/D`) and inverts which sample paints; an inverted stencil no longer fills solid. Regression test added.
- **P1-3 · CI accuracy/SSIM regression gate** — DONE. Three tiny clean-room **CC0-1.0** born-digital fixtures (`fixtures/born/`, reproducible via `conformance/gt/make_ci_fixtures.py`, manifest-lint-cleared); `run_gt.py` gained a **no-oracle** reading-order gate vs inlined `gt_text` (`ci_manifest.json`) and `render_diff.py` a **committed-reference SSIM** gate (`conformance/gt/ssim-refs/`, captured post-fix). New `ci.yml` `accuracy-gate` job fails on regression. Thresholds carry margin (order 0.90, SSIM 0.97); both fail-paths verified. **Note:** with `.venv-oracle` absent, the SSIM gate is self-referential against committed buffers (still catches any renderer change — the requested no-oracle design).

**Residual carried forward:**

- **P1-1r · Symbol/ZapfDingbats fallback — ✅ DONE (2026-06-21)** — *was S · Low* — bundled 3 **OFL (SIL OFL 1.1)** Noto faces under `crates/pdf-fonts/fonts/symbols/` (~1.4 MB: NotoSansMath for Symbol's Greek/math, NotoSansSymbols2 for the ZapfDingbats block, NotoSansSymbols for the 5 crosses). `render.rs::std14_substitute` returns them for non-embedded Symbol/ZapfDingbats, reusing the existing Symbol/ZapfDingbats encoding→Unicode tables + `std_widths` for advances. Coverage **ZapfDingbats 94/94; Symbol 95/97**. Chose OFL over the AGPL URW drop-in to keep the crate Apache-clean — the tradeoff is the glyph SHAPES differ from Adobe's, so SSIM vs fitz is **<1.0 on these (rare) pages** (Symbol 0.61, ZapfDingbats 0.16) — correct semantic glyphs, not blank. **Residual:** `Euro` (U+20AC) + `radicalex` (U+F8E5 PUA) render `.notdef` (2 rare codes, documented in the font PROVENANCE).

### Phase 2 — COMPLETE (2026-06-20) — committed on `main`

All four parity-push clusters landed (+29 symbols, coverage 84.7%→88.4%, deferred 52→23) and were
oracle-cross-checked against real PyMuPDF 1.24.14 (`.venv-oracle`) with zero regressions. Done summary:

- **P2-1 · Page draw-convenience + loader/alias cluster (12 symbols, pure-Python)** — DONE. `draw_curve`/`draw_quad`/`draw_sector`/`draw_squiggle`/`draw_zigzag` (page-level draw convenience over `Shape`), `load_links`/`update_link`, `load_annot`/`load_widget`, `delete_widget`, `cluster_drawings`, `is_wrapped` — all flipped + regen + oracle-checked + tested.
- **P2-2 · `Document.convert_to_pdf` (image inputs)** — DONE (1 symbol). The finished Rust impl (C7) is now exposed; `Document.open` transparently handles image files, raising `PdfUnsupportedError` only for non-image input (fitz-correct). Oracle-checked.
- **P2-3 · Small binding clusters (9 symbols)** — DONE. `Pixmap.samples_ptr`/`Pixmap.__array_interface__` (numpy zero-copy), `Tools.image_profile` + module-level `image_profile`, `Page.language`/`set_language`, `Page.set_contents`, `Document.get_outline_xrefs`, `Document.embfile_upd` — all flipped + regen + oracle-checked + tested.
- **P2-4 · Medium parity items (7 symbols)** — DONE. TOC edits (`Document.set_toc_item`/`del_toc_item`), `Document.version_count`, `Document.extract_font`, `Document.subset`, `Page.add_widget`, `Page.add_caret_annot` — semantics validated vs `.venv-oracle` (fitz's in-place rewrite, not full rebuild).

**Residuals carried forward:**

- **P2r-1 · `set_toc`/`get_toc` page-mapping off-by-one** — *S · correctness* — **✅ FIXED (2026-06-21).**
  Fixed at the py-bindings boundary: PyMuPDF TOC pages are 1-based while the core `TocEntry.page` is 0-based;
  `get_toc` now `+1` / `set_toc` now `-1` with fitz clamping. Oracle-verified (`test_pytoc_004`).
- **P2r-2 · `image_profile` dict-key divergence — RESOLVED, NOT-A-BUG (2026-06-21)** — *S · Low* — **closed.**
  The earlier "divergence" premise was wrong: pdfspine's `image_profile` **already** matches the authoritative
  PyMuPDF `JM_image_profile` dict shape (`colorspace` as an int + a `cs-name`; no `type`/`size`/`colorspace.n`).
  No change needed.

**Note:** three P2 symbols (`image_profile`, `Pixmap.__array_interface__`, `Page.set_language`) could **not** be live-diffed because PyMuPDF 1.24.14's own runtime is broken for them (SWIG marshalling bugs); pdfspine implements the **documented PyMuPDF contract** for these.

### Phase 3 — Post-launch correctness

- **P3-1 · Multi-column reading-order engine — ✅ EFFECTIVELY DONE (verified 2026-06-20)** — *was L · High*
  - The recursive XY-cut + occupancy-valley gutter engine **already landed** (commits `9ff0e6a`/`e56bcb9`/`633f0f6`/`06d24c8`, 06-16 PM). Fresh GT (P3-2): PMC order **0.965/0.995** vs fitz 0.975/0.997, born-digital **0.996** vs 1.000 — within 0.000–0.009 per column doc (PMC212687 0.083→0.996, born 2col 0.549→0.997, 3col 0.409→0.996). No single-column regression; the P1-3 gate now guards it.
  - **Residual → P3-1r — ACCEPTED / WON'T-FIX (2026-06-21)** (*ordering-only, inherent tradeoff*): PMC212689
    scores order 0.645 vs fitz 0.749 — content at full parity (f1 0.940 / jaccard 0.868), only reading-order
    placement differs on this one real-world 2-col doc. A decisive experiment showed any ordering change that
    helps PMC212689 (+0.10, beats fitz) regresses PMC212688 (−0.19) and PMC176547 (−0.02); fitz itself is
    content-order-based (scores only 0.749 here too). Reverted — `layout.rs` == HEAD. Accepted as an inherent
    content-vs-geometric-order tradeoff, not an open todo.

- **P3-2 · PMC near-zero collapse — ✅ DONE (2026-06-20): diagnosed as a STALE REPORT, not a bug** — *M · High*
  - Root cause: `GT-REPORT-pmc.md`/`GT-REPORT-born.md` were generated 06-16 **morning**, before the column engine landed that afternoon. Independently verified the current build is at fitz parity (PMC212687 pdfspine 69409 vs fitz 69385 chars, direct word-jaccard 0.987; born multi-column jaccard 1.0). **No content-dropping bug exists.** Both reports regenerated against the current build + oracle; `run_gt.py` stale-path resolution + score-arg-swap fixed (closing **P0-6r**).

- **P3-3 · Indexed/Separation/DeviceN colorspaces + `/Decode` — ✅ DONE (2026-06-20, `9b01deb`)** — *was L · Medium*
  - New `crates/pdf-core/src/colorspace.rs` — one coherent `ColorSpace` resolver + the shared `PdfFunction` evaluator (types 0/2/3, moved from pdf-render, generalized multi-input for DeviceN). Indexed images now look up the palette; Separation/DeviceN run the tint transform; `/Decode` is applied generally (DCT/JPX excluded to avoid double-apply); and the vector `cs`/`scn` path (`interp.rs` + `state.rs`, q/Q-saved) runs the transform so a **dark 1-component Separation fill no longer renders white**. Pixel-exact vs the fitz oracle on synthetic Indexed/Separation/DeviceN//Decode cases; 4 pdf-core unit + 6 render-integration pixel tests; P1-3 SSIM gate green (no reference drift).
  - **Residual → P3-3r — ✅ FIXED (2026-06-21)** (*was S · Low*): added a **SWOP-like K-axis black point**
    across the 4 render paths, so pure-K (`0 0 0 1 k`) now renders **(34,31,31)** exact vs fitz (was 0,0,0).
    Saturated-CMY primaries still differ (an inherent ICC limitation, documented in code); ICC-accurate spaces
    stay out-of-scope (ICCBased falls back by `/N`); DeviceN type-0 multi-axis tables use nearest-sample per
    non-primary axis. Minor documented inconsistency: the `pdf-edit/src/annot.rs` annotation-appearance
    authoring path was left on the naive transform (out of render scope).

- **P3-4 · Cheap correctness insurance — ✅ DONE (2026-06-20)** — *was S–M · Low–Medium*
  - **Kangxi fold:** `crates/pdf-fonts/src/cmap.rs::invert_to_cid_unicode` now NFKC-folds Kangxi Radicals (U+2F00–U+2FDF) to the canonical ideograph on the predefined-CMap / no-`/ToUnicode` path. Oracle-checked: fitz folds Kangxi (214/214) but **NOT** the CJK Radicals Supplement (U+2E80–U+2EFF) — so pdfspine folds **only Kangxi** to match fitz, and keeps U+2F00 verbatim on the explicit-`/ToUnicode` path. +3 Rust tests.
  - **Edge-case tests** (`python/tests/test_p3_4_edge_cases.py`, 6, oracle-checked): ToUnicode-less Type0 ✓, overlapping/co-located text ✓ (same char multiset as fitz), single-column vertical CJK ✓. **Residual → P3-4r — ✅ FIXED (2026-06-21):** vertical writing-mode (wmode 1) now reads `/W2`+`/DW2` metrics and applies a −y advance, so multi-column vertical CJK reads columns right-to-left like fitz (oracle-verified); the P3-4 tripwire test now asserts the correct order.
  - **Robustness:** new `conformance/gt/run_robustness.py` + `ROBUSTNESS-REPORT.md`; **0 panics** over N=43 GovDocs1 (target 250 — network-bound shortfall behind the local proxy; re-run on an unthrottled link to grow N).

- **P3-5 · FinTabNet gold-table GT — ✅ DONE (scored 2026-07-02)** — *M · Medium*
  - Harness (built 2026-06-20): `conformance/gt/grits.py` (pure-stdlib **GriTS** Top+Con, AGPL-free port, 7-case self-test passes), `fetch_fintabnet.py` (FinTabNet.c, CDLA-Permissive), and a `tables_diff.py --gold` mode (parse gold → run pdfspine `find_tables` in the isolated worker → match by IoU → GriTS). Default fitz-agreement mode unchanged.
  - **Unblocked + scored (2026-07-02):** the original `dax-cdn.cdn.appdomain.cloud` host is **permanently decommissioned** (whole DNS zone SERVFAIL); `fetch_fintabnet.py` now extracts source PDFs from the verbatim HF mirror (`Leon1207/FinTabNet` `archive.zip`, license unchanged CDLA-Permissive-1.0) via zip64 HTTP-Range member extraction (central-directory index cached; `--self-test` green 3/3; provenance recorded in manifest `pdf_source`/`pdf_source_original`). Corpus: **150 pages / 186 structure-eligible gold tables**.
  - **Scores** (recall-weighted over all 186 gold tables; `tables_diff.py --gold` gained a `--strategy` flag, default `lines` unchanged): default `lines` GriTS_Top **0.073** / Con **0.070** (39/150 pages any detection) — **parity with fitz**, whose default also detects ~0 on these borderless financial tables; `strategy="text"` GriTS_Top **0.185** / Con **0.107** (148/150 pages, 148/148 predictions match gold IoU>0.5) — the engine's real detection capability, with a documented structure-quality tradeoff (page-grid over-merge/over-split; matched-only means drop vs lines' few-but-clean matches). These are custom **end-to-end extraction** baselines (full-page detection first; missed gold tables count 0). They are not directly comparable with Microsoft's published TATR ~0.98, which is TSR-only GriTS on gold cropped-table inputs. Reports: `GT-REPORT-tables-gold.md` (+ strategy-comparison section) and `GT-REPORT-tables-gold-text.md`.
  - **TATR vision vertical slice (2026-08-03): implemented, corpus re-score pending.** `page.find_tables(strategy="vision", backend="tatr")` now runs pinned Microsoft detection (`34669b5…`, no-timm backbone) + v1.1-all structure (`7587a7e…`) checkpoints through an optional Python extra. It preserves the base wheel, uses Microsoft's MIT canonical row/column/header/supercell post-processing with the official 10px crop padding, and slots exact pdfspine native words into cells (built-in OCR only when the whole page has no text layer). The default `native_line_guidance=True` can enlarge the structure-recognition crop with a matching native vector-line outline, while `adaptive_crop=True` can add up to two model-driven context expansions when structure objects touch an edge; both retain detector/crop provenance in metadata. Disable native guidance for a pure TATR path, and disable adaptive crop too for a single recognition pass. Real offline CPU smoke: synthetic ruled table detected as exactly 2×3 with `A1…C2` unchanged in ~1.7s. The gold harness consumes direct cells, requires bbox IoU ≥0.5, scores detector P/R/F1 from the raw `metadata.detection_bbox`, pairs extracted structure by the final `Table.bbox`, reports both recall-weighted end-to-end and matched-only GriTS, and uses a persistent JSONL worker so both models load once per run. Worker/model failure now stops immediately, writes `status=invalid` with no aggregate score, and exits non-zero. A gold-crop TSR-only mode remains required for a true apples-to-apples comparison with the published ~0.98. The 150/150 FinTabNet source PDFs were recovered during the 2026-09-05 glyph-geometry corpus run, but the separate vision score has not been rerun; use `tables_diff.py --gold ... --strategy vision` when resuming this item.

- **P3-6 · Table-structure backend benchmark + multi-backend seam — PROPOSED (2026-09-07)** — *M–L · Medium*
  - Decision record: [`docs/adr/0002-table-structure-backends.md`](adr/0002-table-structure-backends.md)
    (Status: Proposed → Accepted after the benchmark). Survey with code pointers, external models,
    metrics and datasets: [`docs/table-structure-models-survey.md`](table-structure-models-survey.md).
  - **Why:** the default structure model (`tatr/v1.1-all`) is general-purpose; Docling TableFormer is
    trained with FinTabNet and reports 96.8 % TEDS on it, and Microsoft also publishes a `v1.1-fin`
    TATR variant. Financial reports are a primary workload, so the default should be picked on a
    measured FinTabNet.c result, not by assumption. Users also want to swap in industry models
    (including their own fine-tunes) without code changes.
  - **Direction (see ADR):** a `TableStructureBackend` Protocol with separately replaceable
    detection / structure stages; `find_tables(backend="tatr" | "tableformer")`; model choice via a
    named alias registry with pinned revisions (`tatr/v1.1-all` default, `tatr/v1.1-fin`,
    `tatr/v1.1-pub`, `tableformer/accurate`, `tableformer/fast`, or any raw HF repo id / local path);
    pip extras by runtime family (`tatr`, `tableformer`, `tables-all`), never by model.
  - **Sub-tasks (in order):**
    1. `tables_diff.py --gold` gains a **gold-crop TSR-only mode** (crop with the gold bbox, score the
       structure stage alone) so numbers are comparable with Microsoft's published ~0.98 GriTS.
    2. **Rerun the vision score** on the recovered 150-page / 186-table FinTabNet.c slice
       (`tables_diff.py --gold ... --strategy vision`), both end-to-end and TSR-only, for `v1.1-all`.
    3. **TableFormer backend** (`docling-ibm-models` `TFPredictor.multi_table_predict`, pdfspine
       detection + native words as `iocr_page`) behind the new Protocol, plus the `tableformer` extra.
    4. **Model alias registry** with `tatr/v1.1-fin` and `tatr/v1.1-pub` aliases, wired to
       `vision_options={"structure_model": ...}`, the `PDFSPINE_TATR_STRUCTURE_MODEL` env var, and a
       `pdfspine models download <alias>` CLI.
    5. **Benchmark report**: GriTS Top/Con (optionally TEDS via `table-recognition-metric`), per-table
       CPU latency, peak memory, weight size and licence for all five candidates → `docs/BENCHMARKS.md`
       and one `GT-REPORT-tables-gold-*.md` per candidate.
    6. **Decide**: apply the ADR threshold (structure-stage GriTS_Con ≥ `v1.1-all` + 0.02 to change the
       financial-report default; otherwise keep `v1.1-all` and ship the rest as opt-in aliases), then
       flip ADR 0002 to Accepted with the chosen default recorded in its registry table.
  - **ONNX backend landed (2026-09-08):** `find_tables(strategy="vision", backend="onnx")` — PP-DocLayout
    layout detection + SLANet-plus cell structure (both Apache-2.0 PaddlePaddle models as RapidAI ONNX
    exports, onnxruntime only, no torch; weights downloaded separately via `PDFSPINE_ONNX_MODELS`) — plus `Page.find_layout()` /
    `Page.get_layout_html()` (semantic HTML, text 100 % from the text layer), all in
    `python/pdfspine/_onnx.py`; user docs in [`docs/guide/layout-html.md`](guide/layout-html.md). The models
    are **not yet validated on an evaluation set**. Follow-up sub-tasks: (a) build the 30–50-page financial
    evaluation set with hand-written correct HTML and a TEDS / cell-alignment scorer; (b) decide priorities
    from the numbers (XY-cut reading order, `rows`/`cols` approximation, table detection cropping to the
    numeric block, model fine-tune / swap); (c) fold the backend into the ADR 0002 `TableStructureBackend`
    Protocol once that refactor happens (it is the end-to-end "third backend" revisit trigger named there).
  - **First real-model baseline (2026-09-08):** three FinTabNet.c pages run by eye against gold
    annotations — full write-up, numbers and reproduction steps in
    [`docs/onnx-backend-baseline-2026-09-08.md`](onnx-backend-baseline-2026-09-08.md)
    (`scripts/onnx_vis.py`). Confirms the numeric-block cropping failure mode from (b) above is the
    dominant error (3 of 5 tables lose their row-label column) and sharpens the fix order for this
    backend specifically:
    - **Layout model switched (2026-09-08):** the original YOLO-based layout detector was replaced by
      PP-DocLayout — PP-DocLayoutV3 by default (with reading order and `vision_footnote`),
      PP-DocLayout-L as the faster optional variant via `layout_variant="pp_doclayout_l"` — because the
      old detector's upstream repo, PyPI metadata and ONNX `license` field all
      say AGPL-3.0. The numbers below are the pre-swap baseline and are superseded by the PP-DocLayout
      re-run in
      [`docs/onnx-backend-baseline-2026-09-08.md`](onnx-backend-baseline-2026-09-08.md).
    1. ~~**Table detection box expansion**~~ — **resolved by the model swap**: the row-label-column crop was a
       failure of the old detector (ADI `Table.bbox` IoU 0.32 / 897 unclaimed words; AMP T1 IoU 0.29; AMP T2
       IoU 0.63); PP-DocLayoutV3 detects the full table on all three pages (IoU 0.99 / 0.85 / 0.92,
       unclaimed words 897 → 23 and 21 → 0). PP-DocLayout-L fixes ADI (0.98) but misclassifies the shaded
       ADBE table as `image` and emits a nested duplicate box on ADI — hence V3 as the default.
    2. ~~**Cell text assignment / column merging**~~ — **landed 2026-09-08**: four geometric rules in
       `_onnx.py`, each behind an `OnnxOptions` switch (`cell_postprocess=False` restores the old path).
       Default on: `$`-style columns folded right / `%`-style left with dashes kept as values
       (`merge_symbol_columns`) and dot-leader stripping (`strip_dot_leaders`). Opt-in, because measurement
       put both below the default on FinTabNet.c: row-band × column-band word assignment
       (`band_word_assignment`) and hallucinated-span splitting (`verify_spans`). FinTabNet.c 150 pages
       GriTS_Top 0.782 → 0.794, GriTS_Con 0.692 → 0.736. `ONNX-016`–`ONNX-020`; numbers in
       [`docs/onnx-backend-baseline-2026-09-08.md`](onnx-backend-baseline-2026-09-08.md), "Cell
       post-processing (2026-09-08)".
    3. **Structure-model swap or fine-tune** — deferred until 1–2 land; SLANet-plus's merged-cell
       prediction is unreliable in both directions (ADI 22 spurious `colspan=2`; ADBE misses 3 gold
       `colspan=8` rows), but more than half the current rows×cols gap traces to 1–2, not the model.
    4. **Recursive XY-cut reading order** — ✅ done (unreleased, `feat/onnx-xycut-reading-order`).
       Originally deferred: the one page with accurate table boxes (ADBE) already ordered correctly, so
       the reading-order errors seen on the other two pages were downstream of item 1, not a band-rule
       limitation. Now implemented in `python/pdfspine/_onnx.py` as the fallback when the layout model
       gives no `read_order` (PP-DocLayoutV3 `read_order` still wins). Not changed: Rust-side `get_text`
       reading order. Not yet done: conformance comparison on real multi-column PDFs. The vertical-cut
       minimum gap is 1% of page width, not calibrated on real data.

### Phase 4 — Post-launch capability / strategic

- **P4-1 · Font handle carries `/FontFile*` program bytes — ✅ DONE (2026-06-21)** — *was L · Medium (API)* · NOT the rendering keystone (C3)
  - New `Font::from_program` (via `ttf-parser`, sharing the renderer's infra): a program-backed `Font` (from `/FontFile*` or user `fontfile=`/`fontbuffer=`) now serves `buffer()` (program bytes), `glyph_bbox(chr)` (real per-glyph outline box), and a real-cmap `valid_codepoints()`. `Font(fontfile=)`/`Font(fontbuffer=)` load the real program (ValueError/OSError on bad input — **no silent Helvetica fallback**). Oracle-cross-checked on Liberation Sans (name / buffer-len / glyph_count exact). **+2 parity** (`Font.buffer`, `Font.glyph_bbox`) → 682/769, **88.7%**; Font class 22/23.
  - Note: pdfspine's `glyph_bbox` returns the **real per-glyph** box; PyMuPDF returns the font-level FontBBox for every glyph (pdfspine strictly more correct). A metrics-only Core-14 handle still raises `PdfUnsupportedError` for `buffer`/`glyph_bbox` (no license-clean bundled substitute, per repo policy).

- **P4-2 · Type1 charstring (PFB/PFA) support — ✅ DONE (2026-06-21)** — *was L · Medium*
  - New first-party, dependency-free `crates/pdf-render/src/type1.rs` (~912 lines): eexec-decrypt (R=55665) + per-charstring decrypt + a Type1 charstring interpreter (hsbw/sbw, the moveto/lineto/curveto family, closepath, callsubr, `seac` accent composition, `flex` via OtherSubrs) feeding the same `PathSink` as the CFF/TrueType paths. `resolve_font_program` now includes `/FontFile`, so an **embedded Type1 font renders real glyphs** instead of blank. Verified **pixel-exact vs the fitz oracle** on a synthetic Type1 `/FontFile` PDF (byte diff 0/120000, SSIM 1.0; was blank pre-P4-2); 2 unit + 1 render-integration test. cargo/clippy/pytest(711)/P1-3 gate all green. Apache-2.0 / pure-Rust (no FreeType).
  - **Residual → P4-2r — ✅ FIXED (2026-06-21)** (*was S · Low*): the outliner now parses the cleartext builtin `/Encoding` (`dup <code> /<name> put`), and `resolve_gid` gains a code→name→GID fallback for non-AGL builtin encodings used without a PDF `/Encoding`. Multiple-Master / hint-replacement (OtherSubr 3 / OtherSubrs ≥14) remain documented safe no-ops (MM renders the default master); all degrade safely, never panic.

- **P4-3 · OCR `recognize()` rayon parallelism — ✅ DONE (2026-06-21)** — *was M · High (OCR latency)*
  - `PaddleOcr::recognize`'s per-box loop is now a rayon `par_iter` with an **indexed collect** → output byte-identical to the sequential version (deterministic, proven vs a captured baseline + a 1-thread-vs-N fingerprint). **3.49× speedup** on a 42-box page (16 cores: 2858ms → 819ms). The `&self`+`Mutex`/`OnceLock` model cache was already thread-safe (no `model.rs` change). `rayon` is a feature-gated (`paddle-ocr`) optional dep — **not** in the lean base wheel. No correctness change, no new symbols.

- **P4-4 · API reference docs cover the full public surface — ✅ DONE (2026-06-21)** — *was M · Medium*
  - Wired **mkdocstrings** (python/griffe, sphinx docstring style) into `mkdocs.yml` + a `docs` extra in `pyproject.toml`; rewrote the drift-prone hand-written `docs/reference/` into 14 mkdocstrings-rendered pages auto-generated from the (already rich) docstrings, plus `scripts/gen_docs_constants.py` (constants value tables) + `scripts/check_docs_coverage.py` (acceptance gate). **307/307 public symbols** documented (= `pdfspine.__all__`); **`mkdocs build --strict` exit 0, no warnings**. `/site/` gitignored.

## 5. Deferred for v1 (do NOT spend effort here pre-release)

- **All render-perf work:** the outline-Path + ObjRef program caches already exist; only per-occurrence
  rasterization remains, and a coverage-mask cache risks sub-pixel-AA regressions. pdfspine already beats
  fitz on open + text. Ship without it. (Optional later: per-glyph coverage-mask cache, clip-bbox bounding,
  `Rc/Arc<Mask>` on `Canvas::save` to avoid q/Q clones; per-page rayon is unnecessary — `get_pixmap`
  already releases the GIL so cross-page threading works today.)
- **ICC-accurate colorspace transform:** large pure-Rust undertaking, marginal SSIM gain — documented deviation.
- **OCMD/layers (7) — ✅ DONE (2026-09-05; this batch):** `add_layer` / `get_layers` / `switch_layer` /
  `set_layer_ui_config` / `get_oc` / `get_ocmd` / `set_ocmd` land with an in-memory layer view that
  rendering AND text extraction honour (hidden XObject `/OC`, `/OC …BDC/EMC` sections, and OCMD `/P`
  policies + `/VE` are evaluated). **Follow-up — ✅ DONE 2026-09-08 (`feat/ocg-gaps`):**
  `oc=` on every content writer now emits the `BDC/EMC` wrapper + `/Properties` resource (XObjects get
  `/OC`), and `/Usage /View /ViewState` + the active configuration's `/AS` are evaluated for rendering
  and text extraction; the only remaining gap is `/Intent`-mismatch hiding (see §0).
- **`Page.run`/`DisplayList.run` (device-callback replay),
  `Page.remove_rotation`, `convert_to_pdf` non-image:** genuinely blocked (need
  a device-replay engine, content-stream rewriting).
  Keep deferred; documenting prevents wasted effort.
- **Splitting the `lib.rs` (4711 lines) / `document.py` (3738 lines) monoliths:** real friction, zero
  correctness impact, churn risk — well after release.
- **Additional OCR languages:** the bundled `ch` model covers CJK+Latin; each extra lang is ~10 MB that
  compounds the wheel-bloat problem — only after P0-5.
- **DocLayNet / more-language corpus breadth:** lower priority than P3-1, which dominates any new corpus's numbers.
- **Encryption-semantics COMPAT gaps — ✅ RESOLVED (2026-07-13; all 5 aligned to fitz).** Re-adjudicated
  each against a fresh **PyMuPDF 1.24.14** oracle (pinned baseline), cross-checked by reading pdfspine's own
  encrypted output back through real fitz. All 5 were genuine pdfspine bugs; every one now matches fitz:
  1. `is_encrypted` — now "still locked" (encrypted **AND** not yet authenticated), flipping `False` after the
     empty-password auto-auth / a successful `authenticate` (was: "has /Encrypt", always truthy).
  2. `permissions` — now `0` while locked (was the raw `/P`, e.g. `-44`); `/P` once unlocked; `-4` (fitz's
     all-allowed sentinel) unencrypted (was `-1`).
  3. `metadata` — now `None` while locked (was a decrypted-garbage dict).
  4. `needs_pass` — now stateless (encrypted AND empty pw doesn't unlock), staying truthy after a real-password
     `authenticate`, mirroring MuPDF `pdf_needs_password` (was `file_key.is_none()`, flipping `False`).
  5. `metadata["encryption"]` — now carries the cipher suffix, e.g. `"Standard V2 R3 128-bit RC4"` /
     `"Standard V5 R6 256-bit AES"`, with the bit-length derived from the parsed key length (correct for
     AES-256 where `/Length` is absent) (was `"Standard V{V} R{R} {Length}-bit"`, no cipher).
  Shaped at the py-bindings PyMuPDF-compat boundary (where `62997e2`'s empty-password auto-auth already lives);
  the lower-level pdf-core/pdf-api explicit-auth Rust contract and its `DOC-CRYPT` conformance tests are
  unchanged. The two tests that had encoded the old behavior (`test_pyfitz_002_encrypted_flow`,
  `test_pyenc_001_aes256_roundtrip`) were corrected to the fitz-measured values; `test_pyenc_002` /
  `test_longtail11.py:308` (real-user-pw, stay locked) were already fitz-correct and untouched.

## 6. Task index

| ID | Title | Effort | Impact | Status | Phase |
|----|-------|:--:|:--:|:--:|:--:|
| P0-1 | Version-from-tag | S | High | ✅ done | 0 |
| P0-2 | Deferred → PdfUnsupportedError contract | M | High | ✅ done | 0 |
| P0-3 | Flip 4 mislabeled symbols + regen COMPAT (→84.7%) | S | Low | ✅ done | 0 |
| P0-4 | Implement/delete 3 fake CI guards | M | Med | ✅ done | 0 |
| P0-5 | OCR wheel-bloat decision (opt-in extra) | M | Med | ✅ done | 0 |
| P0-6 | CHANGELOG + fix stale `/workspace/pypdf` paths | S | Low | ✅ done | 0 |
| P0-2r | `_core` PyO3 deferred members → PdfUnsupportedError (Rust `__getattr__`, 5 members) | M | Med | ✅ done | 0r |
| P0-5r | OCR publishing — model-data companion + OCR-in-wheel (Option A) | M | High | ✅ done | 0r |
| P0-6r | run_gt.py resolves stale-absolute corpus paths (rename-proof) | S | Low | ✅ done | 0r |
| P1-1 | Liberation std-14 fallback fonts (blank body text) | M | High | ✅ done | 1 |
| P1-2 | Honor `/Decode [1 0]` ImageMask | S | Med | ✅ done | 1 |
| P1-3 | Real extraction/render CI accuracy gate | M | High | ✅ done | 1 |
| P1-1r | Symbol/ZapfDingbats fallback (OFL Noto, approx shapes) | S | Low | ✅ done | 1r |
| P2-1 | Page draw-convenience + loader/alias (12 syms) | M | High | ✅ done | 2 |
| P2-2 | `Document.convert_to_pdf` (image inputs) | M | Med | ✅ done | 2 |
| P2-3 | Small binding clusters (Pixmap/Tools/Page/Doc) | S–M | Low–Med | ✅ done | 2 |
| P2-4 | Medium parity (TOC edit, extract_font, subset…) | M | Low | ✅ done | 2 |
| P2r-1 | `set_toc`/`get_toc` page-mapping off-by-one (1-based vs 0-based) | S | Low | ✅ done | 2r |
| P2r-2 | `image_profile` dict-key — NOT-A-BUG (already matches JM_image_profile) | S | Low | ✅ resolved | 2r |
| P3-1 | Multi-column reading-order engine (landed 06-16; verified) | L | High | ✅ done | 3 |
| P3-2 | PMC collapse — diagnosed (stale report, no bug) + reports regen | M | High | ✅ done | 3 |
| P3-1r | PMC212689 ordering-only residual (order 0.645 vs 0.749) | S | Low | accepted · won't-fix | 3r |
| P3-3 | Indexed/Separation/DeviceN + `/Decode` (render) | L | Med | ✅ done | 3 |
| P3-3r | CMYK→RGB K-axis black point (pure-K 34,31,31 vs fitz) | S | Low | ✅ done | 3r |
| P3-4 | Kangxi fold + edge-case tests + robustness rerun | S–M | Low–Med | ✅ done | 3 |
| P3-4r | vertical writing-mode (wmode 1, `/W2`+`/DW2`, −y advance) | M | Low | ✅ done | 3r |
| P3-5 | FinTabNet GriTS absolute score (HF-mirror fetch; lines 0.073 / text 0.185 Top) | M | Med | ✅ done | 3 |
| P3-6 | Table-structure backend benchmark + multi-backend seam (ADR 0002: TATR v1.1-all/fin/pub vs TableFormer; onnx backend landed 2026-09-08) | M–L | Med | proposed | 3 |
| P4-1 | Font carries `/FontFile*` (buffer/glyph_bbox, +2) | L | Med | ✅ done | 4 |
| P4-2 | Type1 charstring (PFB/PFA) support | L | Med | ✅ done | 4 |
| P4-2r | Type1 builtin `/Encoding` parse (hint-replace / MM stay safe no-ops) | S | Low | ✅ done | 4r |
| P4-3 | OCR `recognize()` rayon parallelism (3.49×) | M | High | ✅ done | 4 |
| P4-4 | Full public-surface API docs (mkdocstrings, 307/307) | M | Med | ✅ done | 4 |

**Recommended next (in order):** *(**Phases 0–4 + the residual sweep + P1-1r ALL LANDED 2026-06-21** — on `main`;
parity **88.7%**; every actionable residual is now fixed or flagged. P3-5 score blocked on sandbox data egress.)*
1. **Pre-public chores** (§7) — render-SSIM re-measured (now **0.984 / 0.989**, at parity); P3-5 GriTS
   **scored 2026-07-02** (lines 0.073 = fitz-parity-zero; text 0.185, the real capability number); then
   **flip the repo public + push** (feature-complete at 88.7% — multi-column, colorspaces, OCR parallelism,
   embedded fonts incl. Type1, vertical CJK, Symbol/Dingbats all landed; render at fitz parity).
2. **Accepted / further work** — P3-1r is an accepted won't-fix (inherent content-vs-geometric-order tradeoff,
   `layout.rs` == HEAD); the 21 remaining deferred are the genuinely-blocked long tail (OCG/layers,
   device-replay, a few Type0/Type3 edges).

## 7. Pre-public chores + docs upkeep (do alongside / last)

- Reword any historical commit messages that contain backticks (shell substitutes them).
- **Keep `PARITY.md` + `docs/BENCHMARKS.md` current** — they drift as batches land; refresh after each.
- **Aggregate render-SSIM re-measure** — ✅ DONE (2026-06-21): re-ran `render_diff.py` over the 46-doc render
  corpus vs `.venv-oracle`; **0.945 → 0.984 mean / 0.989 median** (at/near parity); `RENDER-REPORT.md` +
  `docs/BENCHMARKS.md` §5 refreshed. The committed P1-3 `ssim-refs/` were untouched.
- Docs-site completeness pass (`docs/guide`, `docs/reference`, `index.md`) — see P4-4.
- PyPI publish runbook: `docs/RELEASE-PYPI.md` (gated on P0-1 + P0-5); optional name trademark.
- The PyPI runbook records the current shared-model distribution: the published
  `pdfspine` wheel compiles the OCR engine in (no embedded models), while the
  base dependency `ocrspine-models` supplies weights; see `docs/RELEASE-PYPI.md`
  §D.1.
- **Repo is PUBLIC (2026-07).** The whole spine family — pdfspine, docspine, pptspine, ocrspine — flipped to
  GitHub public in 2026-07 (`gh` authed as VoldemortGin); the earlier "stays PRIVATE until everything is done"
  gate is retired. Consumers pin pdfspine crates by git rev against the public repo.

## 8. Verify suite (run from repo root before every commit)

```
cargo fmt --all --check
cargo clippy --workspace --all-targets --all-features -- -D warnings
cargo test --workspace                      # expect 1349+ passed, 0 failed
source .venv/bin/activate && env -u CONDA_PREFIX maturin develop -q
env -u CONDA_PREFIX python -m pytest python/tests/ -q     # expect 593+ passed
python3 scripts/_compat_catalog.py && python3 scripts/compat-symbol-guard.py   # after any API batch
```

**Gotchas:** maturin needs `env -u CONDA_PREFIX`; commit messages must avoid backticks; only ONE agent
rebuilds the wheel at a time (shared `.venv`); always change dispositions in `scripts/_compat_catalog.py`
then regenerate — **never hand-edit `COMPAT.toml`** — and confirm coverage rises with zero regressions +
`compat-symbol-guard.py` exit 0; cross-check every API symbol against `.venv-oracle` (in `.venv`,
`import fitz` is the pdfspine shim). When a batch agent dies mid-run, check the working tree — it usually
left coherent, compiling work; verify + finish rather than restarting. **This machine's tesseract 5.5.2 /
leptonica-1.87.0 install is broken** (reproduces on a trivial external PNG: "Leptonica Error … image file
not found"), so the local OCR tests (3 Rust + 7 pytest) fail for env reasons, not code — ignore them here
and trust a clean machine / CI.

## 9. Markdown → PDF — original extension — ✅ COMPLETE (2026-07-01 → 2026-07-02)

**What & positioning.** A brand-new top-level API `pdfspine.markdown_to_pdf(md_or_path, ...) -> Document`
that renders Markdown to PDF. This is a **pdfspine original extension** (a self-authored, deterministic
block-level layout engine that reuses the existing drawing primitives). It is **NOT** PyMuPDF's
`Story` / `Xml` / `insert_htmlbox` HTML-CSS engine — that stays out of scope (root `PRD.md` §3.2 #2). It
implements no CSS/HTML DOM, only deterministic Markdown layout. Direction is md→pdf (authoring), orthogonal
to the existing pdf→md extraction (`Table.to_markdown`) and image→pdf (`convert_to_pdf`).

**Locked decisions (2026-07-01, via user Q&A):**
- **Route:** pure-Rust in-house renderer — `pulldown-cmark` parses, an in-house layout engine reuses the
  drawing primitives. No external / Python typesetting library, no HTML-CSS engine.
- **Scope:** CommonMark + GFM tables + strikethrough + task lists + image embedding.
- **API:** one top-level function `markdown_to_pdf()`. Original extension → **not** in the fitz-compat
  surface / `COMPAT.toml` (no `PdfUnsupportedError` contract, no parity counting).
- **Defaults (all options-configurable):** A4 595×842pt + 72pt margins; body Helvetica / heading
  Helvetica-Bold / code Courier (Base-14, zero embedding); images from local path + `data:` URI only
  (**no remote-URL fetch** — keeps the no-network property); links rendered as blue text, no link
  annotation in v1 (superseded 2026-09-05 — see the §9 addendum below).

**✅ CJK DECISION — RESOLVED (2026-07-02, user chose Option A).** Don't bundle a font; expose `font=` /
`cjk_font=` to pass a TTF path (PingFang / Noto Sans CJK) for Chinese; unset → CJK renders as missing
glyphs; wheel stays small. No system-font auto-detection, no bundled CJK font. When a TTF is given, embed
via the existing `pdf_edit::fontfile::EmbeddedFont` (Type0/Identity-H, usage-subset `write_type0`), measure
via `EmbeddedFont::char_advance`; `cjk_font` acts as a per-char fallback for codepoints the active Base-14
(or `font=`) face can't encode.

**Reuse map (落点地图 — don't re-investigate):**
- New crate `crates/pdf-markdown` (deps: pdf-core + pdf-edit + pulldown-cmark; add pdf-fonts / pdf-image in
  MD-1). Facade in `pdf-api`, binding in `py-bindings`.
- **Measure / line-break:** `pdf_fonts::std_widths::string_advance(std_name, text, fontsize)`
  (`crates/pdf-fonts/src/std_widths.rs:151`).
- **User-TTF embed + measure (Option A):** `pdf_edit::fontfile::EmbeddedFont` (`crates/pdf-edit/src/fontfile.rs`)
  — `parse(program)` / `glyph_id(ch)` / `char_advance(ch)` / `write_type0(doc, used)` (Type0/Identity-H,
  Flate FontFile2, usage-subset ToUnicode). **Parse ONCE per document and accumulate `used` across all runs,
  write_type0 ONCE at the end** — calling `insert_text(fontfile=)` per run would re-embed the program per call.
- **Base-14 resolve / resource:** `pdf_edit` `resolve_base14` (`crates/pdf-edit/src/text.rs:81`),
  `base14_font_object` (`text.rs:108`).
- **Draw:** `pdf_edit::insert_text` (baseline-point, `text.rs:152`); `Shape` / `draw_rect`
  (`crates/pdf-edit/src/drawing.rs:118` / one-shot `:368`) for code-block backgrounds, table borders,
  blockquote bars; `insert_image_jpeg` / `insert_image_rgb` (`crates/pdf-edit/src/image.rs:33` / `:81`;
  PNG → decode to RGB via `pdf-image` first).
- **Paginate / new page:** `PageEditor::new_page(index, w, h)` (`crates/pdf-edit/src/page_ops.rs:77`);
  build-from-scratch template `pdf-image/src/imagedoc.rs` `empty_seed_pdf()` / `build_pdf()`;
  emit bytes via `DocumentStore::save_to_vec(&SaveOptions::default().with_xref_style(XrefStyle::Table))`.
- **⚠ TRAP:** `insert_textbox` (`text.rs:238`) **drops lines past the bottom edge and does not return the
  overflow text** → unusable for cross-page flow. The layout engine MUST do its own per-line measure +
  wrap + `new_page` before overflow.
- **Python binding path (copy `image_to_pdf`):** Rust `#[pyfunction]` in `crates/py-bindings/src/lib.rs`
  (template `image_to_pdf` ~:3992, register in the `_core` `#[pymodule]` ~:5248, return `PyBytes`);
  Python wrapper in `python/pdfspine/document.py` (mirror `_open_image_bytes` ~:4582 —
  `Document(_core.open_bytes(bytes))`); export in `python/pdfspine/__init__.py` `__all__`; stubs in
  `_core.pyi` + `document.pyi`.

**Phased plan:**
- **MD-0 · Scaffold — ✅ DONE (2026-07-01).** New `crates/pdf-markdown/{Cargo.toml, src/lib.rs,
  tests/smoke.rs}`; root `Cargo.toml` members + `[workspace.dependencies]` (pulldown-cmark 0.12,
  `default-features = false`, with a license note); `supply-chain/config.toml` `[policy.pdf-markdown]`.
  Placeholder `markdown_to_pdf(&str) -> pdf_core::error::Result<Vec<u8>>` parses with
  `ENABLE_TABLES|ENABLE_STRIKETHROUGH|ENABLE_TASKLISTS`, emits a blank A4 page. build / test / fmt /
  `clippy -D warnings` all green.
- **MD-1 · Layout engine — ✅ DONE (2026-07-02).** Build-from-scratch pipeline (NOT PageEditor/`insert_text`
  — those re-embed the font per call): pulldown-cmark events → block model (`model.rs`) → image resolve
  (`images.rs`) → measure/wrap/paginate (`layout.rs`, top-left coords) → content-stream + doc assembly
  (`render.rs`, y-flip; one content stream per page, one shared object per font, deterministic object
  order). Covers H1–H6, paragraphs, bold/italic/bold-italic/inline-code/strikethrough(drawn)/links(blue),
  ordered(+start)/unordered/nested/task lists (vector bullets/checkboxes), nested blockquotes (bar splits
  across pages), code blocks (0.9× Courier, grey bg, char-level hard-break), HR, GFM tables (measured
  col-widths + fair-share shrink, header bold+grey, per-row pagination), images (local + data: URI, JPEG
  passthrough incl. CMYK `/Decode`, PNG/BMP/GIF/WEBP/TIFF via pdf-image, alpha→white composite).
  `Options{page_w/h, margins×4, body_font_size, font, cjk_font, base_dir}` (#[non_exhaustive]). Option A:
  per-char fallback base14→cjk_font→'?', font=→cjk_font→.notdef; embed parse ONCE/doc, `write_type0` ONCE
  (test asserts exactly 1 `/FontFile2`). **48 integration tests** (9 files) round-trip via pdf-api; gates
  green: fmt ✓ clippy -D warnings ✓ `cargo test --workspace` **1442 passed / 0 failed** (new floor).
  Known v1 limits: single-face `font=` (no bold/italic variants), images inside headings/table cells
  dropped, table rows don't split across pages (no header repeat), HTML blocks ignored, WinAnsi
  0x80–0x9F degrade to '?' without cjk_font.
- **MD-2 · Facade — ✅ DONE (2026-07-02).** `crates/pdf-api/src/markdown.rs` re-exports
  `markdown_to_pdf(&str, &Options)` + `MarkdownOptions`; root re-export in `pdf-api/src/lib.rs`; bad-input
  `InvalidArgument` explicitly mapped → `Unsupported` → `PdfUnsupportedError` (the image-path error policy).
  3 facade tests in `crates/pdf-api/tests/markdown_facade.rs`.
- **MD-3 · Python binding — ✅ DONE (2026-07-02).** `#[pyfunction] markdown_to_pdf` (GIL released) →
  `PyBytes`; `document.py` wrapper `markdown_to_pdf(md_or_path, *, font=, cjk_font=, base_dir=,
  page_width=, page_height=, margins=, body_font_size=) -> Document`. `md_or_path` heuristic: treated as a
  FILE iff suffix ∈ {"", .md, .markdown, .txt} AND `Path.is_file()` (then base_dir defaults to its parent);
  anything else = literal Markdown text. `font`/`cjk_font` accept path or bytes; `margins` float or 4-tuple.
  Exported in `__all__` + stubs (`__init__.pyi`/`_core.pyi`/`document.pyi`); **NOT** in the fitz shim /
  COMPAT surface (original extension; compat-symbol-guard is one-directional — no exception needed, verified
  zero COMPAT diff). 10 pytest cases (`MARKDOWN-TO-PDF-001..010`) registered in `docs/test-case-catalog.md`.
  Gates: workspace **1445** green, pytest **749 passed** (≫721 floor; the only 2 fails are a pre-existing
  `test_encrypted.py` conflict with commit `62997e2` auto-auth, unrelated — adjudicated separately).
- **MD-4 · Docs & wrap-up — ✅ DONE (2026-07-02).** README capability row + Quick-start example;
  `CHANGELOG.md` Unreleased/Added; root `PRD.md` §3.2 #2 original-extension note (Story/HTML-CSS stays
  out-of-scope); `_llms` (api/overview/recipes incl. a Chinese `cjk_font` recipe/gotchas — CJK silent-`?`
  degradation listed FIRST; examples live-verified, macOS Hiragino/Songti **TTC collections work**,
  PingFang.ttc absent on this machine); `docs/reference/functions.md` mkdocstrings entry;
  `THIRD-PARTY-NOTICES.md` hand-extended (NO generator exists in-repo despite its header claim — ad-hoc
  since `59f66a0`): +pulldown-cmark 0.12.2 (MIT) + transitive unicase 2.9.0, 184→186 components. Gates:
  `check_docs_coverage.py` 310/310, `mkdocs build --strict` exit 0 / 0 warnings, manifest-lint 0. Also
  fixed two pre-existing strict-gate breakages surfaced by the door: `ImageTable`/`ImageTableCell` were in
  `__all__` but missing from `docs/reference/tables.md`, and `docs/BENCHMARKS.md:15` linked out-of-site
  `../PARITY.md` (→ GitHub blob URL per license.md precedent).

**Resume pointer.** MD-0..MD-4 are **all complete (2026-07-02)** and verified via the full §8 suite; the
feature lives in the working tree pending commit. Nothing left in §9 — future markdown work (bold/italic
user-font variants, row-splitting tables, HTML passthrough) would be a new PRD section, not a resumption
of this one.

**Addendum — MD-5 · link annotations + outline — ✅ DONE (2026-09-05).** The two v1 exclusions are
closed: `Options::links` / `Options::toc` (Python `links=True, toc=True`) on `markdown_to_pdf`.
- Links: the layouter records one box per contiguous same-destination run per line
  (`layout::LinkBox`, top = line-box top, bottom = baseline + 0.25 em); `render.rs` writes them through
  `pdf_edit::insert_link` — `/A /URI` for external destinations (`<user@host>` gets `mailto:`),
  `LinkKind::Goto` + a `/XYZ null top null` `/Dest` patch for `#anchor` links. Anchors resolve against
  GitHub-style slugs (`nav.rs`: lower-case, spaces → `-`, punctuation dropped, `-1`/`-2` duplicates) or an
  explicit `{#id}` attribute (`ENABLE_HEADING_ATTRIBUTES` is now on); percent-decoded first, then
  re-slugified. Unresolved anchors / empty destinations get no annotation; image links are not boxed.
- Outline: every heading in document order (blockquote / list children included), title = flattened
  inline text, written via `pdf_edit::set_toc` after `nav::outline_levels` nests each heading under its
  nearest shallower predecessor (never a level jump), then each item's `/Dest` is pinned to the
  heading's top edge (`get_outline_xrefs` pre-order == flat order).
- Byte stability: a document without links / headings, or with both switches off, produces exactly the
  pre-MD-5 bytes (neither `pdf-edit` path is touched). Tests: `crates/pdf-markdown/tests/links_outline.rs`
  (14) + `nav.rs` unit tests (5) + `MARKDOWN-TO-PDF-011..014` (014 = real-PyMuPDF oracle, skipped unless
  `pytest -p pymupdf` with PyMuPDF installed).

## 10. Shared typesetting engine `pdf-typeset` — Phase A of docspine/pptspine faithful PDF export

**What & positioning.** The **shared-engine project (Phase A)** enabling faithful PDF **export** of
`.docx` (docspine) and `.pptx` (pptspine). pdfspine grows one new workspace crate,
**`crates/pdf-typeset`** (next to `pdf-markdown` in the members list, `Cargo.toml:3-15`); the consumers
add `doc-render` / `ppt-render` crates **in their own repos** and pull pdfspine crates via **git
dependency + pinned rev**, copying the ocrspine precedent (docspine `Cargo.toml:22-29`). `pdf-typeset`
re-exports the pdf-edit surface consumers need, so doc-render/ppt-render declare exactly **ONE** pdfspine
git dep. Scope: **(a)** input model — styled runs (per-run family/size/bold/italic/underline/strike/
color/highlight), paragraph props (alignment incl. justify, line spacing multiple+exact, space
before/after, first-line & hanging indent, left/right indent, list bullet/numbering labels), blocks, and
an absolutely-positioned TextBox spec (fixed rect, vertical anchor top/middle/bottom, word-wrap on/off,
normAutofit fontScale, rotation); **(b)** font resolution & management; **(c)** flow layout with
pagination callbacks (generalized from pdf-markdown) + box layout; **(d)** a preset-geometry subset for
pptx autoshapes; **(e)** table layout primitives (grid measure, cell block layout, per-edge border
painting); **(f)** emission via pdf-edit ops. **Non-goals:** the content-level
`to_markdown → markdown_to_pdf` path explicitly does **NOT** count as export fidelity; Phase A does
**NOT** rewire pdf-markdown onto pdf-typeset (`markdown_to_pdf` stays green, untouched — generalization
is **copy-adapt**; consolidation is a noted future option); no shaping/kerning/ligatures; gradients/
shadows/3D out (below); not part of the fitz-compat/COMPAT surface (crate-level Rust API — the Python
surface lives in the consumer repos, which surface warnings via `warnings.warn`).

**Locked decisions (2026-07-02, family-wide design brief — do not reopen):**
- **Fonts — `fontdb` 0.23 + first-party thin resolver.** fontdb is MIT (passes the `deny.toml:1-27`
  allowlist), 100% pure Rust (directory scan + pure-Rust fontconfig-XML parsing — no CoreText/
  DirectWrite/libfontconfig), pins the **same ttf-parser 0.25** already locked (`Cargo.lock:2101-2104` —
  no duplicate version), enumerates **every TTC face** (`FaceInfo.index`; `with_face_data` hands back the
  exact `(bytes, face_index)` pair the new `parse_indexed` needs), and matches **localized CJK family
  names** (verified in source: all name-table language variants participate in `query`). It is
  dormant-but-stable (0.23.0, 2024-10; still resvg/usvg's pinned backend) — pin the exact version,
  vendoring is the exit strategy; hand-extend `THIRD-PARTY-NOTICES.md` (no generator exists,
  `docs/PRD-NEXT.md:412-413`). fontdb's own query is exact/case-sensitive, so the first-party resolver
  adds: a normalized (case/width-folded) name index, bold/italic → `Query{weight, style}` mapping, a
  **configurable substitution table** with built-in three-platform defaults (宋体/SimSun → Songti SC
  (macOS) / SimSun (Windows) / Noto Serif CJK SC (Linux); 微软雅黑/Microsoft YaHei → PingFang SC /
  Microsoft YaHei / Noto Sans CJK SC; Calibri → Carlito-if-present; Times New Roman → bundled Liberation
  Serif), a per-character fallback chain, and a final fallback to the bundled Liberation/Noto faces
  (`crates/pdf-fonts/src/liberation.rs:36-52`).
- **EmbeddedFont upgrades:** `Face::parse` with a **real TTC face index** (today hardcoded 0 at
  `crates/pdf-edit/src/fontfile.rs:62` and `:108`); a **multi-face family registry**
  (regular/bold/italic/bold-italic = 4 distinct embedded fonts, one embed per doc per face); and a
  **usage-based glyph SUBSETTER — strategic requirement** (system CJK fonts are 10–90 MB; whole-font
  embed kept only as a debug flag).
- **No synthetic bold in v1** — consistent with the render side having no embolden path (correction C9,
  §3): a missing face → substitution/similarity fallback + `ExportWarning`, never fake emboldening.
- **Preset geometry:** v1 subset ≈ **35 presets** (rect, roundRect, ellipse, line, straightConnector1,
  bentConnector2/3, triangle, rtTriangle, diamond, parallelogram, trapezoid, pentagon, hexagon, octagon,
  plus, arc, pie, chord, donut, right/left/up/down/leftRight arrows, star4/5/6, chevron, homePlate,
  wedgeRectCallout, flowChartProcess/Decision/Terminator/Data); every other `prstGeom` value degrades to
  its **bounding-box rect + `ExportWarning`**, with the shape's text still laid out on top (text layout
  is geometry-independent).
- **Fills:** solid fill IN; **constant alpha IN** (cheap `ca`/`CA` ExtGState via the existing
  `add_resource` plumbing, `crates/pdf-edit/src/content.rs:141-172`); **gradients/shadows/3D OUT** for
  v1 (gradient → representative solid color + warning; shadows dropped + warning). Required drawing
  upgrades: alpha ExtGState, `W n` clipping, line join/cap, arbitrary arc→Bézier, roundRect, shape-level
  transforms (`q cm … Q`), text rotation.
- **Engine output:** `ExportResult` carrying pdf bytes/ops + `Vec<ExportWarning>` — every
  unsupported-feature degradation enumerated; consumers surface them in Python via `warnings.warn`.
- **Determinism weakens to per-font-environment:** same machine + same installed fonts ⇒ identical
  bytes; cross-machine output may differ (system-font resolution) — unlike pdf-markdown's absolute
  contract (`crates/pdf-markdown/src/lib.rs:106-110`).
- **Fixture policy:** docspine/pptspine keep their no-binary-fixture charter (synthesize OOXML zips in
  conftest); pdf-typeset unit fixtures follow the `fixtures/born` deterministic-generator pattern (P1-3).

**Acceptance-gate stack (family-wide — every phase gate below cites these anchors):**
1. **CI-blocking content read-back:** source-side `to_text()` vs pdfspine `Page.get_text()`
   (`python/pdfspine/document.py:1813-1843`, words-with-coords), scored with `conformance/gt/score.py`
   (`content_scores:152`, `order_score:198`) — **token-F1 ≥ 0.99 AND order ≥ 0.99** on synthetic fixtures.
2. **CI-blocking structural/geometry asserts:** page count/size, `get_text_words` coordinate tolerance,
   `extractIMGINFO` image survival, non-blank raster via `conformance/gt/render_diff.py`
   (`_near_blank:463-469`).
3. **Local-only advisory LibreOffice oracle:** `/Applications/LibreOffice.app/Contents/MacOS/soffice`
   (binary verified present, 25.2.1.2), `--headless --convert-to pdf`; both PDFs rasterized with
   pdfspine's own `get_pixmap`; SSIM via `render_diff.py` (`ssim:242-281`); **advisory band 0.80–0.90 —
   never in CI**.
4. **Once stable:** committed `.ssimref` references at `--min-ssim 0.97`, following the existing
   accuracy-gate pattern (`.github/workflows/ci.yml:189-194`).

**Reuse map (落点地图 — don't re-investigate):**
- **Pipeline skeleton (copy-adapt from `crates/pdf-markdown`):** the 5-stage pure pipeline
  (`src/lib.rs:117-124`) is the right skeleton. `model.rs` is replaced entirely by the new input IR;
  ~60–70% of `layout.rs` *logic* survives (greedy first-fit wrap + char-granularity force-split
  `layout.rs:310-394`; paginating `Ctx` + `ensure(h)` `:410-461`; pending-gap collapse-at-page-top
  `:442-452` — Word-ish space-before/after semantics for free; per-line pagination `emit_lines`
  `:468-488`; list-marker drawing `:709-775`; table measure/shrink `:834-945`); near-100% of `render.rs`
  assembly survives modulo N fonts (two-pass whole-doc glyph-usage accumulation `render.rs:39-91`, one
  `write_type0` per face per doc `:75-84`, deterministic `SaveOptions` + content-hash `/ID` `:13-15`,
  build-from-scratch seed `:159-177`). Keep top-left authoring coords + y-flip at emission
  (`layout.rs:4-6`).
- **Measurement invariant to preserve:** measurement and drawing share one resolution path
  (`crates/pdf-markdown/src/fonts.rs:16-17`; `FontSet::advance` `:209-218`; per-char fallback `resolve`
  `:169-205`; gid memoization `:99-121`); Base-14 advances via `pdf_fonts::std_widths::string_advance`
  (`crates/pdf-fonts/src/std_widths.rs:147-157`). Advances stay strictly additive per char — no shaper.
- **EmbeddedFont (`crates/pdf-edit/src/fontfile.rs`):** `parse` (`:61-100`), `glyph_id` (`:105-112`),
  `write_type0` Type0/Identity-H with usage-scoped `/W` + `/ToUnicode` (`:155-254`, `:256-268`,
  `:289-314`); the always-written ToUnicode is what guarantees gate-1 read-back extractability.
- **⚠ TRAP — face index 0 is hardcoded TWICE** (`fontfile.rs:62` and the `glyph_id` re-parse at `:108`);
  `ttf_parser::fonts_in_collection` is used nowhere in the repo. TS-3 must thread one `face_index`
  through both call sites.
- **⚠ TRAP — no subsetting exists today:** the whole program is embedded verbatim
  (`fontfile.rs:36-37,81,156-171`); the module doc's "feature-gated `subset` path" (`fontfile.rs:4-5`)
  does not exist anywhere. Raw `.ttc` bytes would embed the **entire multi-face collection** (macOS
  Songti.ttc ≈ 90 MB) — TS-3's subsetter is what makes system-CJK embedding viable at all.
- **⚠ TRAP — `Frag` has no per-run size** (`crates/pdf-markdown/src/layout.rs:148-156`) and `emit_lines`
  assumes one size per paragraph (`:468-476`); `Face` is a fixed 7-variant enum with fixed `F0..F6`
  resource names (`fonts.rs:51-77`) that ripples into assembly pass-1 (`render.rs:41-43,73`).
  pdf-typeset replaces both with `FaceId(usize)` + size-carrying frags; line height = max over frags,
  baseline from real ascent/descent already carried by `EmbeddedFont` (`fontfile.rs:84-88`) — retire the
  `BASELINE_FACTOR = 0.8` heuristic (`layout.rs:23-24`).
- **⚠ TRAP — justify exists nowhere:** `align_offset` is Left/Center/Right only (`layout.rs:516-522`),
  paragraphs hardcode Left (`:573-580`), and pdf-edit's `Align::Justify` silently renders Left
  (`crates/pdf-edit/src/text.rs:44-48`). `Tw` cannot implement it either (Identity-H 2-byte codes — `Tw`
  only affects single-byte code 32) → justify = redistributing the line's space-frag widths, last line
  left.
- **⚠ TRAP — RGB only, no alpha, no clip, no join/cap:** `Color` emits `rg`/`RG` only
  (`crates/pdf-edit/src/color.rs:5-50`); no `ca`/`CA` ExtGState in any authoring API (the only ExtGState
  is the hardcoded highlight `/BM /Multiply`, `annot.rs:2044-2058`); no `W`/`W n` is ever emitted by
  authoring code; `finish()` parameterizes width + dashes only (`drawing.rs:263-271`).
- **⚠ TRAP — `insert_textbox` drops overflow silently** (`text.rs:238`; §9's trap stands): flow layout
  must keep doing its own measure/wrap/paginate; box layout does its own v-align/autofit/clip.
- **Drawing primitives (`crates/pdf-edit/src/drawing.rs`):** `Shape` builder (`:28-42`) — `draw_line`
  `:86` / `draw_polyline` `:96` / `draw_rect` `:118` / `draw_bezier` `:131` / Catmull-Rom `draw_curve`
  `:151` / 4-Bézier `draw_oval`/`draw_circle` `:187-249`; `finish(color, fill, width, dashes, even_odd,
  close_path)` wraps each group `q…Q` (`:263-317`); even-odd `f*` enables donut/frame multi-subpath
  fills. Straight-edge presets (triangles, diamonds, arrows, stars, chevron…) are drawable **today**;
  only arcs/roundRect need the new arc→Bézier segmenting.
- **Transform precedent:** full affine `Matrix` incl. arbitrary-angle `rotate(deg)`
  (`crates/pdf-core/src/geom/matrix.rs:95`, full ops `:9-193`); arbitrary `q a b c d e f cm … Q` emission
  proven in `show_pdf_page` placement (`crates/pdf-edit/src/merge.rs:202-211`). pptx `rot`/`flipH`/
  `flipV` and text rotation = lay out unrotated, wrap the op batch in `q <cm> … Q`.
- **Gate machinery (reuse as-is):** `Page.get_text` words-with-coords
  (`python/pdfspine/document.py:1813-1843`); `conformance/gt/score.py` (`content_scores:152`,
  `order_score:198`); `render_diff.py` (`ssim:242-281`, `_near_blank:463-469`); the committed-`.ssimref`
  gate pattern (`.github/workflows/ci.yml:189-194`).
- **Consumer wiring precedent:** ocrspine-style git dependency + pinned rev (docspine
  `Cargo.toml:22-29`); pdf-typeset re-exports the needed `pdf_edit`/`pdf_core` types so consumers stay
  single-dep.

**Design sketch (`crates/pdf-typeset` — deps: pdf-core + pdf-edit + pdf-fonts + fontdb):**
- **Modules:** `model` (input IR) · `fontres` (fontdb + resolver) · `faces` (`FaceId` registry +
  embed/subset bookkeeping) · `flow` (tokens/wrap/paginate — generalized `layout.rs`) · `boxes` (TextBox
  layout) · `preset` (autoshape outlines → `Shape` ops) · `table` (grid measure / cell layout / per-edge
  borders) · `emit` (op IR → content streams → bytes — copy-adapt `render.rs`) · `warn`
  (`ExportWarning`). `lib.rs` re-exports the consumer-facing pdf-edit/pdf-core surface.
- **Input model (signature level; `#[non_exhaustive]` where growth is expected):**

  ```rust
  pub struct Run { pub text: String, pub style: RunStyle }
  pub struct RunStyle { pub family: String, pub size: f64, pub bold: bool, pub italic: bool,
      pub underline: bool, pub strike: bool, pub color: Rgb, pub highlight: Option<Rgb> }
  pub enum Align { Left, Center, Right, Justify }
  pub enum LineSpacing { Multiple(f64), Exact(f64) }
  pub struct ParaProps { pub align: Align, pub spacing: LineSpacing, pub space_before: f64,
      pub space_after: f64, pub indent_left: f64, pub indent_right: f64,
      pub first_line_indent: f64 /* negative = hanging */, pub list: Option<ListLabel> }
  pub struct ListLabel { pub text: String, pub gutter: f64 } // consumer computes counters/format
  pub enum Block { Paragraph(ParaProps, Vec<Run>), Table(TableSpec), Image(ImageSpec), PageBreak }
  pub enum VAnchor { Top, Middle, Bottom }
  pub struct TextBoxSpec { pub rect: Rect, pub v_anchor: VAnchor, pub wrap: bool,
      pub font_scale: Option<f64> /* normAutofit */, pub rotation_deg: f64, pub clip: bool,
      pub blocks: Vec<Block> }
  pub struct ExportResult { pub pdf: Vec<u8>, pub warnings: Vec<ExportWarning> }
  #[non_exhaustive] pub enum ExportWarning { FontSubstituted { requested: String, used: String },
      GlyphFallback { ch: char, family: String }, PresetDegraded { preset: String },
      GradientDegraded { .. }, BoxOverflowClipped { .. } /* … */ }
  ```

  List counters/numbering formats (`%1.%2`, roman/alpha, restarts) are computed by the **consumer** (it
  owns `numbering.xml` / `buChar` semantics); pdf-typeset receives the final label string + indents.
- **Resolver architecture:** `fontdb::Database` (system scan, or injected `load_font_data` fixtures for
  tests) → first-party folded-name index + substitution tables + weight/style `Query` → `(bytes,
  face_index)` via `with_face_data` → `FaceId` in the embed registry (programs cached per export run);
  per-char fallback chain resolved at tokenization time (same place as today, `layout.rs:248`); every
  substitution/degrade appends an `ExportWarning` — degrade-never-panic (`fonts.rs:15-17` house rule).
- **Flow core:** pagination becomes a callback/trait (`PageProvider: fn next_page(&mut self) ->
  PageGeom`) so docspine sections (per-section page size/margins), plain pages, and fixed-box layout
  (no pagination; clip/overflow policy instead) all share one measure/wrap/emit core.

**Phased plan** (effort per §4 scale — **S** ≈ hours · **M** ≈ 1–2 days · **L** ≈ multi-day; each task
lists why · files · effort · **Acceptance**, the green condition that means "done"):
- **TS-1 · Crate scaffold + input model** — ✅ DONE 2026-07-02 · *M*. New `crates/pdf-typeset` (copy MD-0's scaffold recipe:
  workspace members + `[workspace.dependencies]` + `supply-chain/config.toml` policy); the `model`/`warn`
  types above; op IR (extend pdf-markdown's `Op` vocabulary, `layout.rs:88-139`, with size-carrying text
  + shape/alpha/clip ops). **Acceptance:** workspace fmt / clippy `-D warnings` / test green with the
  crate in; existing floors untouched (`cargo test --workspace` ≥ **1445 passed / 0 failed**;
  pdf-markdown outputs byte-identical); model-construction unit tests pass.
- **TS-2 · System font resolution** — ✅ DONE 2026-07-02 (d3d3563) · *L*.
  - fontdb 0.23 wiring, pinned exact; `memmap` feature decision recorded (*S*).
  - Folded-name index + three-platform substitution tables (built-in defaults + user override) (*M*).
  - Weight/style `Query` mapping + per-char fallback chain + bundled Liberation/Noto final fallback +
    `FontSubstituted`/`GlyphFallback` warning channel (*M*).
  - **Acceptance:** `cargo deny check` green with fontdb added (`deny.toml:1-27` allowlist);
    `THIRD-PARTY-NOTICES.md` hand-extended; resolver unit tests run against an **injected**
    deterministic Database (committed fixture fonts, no system dependence) and pass on all 3 CI OSes; a
    local (non-CI) macOS test resolves 宋体 → Songti SC and 微软雅黑 → PingFang SC; an unknown family
    returns Liberation + exactly one `FontSubstituted` warning (never an error).
- **TS-3 · Multi-face EmbeddedFont + TTC face index + glyph subsetter** — ✅ DONE 2026-07-02 (e0bfd4c; Songti subset 0.101%) · *L*.
  - `EmbeddedFont::parse_indexed(program, face_index)` threading the index through `fontfile.rs:62` and
    `:108`, + `fonts_in_collection` enumeration (*S*).
  - 4-slot family registry (regular/bold/italic/bold-italic, each embedded once per doc) replacing the
    fixed 7-face bookkeeping (`fonts.rs:51-77`, `render.rs:41-43,73`) (*M*).
  - Usage-based glyph subsetter: rebuild glyf/loca/cmap/hmtx/head/hhea/maxp (+ minimal name/post/OS-2)
    from used gids with composite-glyph closure; whole-font embed behind a debug flag (*L* core).
  - **Acceptance:** a doc using all four styles embeds **exactly 4 `/FontFile2`** (extend the
    one-FontFile2 lock, `crates/pdf-markdown/tests/fonts_embed.rs:23`); embedding ≤ 100 glyphs from a
    ≥ 10 MB system TTC face yields a FontFile2 **< 5% of source size**; subset text read-back exact
    (gate 1 ≥ 0.99) and raster SSIM subset-vs-whole-font **≥ 0.99** (`render_diff.py ssim:242-281`).
- **TS-4 · Flow-layout generalization** — ✅ DONE 2026-07-03 · *L*.
  - `FaceId` + per-frag size + real-ascent line boxes (mixed sizes in one line share one baseline) (*M*).
  - Justify via space-frag redistribution, last line left (*M*).
  - Underline/strike/highlight decorations (clone the strike mechanism `layout.rs:502-512`; highlight =
    `FillRect` behind frags using line-box metrics) (*S*).
  - First-line/hanging/left/right indents (per-line-index widths in `wrap()`) + configurable line
    spacing (multiple/exact) + space before/after (parameterize the `layout.rs:19-30` consts) + list
    labels from `ListLabel` (drawing side reusable, `layout.rs:709-775`) (*M*).
  - Table primitives generalized from `layout_table` (`layout.rs:834-945`): fixed + auto grid measure
    (keep fair-share shrink `:865-889`), cell block layout, per-edge border painting (4 `Line` ops per
    cell instead of `StrokeRect`) (*M*).
  - **Acceptance:** synthetic-fixture read-back green — **token-F1 ≥ 0.99 AND order ≥ 0.99** (`score.py`
    `content_scores:152` / `order_score:198`); justified interior lines' right edges within **0.5 pt** of
    the column edge and mixed-size lines share a single baseline y (asserted on `get_text_words` coords,
    `document.py:1813-1843`); repeated runs byte-identical (same font environment).
- **TS-5 · Text boxes** — ✅ DONE 2026-07-03 · *M*. Fixed rect + `VAnchor` (two-pass: wrap → total height → offset), wrap-off
  mode (hard-break lines only), `normAutofit` fontScale (binary-search re-wrap over the pure measure
  path), rotation (`q cm Q` wrap via `Matrix::rotate`), optional `re W n` clip. **Acceptance:** all
  words of a boxed fixture land inside the box rect **± 1 pt** (`get_text_words`); middle/bottom-anchored
  fixtures hit the expected first-baseline y ± 1 pt; an overflowing autofit fixture scales down until
  **zero words lost** in read-back; a 90°-rotated box still passes read-back + non-blank raster
  (`_near_blank:463-469`).
- **TS-6 · Preset geometry subset + drawing upgrades** — ✅ DONE 2026-07-03 (35 presets, 47 tests) · *L*.
  - pdf-edit `Shape` upgrades: arbitrary elliptical-arc→Bézier segmenting + roundRect; line join/cap
    params; constant-alpha ExtGState (`ca`/`CA` via `add_resource`, `content.rs:141-172`); `W n`
    clipping; shape-level `q cm Q` transforms (*M*).
  - The ~35 preset outlines, table-driven, + `rot`/`flipH`/`flipV` handling (*M*).
  - Degradation policy: unknown preset → bounding-box rect + `PresetDegraded`; gradient →
    representative solid + `GradientDegraded`; shadows dropped + warning (*S*).
  - **Acceptance:** every v1 preset has a deterministic raster fixture that is non-blank
    (`_near_blank:463-469`) and matches its committed reference at **SSIM ≥ 0.97**; an unsupported
    preset produces the rect fallback + exactly one `PresetDegraded` warning (asserted); alpha fills
    register one ExtGState object reused across ops (object-count assert).
- **TS-7 · Conformance harness extension** — ✅ DONE 2026-07-03 (4 committed fixtures + read-back/SSIM/drift CI gates + LO oracle docx 0.98 / pptx 0.92 above-band) · *M*. Wire typeset fixtures into the gate stack: read-back
  scoring via `score.py`; committed `.ssimref` at `--min-ssim 0.97` (`ci.yml:189-194` pattern); and the
  **local-only** LO-oracle script (`soffice --headless --convert-to pdf`, rasterize both sides with
  pdfspine `get_pixmap`, SSIM via `render_diff.py ssim:242-281`, advisory band 0.80–0.90).
  **Acceptance:** the CI accuracy-gate job fails on a seeded layout regression and passes at HEAD
  (canary-and-revert proven — the P0-4 norm); the LO script runs end-to-end locally on one `.docx` and
  one `.pptx` sample and emits an advisory report; **no LibreOffice dependency appears in CI**.
- **TS-8 · Consumer feedback batch 1 (Phase B/C round-trip)** — ✅ DONE 2026-07-04 · *M*. First
  ppt-render/doc-render feedback batch against the Phase-A surface:
  - `LineSpacing::AtLeast(f64)` (docx `lineRule="atLeast"`): line height = **max(natural, given)**;
    non-finite/non-positive values degrade to natural. One spacing match site (`flow.rs`) serves
    paragraphs and text boxes alike (*S*).
  - `ListLabel` grows `size_pct: Option<f64>` (pptx `buSzPct`, % of the first run's size) and
    `font: Option<String>` (pptx `buFont` / docx numbering `rFonts`) — label size/family now
    independent of the body run; struct made `#[non_exhaustive]` with a `ListLabel::new(text, gutter)`
    constructor so future knobs stay non-breaking. **Consumer note:** struct-literal construction stops
    compiling outside the crate — build via `ListLabel::new` + field assignment (*S*).
  - `ExportWarning::Custom { kind, detail }` (+ `Display` as `"{kind}: {detail}"`): the generic escape
    hatch for consumer-domain degradations (e.g. a pptx chart placeholder) since the enum is
    `#[non_exhaustive]` and closed to external extension (*S*).
  - `ImageSpec.crop: Option<[f64; 4]>` (pptx `blipFill` `srcRect`, `[l, t, r, b]` cut-away fractions;
    `width`/`height` stay the display size of the cropped result): emitted as the whole image enlarged
    (display / visible fraction) and offset inside a display-rect clip group. Negative insets clamp
    to 0; no-op / non-finite / nothing-visible crops degrade to the uncropped placement — never an
    error (*S*).
  - **pdf-render glyph clip fix** — the known TS-7 renderer gap (`text.rs:446`): glyph fill/stroke
    passed a `None` mask, so clipped-box text leaked outside the clip in in-repo rasters (the PDF
    stream itself was always correct). Both paths now pass the canvas clip mask, mirroring the
    `vector.rs` paint path (*S*).
  **Acceptance:** workspace fmt / clippy `-D warnings` / test green — **1576 passed / 0 failed** (floor
  1571); `RENDER-TEXT-014` asserts a glyph overflowing the clip box rasters **zero ink** below it;
  committed refs **byte-stable** — typeset fixtures regenerate identical, and the accuracy-gate stack
  rerun locally post-fix is green with **zero raster drift** (born 3/3 SSIM = 1.0; typeset read-back
  4/4 order/f1 = 1.0; typeset SSIM 5/5 ≥ 0.9999, and typeset-box's 0.9999 A/B-verified identical
  pre/post-fix — pre-existing, not TS-8 drift); the new knobs default off (`None` / uncropped), so all
  Phase-A outputs are unchanged; pytest fitz-parity surface zero regression.
- **TS-9 · Tab-stop advance** — ✅ DONE 2026-07-08 (9321445; docspine C-9) · *S*. A `\t` advances the pen to
  the next tab stop instead of collapsing to a single space: the interval is Word's `defaultTabStop`
  (0.5 inch = 36 pt default), overridable via `Typesetter::set_tab_interval` (non-finite / non-positive
  ignored). One tab-stop helper (`next_tab_stop`) serves the wrapper's pen advance and the auto
  table-column `natural_width` measurement alike. **Acceptance:** post-tab word x0 lands on the next stop
  within **1 pt** (default 36 pt and a custom 72 pt, read back through `get_text("words")`); justify never
  widens a tab fragment (tab frags are excluded from the space-redistribution count); `natural_width`
  advances the pen past tabs so auto-columns measure tab-indented content correctly; invalid intervals keep
  the 36 pt default.
- **TS-10 · Public text-measurement API** — ✅ DONE 2026-07-13 · *S*. A minimal, elegant measure surface so
  consumers can size before emitting (pptspine autofit, tables grown to content, docspine cell vertical
  alignment all need line height / total text height). `Typesetter::measure_blocks(blocks, width, wrap)` and
  `Typesetter::measure_text_box(spec)` return a `Measurement { lines: Vec<LineMetrics>, height, max_width }`
  where `LineMetrics { ascent, descent, height }` carries each line's real font metrics and its
  spacing-applied advance height. No layout logic is duplicated: `layout_box_content` (emission) and
  `measure_box_content` (measure) share one `box_layout` core, differing only in a line-metric sink toggle,
  so the measure walks the identical `layout_blocks` → `layout_paragraph` path. New types are
  `#[non_exhaustive]` (TS-8 breaking lesson). **Acceptance:** the measured total height equals the height a
  `VAnchor` text box actually anchors within its rect (pinned by a read-back test: a middle-anchored box's
  first baseline falls where `measure_text_box` predicts, ± 1 pt); a single paragraph's line heights sum to
  its total height; per-line ascent/descent match the bundled face metrics; `measure_text_box` equals
  `measure_blocks` at the rect width; `LineSpacing::Multiple(2.0)` doubles the reported line height while
  ascent/descent stay the raw metrics; an empty (run-less) paragraph measures zero lines / zero height.
- **TS-11 · Table cell vertical anchoring + run-level hyperlinks** — ✅ DONE 2026-07-13 · *S*. Two
  docspine-audited gaps only the engine can close, both accumulated off the existing layout path (no
  layout logic duplicated):
  - **Cell v-align:** `TableCell` grows `v_align: VAnchor` (default `Top`). The table layouter already
    knows the cell content height and the finalized row height, so it offsets the content by
    `(row_h − 2·pad − content_h)·anchor` **after** the row height is fixed — orthogonal to content-driven
    row growth (and to consumers computing row heights via the TS-10 measure API) (*S*).
  - **Run hyperlinks:** `RunStyle` grows `link: Option<String>` (target URI). `emit_line` accumulates each
    linked run's real laid-out rectangles (a fourth pass beside highlight/text/decoration), merging
    contiguous same-URI fragments into one rect per line; a new `Op::Link` hot-zone op rides the same
    `translate_ops` / group-transform pipeline as the glyphs, and `emit` turns per-page `Op::Link`s into
    `/Link` annotations (`/A << /S /URI >>`, `/Border [0 0 0]`) mapped through any enclosing transforms and
    y-flipped (*S*).
  - **Acceptance:** middle/bottom-anchored cells place the cell's first baseline at the anchored position
    ± 1 pt (read back via `get_text("words")`; default cell == explicit Top); `get_links` reads back the
    URI and the rect landing within ± 1 pt of the linked run's laid extent (x0 at the text edge, box covers
    the word); adjacent same-URI runs merge to one rect while distinct URIs stay separate; a hard-broken
    linked run yields **two** vertically-separated rects (one per line); an unlinked run produces no
    annotation. `cargo test -p pdf-typeset` + clippy `-D warnings` green.
- **TS-12 · Font-independent line spacing (PowerPoint / Impress rule)** — ✅ DONE 2026-09-05 · *S*. The
  pptx LO-oracle gap (0.92 vs docx 0.98) was measured to come from line-box metrics, not fonts or wrapping:
  PowerPoint's 100 % line spacing is **font-independent** — line height = 1.2 × font size with the baseline
  1.0 × size below the line top (ascent 1.0 em / descent 0.2 em), which LibreOffice Impress emulates for
  ppt/pptx (`ImplCalculateFontIndependentLineSpacing`); the engine used real hhea metrics everywhere
  (Liberation Sans 1.15 em, baseline 0.94 em), so every slide line drifted 1.1–3.8 pt (title 1.7 pt).
  New `LineHeightRule { FontMetrics (default), FontIndependent }` + `Typesetter::set_line_height_rule` /
  `line_height_rule()`: one match site in `flow.rs::line_metrics` serves flow, text boxes, table cells and
  the TS-10 measure API alike (largest size on the line; `LineSpacing` multiple / exact / at-least apply on
  top; decorations / highlight / link rects keep the face metrics). ppt-render sets it once per render;
  docspine leaves the default — `FontMetrics` output is byte-identical (3 of 4 fixtures + refs unchanged).
  `typeset-lo-slide.pdf` opts in (its `.ssimref` regenerated). **Acceptance:** LO oracle (LibreOffice
  26.8.0.3, dpi 100) pptx **0.9228 → 0.9777**, docx unchanged 0.9815; slide baselines LO 197.97 / 227.57 /
  257.16 / 286.75 vs engine 198.0 / 227.6 / 257.2 / 286.8 (title 87.99 vs 88.0); CI typeset gates green
  (read-back 4/4 order / F1 = 1.0; SSIM 5/5 — box 0.9999, others 1.0); `cargo test -p pdf-typeset`
  138 → 149 (11 new: default unchanged, baseline, pitch + read-back, mixed sizes, empty paragraph, measure
  metrics under Multiple / Exact / AtLeast, paged flow, table row height, middle-anchor measure ⇄ layout
  agreement, rule change after layout). **Next candidates** (docspine / pptspine gap survey, 2026-09-05):
  docx paragraph borders / shading (`pBdr` / `shd` — parsed by docspine, no `ParaProps` slot); run-level
  super/subscript, letter-spacing and caps (`RunStyle` gaps both consumers share); the residual docx 0.98
  (Writer places the hhea line gap **below** the descent, the engine above it — 0.5 pt at 12 pt, 1 pt at
  24 pt; verify Word's behaviour before changing).
- **TS-13 · Solid paragraph shading** — ✅ DONE 2026-09-10 (`09740d7`).
  Optional `ParaProps.shading: Option<Rgb>` reuses `FillRect` in shared paragraph
  layout. One fill per page fragment precedes text; equal adjacent fills with
  equal horizontal indents connect intervening spacing within a page. Empty styled
  paragraphs, indents, different colors, page breaks, text boxes and table cells
  are covered by six tests. Text layout/pagination and the four old PDFs remain
  unchanged. LO shading **0.9514 → 0.9868**; solid fills only, no borders/patterns.
- **TS-14 · Nonnegative run character spacing** — ✅ DONE 2026-09-10 (`448fb53`).
  Typed finite nonnegative `CharacterSpacing` defaults to zero and rejects negative
  and nonfinite input. Measured fragment advances drive wrap/alignment and
  decoration/link extents; text-box font scaling scales spacing. Final paragraph
  and soft-wrap lines omit their last tracking advance; explicit breaks retain it,
  matching the measured positive LO cases. Ten tests cover mixed runs, spacing,
  breaks, forced wrapping, tabs, decorations/links, scaling and Unicode combining
  boundaries; zero tracking retains legacy handling. LO **0.8631 → 0.9749** and
  all five prior engine PDFs are byte-identical. No global `Tc`/renderer change;
  negative tracking, scripts, full shaping/graphemes and `lineGap` remain outside
  this increment. Combined isolated crate gate: **165 tests**, clippy/fmt/Rustdoc
  green. Current DOCX/PPTX/shading scores **0.9822 / 0.9780 / 0.9868** are unchanged.
- **TS-15 · Solid paragraph borders** — ✅ DONE 2026-09-11 (unreleased).
  Default-off validated four-edge RGB borders participate in shared paragraph
  measurement and pagination. Matching strokes join, preserving per-paragraph
  side spacing; page fragments restore outer edges. A real LO/Rust regression
  caught internal bottom spacing forcing a 42pt group out of 60pt remaining
  space; bounded closing-edge lookahead fixes it without losing the paired
  true-split bottom/top edges. 179 crate tests (14 new) and independent review
  pass; old six PDFs byte-identical, readback 5/5 and render refs 8/8 pass.
  New LO border score **0.9527 → 0.9836**, previous four oracle pairs unchanged.
  `between`/non-solid borders and consumer migration remain separate work.
  See `docs/typeset-paragraph-borders.md`.
- **Downstream unblocking:** **Phase B (pptspine `ppt-render`)** starts when the TS-2/3/5/6 gates are
  green; **Phase C (docspine `doc-render`)** when the TS-2/3/4 gates (incl. TS-4's table primitives) are
  green. Phase B/C PRDs live in the consumer repos; each pins a pdfspine rev with its needed TS tasks
  landed.

**Resume pointer.** **Phase A is COMPLETE (TS-1..TS-7 all ✅, 2026-07-02→03; +TS-8 consumer batch 1,
2026-07-04; +TS-9 tab stops, 2026-07-08; +TS-10 public measure API + TS-11 cell v-align / run hyperlinks,
2026-07-13; +TS-12 font-independent line rule — LO oracle pptx 0.92 → 0.98, 2026-09-05)** — pdf-typeset ships the
Typesetter facade (layout_flow / layout_text_box / **measure_blocks / measure_text_box** / emit), fontdb
resolution, the TTC-aware glyph subsetter (pdf-edit), the 35-preset subset, and the TS-7 gate stack (typeset
read-back + SSIM in CI accuracy-gate; LO oracle advisory local-only). Consumers pin a git rev of this repo
(first consumer: pptspine ppt-render at `709b41da`; TS-8..TS-11 additions land in later pinned revs —
note the `ListLabel` construction change from TS-8). The measure API (TS-10) is what pptspine autofit /
docspine cell vAlign / content-grown tables call to size before emitting; TS-11 adds `TableCell::v_align`
and `RunStyle::link` (run hyperlinks → `/Link` annotations) for docspine's audited gaps.
The family-wide decisions stay locked: do not reopen fontdb-vs-alternatives, the
no-synthetic-bold rule, the ~35-preset subset, or the gradients-out call. `markdown_to_pdf` (§9) stayed
green and untouched — rewiring pdf-markdown onto pdf-typeset remains a future option, not Phase A. The
TS-7-era renderer gap (glyph fills ignoring the soft clip mask, `pdf-render/src/text.rs:446`) is **fixed
in TS-8**; TS-7 fixtures never overflowed clip boxes, so their committed refs stayed byte-stable.

---

*Re-verified 2026-06-19 from a code-level 5-dimension survey (project health · API parity · rendering ·
extraction/conformance · perf/OCR). §3 is the correction log against this doc's previous A–F framing.
**Phase 0 + P0-5r + Phase 1 on 2026-06-19; Phase 2 + P3-1/P3-2/P3-3/P3-4 on 2026-06-20** (on `main`; coverage
84.7%→**88.7%**; multi-column + colorspaces at parity; OCR `recognize()` parallel + Font program bytes) — §3
rows C1 / C2 / C4 / C6 / C7 / C10 / C11 / C13 fixed + P0-6r closed; P3-5 GriTS harness landed (score blocked
on sandbox CDN egress). **P4-1 / P4-3 / P4-4 / P4-2 landed 2026-06-21**, and a **residuals-clearing sweep the
same day (2026-06-21)** fixed P0-2r / P2r-1 / P3-3r / P3-4r / P4-2r / **P1-1r** (Symbol/ZapfDingbats via OFL
Noto) and resolved P2r-2 as not-a-bug; **render SSIM re-measured 0.945→0.984** (at fitz parity). All
oracle-cross-checked; cargo/clippy clean, pytest 721, P1-3 gate green, parity 88.7%. **Phases 0–4 + every
actionable item complete**; **P3-5 scored 2026-07-02** (DAX dead → HF-mirror fetch; lines 0.073 fitz-parity /
text 0.185 capability) — remaining = **P3-1r** (accepted won't-fix), **§9 MD-1..MD-4**, and the pre-public
flip-to-public.*
