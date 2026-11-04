"""Markdown reading order: ``to_markdown(reading_order=...)`` — ``coords`` /
``engine`` / ``layout`` / ``auto`` (pdfspine-original extension).

The ONNX layout model is never loaded: ``layout`` cases inject a fake
runtime through ``_onnx.find_layout(_runtime=...)`` and a fake render, the
same pattern as ``test_onnx_tables.py``.
"""

from __future__ import annotations

import functools
import importlib.util
from pathlib import Path

import pytest

import pdfspine
from pdfspine import _onnx, _tatr
from pdfspine._markdown import MarkdownOptions
from pdfspine._markdown_layout import apply_layout
from pdfspine._onnx import LayoutBlock


def _export_fixture_module():
    path = Path(__file__).with_name("test_markdown_export.py")
    spec = importlib.util.spec_from_file_location("_pdfspine_md_layout_fixture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_fixture = _export_fixture_module()
_page = _fixture._page
make_pdf = _fixture.make_pdf
_W, _H = 612.0, 792.0


class _FakeImage:
    def __init__(self, size):
        self.size = size


def _two_column_items():
    items = []
    for i, y in enumerate((100, 160, 220)):
        items += [
            (72, y, f"L{i} left column paragraph text here.", 10, "helv"),
            (72, y + 12, f"continued words of the left para {i}.", 10, "helv"),
            (320, y, f"R{i} right column paragraph text here.", 10, "helv"),
            (320, y + 12, f"continued words of the right para {i}.", 10, "helv"),
        ]
    return items


def _order(md: str) -> list[str]:
    return [para[:2] for para in md.strip().split("\n\n")]


# ------------------------------------------------------------ options


def test_reading_order_rejects_unknown_value():
    with pytest.raises(ValueError, match="reading_order"):
        MarkdownOptions(reading_order="bogus")


def test_apply_layout_rejects_unknown_strategy():
    with pytest.raises(ValueError, match="strategy"):
        apply_layout({"blocks": []}, [], strategy="bogus")


def test_apply_layout_titles_strategy_splits_title_lines():
    def line(y, text):
        span = {"text": text, "bbox": [72, y - 10, 200, y], "size": 12, "flags": 0}
        return {"bbox": [72, y - 10, 200, y], "spans": [span]}

    data = {"blocks": [{"type": 0, "lines": [line(100, "Body"), line(130, "Head")]}]}
    title = LayoutBlock(pdfspine.Rect(70, 115, 210, 135), "title", 0.9, "doc_title")
    out = apply_layout(data, [title], strategy="titles")
    assert [len(b["lines"]) for b in out["blocks"]] == [1, 1]
    assert "_heading_level" not in out["blocks"][0]
    assert out["blocks"][1]["_heading_level"] == 1
    assert out["blocks"][1]["_region"] == 0
    assert len(data["blocks"]) == 1


# ------------------------------------------------------- coords / engine


def test_coords_interleaves_and_engine_follows_columns():
    page = _page(_two_column_items())
    coords = _order(page.to_markdown(reading_order="coords"))
    assert coords[:2] == ["L0", "R0"]
    assert sorted(coords) == ["L0", "L1", "L2", "R0", "R1", "R2"]
    assert _order(page.to_markdown(reading_order="engine")) == [
        "L0",
        "L1",
        "L2",
        "R0",
        "R1",
        "R2",
    ]


# ---------------------------------------------------------------- layout

_BODY_A = "This opening paragraph carries enough plain characters to set"
_BODY_B = "the body size, so a short line at the same size is not a heading."
_TITLE = "Methods Overview"
_FOOTER = "Confidential draft page 1"


def _layout_items():
    return [
        (72, 100, _BODY_A, 12, "helv"),
        (72, 115, _BODY_B, 12, "helv"),
        (72, 160, _TITLE, 12, "helv"),
        (72, 200, _BODY_A, 12, "helv"),
        (72, 215, _BODY_B, 12, "helv"),
        (72, 760, _FOOTER, 12, "helv"),
    ]


def _det(label, raw_label, x0, y0, x1, y1):
    """A detection over a page-point box (image pixels at render scale 2)."""
    return {
        "label": label,
        "raw_label": raw_label,
        "score": 0.9,
        "bbox": (2 * x0, 2 * y0, 2 * x1, 2 * y1),
    }


class _LayoutRuntime:
    """Detections in image pixels (render scale 2); by default a
    ``paragraph_title`` over the short line and an ``abandon`` footer."""

    metadata = {"backend": "onnx"}

    def __init__(self, detections=None):
        self.detections = detections

    def detect_layout(self, _image, _options):
        if self.detections is not None:
            return list(self.detections)
        return [
            {
                "label": "title",
                "raw_label": "paragraph_title",
                "score": 0.9,
                "bbox": (120, 290, 800, 336),
            },
            {
                "label": "abandon",
                "raw_label": "footer",
                "score": 0.9,
                "bbox": (120, 1490, 800, 1540),
            },
        ]


def _fake_layout(monkeypatch, configs=None, detections=None):
    rendered = _tatr._RenderedPage(
        image=_FakeImage((int(_W * 2), int(_H * 2))),
        tokens=[],
        page_bbox=(0.0, 0.0, _W, _H),
        scale_x=2.0,
        scale_y=2.0,
        text_source="pdfspine-native",
    )

    def render(_page, config):
        if configs is not None:
            configs.append(config)
        return rendered

    monkeypatch.setattr(_onnx, "_render_page", render)
    monkeypatch.setattr(
        _onnx,
        "find_layout",
        functools.partial(_onnx.find_layout, _runtime=_LayoutRuntime(detections)),
    )


def test_layout_titles_force_heading_and_drop_abandon(monkeypatch):
    page = _page(_layout_items())
    engine = page.to_markdown(reading_order="engine")
    assert _TITLE in engine and f"## {_TITLE}" not in engine
    assert _FOOTER in engine

    configs = []
    _fake_layout(monkeypatch, configs)
    md = page.to_markdown(reading_order="layout")
    assert _FOOTER not in md
    body = f"{_BODY_A} {_BODY_B}"
    # paragraph_title takes the bold-heading level: 1 with no larger size.
    assert md == f"{body}\n\n# {_TITLE}\n\n{body}\n"
    assert configs and configs[0].ocr_if_no_text is False


def test_layout_options_are_forwarded(monkeypatch):
    configs = []
    _fake_layout(monkeypatch, configs)
    _page(_layout_items()).to_markdown(
        reading_order="layout", layout_options={"dpi": 96, "ocr_if_no_text": True}
    )
    assert configs[0].dpi == 96
    assert configs[0].ocr_if_no_text is True


def test_layout_without_models_raises(monkeypatch, tmp_path):
    monkeypatch.setenv("PDFSPINE_ONNX_MODELS", str(tmp_path))
    with pytest.raises(pdfspine.PdfUnsupportedError):
        _page(_layout_items()).to_markdown(reading_order="layout")


# ------------------------------------------------------- layout regions

_COLUMNS = (40, 230, 420)


def _three_column_items():
    # Titles drawn first, as in the ESG report: the engine keeps them as one
    # block at the page top.
    items = [(x, 100, f"Topic {c} heading", 10, "helv") for c, x in enumerate(_COLUMNS)]
    for c, x in enumerate(_COLUMNS):
        items += [
            (x, 140, f"C{c} first paragraph words here", 10, "helv"),
            (x, 152, f"wrapping onto a second line {c}.", 10, "helv"),
            (x, 190, f"D{c} second paragraph words here", 10, "helv"),
            (x, 202, f"wrapping onto a second line {c}.", 10, "helv"),
        ]
    return items


def test_layout_regions_read_three_columns(monkeypatch):
    page = _page(_three_column_items())
    engine = page.to_markdown(reading_order="engine").split("\n\n")
    assert engine[0] == "Topic 0 heading Topic 1 heading Topic 2 heading"

    detections = []
    for x in _COLUMNS:
        detections += [
            _det("title", "paragraph_title", x - 2, 88, x + 80, 106),
            _det("plain text", "text", x - 2, 128, x + 175, 208),
        ]
    _fake_layout(monkeypatch, detections=detections)
    expected = []
    for c in range(3):
        tail = f"wrapping onto a second line {c}."
        expected += [
            f"# Topic {c} heading",
            f"C{c} first paragraph words here {tail}",
            f"D{c} second paragraph words here {tail}",
        ]
    assert page.to_markdown(reading_order="layout") == "\n\n".join(expected) + "\n"


def test_layout_orphan_follows_previous_region(monkeypatch):
    page = _page(_two_column_items())
    # L1 (y 160-172) lies in no block; it follows L0's region.
    _fake_layout(
        monkeypatch,
        detections=[
            _det("plain text", "text", 318, 88, 560, 238),
            _det("plain text", "text", 70, 208, 300, 238),
            _det("plain text", "text", 70, 88, 300, 118),
        ],
    )
    assert _order(page.to_markdown(reading_order="layout")) == [
        "L0",
        "L1",
        "L2",
        "R0",
        "R1",
        "R2",
    ]


def test_layout_smallest_block_abandon_wins(monkeypatch):
    page = _page(_layout_items())
    _fake_layout(
        monkeypatch,
        detections=[
            _det("plain text", "text", 0, 0, _W, _H),
            _det("abandon", "number", 70, 748, 300, 766),
        ],
    )
    body = f"{_BODY_A} {_BODY_B}"
    assert page.to_markdown(reading_order="layout") == (
        f"{body}\n\n{_TITLE}\n\n{body}\n"
    )


def test_layout_wrapped_title_across_blocks_is_one_heading(monkeypatch):
    page = _page(
        [
            (72, 80, "Basic Mechanics of Laminated", 12, "helv"),
            (72, 120, "Composite Plates", 12, "helv"),
            *[(72, 200 + 15 * i, _BODY_A, 12, "helv") for i in range(4)],
        ]
    )
    data = page.get_text("dict", sort=False)
    assert len(data["blocks"]) >= 2
    _fake_layout(monkeypatch, detections=[_det("title", "doc_title", 70, 66, 400, 126)])
    md = page.to_markdown(reading_order="layout")
    assert md.startswith("# Basic Mechanics of Laminated Composite Plates\n\n")
    assert md.count("#") == 1


def test_layout_title_level_size_rule_first(monkeypatch):
    page = _page(
        [
            (72, 80, "Annual Review", 18, "helv"),
            (72, 130, "Section Name", 12, "helv"),
            (72, 160, _BODY_A, 12, "helv"),
            (72, 175, _BODY_B, 12, "helv"),
            (72, 190, _BODY_A, 12, "helv"),
        ]
    )
    _fake_layout(
        monkeypatch,
        detections=[
            _det("title", "paragraph_title", 70, 60, 400, 86),
            _det("title", "paragraph_title", 70, 118, 400, 134),
            _det("plain text", "text", 70, 148, 560, 194),
        ],
    )
    md = page.to_markdown(reading_order="layout")
    # 18 pt is size level 1; the body-size paragraph_title takes the bold
    # level (2), so the levels do not invert.
    assert md.startswith("# Annual Review\n\n## Section Name\n\n")


def test_layout_list_items_in_separate_regions_form_one_list(monkeypatch):
    page = _page(
        [
            (72, 100, "• first", 12, "helv"),
            (72, 140, "• second", 12, "helv"),
            (72, 180, "Trailing paragraph.", 12, "helv"),
        ]
    )
    _fake_layout(
        monkeypatch,
        detections=[
            _det("plain text", "text", 70, 88, 300, 104),
            _det("plain text", "text", 70, 128, 300, 144),
            _det("plain text", "text", 70, 168, 300, 184),
        ],
    )
    assert page.to_markdown(reading_order="layout") == (
        "- first\n- second\n\nTrailing paragraph.\n"
    )


def test_layout_orphan_bullet_glues_to_region_text(monkeypatch):
    page = _page([(72, 100, "•", 12, "helv"), (72, 115, "the item text", 12, "helv")])
    _fake_layout(
        monkeypatch, detections=[_det("plain text", "text", 70, 105, 300, 120)]
    )
    assert page.to_markdown(reading_order="layout") == "- the item text\n"


# ------------------------------------------------------------------ auto


def _unavailable(monkeypatch):
    calls = []

    def find_layout(page, *, options=None, _runtime=None):
        calls.append(options)
        raise pdfspine.PdfUnsupportedError("no onnx runtime")

    monkeypatch.setattr(_onnx, "find_layout", find_layout)
    return calls


def test_auto_falls_back_to_engine(monkeypatch):
    page = _page(_two_column_items())
    engine = page.to_markdown(reading_order="engine")
    calls = _unavailable(monkeypatch)
    assert page.to_markdown() == engine
    assert page.to_markdown(reading_order="auto") == engine
    assert len(calls) == 2


def test_auto_uses_layout_when_available(monkeypatch):
    _fake_layout(monkeypatch)
    assert f"\n# {_TITLE}\n" in _page(_layout_items()).to_markdown()


def test_document_auto_probes_layout_once(monkeypatch, tmp_path):
    stream = make_pdf([{"items": _two_column_items()} for _ in range(3)])
    doc = pdfspine.open(stream=stream, filetype="pdf")
    engine = doc.to_markdown(reading_order="engine")
    calls = _unavailable(monkeypatch)
    assert doc.to_markdown() == engine
    assert len(calls) == 1
    out = tmp_path / "doc.md"
    doc.save_markdown(out, reading_order="auto")
    assert out.read_text(encoding="utf-8") == engine
    assert len(calls) == 2


def test_document_explicit_layout_does_not_fall_back(monkeypatch):
    stream = make_pdf([{"items": _two_column_items()} for _ in range(2)])
    doc = pdfspine.open(stream=stream, filetype="pdf")
    _unavailable(monkeypatch)
    with pytest.raises(pdfspine.PdfUnsupportedError):
        doc.to_markdown(reading_order="layout")
