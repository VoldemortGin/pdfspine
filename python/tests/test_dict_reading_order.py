"""Block-level reading order: ``get_text("dict" / "rawdict" / "blocks",
reading_order=...)`` and ``content_blocks(reading_order=...)``
(pdfspine-original extension).

The ONNX layout model is never loaded: ``layout`` cases reuse the fake
runtime of ``test_markdown_layout.py``.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

import pdfspine


def _layout_fixture_module():
    path = Path(__file__).with_name("test_markdown_layout.py")
    spec = importlib.util.spec_from_file_location("_pdfspine_dict_order_fixture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_fx = _layout_fixture_module()
_COLUMNS = _fx._COLUMNS
_FOOTER = _fx._FOOTER


def _three_column_page():
    return _fx._page([*_fx._three_column_items(), (72, 760, _FOOTER, 10, "helv")])


def _three_column_detections():
    detections = []
    for x in _COLUMNS:
        detections += [
            _fx._det("title", "paragraph_title", x - 2, 88, x + 80, 106),
            _fx._det("plain text", "text", x - 2, 128, x + 175, 208),
        ]
    detections.append(_fx._det("abandon", "footer", 70, 748, 300, 766))
    return detections


def _text_blocks(data):
    return [block for block in data["blocks"] if block["type"] == 0]


def _block_text(block):
    return "\n".join(
        "".join(span["text"] for span in line["spans"]) for line in block["lines"]
    )


def _three_column_order():
    expected = []
    for c in range(3):
        tail = f"wrapping onto a second line {c}."
        expected += [
            f"Topic {c} heading",
            f"C{c} first paragraph words here\n{tail}",
            f"D{c} second paragraph words here\n{tail}",
        ]
    return expected


# ------------------------------------------------------------- layout dict


def test_dict_layout_reads_columns_and_publishes_region_keys(monkeypatch):
    page = _three_column_page()
    _fx._fake_layout(monkeypatch, detections=_three_column_detections())
    data = page.get_text("dict", reading_order="layout")
    blocks = _text_blocks(data)
    texts = [_block_text(block) for block in blocks]
    assert texts == _three_column_order()
    assert _FOOTER in page.get_text("text")
    for block, text in zip(blocks, texts):
        assert isinstance(block["layout_region"], int)
        assert not any(key.startswith("_") for key in block)
        if "heading" in text:
            assert block["layout_label"] == "title"
            assert block["layout_title"] == "paragraph_title"
        else:
            assert block["layout_label"] == "plain text"
            assert "layout_title" not in block
    assert len({b["layout_region"] for b in blocks}) == 6


def test_dict_layout_orphan_lines_are_labelled_orphan(monkeypatch):
    page = _fx._page(_fx._two_column_items())
    _fx._fake_layout(
        monkeypatch,
        detections=[
            _fx._det("plain text", "text", 318, 88, 560, 238),
            _fx._det("plain text", "text", 70, 208, 300, 238),
            _fx._det("plain text", "text", 70, 88, 300, 118),
        ],
    )
    blocks = _text_blocks(page.get_text("dict", reading_order="layout"))
    labels = {_block_text(b)[:2]: b["layout_label"] for b in blocks}
    assert labels["L1"] == "orphan"
    assert labels["L0"] == "plain text"
    assert blocks[0]["layout_region"] != blocks[1]["layout_region"]


def test_rawdict_layout_matches_dict_order(monkeypatch):
    page = _three_column_page()
    _fx._fake_layout(monkeypatch, detections=_three_column_detections())
    data = page.get_text("dict", reading_order="layout")
    raw = page.get_text("rawdict", reading_order="layout")
    raw_blocks = _text_blocks(raw)
    raw_texts = [
        "\n".join(
            "".join(c["c"] for span in line["spans"] for c in span["chars"])
            for line in block["lines"]
        )
        for block in raw_blocks
    ]
    assert raw_texts == [_block_text(b) for b in _text_blocks(data)]
    assert all(
        "text" not in span
        for b in raw_blocks
        for line in b["lines"]
        for span in line["spans"]
    )
    assert [b["layout_label"] for b in raw_blocks] == [
        b["layout_label"] for b in _text_blocks(data)
    ]


def test_blocks_layout_keeps_tuple_shape_in_layout_order(monkeypatch):
    page = _three_column_page()
    _fx._fake_layout(monkeypatch, detections=_three_column_detections())
    data = page.get_text("dict", reading_order="layout")
    tuples = page.get_text("blocks", reading_order="layout")
    native = page.get_text("blocks")
    assert {len(t) for t in tuples} == {len(native[0])} == {7}
    assert [t[4] for t in tuples] == [_block_text(b) + "\n" for b in _text_blocks(data)]
    assert all(t[6] == 0 for t in tuples)


# ----------------------------------------------------------- coords / engine


@pytest.mark.parametrize("option", ["dict", "rawdict", "blocks"])
def test_coords_and_engine_alias_sort(option):
    page = _fx._page(_fx._two_column_items())
    assert page.get_text(option, reading_order="coords") == page.get_text(
        option, sort=True
    )
    assert page.get_text(option, reading_order="engine") == page.get_text(
        option, sort=False
    )
    assert page.get_text(option, reading_order="engine", sort=True) == page.get_text(
        option, sort=False
    )


def test_reading_order_rejected_for_other_options():
    page = _fx._page(_fx._two_column_items())
    with pytest.raises(ValueError, match="reading_order"):
        page.get_text("text", reading_order="layout")
    with pytest.raises(ValueError, match="reading_order"):
        page.get_text("dict", reading_order="bogus")


# -------------------------------------------------------------------- auto


def test_auto_falls_back_and_remembers_per_document(monkeypatch):
    stream = _fx.make_pdf([{"items": _fx._two_column_items()} for _ in range(2)])
    doc = pdfspine.open(stream=stream, filetype="pdf")
    engine = [doc[i].get_text("dict", sort=False) for i in range(2)]
    calls = _fx._unavailable(monkeypatch)
    assert doc[0].get_text("dict", reading_order="auto") == engine[0]
    assert doc[1].get_text("dict", reading_order="auto") == engine[1]
    assert len(calls) == 1
    with pytest.raises(pdfspine.PdfUnsupportedError):
        doc[1].get_text("dict", reading_order="layout")
    other = pdfspine.open(stream=stream, filetype="pdf")
    other[0].get_text("blocks", reading_order="auto")
    assert len(calls) == 3


def test_auto_reuses_markdown_fallback(monkeypatch):
    stream = _fx.make_pdf([{"items": _fx._two_column_items()} for _ in range(2)])
    doc = pdfspine.open(stream=stream, filetype="pdf")
    calls = _fx._unavailable(monkeypatch)
    doc.to_markdown()
    assert len(calls) == 1
    doc[1].get_text("dict", reading_order="auto")
    assert len(calls) == 1


def test_auto_uses_layout_when_available(monkeypatch):
    page = _three_column_page()
    _fx._fake_layout(monkeypatch, detections=_three_column_detections())
    assert page.get_text("dict", reading_order="auto") == page.get_text(
        "dict", reading_order="layout"
    )


def test_layout_options_are_forwarded(monkeypatch):
    configs = []
    _fx._fake_layout(monkeypatch, configs)
    _fx._page(_fx._layout_items()).get_text(
        "dict", reading_order="layout", layout_options={"dpi": 96}
    )
    assert configs[0].dpi == 96
    assert configs[0].ocr_if_no_text is False


# ---------------------------------------------------------- content_blocks


def test_content_blocks_layout_follows_dict(monkeypatch):
    page = _three_column_page()
    _fx._fake_layout(monkeypatch, detections=_three_column_detections())
    data = page.get_text("dict", reading_order="layout")
    blocks = page.content_blocks(reading_order="layout")
    assert [b.text for b in blocks] == [_block_text(b) for b in _text_blocks(data)]
    assert [(b.layout_region, b.layout_label, b.layout_title) for b in blocks] == [
        (b["layout_region"], b["layout_label"], b.get("layout_title"))
        for b in _text_blocks(data)
    ]
    assert all(b.layout_label is None for b in page.content_blocks())


def test_content_blocks_layout_keeps_table_text(monkeypatch):
    page = _fx._fixture._table_page()
    _fx._fake_layout(
        monkeypatch,
        detections=[
            _fx._det("plain text", "text", 70, 136, 300, 154),
            _fx._det("table", "table", 70, 198, 274, 292),
            _fx._det("plain text", "text", 70, 326, 300, 344),
        ],
    )
    blocks = page.content_blocks(reading_order="layout")
    text = "\n".join(b.text for b in blocks)
    for word in ("Name", "Qty", "Apple", "Pear", "5"):
        assert word in text
    assert blocks[0].text == "Before the table."
    assert blocks[-1].text == "After the table."
    assert {b.layout_label for b in blocks[1:-1]} == {"table"}
