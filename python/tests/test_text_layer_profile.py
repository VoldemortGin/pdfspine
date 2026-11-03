"""TEXT-LAYER-PROFILE-* — ``Page.get_text_layer_profile`` 宽容文本层判定，以及
``/Resources`` 继承自父 ``/Pages`` 的扫描页 ``is_image_only`` 修复。

夹具在测试内现场合成（写法沿用 ``test_pixmap.py`` 的单页整图 PDF），确定性、
无外部文件：4 页混合 PDF——第 1、2 页数字文本页；第 3 页整页位图 + ``re W n``
裁剪路径 + 一行页码；第 4 页整页位图且叶子页无 ``/Resources``（继承自父节点）。
"""

from __future__ import annotations

import zlib

import pytest

import pdfspine


def _build_pdf(objects: list[tuple[int, bytes]], root: int) -> bytes:
    out = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    offsets: dict[int, int] = {}
    max_num = 0
    for num, body in objects:
        offsets[num] = len(out)
        out += f"{num} 0 obj\n".encode() + body + b"\nendobj\n"
        max_num = max(max_num, num)
    size = max_num + 1
    startxref = len(out)
    out += b"xref\n" + f"0 {size}\n".encode() + b"0000000000 65535 f \n"
    for num in range(1, size):
        if num in offsets:
            out += f"{offsets[num]:010} 00000 n \n".encode()
        else:
            out += b"0000000000 65535 f \n"
    out += b"trailer\n" + f"<< /Size {size} /Root {root} 0 R >>\n".encode()
    out += b"startxref\n" + f"{startxref}\n".encode() + b"%%EOF\n"
    return bytes(out)


def _stream(content: str) -> bytes:
    data = content.encode()
    return f"<< /Length {len(data)} >>\nstream\n".encode() + data + b"\nendstream"


def _image_obj(w: int, h: int) -> bytes:
    samples = bytes(((x * 17) & 0xFF) for _ in range(h) for x in range(w * 3))
    img = zlib.compress(samples)
    return (
        b"<< /Type /XObject /Subtype /Image "
        + f"/Width {w} /Height {h} ".encode()
        + b"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode "
        + f"/Length {len(img)} ".encode()
        + b">>\nstream\n"
        + img
        + b"\nendstream"
    )


_FULL_IMAGE = "q 200 0 0 200 0 0 cm /Im0 Do Q"
_TEXT = (
    "BT /F1 10 Tf 20 170 Td (Quarterly report: revenue grew steadily) Tj "
    "0 -14 Td (across all regions during the fiscal year.) Tj ET"
)


def mixed_pdf() -> bytes:
    """4 页混合 PDF（数字 / 数字 / 扫描 + 裁剪 + 页码 / 扫描 + 继承资源）。"""
    font = b"/Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >>"
    text_res = b"/Resources << " + font + b" >>"
    scan_res = b"/Resources << /XObject << /Im0 20 0 R >> " + font + b" >>"
    page = b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] "
    return _build_pdf(
        [
            (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
            # 根 /Pages 节点携带 /Resources，供第 4 页（叶子无 /Resources）继承。
            (
                2,
                b"<< /Type /Pages /Kids [3 0 R 4 0 R 5 0 R 6 0 R] /Count 4 "
                b"/Resources << /XObject << /Im0 20 0 R >> >> >>",
            ),
            (3, page + text_res + b" /Contents 10 0 R >>"),
            (4, page + text_res + b" /Contents 11 0 R >>"),
            (5, page + scan_res + b" /Contents 12 0 R >>"),
            (6, page + b"/Contents 13 0 R >>"),
            (10, _stream(_TEXT)),
            (11, _stream(_TEXT.replace("Quarterly", "Annual"))),
            (
                12,
                _stream(
                    "q 0 0 200 200 re W n "
                    + _FULL_IMAGE
                    + " Q BT /F1 8 Tf 95 8 Td (- 3 -) Tj ET"
                ),
            ),
            (13, _stream(_FULL_IMAGE)),
            (20, _image_obj(8, 6)),
        ],
        root=1,
    )


def scan_with_text_pdf(text_ops: str) -> bytes:
    """单页整页位图 + 给定文本算子（如水印 / 隐形 Tr3 OCR 文本层）。"""
    return _build_pdf(
        [
            (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
            (2, b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>"),
            (
                3,
                b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] "
                b"/Resources << /XObject << /Im0 20 0 R >> /Font << /F1 << "
                b"/Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> "
                b"/Contents 10 0 R >>",
            ),
            (10, _stream(_FULL_IMAGE + " " + text_ops)),
            (20, _image_obj(8, 6)),
        ],
        root=1,
    )


@pytest.fixture(scope="module")
def doc():
    return pdfspine.open(stream=mixed_pdf())


@pytest.mark.parametrize("index", [0, 1])
def test_text_layer_profile_digital_pages(doc, index):
    profile = doc[index].get_text_layer_profile()
    assert profile["kind"] == "text"
    assert profile["needs_ocr"] is False
    assert profile["text_chars"] >= pdfspine.document.TEXT_LAYER_MIN_CHARS
    assert profile["image_coverage"] == 0.0


def test_text_layer_profile_scan_with_clip_and_page_number(doc):
    page = doc[2]
    # 严格白名单语义不变：裁剪路径与页码文字让它不是"纯图像页"。
    assert page.is_image_only is False
    profile = page.get_text_layer_profile()
    assert profile["kind"] in {"scan", "mixed"}
    assert profile["needs_ocr"] is True
    assert 0 < profile["text_chars"] < pdfspine.document.TEXT_LAYER_MIN_CHARS
    assert profile["image_coverage"] == pytest.approx(1.0)


def test_inherited_resources_scan_is_image_only(doc):
    page = doc[3]
    assert page.is_image_only is True
    profile = page.get_text_layer_profile()
    assert profile["kind"] == "scan"
    assert profile["needs_ocr"] is True
    assert profile["image_coverage"] == pytest.approx(1.0)


def test_text_layer_profile_blank_page():
    blank = pdfspine.open()
    blank.new_page()
    profile = blank[0].get_text_layer_profile()
    assert profile == {
        "text_chars": 0,
        "image_coverage": 0.0,
        "drawing_count": 0,
        "garbled_ratio": 0.0,
        "kind": "blank",
        "needs_ocr": False,
    }


def test_text_layer_profile_scan_with_watermark_is_mixed():
    # 20..99 个字符（水印 / 页眉）压在整页位图上：文本层不足以代表正文。
    page = pdfspine.open(
        stream=scan_with_text_pdf(
            "BT /F1 8 Tf 10 190 Td (CONFIDENTIAL DRAFT - internal use only) Tj ET"
        )
    )[0]
    profile = page.get_text_layer_profile()
    assert profile["kind"] == "mixed"
    assert profile["needs_ocr"] is True


def test_text_layer_profile_invisible_ocr_layer_is_text():
    # OCR 版 PDF：整页位图 + 大量隐形（Tr 3）文本，文本层可用，无需再 OCR。
    lines = " ".join(
        f"0 -10 Td (Line {i}: the quick brown fox jumps over the lazy dog.) Tj"
        for i in range(6)
    )
    page = pdfspine.open(
        stream=scan_with_text_pdf(f"BT 3 Tr /F1 8 Tf 10 190 Td {lines} ET")
    )[0]
    profile = page.get_text_layer_profile()
    assert profile["text_chars"] >= pdfspine.document.MIXED_MAX_CHARS
    assert profile["image_coverage"] == pytest.approx(1.0)
    assert profile["kind"] == "text"
    assert profile["needs_ocr"] is False


def _vector_only_pdf(n_rects: int) -> bytes:
    content = " ".join(
        f"{(i % 10) * 10} {(i // 10) * 10} 5 5 re f" for i in range(n_rects)
    )
    return _build_pdf(
        [
            (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
            (2, b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>"),
            (
                3,
                b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] "
                b"/Resources << >> /Contents 10 0 R >>",
            ),
            (10, _stream(content)),
        ],
        root=1,
    )


def test_text_layer_profile_outlined_text_is_vector():
    # 文字已转曲线：无文本、无图像，仅大量小矩形路径 -> "vector"，需要 OCR。
    profile = pdfspine.open(stream=_vector_only_pdf(60))[0].get_text_layer_profile()
    assert profile["text_chars"] == 0
    assert profile["image_coverage"] == 0.0
    assert profile["drawing_count"] >= pdfspine.document.VECTOR_TEXT_MIN_DRAWINGS
    assert profile["kind"] == "vector"
    assert profile["needs_ocr"] is True


def test_text_layer_profile_few_paths_is_blank():
    # 少量装饰线 / 表格框达不到阈值，仍为 "blank"。
    profile = pdfspine.open(stream=_vector_only_pdf(5))[0].get_text_layer_profile()
    assert profile["kind"] == "blank"
    assert profile["needs_ocr"] is False


def _garbled_pdf() -> bytes:
    """单页：Helvetica 的 /Differences 把 A..Z 映射到无 Unicode 含义的 /g1../g26
    字形名（无 ToUnicode），引擎只能解出 U+FFFD——即 CID 字体缺 ToUnicode 的乱码页。"""
    names = " ".join(f"/g{i}" for i in range(1, 27))
    font = (
        "/Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
        f"/Encoding << /Differences [65 {names}] >> >> >>"
    ).encode()
    return _build_pdf(
        [
            (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
            (2, b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>"),
            (
                3,
                b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] "
                b"/Resources << " + font + b" >> /Contents 10 0 R >>",
            ),
            (
                10,
                _stream(
                    "BT /F1 10 Tf 20 170 Td (ABCDEFGHIJKLMNOPQRSTUVWXYZ ABCDEFG) Tj ET"
                ),
            ),
        ],
        root=1,
    )


def test_text_layer_profile_undecodable_text_is_garbled():
    profile = pdfspine.open(stream=_garbled_pdf())[0].get_text_layer_profile()
    assert profile["text_chars"] >= pdfspine.document.TEXT_LAYER_MIN_CHARS
    assert profile["garbled_ratio"] == pytest.approx(1.0)
    assert profile["kind"] == "garbled"
    assert profile["needs_ocr"] is True


def test_text_layer_profile_digital_page_has_no_garbled_chars(doc):
    assert doc[0].get_text_layer_profile()["garbled_ratio"] == 0.0


@pytest.mark.parametrize(
    ("text", "ratio"),
    [
        ("", 0.0),
        ("  \n\t ", 0.0),
        ("abcd", 0.0),
        ("ab\ufffd\ufffd", 0.5),
        ("a\ue000\uf8ff\U000f0000", 0.75),  # BMP 私用区 + 补充私用区
        ("a\x01\x9f b", 0.5),  # C0 / C1 控制字符；空白不计
        ("\ud800ab", 1 / 3),  # 孤立代理项
    ],
)
def test_garbled_ratio_definition(text, ratio):
    assert pdfspine.document._garbled_ratio(text) == pytest.approx(ratio)


def test_text_layer_report_summarises_pages(doc):
    report = doc.get_text_layer_report()
    assert report == {
        "pages_total": 4,
        "kinds": {"text": 2, "scan": 2},
        "needs_ocr": [2, 3],
        "garbled": [],
        "blank": [],
    }


def test_text_layer_report_lists_garbled_and_blank_pages():
    doc = pdfspine.open(stream=_garbled_pdf())
    doc.new_page()
    report = doc.get_text_layer_report()
    assert report["kinds"] == {"garbled": 1, "blank": 1}
    assert report["needs_ocr"] == [0]
    assert report["garbled"] == [0]
    assert report["blank"] == [1]
