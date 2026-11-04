"""Idiomatic-Python ``Document`` / ``Page`` wrappers over the Rust ``_core``
handles (PRD §9.2 / §9.4 / §9.5).

These thin wrappers add PyMuPDF-compatible names and return geometry value types
(:class:`~pdfspine.geometry.Rect`) instead of raw tuples. Known-but-unimplemented
PyMuPDF methods raise :class:`~pdfspine._core.PdfUnsupportedError` (never
``AttributeError``), per PRD §9.5.
"""

from __future__ import annotations

import builtins
import html
import math
import os
import unicodedata
from typing import Iterator, Literal, Mapping, Sequence

from . import _core
from ._compat_deferred import DEFERRED as _DEFERRED_SYMBOLS
from ._core import PdfError, PdfUnsupportedError
from ._layout import layout_text as _layout_text
from ._markdown_layout import DEFAULT_STRATEGY as _LAYOUT_STRATEGY
from ._markdown_layout import apply_layout as _apply_layout
from ._table_slots import TableSnapshot as _TableSnapshot
from ._table_slots import table_snapshot as _table_snapshot
from ._markdown import (
    MarkdownOptions,
    TableRegion,
    compute_heading_scale,
    render_page,
    table_is_plausible,
)
from .constants import (
    CS_CMYK,
    CS_GRAY,
    CS_RGB,
    PDF_ANNOT_LINK,
    TEXT_DEHYPHENATE,
    TEXT_PRESERVE_IMAGES,
    TEXTFLAGS_BLOCKS,
    TEXTFLAGS_DICT,
)

# Back-compat re-exports: these constants historically lived in this module; keep
# them importable as ``pdfspine.document.PDF_ENCRYPT_*`` (canonical home is now
# pdfspine.constants).
from .constants import PDF_ENCRYPT_AES_128 as PDF_ENCRYPT_AES_128  # noqa: F401,PLC0414
from .constants import PDF_ENCRYPT_AES_256 as PDF_ENCRYPT_AES_256  # noqa: F401,PLC0414
from .constants import PDF_ENCRYPT_KEEP as PDF_ENCRYPT_KEEP  # noqa: F401,PLC0414
from .constants import PDF_ENCRYPT_NONE as PDF_ENCRYPT_NONE  # noqa: F401,PLC0414
from .constants import PDF_ENCRYPT_RC4_40 as PDF_ENCRYPT_RC4_40  # noqa: F401,PLC0414
from .constants import PDF_ENCRYPT_RC4_128 as PDF_ENCRYPT_RC4_128  # noqa: F401,PLC0414
from .constants import PDF_ENCRYPT_UNKNOWN as PDF_ENCRYPT_UNKNOWN  # noqa: F401,PLC0414
from .constants import PDF_PERM_ACCESSIBILITY as PDF_PERM_ACCESSIBILITY  # noqa: F401,PLC0414
from .geometry import FZ_MAX_INF_RECT, FZ_MIN_INF_RECT, Matrix, Point, Quad, Rect
from .models import (
    FilledRectangle,
    ImageBlock,
    LinkAnnotation,
    TableCell,
    TableSlot,
    TextBlock,
)

# Deferred baseline symbols carry richer, human-facing hints where we have one;
# the authoritative deferred set itself is the generated ``_compat_deferred``
# module (derived from COMPAT.toml). Accessing any deferred symbol raises a
# typed, catchable PdfUnsupportedError — never AttributeError (PRD §7 / §9.5).
_DEFERRED_HINTS: dict[str, str] = {}


def _deferred_members(group: str) -> frozenset[str]:
    """The deferred baseline members owned by ``group`` (e.g. ``"Page"``)."""
    prefix = f"{group}."
    return frozenset(
        sym[len(prefix) :] for sym in _DEFERRED_SYMBOLS if sym.startswith(prefix)
    )


def _raise_deferred(group: str, name: str) -> None:
    """Raise ``PdfUnsupportedError`` for a deferred ``group.name`` symbol."""
    hint = _DEFERRED_HINTS.get(f"{group}.{name}")
    detail = f": {hint}" if hint else ""
    raise PdfUnsupportedError(
        f"{group}.{name} is deferred / not yet implemented{detail}. "
        "See the pdfspine parity matrix (COMPAT.toml)."
    )


# ``Page.get_text_layer_profile`` 的分类阈值（确定性启发式，零模型、零网络）。
# 少于 20 个可见字符的文本层连一句话都不够，典型是扫描页上的页码 / 页眉 / 水印，
# 不能当作可用正文。
TEXT_LAYER_MIN_CHARS = 20
# 图像并集覆盖页面一半以上即视为"以位图为主体"的页面；整页扫描通常 ≈1.0，
# 正文里的插图 / 图表很少超过一半。
SCAN_IMAGE_COVERAGE = 0.5
# 位图为主体、文本又不足 100 字符时判 "mixed"：扫描图 + 页码 / 水印 / 少量批注，
# 文本层远不足以代表正文，仍需 OCR。带隐形 Tr3 OCR 文本层的 PDF 通常每页数百
# 字符以上，会落到 "text"。
MIXED_MAX_CHARS = 100
# 文字已转曲线的纯矢量页：文本层不足而路径数 >= 50 判 "vector"。一行文字转曲后
# 通常是几十个路径，而少量装饰线 / 表格框达不到这个量级，不会被误判。
VECTOR_TEXT_MIN_DRAWINGS = 50
# 不可解码字符（定义见 ``_garbled_ratio``）占可见字符 >= 30% 判 "garbled"：典型是
# CID 字体缺 /ToUnicode，取出的字符大半是 U+FFFD / 私用区码位，文本层不可引用，
# 需 OCR。0.3 与 rag-platform ``pdfspine_parser.GARBLED_PAGE_THRESHOLD`` 现用值一致；
# 零星的私用区图标 / 项目符号远达不到这个比例。
GARBLED_RATIO_THRESHOLD = 0.3

# 私用区（Co，含补充私用区）、孤立代理项（Cs）。不把未分配（Cn）计为乱码：unicodedata 的判断
# 随 Python 版本变化，会破坏确定性。
_UNDECODABLE_CATEGORIES = frozenset({"Co", "Cs"})


def _garbled_ratio(text: str) -> float:
    """非空白字符中不可解码字符的占比，空文本为 0.0。

    不可解码 = U+FFFD（引擎对 ``.notdef`` / 无 Unicode 映射字形的输出）、
    私用区 U+E000–F8FF 与补充私用区、孤立代理项、以及非空白的
    C0 / C1 控制字符——rag-platform ``garbled_ratio`` 与 ragspine
    ``is_garbled_text`` 两处判定的并集，但不含 ragspine 计入的未分配码位（Cn）——``unicodedata`` 对 Cn 的判断随 Python 版本变化，会破坏确定性（Unicode 类别取自 ``unicodedata``）。
    """
    total = garbled = 0
    for ch in text:
        if ch.isspace():
            continue
        total += 1
        category = unicodedata.category(ch)
        if ch == "\ufffd" or category in _UNDECODABLE_CATEGORIES or category == "Cc":
            garbled += 1
    return garbled / total if total else 0.0


def _union_area(rects: list[tuple[float, float, float, float]]) -> float:
    """轴对齐矩形并集面积（坐标压缩，精确且确定）。"""
    rects = [r for r in rects if r[2] > r[0] and r[3] > r[1]]
    if not rects:
        return 0.0
    xs = sorted({x for r in rects for x in (r[0], r[2])})
    area = 0.0
    for xa, xb in zip(xs, xs[1:]):
        spans = sorted((r[1], r[3]) for r in rects if r[0] <= xa and r[2] >= xb)
        covered, end = 0.0, -math.inf
        for y0, y1 in spans:
            if y1 > end:
                covered += y1 - max(y0, end)
                end = y1
        area += covered * (xb - xa)
    return area


_OCR_MODELS_ENV = "PDFSPINE_OCR_MODELS"
# The OCR inference lives in the sibling ``ocrspine`` crate, whose ``models_dir()``
# reads ``OCRSPINE_MODELS``. We mirror the resolved pdfspine model directory into
# it so the weights are found with no extra setup.
_OCRSPINE_MODELS_ENV = "OCRSPINE_MODELS"


def _ensure_ocr_models_env() -> None:
    """Point the Rust PaddleOCR engine at the model weights.

    The published ``pdfspine`` wheel has the OCR *code* compiled in but ships no
    models; the ~28 MB PP-OCRv5 ONNX weights come from the shared
    ``ocrspine-models`` data package (a hard dependency, so a plain
    ``pip install pdfspine`` is full-OCR-capable offline). The OCR inference runs
    in the sibling ``ocrspine`` crate, whose ``models_dir()`` reads
    ``OCRSPINE_MODELS``. Before invoking the ``engine="paddle"`` path we resolve a
    model directory and export it as BOTH ``OCRSPINE_MODELS`` (what the engine
    reads) and ``PDFSPINE_OCR_MODELS`` (kept as the documented pdfspine-side
    override), so the weights are found with no network access.

    Resolution order (lazy, cheap, idempotent, cross-platform):

    1. ``PDFSPINE_OCR_MODELS`` already in the environment → mirror it into
       ``OCRSPINE_MODELS`` (explicit user override);
    2. else the installed ``ocrspine_models`` shared data package → set both from
       its ``models_dir()`` (the default for an installed wheel);
    3. else the legacy ``pdfspine_ocr_models`` companion → set both from there
       (kept for back-compat with the old data-package layout);
    4. else do nothing — the engine falls back to the in-crate ``ocrspine/models``
       dev directory (source checkout), or raises a clear ``PdfUnsupportedError``
       pointing at ``pip install pdfspine``.
    """

    def _export(directory: str) -> None:
        os.environ[_OCR_MODELS_ENV] = directory
        os.environ[_OCRSPINE_MODELS_ENV] = directory

    override = os.environ.get(_OCR_MODELS_ENV)
    if override:
        # Honor the documented pdfspine override by mirroring it to the engine var
        # (unconditionally — an explicit override must deterministically drive the
        # engine, overriding any stale ``OCRSPINE_MODELS`` from a prior call).
        os.environ[_OCRSPINE_MODELS_ENV] = override
        return
    try:
        import ocrspine_models
    except ImportError:
        ocrspine_models = None  # type: ignore[assignment]
    if ocrspine_models is not None:
        try:
            _export(os.fspath(ocrspine_models.models_dir()))
            return
        except Exception:
            # A broken/partial data-package install must not mask the engine's own
            # clear error; fall through to the legacy companion / no-op.
            pass
    try:
        import pdfspine_ocr_models
    except ImportError:
        return
    try:
        _export(os.fspath(pdfspine_ocr_models.models_dir()))
    except Exception:
        # A broken/partial companion install must not mask the engine's own clear
        # error; leave the env unset and let the Rust side report.
        pass


def _rect(t: tuple[float, float, float, float]) -> Rect:
    return Rect(*t)


def _as_clip(clip) -> tuple[float, float, float, float] | None:
    """Normalizes a clip argument (``Rect``/sequence/``None``) to a 4-tuple."""
    if clip is None:
        return None
    return (float(clip[0]), float(clip[1]), float(clip[2]), float(clip[3]))


def _pt(p) -> tuple[float, float]:
    """Normalizes a point (``Point``/sequence/2-tuple) to ``(x, y)`` floats."""
    return (float(p[0]), float(p[1]))


def _rt(r) -> tuple[float, float, float, float]:
    """Normalizes a rect (``Rect``/``IRect``/sequence/4-tuple) to a 4-tuple."""
    return (float(r[0]), float(r[1]), float(r[2]), float(r[3]))


def _intersects(
    a: tuple[float, float, float, float], b: tuple[float, float, float, float]
) -> bool:
    """Whether two (un-normalized) rects overlap."""
    ax0, ay0, ax1, ay1 = (
        min(a[0], a[2]),
        min(a[1], a[3]),
        max(a[0], a[2]),
        max(a[1], a[3]),
    )
    bx0, by0, bx1, by1 = (
        min(b[0], b[2]),
        min(b[1], b[3]),
        max(b[0], b[2]),
        max(b[1], b[3]),
    )
    return ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1


def _hor_matrix(c: Point, p: Point) -> Matrix:
    """The matrix mapping ``c`` -> origin and ``p`` onto the +x axis (PyMuPDF
    ``util_hor_matrix``): translate by ``-c`` then rotate by the normalized
    ``p - c`` vector. Used by :meth:`Shape.draw_squiggle` / ``draw_zigzag``."""
    s = (p - c).unit
    m1 = Matrix(1, 0, 0, 1, -c.x, -c.y)
    m2 = Matrix(s.x, -s.y, s.y, s.x, 0, 0)
    return m1 * m2


def _color(c) -> tuple[float, float, float] | None:
    """Normalizes a color to an ``(r, g, b)`` float tuple or ``None``.

    Accepts ``None`` (→ ``None``), a single number (gray → ``(c, c, c)``), or a
    3-sequence (→ ``(r, g, b)``), matching PyMuPDF's color leniency.
    """
    if c is None:
        return None
    if isinstance(c, (int, float)):
        g = float(c)
        return (g, g, g)
    return (float(c[0]), float(c[1]), float(c[2]))


def _quad(q) -> tuple[float, float, float, float, float, float, float, float]:
    """Normalizes one quad to the corner-coord 8-tuple
    ``(ul.x, ul.y, ur.x, ur.y, ll.x, ll.y, lr.x, lr.y)`` the core expects.

    Accepts a :class:`Quad`, a :class:`Rect`/4-sequence (rect → quad corners),
    or an existing 8-sequence.
    """
    if isinstance(q, Quad):
        return (
            q.ul.x,
            q.ul.y,
            q.ur.x,
            q.ur.y,
            q.ll.x,
            q.ll.y,
            q.lr.x,
            q.lr.y,
        )
    seq = tuple(float(v) for v in q)
    if len(seq) == 8:
        return seq  # type: ignore[return-value]
    if len(seq) == 4:
        x0, y0, x1, y1 = seq
        return (x0, y0, x1, y0, x0, y1, x1, y1)
    raise ValueError("a quad must be a Quad, a 4-rect or an 8-tuple")


def _quads(arg) -> list[tuple[float, ...]]:
    """Normalizes a quad argument to a list of corner-coord 8-tuples.

    PyMuPDF's ``add_highlight_annot`` (and kin) accept a single ``Quad``/``Rect``
    *or* a list of them; this wraps a single value in a list, else maps each.
    """
    if isinstance(arg, Quad):
        return [_quad(arg)]
    # A bare Rect or flat 4-/8-sequence of numbers is a single quad.
    if isinstance(arg, Rect):
        return [_quad(arg)]
    seq = list(arg)
    if seq and all(isinstance(v, (int, float)) for v in seq):
        return [_quad(seq)]
    return [_quad(q) for q in seq]


# Subtype string → PyMuPDF annotation-type int (PyMuPDF ``annot.type[0]``).
_ANNOT_TYPE_INT = {
    "Text": 0,
    "Link": 1,
    "FreeText": 2,
    "Line": 3,
    "Square": 4,
    "Circle": 5,
    "Polygon": 6,
    "PolyLine": 7,
    "Highlight": 8,
    "Underline": 9,
    "Squiggly": 10,
    "StrikeOut": 11,
    "Stamp": 13,
    "Caret": 14,
    "Ink": 15,
    "Popup": 16,
    "FileAttachment": 17,
    "Sound": 18,
    "Movie": 19,
    "Widget": 21,
    "Redact": 25,
}


def _quad_from_corners(t: tuple[float, ...]) -> Quad:
    """Builds a :class:`Quad` from the corner-coord 8-tuple
    ``(ul.x, ul.y, ur.x, ur.y, ll.x, ll.y, lr.x, lr.y)`` the core returns."""
    return Quad(
        Point(t[0], t[1]),
        Point(t[2], t[3]),
        Point(t[4], t[5]),
        Point(t[6], t[7]),
    )


def _rect_from_corners(t: tuple[float, ...]) -> Rect:
    """The enclosing :class:`Rect` of the corner-coord 8-tuple."""
    xs = (t[0], t[2], t[4], t[6])
    ys = (t[1], t[3], t[5], t[7])
    return Rect(min(xs), min(ys), max(xs), max(ys))


def _is_content_wrapped(content: bytes) -> bool:
    """Whether a page content stream is already in a balanced graphics state.

    Matches MuPDF's ``pdf_count_q_balance() == (0, 0)`` test used by PyMuPDF's
    ``Page.is_wrapped``: the content is wrapped when it is empty, or when its
    very first operator is ``q``, its very last is ``Q``, and that outermost
    ``q … Q`` scope spans the *whole* stream (the running depth never returns to
    zero before the final ``Q``) with overall-balanced ``q``/``Q`` operators.
    ``q``/``Q`` bytes inside literal strings, hex strings and comments are
    skipped so they aren't mistaken for operators.
    """
    i = 0
    n = len(content)
    depth = 0
    seen_any = False  # any drawing/text content token at all
    first_q = False  # the very first content token was a `q`
    outside = False  # some content token sits outside the outermost q … Q scope
    while i < n:
        ch = content[i : i + 1]
        if ch == b"%":  # comment to end of line
            j = content.find(b"\n", i)
            i = n if j < 0 else j + 1
            continue
        if ch == b"(":  # literal string (balanced parens, backslash escapes)
            seen_any = True
            if depth == 0:
                outside = True
            d = 1
            i += 1
            while i < n and d > 0:
                c = content[i : i + 1]
                if c == b"\\":
                    i += 2
                    continue
                if c == b"(":
                    d += 1
                elif c == b")":
                    d -= 1
                i += 1
            continue
        if ch == b"<":  # hex string / dict — skip to its '>'
            seen_any = True
            if depth == 0:
                outside = True
            j = content.find(b">", i)
            i = n if j < 0 else j + 1
            continue
        if ch in b" \t\r\n":
            i += 1
            continue
        j = i
        while j < n and content[j : j + 1] not in b" \t\r\n()<>[]{}/%":
            j += 1
        if j == i:  # a delimiter byte ([]{}/) etc.) — operand, not an operator
            i += 1
            continue
        tok = content[i:j]
        i = j
        if not seen_any:
            first_q = tok == b"q"
        seen_any = True
        if tok == b"q":
            depth += 1
            continue
        if tok == b"Q":
            depth -= 1
            continue
        # any other operator / number / name operand
        if depth == 0:
            outside = True
    if not seen_any:  # genuinely empty content -> trivially balanced
        return True
    # Wrapped iff every content token lives inside a single, balanced q … Q whose
    # `q` is the first token and which never re-opens at depth 0.
    return first_q and depth == 0 and not outside


class Annot:
    """A page annotation (PyMuPDF ``fitz.Annot``).

    Wraps a Rust ``_core.Annot``, exposing PyMuPDF's annotation surface and
    returning geometry value types (:class:`Rect`/:class:`Point`).
    """

    __slots__ = ("_annot", "_parent", "_siblings", "_index")

    def __init__(
        self, core_annot: "_core.Annot", parent=None, siblings=None, index=0
    ) -> None:
        self._annot = core_annot
        self._parent = parent
        self._siblings = siblings
        self._index = index

    @property
    def rect(self) -> Rect:
        """The annotation rectangle (PyMuPDF ``annot.rect``)."""
        return _rect(self._annot.rect)

    @property
    def type(self) -> tuple[int, str]:
        """``(type_int, type_string)`` (PyMuPDF ``annot.type``)."""
        s = self._annot.type_string
        return (_ANNOT_TYPE_INT.get(s, -1), s)

    @property
    def xref(self) -> int:
        """The annotation object's ``xref`` (PyMuPDF ``annot.xref``)."""
        return self._annot.xref

    @property
    def info(self) -> dict:
        """The annotation info dict (PyMuPDF ``annot.info``).

        Always carries PyMuPDF's keys; ones the core doesn't track are ``""``.
        """
        core = self._annot.info()
        return {
            "content": core.get("content", ""),
            "name": core.get("icon_name", ""),
            "title": core.get("title", ""),
            "creationDate": "",
            "modDate": "",
            "subject": "",
            "id": core.get("id", ""),
        }

    @property
    def colors(self) -> dict:
        """``{"stroke": (r,g,b)|None, "fill": (r,g,b)|None}`` (PyMuPDF ``annot.colors``)."""
        return self._annot.colors()

    @property
    def opacity(self) -> float:
        """The annotation opacity ∈ [0, 1] (PyMuPDF ``annot.opacity``)."""
        return self._annot.opacity

    @property
    def flags(self) -> int:
        """The annotation flags bitfield (PyMuPDF ``annot.flags``)."""
        return self._annot.flags

    @property
    def border(self) -> dict:
        """``{"width": w, "style": s, "dashes": [...]}`` (PyMuPDF ``annot.border``)."""
        width, style, dashes = self._annot.border_tuple()
        return {"width": width, "style": style, "dashes": list(dashes)}

    @property
    def line_ends(self) -> tuple[int, int]:
        """The ``(start, end)`` line-ending style codes (PyMuPDF ``annot.line_ends``)."""
        return self._annot.line_ends()

    @property
    def blendmode(self) -> str | None:
        """The blend mode ``/BM``, or ``None`` (PyMuPDF ``annot.blendmode``)."""
        return self._annot.blendmode

    @property
    def is_open(self) -> bool:
        """Whether the annotation is open (PyMuPDF ``annot.is_open``)."""
        return self._annot.is_open

    @property
    def vertices(self) -> list:
        """The annotation vertices as :class:`Point` list (PyMuPDF ``annot.vertices``)."""
        return [Point(*v) for v in self._annot.vertices()]

    @property
    def has_appearance(self) -> bool:
        """Whether the annotation carries an ``/AP`` appearance stream."""
        return self._annot.has_appearance

    def has_ap(self) -> bool:
        """Whether the annotation carries an ``/AP`` appearance (PyMuPDF ``annot.has_ap``)."""
        return self._annot.has_appearance

    # --- setters ---
    def set_rect(self, rect) -> None:
        """Sets the annotation rectangle (PyMuPDF ``annot.set_rect``)."""
        self._annot.set_rect(_rt(rect))

    def set_colors(self, colors=None, *, stroke=None, fill=None, **_ignored) -> None:
        """Sets the stroke/fill colors (PyMuPDF ``annot.set_colors``).

        Accepts a ``colors=`` dict (``{"stroke": ..., "fill": ...}``) or the
        ``stroke=``/``fill=`` keywords.
        """
        if colors is not None:
            stroke = colors.get("stroke", stroke)
            fill = colors.get("fill", fill)
        self._annot.set_colors(stroke=_color(stroke), fill=_color(fill))

    def set_opacity(self, opacity: float) -> None:
        """Sets the annotation opacity (PyMuPDF ``annot.set_opacity``)."""
        self._annot.set_opacity(float(opacity))

    def set_border(self, border=None, *, width=None, **_ignored) -> None:
        """Sets the border width (PyMuPDF ``annot.set_border``)."""
        if border is not None and isinstance(border, dict):
            width = border.get("width", width)
        self._annot.set_border(width=1.0 if width is None else float(width))

    def set_line_ends(self, start: int, end: int) -> None:
        """Sets the ``(start, end)`` line-ending styles (PyMuPDF ``annot.set_line_ends``)."""
        self._annot.set_line_ends(int(start), int(end))

    def set_blendmode(self, blend_mode: str) -> None:
        """Sets the blend mode ``/BM`` (PyMuPDF ``annot.set_blendmode``)."""
        self._annot.set_blendmode(str(blend_mode))

    def set_name(self, name: str) -> None:
        """Sets the icon/appearance ``/Name`` (PyMuPDF ``annot.set_name``)."""
        self._annot.set_name(str(name))

    def set_open(self, is_open: bool) -> None:
        """Sets the ``/Open`` flag (PyMuPDF ``annot.set_open``)."""
        self._annot.set_open(bool(is_open))

    def set_flags(self, flags: int) -> None:
        """Sets the annotation flags (PyMuPDF ``annot.set_flags``)."""
        self._annot.set_flags(int(flags))

    def set_info(self, info=None, *, content=None, title=None, name=None) -> None:
        """Sets the annotation info (PyMuPDF ``annot.set_info``).

        Accepts an ``info=`` dict or ``content=``/``title=`` keywords. The legacy
        pdfspine-only ``name=`` extension writes the `/NM` ID, returned as
        ``info["id"]``; use ``set_name`` to change the appearance/icon name.
        """
        if info is not None:
            content = info.get("content", content)
            title = info.get("title", title)
            name = info.get("name", name)
        self._annot.set_info(content=content, title=title, name=name)

    def update(self, **_ignored) -> bool:
        """Regenerates the appearance stream (PyMuPDF ``annot.update``).

        Extra PyMuPDF kwargs (``opacity``/``blend_mode``/…) are accepted and
        ignored.
        """
        self._annot.update()
        return True

    @property
    def rect_delta(self):
        """The ``(left, top, right, bottom)`` ``/RD`` rect deltas, or ``None``
        (PyMuPDF ``annot.rect_delta``)."""
        return self._annot.rect_delta()

    @property
    def has_popup(self) -> bool:
        """Whether the annotation has a ``/Popup`` (PyMuPDF ``annot.has_popup``)."""
        return self._annot.has_popup

    @property
    def popup_xref(self) -> int:
        """The ``/Popup`` object ``xref``, or ``0`` (PyMuPDF ``annot.popup_xref``)."""
        return self._annot.popup_xref

    @property
    def popup_rect(self) -> Rect:
        """The ``/Popup`` rectangle (PyMuPDF ``annot.popup_rect``).

        Returns the infinite rect when no popup is present, matching PyMuPDF.
        """
        r = self._annot.popup_rect
        if r is None:
            return Rect(
                FZ_MIN_INF_RECT, FZ_MIN_INF_RECT, FZ_MAX_INF_RECT, FZ_MAX_INF_RECT
            )
        return _rect(r)

    @property
    def language(self) -> str:
        """The ``/Lang`` language identifier (PyMuPDF ``annot.language``)."""
        return self._annot.language

    @property
    def irt_xref(self) -> int:
        """The ``/IRT`` in-reply-to ``xref``, or ``0`` (PyMuPDF ``annot.irt_xref``)."""
        return self._annot.irt_xref

    def apn_bbox(self) -> Rect:
        """The ``/AP /N`` appearance ``/BBox`` (PyMuPDF ``annot.apn_bbox``).

        Returns MuPDF's infinite-rect sentinel when there is no ``/AP /N`` stream
        or it carries no ``/BBox`` (matching PyMuPDF).
        """
        r = self._annot.apn_bbox()
        if r is None:
            return Rect(
                FZ_MIN_INF_RECT, FZ_MIN_INF_RECT, FZ_MAX_INF_RECT, FZ_MAX_INF_RECT
            )
        return _rect(r)

    def apn_matrix(self) -> Matrix:
        """The ``/AP /N`` appearance ``/Matrix`` (PyMuPDF ``annot.apn_matrix``)."""
        return Matrix(*self._annot.apn_matrix())

    def file_info(self) -> dict:
        """The embedded-file info dict (PyMuPDF ``annot.file_info``).

        Returns exactly ``{'filename', 'description', 'length', 'size'}`` to match
        PyMuPDF 1.27's key set; ``description`` defaults to the filename when no
        ``/Desc`` is present.
        """
        return self._annot.file_info()

    def get_file(self) -> bytes:
        """The embedded file's bytes (PyMuPDF ``annot.get_file``)."""
        return self._annot.get_file()

    def get_textbox(self, rect, textpage=None) -> str:
        """Text in ``rect`` from this annotation's own appearance.

        Character bounding boxes overlap the query in rotated page coordinates.
        Prebuilt annotation-owned text pages are not currently supported; a
        supplied ``textpage`` raises ``ValueError``, as in PyMuPDF 1.28.2.
        """
        if textpage is not None:
            raise ValueError("not a textpage of this page")
        return self._annot.get_textbox(_rt(rect))

    def set_rotation(self, rotation: int) -> None:
        """Sets the ``/Rotate`` value (PyMuPDF ``annot.set_rotation``)."""
        self._annot.set_rotation(int(rotation))

    def set_popup(self, rect) -> None:
        """Adds / replaces the ``/Popup`` covering ``rect`` (PyMuPDF
        ``annot.set_popup``)."""
        self._annot.set_popup(_rt(rect))

    def set_apn_bbox(self, bbox) -> None:
        """Sets the ``/AP /N`` ``/BBox`` (PyMuPDF ``annot.set_apn_bbox``)."""
        self._annot.set_apn_bbox(_rt(bbox))

    def set_apn_matrix(self, matrix) -> None:
        """Sets the ``/AP /N`` ``/Matrix`` (PyMuPDF ``annot.set_apn_matrix``)."""
        m = matrix
        self._annot.set_apn_matrix((m[0], m[1], m[2], m[3], m[4], m[5]))

    def set_language(self, language) -> None:
        """Sets the ``/Lang`` identifier (PyMuPDF ``annot.set_language``)."""
        self._annot.set_language("" if language is None else str(language))

    def set_irt_xref(self, xref: int) -> None:
        """Sets the ``/IRT`` in-reply-to reference (PyMuPDF ``annot.set_irt_xref``)."""
        self._annot.set_irt_xref(int(xref))

    def delete_responses(self) -> None:
        """Deletes reply annotations to this one (PyMuPDF ``annot.delete_responses``)."""
        self._annot.delete_responses()

    def clean_contents(self, sanitize: int = 1) -> None:
        """Sanitizes the ``/AP /N`` stream (PyMuPDF ``annot.clean_contents``)."""
        self._annot.clean_contents(int(sanitize))

    def update_file(
        self, buffer_=None, filename=None, ufilename=None, desc=None
    ) -> None:
        """Replaces the embedded file content / metadata (PyMuPDF
        ``annot.update_file``). The first parameter is ``buffer_`` to match
        fitz's signature."""
        self._annot.update_file(
            buffer_=buffer_, filename=filename, ufilename=ufilename, desc=desc
        )

    @property
    def next(self) -> "Annot | None":
        """The next annotation on the page, or ``None`` (PyMuPDF ``annot.next``)."""
        if self._siblings is None or self._index + 1 >= len(self._siblings):
            return None
        nxt = self._siblings[self._index + 1]
        return Annot(
            nxt, parent=self._parent, siblings=self._siblings, index=self._index + 1
        )

    def get_textpage(self, clip=None, flags: int = 0) -> "TextPage":
        """A :class:`TextPage` for the annotation's region (PyMuPDF
        ``annot.get_textpage``). Defaults to the annotation's own rect."""
        if self._parent is None:
            raise PdfError("Annot.get_textpage requires the owning page")
        clip = clip if clip is not None else self._page_rect()
        return self._parent.get_textpage(clip=clip, flags=flags)

    def _page_rect(self) -> Rect:
        """The annotation rect in page (y-down) space, the space ``clip=``
        expects. ``Annot.rect`` is PDF user space, so it is brought over by
        ``page.transformation_matrix``."""
        assert self._parent is not None
        return Rect(*self.rect) * self._parent.transformation_matrix

    def get_text(self, option: str = "text", *, clip=None, flags=None, **_ignored):
        """Text under the annotation (PyMuPDF ``annot.get_text``).

        Extracts the page text restricted to the annotation rect (or ``clip``).
        """
        if self._parent is None:
            raise PdfError("Annot.get_text requires the owning page")
        clip = clip if clip is not None else self._page_rect()
        return self._parent.get_text(option, clip=clip, flags=flags)

    # --- PyMuPDF deprecated camelCase aliases ---
    def setColors(self, *args, **kw) -> None:  # noqa: N802
        self.set_colors(*args, **kw)

    def setRect(self, rect) -> None:  # noqa: N802
        self.set_rect(rect)

    def setOpacity(self, opacity: float) -> None:  # noqa: N802
        self.set_opacity(opacity)

    def setBorder(self, *args, **kw) -> None:  # noqa: N802
        self.set_border(*args, **kw)

    def setInfo(self, *args, **kw) -> None:  # noqa: N802
        self.set_info(*args, **kw)

    def setFlags(self, flags: int) -> None:  # noqa: N802
        self.set_flags(flags)

    def __repr__(self) -> str:
        t = self._annot.type_string
        return f"<pdfspine.Annot {t!r} xref={self._annot.xref}>"


class Widget:
    """An AcroForm field widget (PyMuPDF ``fitz.Widget``).

    PyMuPDF's ``Widget`` is a mutable struct: set :attr:`field_value` then call
    :meth:`update`. This wrapper buffers the pending value the same way.
    """

    __slots__ = ("_widget", "_pending_value", "_has_pending", "next", "_new")

    def __init__(self, core_widget: "_core.Widget | None" = None) -> None:
        self._widget = core_widget
        self._pending_value = None
        self._has_pending = False
        #: The next widget on the page, or ``None`` (PyMuPDF ``widget.next``).
        #: Wired up by :meth:`Page.widgets` / :attr:`Page.first_widget`.
        self.next: "Widget | None" = None
        # Authoring mode (``fitz.Widget()`` with no core widget): writable
        # attributes buffered here until ``Page.add_widget`` materializes them.
        self._new: dict | None = (
            None
            if core_widget is not None
            else {
                "rect": None,
                "field_name": "",
                "field_type": 0,
                "field_value": "",
                "field_flags": 0,
                "choice_values": [],
                "text_color": (0.0, 0.0, 0.0),
                "text_font": "Helv",
                "text_fontsize": 0.0,
            }
        )

    @property
    def rect(self) -> Rect:
        """The widget rectangle (PyMuPDF ``widget.rect``)."""
        if self._new is not None:
            return self._new["rect"]
        return _rect(self._widget.rect)

    @rect.setter
    def rect(self, value) -> None:
        if self._new is None:
            raise PdfUnsupportedError("widget.rect is read-only for an existing widget")
        self._new["rect"] = value

    @property
    def xref(self) -> int:
        """The widget object's ``xref`` (PyMuPDF ``widget.xref``)."""
        return self._widget.xref

    @property
    def field_type(self) -> int:
        """The PyMuPDF field-type int (PyMuPDF ``widget.field_type``)."""
        if self._new is not None:
            return self._new["field_type"]
        return self._widget.field_type

    @field_type.setter
    def field_type(self, value: int) -> None:
        if self._new is None:
            raise PdfUnsupportedError(
                "widget.field_type is read-only for an existing widget"
            )
        self._new["field_type"] = int(value)

    @property
    def field_type_string(self) -> str:
        """The field-type name (PyMuPDF ``widget.field_type_string``)."""
        return self._widget.field_type_string

    @property
    def field_name(self) -> str | None:
        """The fully-qualified field name (PyMuPDF ``widget.field_name``)."""
        if self._new is not None:
            return self._new["field_name"]
        return self._widget.field_name

    @field_name.setter
    def field_name(self, value: str) -> None:
        if self._new is None:
            raise PdfUnsupportedError(
                "widget.field_name is read-only for an existing widget"
            )
        self._new["field_name"] = str(value)

    @property
    def field_label(self) -> str | None:
        """The field's user label / ``/TU`` (PyMuPDF ``widget.field_label``)."""
        return self._widget.field_label

    @property
    def field_value(self):
        """The field value (PyMuPDF ``widget.field_value``).

        Returns the pending (set-but-not-yet-updated) value if one was assigned,
        else the value read from the document.
        """
        if self._new is not None:
            return self._new["field_value"]
        if self._has_pending:
            return self._pending_value
        return self._widget.field_value

    @field_value.setter
    def field_value(self, value) -> None:
        if self._new is not None:
            self._new["field_value"] = value
            return
        self._pending_value = value
        self._has_pending = True

    @property
    def field_flags(self) -> int:
        """The field flags bitfield (PyMuPDF ``widget.field_flags``)."""
        if self._new is not None:
            return self._new["field_flags"]
        return self._widget.field_flags

    @field_flags.setter
    def field_flags(self, value: int) -> None:
        if self._new is None:
            raise PdfUnsupportedError(
                "widget.field_flags is read-only for an existing widget"
            )
        self._new["field_flags"] = int(value)

    @property
    def choice_values(self) -> list[str]:
        """The choice options for combo/list fields (PyMuPDF ``widget.choice_values``)."""
        if self._new is not None:
            return self._new["choice_values"]
        return self._widget.choice_values

    @choice_values.setter
    def choice_values(self, value) -> None:
        if self._new is None:
            raise PdfUnsupportedError(
                "widget.choice_values is read-only for an existing widget"
            )
        self._new["choice_values"] = [str(v) for v in value]

    @property
    def button_states(self) -> list[str]:
        """The on-states for checkbox/radio fields (PyMuPDF ``widget.button_states``)."""
        return self._widget.button_states

    @property
    def border_color(self) -> list[float] | None:
        """The ``/MK /BC`` border color components (PyMuPDF ``widget.border_color``)."""
        return self._widget.border_color

    @property
    def fill_color(self) -> list[float] | None:
        """The ``/MK /BG`` fill color components (PyMuPDF ``widget.fill_color``)."""
        return self._widget.fill_color

    @property
    def border_style(self) -> str:
        """The border style name (PyMuPDF ``widget.border_style``)."""
        return self._widget.border_style

    @property
    def border_width(self) -> float:
        """The border width (PyMuPDF ``widget.border_width``)."""
        return self._widget.border_width

    @property
    def border_dashes(self) -> list[int] | None:
        """The border dash pattern (PyMuPDF ``widget.border_dashes``)."""
        return self._widget.border_dashes

    @property
    def text_color(self) -> list[float]:
        """The ``/DA`` text color components (PyMuPDF ``widget.text_color``)."""
        if self._new is not None:
            return list(self._new["text_color"])
        return self._widget.text_color

    @text_color.setter
    def text_color(self, value) -> None:
        if self._new is None:
            raise PdfUnsupportedError(
                "widget.text_color is read-only for an existing widget"
            )
        self._new["text_color"] = tuple(float(c) for c in value)

    @property
    def text_font(self) -> str:
        """The ``/DA`` text font name (PyMuPDF ``widget.text_font``)."""
        if self._new is not None:
            return self._new["text_font"]
        return self._widget.text_font

    @text_font.setter
    def text_font(self, value: str) -> None:
        if self._new is None:
            raise PdfUnsupportedError(
                "widget.text_font is read-only for an existing widget"
            )
        self._new["text_font"] = str(value)

    @property
    def text_fontsize(self) -> float:
        """The ``/DA`` text font size (PyMuPDF ``widget.text_fontsize``)."""
        if self._new is not None:
            return self._new["text_fontsize"]
        return self._widget.text_fontsize

    @text_fontsize.setter
    def text_fontsize(self, value: float) -> None:
        if self._new is None:
            raise PdfUnsupportedError(
                "widget.text_fontsize is read-only for an existing widget"
            )
        self._new["text_fontsize"] = float(value)

    @property
    def text_maxlen(self) -> int:
        """The ``/MaxLen`` maximum text length (PyMuPDF ``widget.text_maxlen``)."""
        return self._widget.text_maxlen

    @property
    def text_format(self) -> int:
        """The ``/Q`` text quadding 0/1/2 (PyMuPDF ``widget.text_format``)."""
        return self._widget.text_format

    @property
    def button_caption(self) -> str | None:
        """The pushbutton caption ``/MK /CA`` (PyMuPDF ``widget.button_caption``)."""
        return self._widget.button_caption

    @property
    def field_display(self) -> int:
        """The annotation display flags ``/F`` (PyMuPDF ``widget.field_display``)."""
        return self._widget.field_display

    @property
    def is_signed(self) -> bool | None:
        """Whether a signature field is signed (PyMuPDF ``widget.is_signed``)."""
        return self._widget.is_signed

    @property
    def rb_parent(self) -> int | None:
        """The radio-group parent xref (PyMuPDF ``widget.rb_parent``)."""
        return self._widget.rb_parent

    def on_state(self) -> str | None:
        """The button widget's current on-state name (PyMuPDF ``widget.on_state``)."""
        return self._widget.on_state()

    def reset(self) -> None:
        """Resets the field to its default value (PyMuPDF ``widget.reset``)."""
        self._widget.reset()

    def update(self, value=None) -> None:
        """Writes the field value back to the document (PyMuPDF ``widget.update``)."""
        if value is not None:
            self._pending_value = value
            self._has_pending = True
        if self._has_pending:
            self._widget.update(self._pending_value)
            self._has_pending = False
            self._pending_value = None
        else:
            self._widget.update()

    def __repr__(self) -> str:
        return f"<pdfspine.Widget {self._widget.field_name!r} xref={self._widget.xref}>"


class Shape:
    """A reusable drawing canvas for one page (PyMuPDF ``fitz.Shape``).

    Build geometry with the ``draw_*`` methods, style it with :meth:`finish`,
    then write it to the page with :meth:`commit`.
    """

    # PyMuPDF's draw_curve (3-point) control constant.
    _CURVE_KAPPA = 0.55228474983

    __slots__ = ("_shape", "_page", "_doc", "_rect")

    def __init__(
        self,
        core_shape: "_core.Shape",
        page: "Page | None" = None,
        doc: "Document | None" = None,
    ) -> None:
        self._shape = core_shape
        self._page = page
        self._doc = doc
        # The accumulated drawing bounding box (PyMuPDF ``Shape.rect``); ``None``
        # until the first geometry is added.
        self._rect: Rect | None = None

    def draw_line(self, p1, p2) -> Point:
        """Draws a line segment (PyMuPDF ``shape.draw_line``)."""
        self._shape.draw_line(_pt(p1), _pt(p2))
        self.update_rect(p1)
        self.update_rect(p2)
        return Point(*_pt(p2))

    def draw_rect(self, rect) -> Rect:
        """Draws a rectangle (PyMuPDF ``shape.draw_rect``)."""
        self._shape.draw_rect(_rt(rect))
        self.update_rect(rect)
        return _rect(_rt(rect))

    def draw_circle(self, center, radius) -> Point:
        """Draws a circle (PyMuPDF ``shape.draw_circle``)."""
        self._shape.draw_circle(_pt(center), float(radius))
        return Point(*_pt(center))

    def draw_oval(self, rect) -> Rect:
        """Draws an ellipse inscribed in ``rect`` (PyMuPDF ``shape.draw_oval``)."""
        self._shape.draw_oval(_rt(rect))
        self.update_rect(rect)
        return _rect(_rt(rect))

    def draw_bezier(self, p1, p2, p3, p4) -> Point:
        """Draws a cubic Bézier curve (PyMuPDF ``shape.draw_bezier``)."""
        self._shape.draw_bezier(_pt(p1), _pt(p2), _pt(p3), _pt(p4))
        for p in (p1, p2, p3, p4):
            self.update_rect(p)
        return Point(*_pt(p4))

    def draw_polyline(self, points) -> Point:
        """Draws a connected polyline (PyMuPDF ``shape.draw_polyline``)."""
        pts = [_pt(p) for p in points]
        self._shape.draw_polyline(pts)
        for p in pts:
            self.update_rect(p)
        return Point(*pts[-1]) if pts else Point()

    def draw_curve(self, points) -> Point:
        """Draws a smooth curve through ``points`` (PyMuPDF ``shape.draw_curve``)."""
        pts = [_pt(p) for p in points]
        self._shape.draw_curve(pts)
        for p in pts:
            self.update_rect(p)
        return Point(*pts[-1]) if pts else Point()

    def draw_quad(self, quad) -> Point:
        """Draws a (closed) quadrilateral (PyMuPDF ``shape.draw_quad``).

        Mirrors PyMuPDF exactly: emits ``draw_polyline([ul, ll, lr, ur, ul])``.
        Accepts an :class:`~pdfspine.geometry.Quad` (uses its named corners) or
        a 4-sequence of points in PyMuPDF ``(ul, ur, lr, ll)`` order.
        """
        if all(hasattr(quad, c) for c in ("ul", "ur", "ll", "lr")):
            ul, ur, ll, lr = quad.ul, quad.ur, quad.ll, quad.lr
        else:
            ul, ur, ll, lr = (quad[0], quad[1], quad[2], quad[3])
        return self.draw_polyline([ul, ll, lr, ur, ul])

    def draw_curve3(self, p1, p2, p3) -> Point:
        """PyMuPDF's 3-point ``draw_curve``: a cubic through ``p1`` and ``p3``
        with single control point ``p2``. (pdfspine's public ``draw_curve`` takes a
        point list, so this private helper preserves the exact PyMuPDF math used
        by :meth:`draw_squiggle`.)"""
        a = Point(*_pt(p1))
        b = Point(*_pt(p2))
        c = Point(*_pt(p3))
        k = self._CURVE_KAPPA
        k1 = a + (b - a) * k
        k2 = c + (b - c) * k
        return self.draw_bezier(a, k1, k2, c)

    def draw_sector(self, center, point, angle, fullSector: bool = True) -> Point:  # noqa: N803
        """Draws a circular sector / pie wedge (PyMuPDF ``shape.draw_sector``).

        Sweeps ``angle`` degrees from ``point`` around ``center``. Replicates
        PyMuPDF's 90°-arc decomposition (cubic Béziers) exactly. With
        ``fullSector`` the arc is closed back through ``center``.
        """
        center = Point(*_pt(center))
        point = Point(*_pt(point))
        betar = math.radians(-float(angle))
        w360 = math.radians(math.copysign(360, betar)) * (-1)
        w90 = math.radians(math.copysign(90, betar))
        w45 = w90 / 2
        while abs(betar) > 2 * math.pi:
            betar += w360
        C = center
        P = point
        S = P - C
        rad = abs(S)
        if not rad > 1e-5:
            raise ValueError("radius must be positive")
        alfa = self.horizontal_angle(center, point)
        Q = Point(0, 0)
        # 'm' to the start point so the arc chains from there.
        last = point
        while abs(betar) > abs(w90):  # full 90° arcs
            q1 = C.x + math.cos(alfa + w90) * rad
            q2 = C.y + math.sin(alfa + w90) * rad
            Q = Point(q1, q2)
            r1 = C.x + math.cos(alfa + w45) * rad / math.cos(w45)
            r2 = C.y + math.sin(alfa + w45) * rad / math.cos(w45)
            R = Point(r1, r2)
            kappah = (1 - math.cos(w45)) * 4 / 3 / abs(R - Q)
            kappa = kappah * abs(P - Q)
            cp1 = P + (R - P) * kappa
            cp2 = Q + (R - Q) * kappa
            self.draw_bezier(last, cp1, cp2, Q)
            last = Q
            betar -= w90
            alfa += w90
            P = Q
        if abs(betar) > 1e-3:  # remaining partial arc
            beta2 = betar / 2
            q1 = C.x + math.cos(alfa + betar) * rad
            q2 = C.y + math.sin(alfa + betar) * rad
            Q = Point(q1, q2)
            r1 = C.x + math.cos(alfa + beta2) * rad / math.cos(beta2)
            r2 = C.y + math.sin(alfa + beta2) * rad / math.cos(beta2)
            R = Point(r1, r2)
            kappah = (1 - math.cos(beta2)) * 4 / 3 / abs(R - Q)
            kappa = kappah * abs(P - Q) / (1 - math.cos(betar))
            cp1 = P + (R - P) * kappa
            cp2 = Q + (R - Q) * kappa
            self.draw_bezier(last, cp1, cp2, Q)
            last = Q
        if fullSector:
            # Close the wedge as a fresh subpath: arc-start (``point``) ->
            # ``center`` -> arc-end ``Q``, then closepath (`h`) back to ``point``
            # — exactly as PyMuPDF does (the `h` is emitted, not an explicit line).
            self.draw_polyline([point, center, Q])
            self._shape.draw_close()
        return Point(Q.x, Q.y)

    def draw_squiggle(self, p1, p2, breadth: float = 2) -> Point:
        """Draws a wavy / squiggly line from ``p1`` to ``p2`` (PyMuPDF
        ``shape.draw_squiggle``). Replicates PyMuPDF's phase math exactly."""
        a = Point(*_pt(p1))
        b = Point(*_pt(p2))
        rad = abs(b - a)
        cnt = 4 * int(round(rad / (4 * breadth)))
        if cnt < 4:
            raise ValueError("points too close")
        mb = rad / cnt
        i_mat = ~Matrix(_hor_matrix(a, b))
        k = 2.4142135623765633
        points = []
        for i in range(1, cnt):
            if i % 4 == 1:
                p = Point(i, -k) * mb
            elif i % 4 == 3:
                p = Point(i, k) * mb
            else:
                p = Point(i, 0) * mb
            points.append(p * i_mat)
        points = [a] + points + [b]
        n = len(points)
        i = 0
        while i + 2 < n:
            self.draw_curve3(points[i], points[i + 1], points[i + 2])
            i += 2
        return Point(b.x, b.y)

    def draw_zigzag(self, p1, p2, breadth: float = 2) -> Point:
        """Draws a zig-zagged line from ``p1`` to ``p2`` (PyMuPDF
        ``shape.draw_zigzag``). Replicates PyMuPDF's phase math exactly."""
        a = Point(*_pt(p1))
        b = Point(*_pt(p2))
        rad = abs(b - a)
        cnt = 4 * int(round(rad / (4 * breadth)))
        if cnt < 4:
            raise ValueError("points too close")
        mb = rad / cnt
        i_mat = ~Matrix(_hor_matrix(a, b))
        points = []
        for i in range(1, cnt):
            if i % 4 == 1:
                p = Point(i, -1) * mb
            elif i % 4 == 3:
                p = Point(i, 1) * mb
            else:
                continue
            points.append(p * i_mat)
        self.draw_polyline([a] + points + [b])
        return Point(b.x, b.y)

    def finish(
        self,
        color=None,
        fill=None,
        width: float = 1.0,
        dashes=None,
        even_odd: bool = False,
        closePath: bool = False,  # noqa: N803  (PyMuPDF uses camelCase here)
        oc: int = 0,
        **_ignored,
    ) -> None:
        """Styles and closes the current drawing path (PyMuPDF ``shape.finish``).

        A non-zero ``oc`` (an OCG / OCMD xref) wraps the block in an
        ``/OC /MCn BDC`` … ``EMC`` marked-content section; it is validated at
        :meth:`commit`.
        """
        self._shape.finish(
            color=_color(color),
            fill=_color(fill),
            width=float(width),
            dashes=dashes,
            even_odd=bool(even_odd),
            close_path=bool(closePath),
            oc=int(oc),
        )

    def commit(self, overlay: bool = True) -> None:
        """Writes the accumulated drawing to the page (PyMuPDF ``shape.commit``)."""
        self._shape.commit(overlay=bool(overlay))

    # --- text (PyMuPDF Shape.insert_text / insert_textbox) ---
    #
    # PyMuPDF buffers Shape text until ``commit``; pdfspine writes it onto the
    # owning page immediately. The page is the same object, so the on-page
    # result and the return values (line count / leftover height) are identical.
    def insert_text(
        self,
        point,
        text,
        *,
        fontname: str = "helv",
        fontsize: float = 11.0,
        color=(0, 0, 0),
        fontfile=None,
        oc: int = 0,
        **_ignored,
    ) -> int:
        """Writes ``text`` at ``point`` (PyMuPDF ``shape.insert_text``).

        Returns the number of lines written. ``text`` may be a string or a
        list/tuple of lines. ``oc`` wraps the text in optional content.
        """
        if self._page is None:
            raise PdfUnsupportedError("Shape.insert_text() needs an owning Page")
        if isinstance(text, (list, tuple)):
            text = "\n".join(str(t) for t in text)
        return self._page.insert_text(
            point,
            str(text),
            fontname=fontname,
            fontsize=float(fontsize),
            color=color,
            fontfile=fontfile,
            oc=oc,
        )

    def insert_textbox(
        self,
        rect,
        buffer,
        *,
        fontname: str = "helv",
        fontsize: float = 11.0,
        color=(0, 0, 0),
        align: int = 0,
        fontfile=None,
        oc: int = 0,
        **_ignored,
    ) -> float:
        """Fills ``rect`` with wrapped ``buffer`` (PyMuPDF ``shape.insert_textbox``).

        Returns the unused (or, if negative, deficit) vertical space, like
        PyMuPDF. Also extends the shape's accumulated :attr:`rect`. ``oc``
        wraps the text in optional content.
        """
        if self._page is None:
            raise PdfUnsupportedError("Shape.insert_textbox() needs an owning Page")
        if isinstance(buffer, (list, tuple)):
            buffer = "\n".join(str(t) for t in buffer)
        more = self._page.insert_textbox(
            rect,
            str(buffer),
            fontname=fontname,
            fontsize=float(fontsize),
            color=color,
            align=int(align),
            fontfile=fontfile,
            oc=oc,
        )
        self.update_rect(rect)
        return more

    # --- geometry / parent properties (PyMuPDF Shape.*) ---
    @property
    def doc(self) -> "Document | None":
        """The owning :class:`Document` (PyMuPDF ``Shape.doc``)."""
        return self._doc

    @property
    def page(self) -> "Page | None":
        """The owning :class:`Page` (PyMuPDF ``Shape.page``)."""
        return self._page

    @property
    def width(self) -> float:
        """The page's media-box width (PyMuPDF ``Shape.width``)."""
        return self._page.mediabox_size.x if self._page is not None else 0.0

    @property
    def height(self) -> float:
        """The page's media-box height (PyMuPDF ``Shape.height``)."""
        return self._page.mediabox_size.y if self._page is not None else 0.0

    @property
    def x(self) -> float:
        """The page crop-box ``x0`` origin (PyMuPDF ``Shape.x``)."""
        return self._page.cropbox_position.x if self._page is not None else 0.0

    @property
    def y(self) -> float:
        """The page crop-box ``y0`` origin (PyMuPDF ``Shape.y``)."""
        return self._page.cropbox_position.y if self._page is not None else 0.0

    @property
    def rect(self) -> Rect | None:
        """The bounding box of all drawn geometry, or ``None`` (PyMuPDF
        ``Shape.rect``)."""
        return self._rect

    @staticmethod
    def horizontal_angle(c, p) -> float:
        """The angle (radians) of the vector ``c`` -> ``p`` relative to the
        horizontal, quadrant-aware (PyMuPDF ``Shape.horizontal_angle``)."""
        c = Point(*_pt(c))
        p = Point(*_pt(p))
        s = (p - c).unit
        alfa = math.asin(abs(s.y))
        if s.x < 0:
            if s.y <= 0:
                alfa = -(math.pi - alfa)
            else:
                alfa = math.pi - alfa
        else:
            if s.y >= 0:
                pass
            else:
                alfa = -alfa
        return alfa

    def update_rect(self, x) -> None:
        """Extends the accumulated :attr:`rect` to include point/rect ``x``
        (PyMuPDF ``Shape.updateRect``)."""
        is_rect = hasattr(x, "__len__") and len(x) == 4
        if self._rect is None:
            if is_rect:
                r = _rect(_rt(x))
                self._rect = r.normalize()
            else:
                px, py = _pt(x)
                self._rect = Rect(px, py, px, py)
            return
        if is_rect:
            rx0, ry0, rx1, ry1 = _rt(x)
            x0, x1 = min(rx0, rx1), max(rx0, rx1)
            y0, y1 = min(ry0, ry1), max(ry0, ry1)
        else:
            px, py = _pt(x)
            x0 = x1 = px
            y0 = y1 = py
        self._rect = Rect(
            min(self._rect.x0, x0),
            min(self._rect.y0, y0),
            max(self._rect.x1, x1),
            max(self._rect.y1, y1),
        )

    # PyMuPDF deprecated camelCase alias.
    def updateRect(self, x) -> None:  # noqa: N802
        self.update_rect(x)

    def __repr__(self) -> str:
        return "<pdfspine.Shape>"


class TextPage:
    """A reusable text-extraction handle (PyMuPDF ``fitz.TextPage``).

    Built by :meth:`Page.get_textpage`; pass it back to
    :meth:`Page.get_text` / :meth:`Page.search_for` via ``textpage=`` to avoid
    re-parsing the page (PRD §9.4).
    """

    __slots__ = ("_tp",)

    def __init__(self, core_tp: "_core.TextPage") -> None:
        self._tp = core_tp

    def extractText(self) -> str:
        return self._tp.extractText()

    def extractWORDS(self) -> list[tuple]:
        return self._tp.extractWORDS()

    def extractBLOCKS(self) -> list[tuple]:
        return self._tp.extractBLOCKS()

    def extractDICT(self) -> dict:
        return self._tp.extractDICT()

    def extractRAWDICT(self) -> dict:
        return self._tp.extractRAWDICT()

    def extractJSON(self) -> str:
        return self._tp.extractJSON()

    def extractRAWJSON(self) -> str:  # noqa: N802
        return self._tp.extractRAWJSON()

    def extractHTML(self) -> str:  # noqa: N802
        """fitz-shaped HTML (PyMuPDF ``TextPage.extractHTML``)."""
        return self._tp.extractHTML()

    def extractXHTML(self) -> str:  # noqa: N802
        """fitz-shaped XHTML (PyMuPDF ``TextPage.extractXHTML``)."""
        return self._tp.extractXHTML()

    def extractXML(self) -> str:  # noqa: N802
        """fitz-shaped char-level XML (PyMuPDF ``TextPage.extractXML``)."""
        return self._tp.extractXML()

    def extractTextbox(self, rect) -> str:  # noqa: N802
        """The text contained in ``rect`` (PyMuPDF ``TextPage.extractTextbox``)."""
        r = (
            rect
            if isinstance(rect, (tuple, list))
            else (rect.x0, rect.y0, rect.x1, rect.y1)
        )
        return self._tp.extractTextbox(
            (float(r[0]), float(r[1]), float(r[2]), float(r[3]))
        )

    def extractSelection(self, a, b) -> str:  # noqa: N802
        """Text between two points like a mouse drag (PyMuPDF
        ``TextPage.extractSelection``). ``a``/``b`` are points or ``(x, y)``."""
        pa = a if isinstance(a, (tuple, list)) else (a.x, a.y)
        pb = b if isinstance(b, (tuple, list)) else (b.x, b.y)
        return self._tp.extractSelection(
            (float(pa[0]), float(pa[1])), (float(pb[0]), float(pb[1]))
        )

    def search(self, needle: str, quads: bool = False) -> list:
        """All occurrences of ``needle`` (PyMuPDF ``TextPage.search``).

        Returns a list of :class:`Quad` when ``quads`` is ``True``, else a list
        of :class:`Rect` (the enclosing rectangle of each hit)."""
        hits = self._tp.search(needle, quads)
        if quads:
            # The core returns each quad as an 8-tuple
            # (ul.x, ul.y, ur.x, ur.y, ll.x, ll.y, lr.x, lr.y).
            return [
                Quad((q[0], q[1]), (q[2], q[3]), (q[4], q[5]), (q[6], q[7]))
                for q in hits
            ]
        return [Rect(*r) for r in hits]

    def extractIMGINFO(self) -> list[dict]:  # noqa: N802
        """Per-image info dicts for images on the page (PyMuPDF
        ``TextPage.extractIMGINFO``)."""
        return self._tp.extractIMGINFO()

    def poolsize(self) -> int:
        """The structured-text pool size (PyMuPDF ``TextPage.poolsize``)."""
        return self._tp.poolsize()

    @property
    def rect(self) -> Rect:
        return Rect(0.0, 0.0, self._tp.width, self._tp.height)

    def __repr__(self) -> str:
        return repr(self._tp)


class Table:
    """One detected table on a page (PyMuPDF ``fitz.table.Table``).

    Wraps either a Rust ``_core.Table`` (native strategies) or the validated
    Python TATR structure record (vision strategy), returning geometry as
    :class:`Rect` value types. ``extract()`` returns the cell-text grid
    (PyMuPDF-compatible); ``to_markdown()`` / ``to_html()`` render the table.
    Use ``slots`` and ``origin_cells`` for explicit text states and unambiguous
    ownership of merged cells across native, TATR, and ONNX backends.
    """

    __slots__ = ("_table", "_slot_cache")

    def __init__(self, core_table) -> None:
        self._table = core_table
        self._slot_cache: _TableSnapshot | None = None

    @property
    def bbox(self) -> Rect:
        """The table bounding box (PyMuPDF ``Table.bbox``)."""
        return _rect(self._table.bbox)

    @property
    def row_count(self) -> int:
        """The number of cell rows (PyMuPDF ``Table.row_count``)."""
        return self._table.row_count

    @property
    def col_count(self) -> int:
        """The number of cell columns (PyMuPDF ``Table.col_count``)."""
        return self._table.col_count

    @property
    def header(self) -> list:
        """The header row's cell text, or ``[]`` (PyMuPDF ``Table.header``)."""
        return self._table.header

    @property
    def rows(self) -> list[float]:
        """The snapped horizontal grid-line y positions (PyMuPDF ``Table.rows``)."""
        return self._table.rows

    @property
    def cols(self) -> list[float]:
        """The snapped vertical grid-line x positions (PyMuPDF ``Table.cols``)."""
        return self._table.cols

    @property
    def cells(self) -> list:
        """The per-slot cell rects (row-major), each a :class:`Rect` or ``None``
        for an absent / merge-continuation slot (PyMuPDF ``Table.cells``).

        This compatibility grid does not identify why a slot is ``None``.
        Use :attr:`slots` for explicit states and originating cells.
        """
        return [
            [(_rect(c) if c is not None else None) for c in row]
            for row in self._table.cells
        ]

    @property
    def spans(self) -> list:
        """One span per originating cell as
        ``(row, col, row_span, col_span, Rect)`` (PyMuPDF ``Table.spans``)."""
        return [
            (r, c, rs, cs, _rect(rect)) for (r, c, rs, cs, rect) in self._table.spans
        ]

    def _typed_snapshot(self) -> _TableSnapshot:
        if self._slot_cache is None:
            self._slot_cache = _table_snapshot(
                self.row_count, self.col_count, self._table.cell_records
            )
        return self._slot_cache

    @property
    def slots(self) -> tuple[tuple[TableSlot, ...], ...]:
        """The complete row-major grid of explicit, zero-based slot states.

        States are ``present``, ``blank``, ``unavailable`` or ``continuation``.
        Every continuation references its unique originating :class:`TableCell`
        through ``slot.cell`` and its coordinates through ``slot.origin``.
        An uncovered structural gap is unavailable with no originating cell.

        The tuple grid is cached together with :attr:`origin_cells`; accessing
        either property does not rerun detection, model inference, or OCR.
        Invalid overlapping or out-of-grid backend spans raise ``ValueError``.
        """
        return self._typed_snapshot()[0]

    @property
    def origin_cells(self) -> tuple[TableCell, ...]:
        """The detected originating cells, row-major, including empty cells.

        Each cell retains its zero-based row/column, spans, full bounding box,
        explicit text state and text. Origin and continuation slots reference
        these same objects; continuation slots do not add another cell.
        """
        return self._typed_snapshot()[1]

    @property
    def confidence(self) -> float | None:
        """Model confidence for vision tables; ``None`` for native strategies."""
        value = getattr(self._table, "confidence", None)
        return None if value is None else float(value)

    @property
    def source(self) -> str:
        """The producing backend: ``"native"``, ``"tatr"`` or ``"onnx"``."""
        return str(getattr(self._table, "source", "native"))

    @property
    def text_source(self) -> str:
        """Cell-text source (native PDF text, OCR, or ``"none"``)."""
        return str(getattr(self._table, "text_source", "pdfspine-native"))

    @property
    def metadata(self) -> dict:
        """Reproducibility metadata for an external table backend."""
        return dict(getattr(self._table, "metadata", {}))

    def extract(self) -> list[list]:
        """The cell-text grid (row-major); ``None`` for an empty /
        unavailable / continuation slot (PyMuPDF ``Table.extract``).

        Use :attr:`slots` to distinguish these cases without guessing from
        ``None``; this compatibility return value remains unchanged.
        """
        return self._table.extract()

    def to_markdown(self) -> str:
        """The table as GitHub-Flavored-Markdown (PyMuPDF ``Table.to_markdown``)."""
        return self._table.to_markdown()

    def to_html(self) -> str:
        """The table as an HTML ``<table>`` string (pdfspine extra)."""
        return self._table.to_html()

    # PyMuPDF deprecated camelCase aliases.
    def toMarkdown(self) -> str:  # noqa: N802
        return self.to_markdown()

    def __repr__(self) -> str:
        return f"<pdfspine.Table {self.row_count}x{self.col_count}>"


class TableFinder:
    """A page's detected tables (PyMuPDF ``fitz.table.TableFinder``).

    Iterable and indexable; ``len(finder)`` is the table count and
    ``finder.tables`` is the list of :class:`Table`.
    """

    __slots__ = ("_finder",)

    def __init__(self, core_finder) -> None:
        self._finder = core_finder

    @property
    def tables(self) -> list[Table]:
        """The detected tables (PyMuPDF ``TableFinder.tables``)."""
        return [Table(t) for t in self._finder.tables]

    def __len__(self) -> int:
        return len(self._finder)

    def __getitem__(self, index: int) -> Table:
        return Table(self._finder[index])

    def __iter__(self) -> Iterator[Table]:
        for t in self._finder.tables:
            yield Table(t)

    def __repr__(self) -> str:
        return f"<pdfspine.TableFinder tables={len(self)}>"


class ImageTableCell:
    """One cell of a raster :class:`ImageTable` (pdfspine extra; not in PyMuPDF).

    Carries the grid position plus everything recovered from the image: text,
    bbox (a :class:`Rect`, page points), ``bg_color`` / ``text_color`` as
    ``(r, g, b)`` tuples, and the mean OCR ``confidence`` (``0.0..=100.0``).
    """

    __slots__ = ("_cell",)

    def __init__(self, core_cell: "_core.ImageTableCell") -> None:
        self._cell = core_cell

    @property
    def row(self) -> int:
        """The 0-based grid row of the cell's top-left slot."""
        return self._cell.row

    @property
    def col(self) -> int:
        """The 0-based grid column of the cell's top-left slot."""
        return self._cell.col

    @property
    def row_span(self) -> int:
        """How many grid rows this cell spans (``>= 1``)."""
        return self._cell.row_span

    @property
    def col_span(self) -> int:
        """How many grid columns this cell spans (``>= 1``)."""
        return self._cell.col_span

    @property
    def bbox(self) -> Rect:
        """The cell bounding box (page points)."""
        return _rect(self._cell.bbox)

    @property
    def text(self) -> str:
        """The OCR text of the cell's words (reading order, space-joined)."""
        return self._cell.text

    @property
    def confidence(self) -> float:
        """The mean OCR confidence (``0.0..=100.0``); ``0.0`` if the cell is empty."""
        return self._cell.confidence

    @property
    def bg_color(self) -> tuple[int, int, int]:
        """The cell background color as an ``(r, g, b)`` tuple."""
        return self._cell.bg_color

    @property
    def text_color(self) -> tuple[int, int, int]:
        """The cell text / foreground color as an ``(r, g, b)`` tuple."""
        return self._cell.text_color

    def __repr__(self) -> str:
        return f"<pdfspine.ImageTableCell ({self.row},{self.col}) {self.text!r}>"


class ImageTable:
    """One table reconstructed from a raster image (pdfspine extra).

    Returned by :meth:`Page.find_image_tables` for scanned / image-only pages
    (no text layer, no vector rulings). Field naming mirrors :class:`Table`
    (``bbox`` / ``row_count`` / ``col_count`` / ``cols`` / ``rows``); ``cells``
    is the list of present :class:`ImageTableCell`, each carrying the per-cell
    color + OCR confidence the vector :class:`Table` has no place for.
    """

    __slots__ = ("_table",)

    def __init__(self, core_table: "_core.ImageTable") -> None:
        self._table = core_table

    @property
    def bbox(self) -> Rect:
        """The table bounding box (page points)."""
        return _rect(self._table.bbox)

    @property
    def row_count(self) -> int:
        """The number of grid rows."""
        return self._table.row_count

    @property
    def col_count(self) -> int:
        """The number of grid columns."""
        return self._table.col_count

    @property
    def cols(self) -> list[float]:
        """The ``col_count + 1`` vertical grid-line x positions (page points)."""
        return self._table.cols

    @property
    def rows(self) -> list[float]:
        """The ``row_count + 1`` horizontal grid-line y positions (page points)."""
        return self._table.rows

    @property
    def cells(self) -> list[ImageTableCell]:
        """The present cells (grid slots with at least one word), row-major."""
        return [ImageTableCell(c) for c in self._table.cells]

    def cell(self, row: int, col: int) -> ImageTableCell | None:
        """The present cell anchored at grid slot ``(row, col)``, or ``None``."""
        for c in self._table.cells:
            if c.row == row and c.col == col:
                return ImageTableCell(c)
        return None

    def extract(self) -> list[list[str | None]]:
        """The cell-text grid (row-major); ``None`` for an empty grid slot.

        Mirrors :meth:`Table.extract`: a merged cell's text appears in its
        originating (top-left) slot and the covered slots are ``None``.
        """
        grid: list[list[str | None]] = [
            [None] * self.col_count for _ in range(self.row_count)
        ]
        for c in self._table.cells:
            if 0 <= c.row < self.row_count and 0 <= c.col < self.col_count:
                grid[c.row][c.col] = c.text
        return grid

    def __repr__(self) -> str:
        return (
            f"<pdfspine.ImageTable {self.row_count}x{self.col_count} "
            f"cells={len(self._table.cells)}>"
        )


# ``Pixmap`` is the Rust ``_core.Pixmap`` directly (PyMuPDF ``fitz.Pixmap``,
# PRD §8.10 / §3.3). Using the native pyclass — rather than a pure-Python wrapper
# — means the zero-copy **buffer protocol** (``memoryview(pix)`` /
# ``numpy.frombuffer(pix)``) works on every supported interpreter (PEP 688's
# pure-Python ``__buffer__`` is 3.12-only; the native ``bf_getbuffer`` slot is
# universal on our ≥3.11 abi3 floor). The enforced copy-on-write lifetime
# contract (PRD §9.4) lives in the Rust class: a live view keeps the bytes alive
# past the Pixmap's GC, and in-place mutators copy-on-write under a live view.
#
# Construct a blank pixmap as ``Pixmap(colorspace, irect, alpha=False)`` where
# ``colorspace`` is a component count (1/3/4) or a name string, or obtain one
# from :meth:`Page.get_pixmap`. ``pix.samples`` is an owning ``bytes`` copy;
# ``memoryview(pix)`` is the zero-copy path.
Pixmap = _core.Pixmap

# ``DisplayList`` is the Rust ``_core.DisplayList`` directly (PyMuPDF
# ``fitz.DisplayList``, PRD §8.11). Obtain one from :meth:`Page.get_displaylist`
# and replay it with ``dl.get_pixmap(...)``.
DisplayList = _core.DisplayList

# ``Font`` is the Rust ``_core.Font`` directly (PyMuPDF ``fitz.Font``): a
# standalone Core-14 font handle exposing name / metrics / advances /
# glyph-name ↔ Unicode helpers (PRD §8.5).
Font = _core.Font

# The 14 standard PDF base-font names (PyMuPDF module-level
# ``fitz.Base14_fontnames``).
Base14_fontnames = _core.Base14_fontnames

# ``Tools`` / ``TOOLS`` is PyMuPDF's utility singleton (cache knobs, ids,
# version, warnings). Most methods are advisory no-ops in the pure-Rust core.
Tools = _core.Tools
TOOLS = _core.TOOLS


class Page:
    """One page of a :class:`Document` (PyMuPDF ``fitz.Page``)."""

    __slots__ = ("_page", "_parent")

    def __init__(
        self, core_page: "_core.Page", parent: "Document | None" = None
    ) -> None:
        self._page = core_page
        self._parent = parent

    @property
    def number(self) -> int:
        """The zero-based page index (PyMuPDF ``page.number``)."""
        return self._page.number

    @property
    def rect(self) -> Rect:
        """The page bound ``CropBox ∩ MediaBox`` (PyMuPDF ``page.rect``)."""
        return _rect(self._page.rect())

    def bound(self) -> Rect:
        """Alias for :attr:`rect` (PyMuPDF ``page.bound()``)."""
        return _rect(self._page.bound())

    @property
    def mediabox(self) -> Rect:
        """The effective ``/MediaBox`` (inherited)."""
        return _rect(self._page.mediabox())

    @property
    def cropbox(self) -> Rect:
        """The effective ``/CropBox`` (inherited, clipped to media box)."""
        return _rect(self._page.cropbox())

    @property
    def rotation(self) -> int:
        """The normalized rotation ∈ {0, 90, 180, 270} (PyMuPDF ``page.rotation``)."""
        return self._page.rotation()

    @property
    def artbox(self) -> Rect:
        """The effective ``/ArtBox`` (defaults to the crop box; PyMuPDF ``page.artbox``)."""
        return _rect(self._page.artbox())

    @property
    def bleedbox(self) -> Rect:
        """The effective ``/BleedBox`` (defaults to the crop box; PyMuPDF ``page.bleedbox``)."""
        return _rect(self._page.bleedbox())

    @property
    def trimbox(self) -> Rect:
        """The effective ``/TrimBox`` (defaults to the crop box; PyMuPDF ``page.trimbox``)."""
        return _rect(self._page.trimbox())

    @property
    def mediabox_size(self) -> Point:
        """The media-box ``(width, height)`` as a :class:`Point` (PyMuPDF ``page.mediabox_size``)."""
        mb = self._page.mediabox()
        return Point(mb[2] - mb[0], mb[3] - mb[1])

    @property
    def cropbox_position(self) -> Point:
        """The crop-box origin ``(x0, y0)`` as a :class:`Point` (PyMuPDF ``page.cropbox_position``)."""
        cb = self._page.cropbox()
        return Point(cb[0], cb[1])

    @property
    def transformation_matrix(self) -> Matrix:
        """The page-to-fitz transformation matrix (PyMuPDF ``page.transformation_matrix``)."""
        return Matrix(*self._page.transformation_matrix())

    @property
    def rotation_matrix(self) -> Matrix:
        """The page rotation matrix (PyMuPDF ``page.rotation_matrix``)."""
        return Matrix(*self._page.rotation_matrix())

    @property
    def derotation_matrix(self) -> Matrix:
        """The inverse rotation matrix (PyMuPDF ``page.derotation_matrix``)."""
        return Matrix(*self._page.derotation_matrix())

    @property
    def xref(self) -> int:
        """The page object's xref number (PyMuPDF ``page.xref``)."""
        return self._page.xref

    @property
    def parent(self) -> "Document | None":
        """The owning :class:`Document` (PyMuPDF ``page.parent``); ``page.parent is doc``."""
        return self._parent

    # --- text extraction (PRD §8.6 / §9.4) ---
    def get_textpage(self, flags: int | None = None, clip=None) -> TextPage:
        """Builds a reusable :class:`TextPage` (PyMuPDF ``page.get_textpage``)."""
        return TextPage(self._page.get_textpage(flags, _as_clip(clip)))

    def extend_textpage(self, tpage: TextPage, flags: int = 0, matrix=None) -> None:
        """Append this page to an existing text page, preserving its identity and rect.

        New content is transformed and clipped to the target; errors leave the
        target unchanged. Matrix values must be finite. Existing ordinary Page
        targets retain their legacy image visibility; recorded targets retain
        their creation flags. Each new segment uses its own ``flags``.
        """
        if not isinstance(tpage, TextPage):
            raise TypeError("tpage must be a TextPage")
        if self._parent is not None and self._parent.is_closed:
            raise ValueError("source document is closed")
        if matrix is None:
            matrix = Matrix(1, 0, 0, 1, 0, 0)
        elif not isinstance(matrix, Matrix):
            raise TypeError("matrix must be a Matrix or None")
        values = tuple(matrix)
        if not all(math.isfinite(value) for value in values):
            raise ValueError("matrix coefficients must be finite")
        replacement = self._page.extend_textpage(tpage._tp, flags, values)
        tpage._tp = replacement

    def get_textpage_ocr(
        self,
        flags: int = 3,
        language: str = "eng",
        dpi: int = 72,
        full: bool = True,
        tessdata: str | None = None,
        engine: str = "paddle",
    ) -> TextPage:
        """Builds an OCR :class:`TextPage` from the selected engine (PyMuPDF
        ``page.get_textpage_ocr``).

        Rasterizes the page at ``dpi``, recognizes it, and returns a
        :class:`TextPage` whose ``get_text`` / ``search_for`` work on the OCR
        result. ``full=False`` (image-region-only OCR) is not yet implemented and
        falls back to full-page OCR.

        ``engine`` selects the backend: ``"paddle"`` (default; pdfspine's
        pure-Rust PaddleOCR, stronger on mixed CJK+Latin text and requiring no
        external binary) or ``"tesseract"`` (the system Tesseract CLI kept for
        PyMuPDF compatibility, using ``language`` / ``tessdata``). ``tessdata``
        is ignored by PaddleOCR.
        Raises ``PdfUnsupportedError`` if the selected engine is unavailable.
        """
        if engine == "paddle":
            _ensure_ocr_models_env()
        return TextPage(
            self._page.get_textpage_ocr(flags, language, dpi, full, tessdata, engine)
        )

    def get_text(
        self,
        option: str = "text",
        *,
        clip=None,
        flags: int | None = None,
        textpage: TextPage | None = None,
        sort: bool = False,
        reading_order: Literal["auto", "engine", "coords", "layout"] | None = None,
        layout_options: Mapping[str, object] | None = None,
    ):
        """Extracts text (PyMuPDF ``page.get_text``).

        Returns the native object per ``option``: ``str`` for
        ``text``/``html``/``xhtml``/``xml``/``json``/``rawjson``;
        ``list[tuple]`` for ``blocks``/``words``; ``dict`` for
        ``dict``/``rawdict``. Reuses ``textpage`` when given; ``sort`` orders
        blocks by ``(y, x)``.

        ``option="layout"`` (pdfspine-original extension) returns
        layout-preserving text with default tolerances — see
        :meth:`get_text_layout` for the tunable form; ``sort`` is ignored
        because the output is always in visual order.

        ``reading_order`` (pdfspine-original extension; only for ``dict`` /
        ``rawdict`` / ``blocks``, any other ``option`` raises ``ValueError``)
        picks the block order the same way as :meth:`to_markdown`; when given,
        ``sort`` is ignored. ``None`` keeps the ``sort`` behaviour,
        ``"coords"`` is ``sort=True``, ``"engine"`` is ``sort=False`` (the
        engine XY-cut order). ``"layout"`` reorders the ``sort=False`` blocks
        by :meth:`find_layout` regions (``layout_options`` are
        ``OnnxOptions`` fields, ``ocr_if_no_text`` defaulting to ``False``):
        regions are read by XY-cut, lines keep engine order inside a region,
        lines in an ``abandon`` region (headers, footers, page numbers) are
        removed, and a block holds the lines of one region only. Every text
        block of ``dict`` / ``rawdict`` then carries ``"layout_region"``
        (``int``, the region number), ``"layout_label"`` (the region's
        normalized label such as ``"title"`` / ``"plain text"`` /
        ``"table"``, or ``"orphan"`` for lines in no region) and, for title
        regions, ``"layout_title"`` (the raw label, ``"doc_title"`` /
        ``"paragraph_title"``); heading levels are left to the caller.
        ``blocks`` keeps its tuple shape, in layout order. ``"auto"`` uses
        ``"layout"`` and falls back to ``"engine"`` on
        ``PdfUnsupportedError`` (ONNX runtime or model missing), remembering
        the fallback on the owning :class:`Document` so later pages do not
        retry; ``"layout"`` never falls back.
        """
        if reading_order is not None:
            if option not in ("dict", "rawdict", "blocks"):
                raise ValueError(
                    "reading_order is only supported for get_text('dict' / "
                    f"'rawdict' / 'blocks'), not {option!r}"
                )
            if reading_order not in ("auto", "engine", "coords", "layout"):
                raise ValueError(f"unknown reading_order {reading_order!r}")
            layout, order = self._reading_layout(
                reading_order, layout_options, remembered=True
            )
            if layout is not None:
                return self._layout_text(option, layout, clip, flags, textpage)
            sort = order == "coords"
        if option == "layout":
            return self.get_text_layout(clip=clip, flags=flags, textpage=textpage)
        tp = textpage._tp if textpage is not None else None
        return self._page.get_text(
            option, clip=_as_clip(clip), flags=flags, textpage=tp, sort=sort
        )

    def _reading_layout(
        self,
        order: str,
        layout_options: Mapping[str, object] | None,
        *,
        remembered: bool = False,
    ) -> tuple[list | None, str]:
        """The :meth:`find_layout` blocks for ``order`` (``None`` unless
        ``"layout"`` / ``"auto"``) and the order actually used. ``"auto"``
        falls back to ``"engine"`` on ``PdfUnsupportedError`` and records it
        on the owning document; with ``remembered`` a recorded fallback skips
        the probe."""
        if order not in ("layout", "auto"):
            return None, order
        doc = self._parent
        if remembered and order == "auto" and doc is not None:
            if doc._layout_unavailable:
                return None, "engine"
        vision = {"ocr_if_no_text": False, **(layout_options or {})}
        try:
            return self.find_layout(**vision), "layout"
        except PdfUnsupportedError:
            if order == "layout":
                raise
            if doc is not None:
                doc._layout_unavailable = True
            return None, "engine"

    def _layout_text(self, option: str, layout: list, clip, flags, textpage):
        """``get_text(option)`` regrouped by the layout regions (see
        :meth:`get_text`)."""
        tp = textpage._tp if textpage is not None else None
        source = "dict" if option == "blocks" else option
        if option == "blocks" and flags is None:
            flags = TEXTFLAGS_BLOCKS
        data = self._page.get_text(
            source, clip=_as_clip(clip), flags=flags, textpage=tp, sort=False
        )
        spans = []
        if option == "rawdict":
            # apply_layout reads span "text"; lend it from the chars.
            for block in data.get("blocks", ()):
                for line in block.get("lines", ()):
                    for span in line.get("spans", ()):
                        span["text"] = "".join(c["c"] for c in span.get("chars", ()))
                        spans.append(span)
        data = _apply_layout(data, layout, strategy=_LAYOUT_STRATEGY)
        for span in spans:
            del span["text"]
        for block in data["blocks"]:
            if "_region" not in block:
                continue
            region = block.pop("_region")
            block.pop("_heading_level", None)
            label = layout[region].label if region < len(layout) else "orphan"
            block["layout_region"] = region
            block["layout_label"] = label
            if label == "title":
                block["layout_title"] = layout[region].raw_label
        if option != "blocks":
            return data
        dehyphenate = bool(flags & TEXT_DEHYPHENATE)
        out = []
        for block in data["blocks"]:
            x0, y0, x1, y1 = (float(v) for v in block["bbox"])
            number = int(block["number"])
            if block.get("type") == 0:
                texts = [
                    "".join(span.get("text", "") for span in line.get("spans", ()))
                    for line in block.get("lines", ())
                ]
                text = ""
                for i, line_text in enumerate(texts):
                    if dehyphenate and i + 1 < len(texts) and line_text.endswith("-"):
                        text += line_text.rstrip("-")
                    else:
                        text += line_text + ("\n" if i + 1 < len(texts) else "")
                out.append((x0, y0, x1, y1, text + "\n", number, 0))
            elif block.get("type") == 1:
                marker = f"<image: {block.get('width', 0)}x{block.get('height', 0)}>\n"
                out.append((x0, y0, x1, y1, marker, number, 1))
        return out

    def get_text_layout(
        self,
        *,
        clip=None,
        flags: int | None = None,
        textpage: TextPage | None = None,
        y_tolerance: float = 3.0,
        char_width: float | None = None,
    ) -> str:
        """Layout-preserving plain text (pdfspine-original extension; also
        reachable as ``get_text("layout")``).

        Words (``get_text("words")``) are regrouped into visual lines with a
        *y tolerance*: a word joins the current line when its vertical center
        lies within ``y_tolerance`` points of the line's anchor, so the
        sub-point baseline jitter that makes an exact ``(y, x)`` sort split one
        visual line in two is absorbed. Lines are ordered top-to-bottom, words
        left-to-right, and each word is placed on a character grid whose cell
        is ``char_width`` points (``None`` = the median glyph width of the
        page), so columns stay aligned as space padding, like
        ``pdftotext -layout``. Vertical gaps wider than a typical line pitch
        become blank lines (at most two). Every line ends with ``"\\n"``; a page
        without words yields ``""``. ``clip`` limits the words to a rectangle
        (bbox intersection); ``flags``/``textpage`` are passed through.

        >>> import pdfspine
        >>> page = pdfspine.open().new_page(width=300, height=200)
        >>> n = page.insert_text((20, 50), "Item", fontsize=10)
        >>> n = page.insert_text((150, 50.4), "Price", fontsize=10)
        >>> text = page.get_text("layout")
        >>> text.count("\\n"), text.index("Price") > 20
        (1, True)
        """
        tp = textpage._tp if textpage is not None else None
        words = self._page.get_text(
            "words", clip=None, flags=flags, textpage=tp, sort=False
        )
        if clip is not None:
            cr = _rt(clip)
            words = [w for w in words if _intersects((w[0], w[1], w[2], w[3]), cr)]
        return _layout_text(words, y_tolerance=y_tolerance, char_width=char_width)

    def get_text_words(
        self, *, clip=None, flags: int | None = None, sort: bool = False
    ) -> list[tuple]:
        """Word tuples ``(x0, y0, x1, y1, word, block, line, word_no)`` (PyMuPDF
        ``page.get_text_words``). When ``clip`` is given, only words whose bbox
        intersects the clip are returned."""
        words = self._page.get_text(
            "words", clip=None, flags=flags, textpage=None, sort=sort
        )
        if clip is None:
            return words
        cr = _rt(clip)
        return [w for w in words if _intersects((w[0], w[1], w[2], w[3]), cr)]

    def get_text_blocks(
        self, *, clip=None, flags: int | None = None, sort: bool = False
    ) -> list[tuple]:
        """Block tuples ``(x0, y0, x1, y1, text, block_no, block_type)`` (PyMuPDF
        ``page.get_text_blocks``). ``clip`` filters by bbox intersection."""
        blocks = self._page.get_text(
            "blocks", clip=None, flags=flags, textpage=None, sort=sort
        )
        if clip is None:
            return blocks
        cr = _rt(clip)
        return [b for b in blocks if _intersects((b[0], b[1], b[2], b[3]), cr)]

    def get_textbox(self, rect, *, textpage: TextPage | None = None) -> str:
        """The text within ``rect`` (PyMuPDF ``page.get_textbox``). A word is
        included when its bbox intersects ``rect``; words are joined preserving
        line breaks."""
        cr = _rt(rect)
        words = self._page.get_text(
            "words", clip=None, flags=None, textpage=None, sort=False
        )
        sel = [w for w in words if _intersects((w[0], w[1], w[2], w[3]), cr)]
        # Group selected words by (block, line) preserving order, join with spaces;
        # separate lines with newlines.
        lines: list[str] = []
        cur_key = None
        cur: list[str] = []
        for w in sel:
            key = (w[5], w[6])
            if key != cur_key and cur:
                lines.append(" ".join(cur))
                cur = []
            cur_key = key
            cur.append(w[4])
        if cur:
            lines.append(" ".join(cur))
        return "\n".join(lines)

    def get_text_selection(self, p1, p2, clip=None) -> str:
        """The text between two points ``p1`` and ``p2`` (PyMuPDF
        ``page.get_text_selection``). Selects words whose bbox falls within the
        rectangle spanned by ``p1``/``p2`` (intersected with ``clip``)."""
        a = _pt(p1)
        b = _pt(p2)
        sel_rect = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
        if clip is not None:
            cr = _rt(clip)
            sel_rect = (
                max(sel_rect[0], cr[0]),
                max(sel_rect[1], cr[1]),
                min(sel_rect[2], cr[2]),
                min(sel_rect[3], cr[3]),
            )
        return self.get_textbox(sel_rect)

    @property
    def first_link(self) -> "Link | None":
        """The first link on the page, or ``None`` (PyMuPDF ``page.first_link``)."""
        core = self._page.first_link
        return Link(core, self) if core is not None else None

    def links(self, kinds=None) -> Iterator["Link"]:
        """Iterates the page's links as :class:`Link` objects (PyMuPDF
        ``page.links``). When ``kinds`` is given, only links of those kinds are
        yielded."""
        for core in self._page.link_objects():
            link = Link(core, self)
            if kinds is None or link.kind in kinds:
                yield link

    def search_for(
        self,
        needle: str,
        *,
        hit_max: int = 0,
        quads: bool = False,
        clip=None,
        flags: int | None = None,
        textpage: TextPage | None = None,
    ) -> list:
        """Searches for ``needle`` (PyMuPDF ``page.search_for``).

        Returns a list of :class:`Quad` (``quads=True``) or :class:`Rect`
        (default), each overlapping a hit.
        """
        tp = textpage._tp if textpage is not None else None
        hits = self._page.search_for(
            needle,
            hit_max=hit_max,
            quads=quads,
            clip=_as_clip(clip),
            flags=flags,
            textpage=tp,
        )
        if quads:
            return [_quad_from_corners(h) for h in hits]
        return [_rect_from_corners(h) for h in hits]

    # --- inventory (PRD §8.6) ---
    def get_fonts(self, full: bool = False) -> list[tuple]:
        """The page's fonts as PyMuPDF tuples (PyMuPDF ``page.get_fonts``)."""
        return self._page.get_fonts(full)

    def get_images(self, full: bool = False) -> list[tuple]:
        """The page's images as PyMuPDF tuples (PyMuPDF ``page.get_images``)."""
        return self._page.get_images(full)

    def get_paint_profile(self) -> _core.PaintProfile:
        """Return pdfspine's immutable strict paint/resource profile."""
        return self._page.get_paint_profile()

    def get_xobjects(self) -> list[tuple]:
        """The page's XObjects (PyMuPDF ``page.get_xobjects``).

        Each entry is ``(xref, name, type, bbox, matrix, referencer)`` where
        ``type`` is ``"Form"`` or ``"Image"``, ``bbox`` is a :class:`Rect`, and
        ``matrix`` is a :class:`Matrix`.
        """
        out = []
        for xref, name, kind, bbox, matrix, ref in self._page.get_xobjects():
            out.append((xref, name, kind, _rect(bbox), Matrix(*matrix), ref))
        return out

    def get_image_rects(self, *_args, **_kwargs) -> list[Rect]:
        """The page's image placements as :class:`Rect` (PyMuPDF
        ``page.get_image_rects``). One rectangle per painted image."""
        return [
            _rect(bbox) for _name, _inline, bbox, _w, _h in self._page.get_image_rects()
        ]

    def get_image_info(self, *_args, **_kwargs) -> list[dict]:
        """Per-image placement info dicts (PyMuPDF ``page.get_image_info``).

        Each dict carries ``number``, ``xref``, ``name``, ``bbox`` (:class:`Rect`),
        ``width``, ``height``, ``bpc``, ``colorspace``/``cs-name``, and ``filter``.
        """
        out = []
        for info in self._page.get_image_info():
            info = dict(info)
            info["bbox"] = _rect(info["bbox"])
            out.append(info)
        return out

    def get_image_bbox(self, name_or_xref, *_args, **_kwargs) -> Rect:
        """The :class:`Rect` bbox of the image identified by ``name_or_xref``
        (PyMuPDF ``page.get_image_bbox``). Accepts a resource name, an xref int,
        or a ``get_images`` tuple. Returns an empty :class:`Rect` if not found."""
        if isinstance(name_or_xref, (tuple, list)) and name_or_xref:
            # A get_images() tuple: PyMuPDF accepts the whole entry; use its name
            # (index 7) when present, else its xref (index 0).
            key = (
                name_or_xref[7]
                if len(name_or_xref) > 7 and name_or_xref[7]
                else name_or_xref[0]
            )
        else:
            key = name_or_xref
        bbox = self._page.get_image_bbox(str(key))
        return _rect(bbox) if bbox is not None else Rect(0, 0, 0, 0)

    def get_contents(self) -> list[int]:
        """The object numbers of the page's content streams (PyMuPDF
        ``page.get_contents``)."""
        return self._page.get_contents()

    def read_contents(self) -> bytes:
        """The decoded, concatenated content-stream bytes (PyMuPDF
        ``page.read_contents``)."""
        return self._page.read_contents()

    def set_contents(self, xref: int) -> None:
        """Points the page's ``/Contents`` at the stream object ``xref`` (PyMuPDF
        ``page.set_contents``). ``xref`` must be an existing stream object."""
        self._page.set_contents(int(xref))

    @property
    def language(self) -> str | None:
        """The page's ``/Lang`` (PyMuPDF ``page.language``), read inheritably, or
        ``None`` when no ``/Lang`` is set."""
        return self._page.language

    def set_language(self, language: str | None = None) -> None:
        """Sets the page's ``/Lang`` (PyMuPDF ``page.set_language``). The tag is
        normalized to MuPDF's compact ISO-639 form; ``None`` / an empty / invalid
        tag removes ``/Lang``."""
        self._page.set_language(language)

    def clean_contents(self, *args, **kwargs) -> None:
        """Consolidates ``/Contents`` into a single stream (PyMuPDF
        ``page.clean_contents``)."""
        self._page.clean_contents(*args, **kwargs)

    def wrap_contents(self) -> None:
        """Wraps the page content in a balanced ``q … Q`` (PyMuPDF
        ``page.wrap_contents``)."""
        self._page.wrap_contents()

    @property
    def is_wrapped(self) -> bool:
        """Whether ``/Contents`` is already in a balanced graphics state (PyMuPDF
        ``page.is_wrapped``).

        ``True`` once the content's ``q``/``Q`` operators are balanced — i.e. a
        prior :meth:`wrap_contents` (or an empty page), so a later append starts
        from the default graphics state.
        """
        return _is_content_wrapped(self.read_contents())

    def delete_image(self, name_or_xref, *_args, **_kwargs) -> None:
        """Deletes an image XObject by resource name or xref, replacing it with a
        transparent stub (PyMuPDF ``page.delete_image``)."""
        self._page.delete_image(str(name_or_xref))

    def replace_image(
        self, name_or_xref, *, filename=None, stream=None, pixmap=None, **_kwargs
    ) -> None:
        """Replaces an image XObject (by name or xref) with a new JPEG, keeping
        the existing placement (PyMuPDF ``page.replace_image``).

        Provide the new image via ``stream=`` (JPEG bytes) or ``filename=`` (a
        path to a JPEG file).
        """
        if stream is None and filename is not None:
            with builtins.open(os.fspath(filename), "rb") as fh:
                stream = fh.read()
        if stream is None:
            raise ValueError("replace_image requires stream= or filename= (JPEG)")
        self._page.replace_image(str(name_or_xref), stream=bytes(stream))

    def set_oc(self, oc: int) -> None:
        """Binds the page's content to an optional-content group (PyMuPDF
        ``page.set_oc``); ``0`` clears the binding."""
        self._page.set_oc(int(oc))

    def get_oc(self) -> int:
        """The xref of the optional-content group bound to this page, or ``0``
        (PyMuPDF ``page.get_oc``)."""
        return self._page.get_oc()

    def get_texttrace(self) -> list[dict]:
        """The low-level per-glyph text trace (PyMuPDF ``page.get_texttrace``):
        a list of span dicts, each with style metadata and a ``chars`` list of
        ``(ucs, gid, origin, bbox)`` tuples."""
        return self._page.get_texttrace()

    def get_bboxlog(self, *args, **kwargs) -> list[tuple]:
        """The page's bbox paint log (PyMuPDF ``page.get_bboxlog``): a list of
        ``(op, bbox)`` tuples in reading order."""
        return self._page.get_bboxlog(*args, **kwargs)

    def show_pdf_page(
        self, rect, src: "Document", pno: int = 0, *_args, oc: int = 0, **_kwargs
    ) -> str:
        """Places ``src``'s page ``pno`` onto this page as a Form XObject filling
        ``rect`` (PyMuPDF ``page.show_pdf_page``). Returns the XObject name. A
        non-zero ``oc`` (an OCG / OCMD xref) becomes the form's ``/OC``."""
        return self._page.show_pdf_page(_rt(rect), src._doc, int(pno), oc=int(oc))

    # --- get_pixmap (PRD §3.3 / §8.10) ---
    def get_pixmap(
        self,
        *,
        matrix=None,
        dpi: int | None = None,
        colorspace=None,
        alpha: bool = False,
        clip=None,
    ) -> Pixmap:
        """Renders the page to a :class:`Pixmap` (PyMuPDF ``page.get_pixmap``).

        Renders **any** page (PRD §8.11): image-only pages take a fast
        native-raster path; vector / text / mixed pages are rasterized full-page
        (text, fills, strokes, images, clips, axial/radial shadings).

        ``matrix`` (a :class:`~pdfspine.Matrix` / 6-sequence) or ``dpi`` set the
        output resolution; ``colorspace`` selects Gray/RGB/CMYK; ``alpha`` adds
        an alpha channel; ``clip`` is a device-space sub-rectangle.
        """
        mtx = None
        if matrix is not None:
            m = tuple(float(v) for v in matrix)
            if len(m) != 6:
                raise ValueError("matrix must be a 6-sequence (a, b, c, d, e, f)")
            mtx = m
        cs = colorspace.n if hasattr(colorspace, "n") else colorspace
        return self._page.get_pixmap(
            matrix=mtx,
            dpi=dpi,
            colorspace=cs,
            alpha=alpha,
            clip=_as_clip(clip),
        )

    def run(self, dw, m) -> None:
        """Replay into pdfspine.ReplayDevice (not a native MuPDF device)."""
        if self._parent is not None and self._parent.is_closed:
            raise ValueError("source document is closed")
        return self.get_displaylist().run(dw, m, None)

    def get_displaylist(self, annots: bool = True) -> "DisplayList":
        """Records the page's drawcalls into a :class:`DisplayList` (PyMuPDF
        ``page.get_displaylist``). Replay with ``dl.get_pixmap(...)``."""
        return self._page.get_displaylist(bool(annots))

    @property
    def is_image_only(self) -> bool:
        """Whether the page is image-only (in scope for ``get_pixmap``)."""
        return self._page.is_image_only

    def get_text_layer_profile(self) -> dict:
        """pdfspine 扩展：宽容地判断页面文本层是否可用、是否需要 OCR。

        与严格白名单语义的 :attr:`is_image_only`（服务渲染快速路径）不同，本方法
        容忍扫描页上的裁剪路径、页码文字等杂质。返回 dict：

        - ``text_chars``：文本层非空白字符数（含隐形 Tr3 文本）；
        - ``image_coverage``：图像 bbox 并集面积 / 页面面积，裁到页面内，0..1；
        - ``drawing_count``：矢量路径数（``get_drawings`` 条目数）；
        - ``garbled_ratio``：非空白字符中不可解码字符的占比，0..1，无文本为 0.0。
          不可解码 = U+FFFD（含 ``.notdef`` / 无 Unicode 映射的字形）、私用区
          U+E000–F8FF 与补充私用区、孤立代理项、非空白的 C0 / C1
          控制字符；
        - ``kind``：``"text"`` / ``"scan"`` / ``"mixed"`` / ``"garbled"`` /
          ``"vector"`` / ``"blank"``；``"garbled"`` 指文本层够长（>= 20 字符）
          但 ``garbled_ratio >= GARBLED_RATIO_THRESHOLD``（典型：CID 字体缺
          ``/ToUnicode``）；``"vector"`` 指文字已转曲线的纯矢量页（文本不足 20
          字符且路径数 >= ``VECTOR_TEXT_MIN_DRAWINGS``）；
        - ``needs_ocr``：``kind`` 为 ``"scan"`` / ``"mixed"`` / ``"garbled"`` /
          ``"vector"`` 时为 ``True``。

        判定顺序：先 scan / mixed（是不是扫描图），再 garbled（文本层是否可信），
        再 vector / blank / text。阈值见模块常量 ``TEXT_LAYER_MIN_CHARS`` /
        ``SCAN_IMAGE_COVERAGE`` / ``MIXED_MAX_CHARS`` / ``GARBLED_RATIO_THRESHOLD``
        / ``VECTOR_TEXT_MIN_DRAWINGS``。无文本无图且路径很少的页面判 ``"blank"``。
        """
        text = self.get_text("text")
        text_chars = sum(1 for ch in text if not ch.isspace())
        garbled_ratio = _garbled_ratio(text)
        page = self.rect
        page_area = page.width * page.height
        clipped = [
            (
                max(x0, page.x0),
                max(y0, page.y0),
                min(x1, page.x1),
                min(y1, page.y1),
            )
            for _name, _inline, (x0, y0, x1, y1), _w, _h in self._page.get_image_rects()
        ]
        coverage = _union_area(clipped) / page_area if page_area > 0 else 0.0
        coverage = min(max(coverage, 0.0), 1.0)
        drawing_count = len(self._page.get_drawings())

        if self.is_image_only or (
            text_chars < TEXT_LAYER_MIN_CHARS and coverage >= SCAN_IMAGE_COVERAGE
        ):
            kind = "scan"
        elif text_chars < MIXED_MAX_CHARS and coverage >= SCAN_IMAGE_COVERAGE:
            kind = "mixed"
        elif (
            text_chars >= TEXT_LAYER_MIN_CHARS
            and garbled_ratio >= GARBLED_RATIO_THRESHOLD
        ):
            kind = "garbled"
        elif (
            text_chars < TEXT_LAYER_MIN_CHARS
            and drawing_count >= VECTOR_TEXT_MIN_DRAWINGS
        ):
            kind = "vector"
        elif text_chars == 0 and coverage == 0.0:
            kind = "blank"
        else:
            kind = "text"
        return {
            "text_chars": text_chars,
            "image_coverage": coverage,
            "drawing_count": drawing_count,
            "garbled_ratio": garbled_ratio,
            "kind": kind,
            "needs_ocr": kind in ("scan", "mixed", "garbled", "vector"),
        }

    # --- table detection (PRD §7, M7) ---
    def find_tables(
        self,
        *,
        strategy: str = "lines",
        backend: str | None = None,
        vision_options: Mapping[str, object] | None = None,
        line_max_thickness: float = 3.0,
        snap_tolerance: float = 3.0,
        min_line_length: float = 3.0,
        clip=None,
        **_ignored,
    ) -> "TableFinder":
        """Detects the tables on this page (PyMuPDF ``page.find_tables``).

        ``strategy`` is ``"lines"`` (default), ``"lines_strict"``, ``"text"``
        or pdfspine's opt-in ``"vision"`` extension. Vision uses Microsoft
        Table Transformer (``backend="tatr"``, the default) or the ONNX
        PP-DocLayout + SLANet-plus pair (``backend="onnx"``), with model
        options in ``vision_options``. The optional runtimes are installed with
        ``pip install 'pdfspine[tatr]'`` / ``'pdfspine[onnx]'``; weights are
        never bundled (TATR: pinned Hugging Face cache; ONNX:
        ``PDFSPINE_ONNX_MODELS``).

        PyMuPDF's ``vertical_strategy``/``horizontal_strategy`` kwargs are
        accepted: a single non-default value selects that strategy. Returns a
        :class:`TableFinder` (iterable; ``.tables`` is the list).
        """
        normalized_strategy = str(strategy).casefold()
        normalized_backend = None if backend is None else str(backend).casefold()
        vision_requested = (
            normalized_strategy in {"vision", "tatr"} or normalized_backend is not None
        )
        if vision_requested:
            if normalized_backend not in {None, "tatr", "onnx"}:
                raise PdfUnsupportedError(
                    f"unsupported vision table backend {backend!r}; "
                    "expected 'tatr' or 'onnx'"
                )
            if normalized_backend == "onnx":
                from ._onnx import find_tables as _find_onnx_tables

                return TableFinder(
                    _find_onnx_tables(self, clip=clip, options=vision_options)
                )
            from ._tatr import find_tables as _find_vision_tables

            return TableFinder(
                _find_vision_tables(
                    self,
                    clip=clip,
                    options=vision_options,
                )
            )
        if vision_options is not None:
            raise TypeError(
                "vision_options requires strategy='vision' or backend='tatr'/'onnx'"
            )
        # PyMuPDF passes vertical_strategy / horizontal_strategy; honor either.
        vs = _ignored.get("vertical_strategy")
        hs = _ignored.get("horizontal_strategy")
        for cand in (vs, hs):
            if cand:
                strategy = str(cand)
                break
        return TableFinder(
            self._page.find_tables(
                strategy=strategy,
                line_max_thickness=float(line_max_thickness),
                snap_tolerance=float(snap_tolerance),
                min_line_length=float(min_line_length),
            )
        )

    # --- ONNX layout analysis (pdfspine extra; not in PyMuPDF) ---
    def find_layout(self, **vision_options) -> list:
        """Detect layout regions (titles, paragraphs, tables, figures,
        captions, headers/footers) with the opt-in ONNX PP-DocLayout model.

        Returns a list of :class:`pdfspine.LayoutBlock` in reading order, with
        ``bbox`` in page points. Keyword arguments are
        :class:`pdfspine.OnnxOptions` fields (``layout_model``,
        ``layout_variant``, ``providers``, ``layout_threshold``, ``dpi``, ...).
        Requires ``pip install 'pdfspine[onnx]'`` and the model file under
        ``PDFSPINE_ONNX_MODELS``.
        """
        from ._onnx import find_layout as _find_layout

        return _find_layout(self, options=vision_options or None)

    def get_layout_html(self, **vision_options) -> str:
        """Render this page as semantic HTML (headings, paragraphs, captions,
        ``<table>`` with ``rowspan``/``colspan``, ``<figure>`` placeholders)
        using the ONNX layout + table models for geometry only.

        On a page with a text layer every character comes from it and no OCR is
        performed; a page with no text layer is OCR'd automatically when
        ``ocr_if_no_text=True`` (the default; see ``ocr_engine`` /
        ``ocr_language``).
        Keyword arguments are :class:`pdfspine.OnnxOptions` fields.
        """
        from ._onnx import get_layout_html as _get_layout_html

        return _get_layout_html(self, options=vision_options or None)

    def find_image_tables(
        self,
        *,
        engine: str = "paddle",
        dpi: int = 150,
        language: str = "eng",
        min_confidence: float = 0.0,
        row_gap_ratio: float = 0.5,
        col_gap_ratio: float = 0.7,
    ) -> list[ImageTable]:
        """Reconstruct tables that live **inside a raster image** on this page
        (scanned / image-only, no text layer, no vector rulings) into a
        structured grid, preserving everything per cell: text, bbox, background
        color, text color, and OCR confidence (pdfspine extra; not in PyMuPDF).

        This is the opt-in, high-fidelity path: the default
        :meth:`find_tables` reads vector rulings / the text layer and returns
        nothing for an image table. Call this when you need the full per-cell
        raster detail back.

        ``engine`` must be ``"paddle"`` — the local, deterministic pure-Rust
        PaddleOCR engine, compiled into the default wheel; its PP-OCRv5 models
        are installed automatically with pdfspine via the ``ocrspine-models``
        dependency. A lean / source build needs the ``ocr`` feature
        (``maturin develop --features ocr``); without it, or with any other
        engine, this raises :class:`PdfUnsupportedError`. ``dpi`` is the render
        resolution (higher is sharper for OCR but slower); ``min_confidence``
        drops low-confidence OCR words before gridding; ``row_gap_ratio`` /
        ``col_gap_ratio`` tune the row/column clustering.

        Returns a list of :class:`ImageTable` (at most one in v1); an empty list
        when no table is recovered.
        """
        if engine == "paddle":
            _ensure_ocr_models_env()
        cores = self._page.find_image_tables(
            engine=engine,
            dpi=int(dpi),
            language=language,
            min_confidence=float(min_confidence),
            row_gap_ratio=float(row_gap_ratio),
            col_gap_ratio=float(col_gap_ratio),
        )
        return [ImageTable(t) for t in cores]

    # --- SVG export (PRD §7, M7) ---
    def get_svg_image(
        self, matrix=None, *, text_as_path: bool = True, **_ignored
    ) -> str:
        """Renders this page to a standalone SVG document string (PyMuPDF
        ``page.get_svg_image``).

        ``matrix`` is an optional :class:`Matrix` / 6-sequence page-space
        transform. PyMuPDF's ``text_as_path`` kwarg is accepted and ignored.
        """
        mtx = None
        if matrix is not None:
            m = tuple(float(v) for v in matrix)
            if len(m) != 6:
                raise ValueError("matrix must be a 6-sequence (a, b, c, d, e, f)")
            mtx = m
        return self._page.get_svg_image(matrix=mtx)

    # --- links / labels / rotation (PRD §8.9) ---
    def get_links(self) -> list[dict]:
        """The page's link annotations (PyMuPDF ``page.get_links``).

        Each link is a dict with ``kind`` (0 none / 1 goto / 2 uri), ``from``
        (a :class:`Rect`), and ``uri``/``page`` as applicable, plus ``xref``.
        """
        out = []
        for link in self._page.get_links():
            link = dict(link)
            if "from" in link:
                link["from"] = _rect(link["from"])
            out.append(link)
        return out

    def insert_link(self, link: dict) -> None:
        """Inserts a link annotation (PyMuPDF ``page.insert_link``).

        ``link`` is a dict with ``kind`` (1 goto / 2 uri), ``from`` (a rect or
        4-sequence) and ``uri`` or ``page``.
        """
        spec = dict(link)
        if "from" in spec:
            fr = spec["from"]
            spec["from"] = (float(fr[0]), float(fr[1]), float(fr[2]), float(fr[3]))
        self._page.insert_link(spec)

    def delete_link(self, link: dict) -> None:
        """Deletes a link annotation by its ``xref`` (PyMuPDF ``page.delete_link``)."""
        self._page.delete_link(int(link["xref"]))

    def load_links(self) -> "Link | None":
        """The first link on the page, or ``None`` (PyMuPDF ``page.load_links``).

        PyMuPDF's ``load_links`` returns the first :class:`Link`; the remaining
        links are reachable via its :attr:`Link.next` chain. Equivalent to
        :attr:`first_link`.
        """
        return self.first_link

    def update_link(self, link: dict) -> None:
        """Updates an existing link annotation in place (PyMuPDF ``page.update_link``).

        ``link`` is a ``get_links`` dict carrying the link's ``xref`` plus the new
        ``kind``/``from``/``uri``/``page`` values. Implemented as a delete of the
        old link by xref followed by re-insertion of the new spec.
        """
        self.delete_link(link)
        self.insert_link(link)

    # --- typed page content (pdfspine-original extension) ---
    def content_blocks(
        self,
        sort: bool = True,
        *,
        reading_order: Literal["auto", "engine", "coords", "layout"] | None = None,
        layout_options: Mapping[str, object] | None = None,
    ) -> tuple["TextBlock | ImageBlock", ...]:
        """The page's content as typed blocks (pdfspine-original extension).

        Converts the ``get_text("dict", sort=sort)`` block sequence into value
        objects, preserving its order: a ``type == 0`` block becomes a
        :class:`~pdfspine.models.TextBlock` (span texts concatenated per line,
        lines joined with newlines), a ``type == 1`` block becomes an
        :class:`~pdfspine.models.ImageBlock` keeping the original encoded
        image bytes and extension untouched (no OCR, no re-encoding);
        :attr:`~pdfspine.models.ImageBlock.image` is ``None`` when the payload
        is unavailable. Blocks of any other type are skipped.

        ``reading_order`` / ``layout_options`` are passed to
        :meth:`get_text` (``sort`` is ignored when ``reading_order`` is
        given); with ``"layout"`` (or ``"auto"`` when the model is available)
        each :class:`~pdfspine.models.TextBlock` carries ``layout_region``,
        ``layout_label`` and ``layout_title`` from the block's public keys
        (``None`` otherwise).

        >>> import pdfspine
        >>> page = pdfspine.open().new_page(width=300, height=200)
        >>> lines = page.insert_text((50, 100), "Hello", fontsize=12)
        >>> [type(block).__name__ for block in page.content_blocks()]
        ['TextBlock']
        >>> page.content_blocks()[0].text
        'Hello'
        """
        blocks: list[TextBlock | ImageBlock] = []
        data = self.get_text(
            "dict",
            sort=sort,
            reading_order=reading_order,
            layout_options=layout_options,
        )
        for block in data["blocks"]:
            block_type = block.get("type")
            bbox = _rect(_rt(block["bbox"]))
            if block_type == 0:
                text = "\n".join(
                    "".join(span.get("text", "") for span in line.get("spans", ()))
                    for line in block.get("lines", ())
                )
                blocks.append(
                    TextBlock(
                        number=int(block["number"]),
                        bbox=bbox,
                        text=text,
                        layout_region=block.get("layout_region"),
                        layout_label=block.get("layout_label"),
                        layout_title=block.get("layout_title"),
                    )
                )
            elif block_type == 1:
                payload = block.get("image")
                blocks.append(
                    ImageBlock(
                        number=int(block["number"]),
                        bbox=bbox,
                        width=int(block.get("width", 0)),
                        height=int(block.get("height", 0)),
                        ext=str(block.get("ext", "")),
                        image=bytes(payload) if payload else None,
                    )
                )
        return tuple(blocks)

    def _markdown_source(
        self,
        clip,
        options: MarkdownOptions,
        layout_options: Mapping[str, object] | None = None,
        *,
        order: str | None = None,
    ) -> tuple[dict, list[TableRegion], str]:
        """The ``dict`` data (reading order), detected tables and the
        reading order actually used (``"coords"`` / ``"engine"`` /
        ``"layout"``) feeding :meth:`to_markdown`. ``order`` overrides
        ``options.reading_order``; ``"auto"`` falls back to ``"engine"`` only
        on ``PdfUnsupportedError`` from :meth:`find_layout`. Image payloads
        are dropped to keep the data light; image blocks themselves are kept
        only when placeholders are requested. With ``options.ocr == "auto"``
        a page whose text layer ``needs_ocr`` is read from a PaddleOCR text
        page instead."""
        layout, order = self._reading_layout(
            order or options.reading_order, layout_options
        )
        flags = TEXTFLAGS_DICT
        if not options.images:
            flags &= ~TEXT_PRESERVE_IMAGES
        textpage = None
        if options.ocr == "auto" and self.get_text_layer_profile()["needs_ocr"]:
            textpage = self.get_textpage_ocr(dpi=options.ocr_dpi, engine="paddle")
        data = self.get_text(
            "dict", clip=clip, flags=flags, textpage=textpage, sort=order == "coords"
        )
        # The dict is already clipped per character; the bbox filters below
        # stay as an idempotent guard.
        cr = _rt(clip) if clip is not None else None
        blocks = []
        for block in data.get("blocks", ()):
            if cr is not None and not _intersects(_rt(block["bbox"]), cr):
                continue
            if block.get("type") == 1:
                block["image"] = None
            elif cr is not None:
                block["lines"] = [
                    line
                    for line in block.get("lines", ())
                    if _intersects(_rt(line["bbox"]), cr)
                ]
            blocks.append(block)
        data["blocks"] = blocks
        if layout is not None:
            data = _apply_layout(data, layout, strategy=_LAYOUT_STRATEGY)
        regions: list[TableRegion] = []
        if options.tables:
            px0, py0, px1, py1 = cr if cr is not None else _rt(self.rect)
            page_area = abs(px1 - px0) * abs(py1 - py0)
            for table in self.find_tables(strategy=options.table_strategy, clip=clip):
                bbox = _rt(table.bbox)
                if table_is_plausible(bbox, table.extract(), page_area):
                    rendered = (
                        table.to_html()
                        if options.table_format == "html"
                        else table.to_markdown()
                    )
                    regions.append(TableRegion(bbox, rendered))
        return data, regions, order

    def to_markdown(
        self,
        *,
        clip=None,
        tables: bool = True,
        table_strategy: str = "lines",
        heading_levels: int = 3,
        heading_ratio: float = 1.15,
        bold_headings: bool = True,
        emphasis: bool = True,
        images: bool = False,
        table_format: Literal["gfm", "html"] = "gfm",
        ocr: Literal["never", "auto"] = "never",
        ocr_dpi: int = 150,
        reading_order: Literal["auto", "engine", "coords", "layout"] = "auto",
        layout_options: Mapping[str, object] | None = None,
    ) -> str:
        """The page as Markdown for RAG / LLM pipelines (pdfspine-original
        extension).

        Walks ``get_text("dict")`` in the order chosen by ``reading_order``
        and renders:

        * **Headings** — font sizes are clustered to the nearest half point;
          the class carrying the most characters is the *body size*. Every
          distinct size at or above ``body_size * heading_ratio`` becomes a
          heading level, largest first, capped at ``heading_levels`` (deeper
          sizes share the last level). With ``bold_headings``, a block whose
          leading lines are all bold at body size, at most two lines / fifteen
          words and not ending in ``.``/``;``/``,`` becomes the next-deeper
          level. Heading candidates that read like paragraphs — over thirty
          words, several lines ending with a period, or fewer than three
          alphanumeric characters — stay body text.
        * **Paragraphs** — the lines of a block joined by spaces (soft
          hyphenation mended), one paragraph per line of output, blank lines
          between blocks. Lines opening with a Markdown block marker are
          escaped.
        * **Lists** — lines starting with a bullet glyph (``•`` ``◦`` ``▪``
          ``–`` ``-`` ``*`` …) become ``- item``, ``1.``/``1)`` become
          ``1. item``, letter/roman labels become ``- (a) item``; wrapped
          continuation lines join their item and indentation (relative to the
          first item, in steps of 1.5 × body size) nests up to four levels.
        * **Tables** — with ``tables=True`` every table found by
          :meth:`find_tables` (``table_strategy``; ``"lines"`` by default) is
          rendered through :meth:`Table.to_markdown` (``table_format="gfm"``,
          the default) or :meth:`Table.to_html` (``table_format="html"``,
          lossless ``rowspan`` / ``colspan``) and replaces the text lines
          inside its bbox at the point of the first such line. Grids
          that are not tables — covering nearly the whole page, with fewer
          than two filled cells, or holding a cell of running prose (over 500
          characters) — are ignored and their text stays in the flow.
        * **Inline styles** — with ``emphasis``, bold spans become
          ``**bold**``, italic ``_italic_``, monospace ```code```; a block
          set entirely in a monospace font becomes a fenced code block.
        * **Images** — skipped unless ``images=True``, which emits
          ``![image](page-N-image-K.ext)`` placeholders (nothing is written to
          disk).

        ``clip`` restricts extraction to a rectangle (handy for cutting running
        headers and footers). Returns ``""`` for a page without content;
        otherwise the text ends with a single newline.

        ``ocr="never"`` (default) only reads the existing text layer, so a
        scanned page yields ``""``. ``ocr="auto"`` checks
        :meth:`get_text_layer_profile` and, when it reports ``needs_ocr``
        (``scan`` / ``mixed`` / ``garbled`` / ``vector``), renders from
        :meth:`get_textpage_ocr` with ``engine="paddle"`` at ``ocr_dpi``
        instead: the OCR text page *replaces* the page's text layer (even for
        ``mixed`` pages — the two are not merged). Table detection still reads
        the native page. OCR errors (e.g. ``PdfUnsupportedError`` when the
        engine is unavailable) propagate; they are not swallowed.

        ``reading_order`` picks the block order:

        * ``"engine"`` — ``get_text("dict", sort=False)``: the engine's
          column-aware XY-cut order (the 0.12.1 behaviour).
        * ``"coords"`` — ``sort=True``: the PyMuPDF ``(y0, x0)`` re-sort,
          which interleaves side-by-side columns (the 0.12.0 behaviour).
        * ``"layout"`` — regions from :meth:`find_layout` (the opt-in ONNX
          PP-DocLayout model): each line goes to the smallest region holding
          its center (an ``abandon`` region — running headers, footers, page
          numbers — drops it); regions are read in recursive XY-cut order of
          their boxes, lines inside a region in engine order; lines in no
          region follow the region of the previous line in engine order.
          Lines in a ``title`` region are headings: the size-rule level, else
          1 (``doc_title``) or the bold-heading level (``paragraph_title``).
          A title region never joins its neighbours. ``layout_options``
          are :class:`pdfspine.OnnxOptions` fields passed to
          :meth:`find_layout` (``ocr_if_no_text`` defaults to ``False``).
          A missing ONNX runtime or model raises ``PdfUnsupportedError``.
        * ``"auto"`` (default) — ``"layout"`` when the ONNX runtime and model
          are available, else ``"engine"``: only ``PdfUnsupportedError``
          from :meth:`find_layout` triggers the fallback, other errors
          propagate. :meth:`Document.to_markdown` probes once — after the
          first page falls back, the remaining pages use ``"engine"``
          directly.

        >>> import pdfspine
        >>> page = pdfspine.open().new_page(width=300, height=200)
        >>> n = page.insert_text((20, 40), "Title", fontname="hebo", fontsize=18)
        >>> n = page.insert_text((20, 70), "Body text.", fontsize=11)
        >>> print(page.to_markdown())
        # Title
        <BLANKLINE>
        Body text.
        <BLANKLINE>
        """
        options = MarkdownOptions(
            tables=tables,
            table_strategy=table_strategy,
            heading_levels=heading_levels,
            heading_ratio=heading_ratio,
            bold_headings=bold_headings,
            emphasis=emphasis,
            images=images,
            table_format=table_format,
            ocr=ocr,
            ocr_dpi=ocr_dpi,
            reading_order=reading_order,
        )
        data, regions, _ = self._markdown_source(clip, options, layout_options)
        scale = compute_heading_scale([data], options)
        return render_page(data, regions, scale, options, page_number=self.number)

    def link_annotations(self) -> tuple[LinkAnnotation, ...]:
        """The page's external-URI links, typed (pdfspine-original extension).

        Filters :meth:`get_links` down to links carrying a non-empty external
        URI (``kind == 2`` / ``LINK_URI``): internal GoTo/named destinations
        are not returned, and entries with an empty URI or a malformed
        ``from`` rectangle are skipped (tolerant-parse convention — this never
        raises on odd link data). Named ``link_annotations`` — not ``links``
        — because :meth:`links` is the PyMuPDF-compatible :class:`Link`
        iterator, which keeps its fitz semantics unchanged.

        >>> import pdfspine
        >>> page = pdfspine.open().new_page(width=300, height=200)
        >>> page.insert_link(
        ...     {"kind": 2, "from": (10, 10, 60, 30), "uri": "https://example.org"}
        ... )
        >>> page.link_annotations()
        (LinkAnnotation(uri='https://example.org', rect=Rect(10.0, 10.0, 60.0, 30.0)),)
        """
        out: list[LinkAnnotation] = []
        for link in self.get_links():
            if link.get("kind") != 2:
                continue
            uri = link.get("uri")
            if not uri:
                continue
            try:
                rect = _rect(_rt(link["from"]))
            except (KeyError, TypeError, IndexError, ValueError):
                continue
            out.append(LinkAnnotation(uri=str(uri), rect=rect))
        return tuple(out)

    def text_in_rect(self, rect, *, sort: str = "visual") -> str:
        """Text of the spans centered inside ``rect``, in visual order
        (pdfspine-original extension).

        Walks the text spans of ``get_text("dict")`` (image blocks are
        ignored) and selects a span when its bbox center point lies inside
        ``rect`` (a :class:`Rect` or any 4-sequence). Selected spans are
        regrouped into visual lines — a span joins a line when its vertical
        center falls inside the line's y-band — so label text reads correctly
        even when ``Table.extract()`` (or the block order) does not: lines are
        ordered by ``(y0, x0)`` and joined with newlines; spans within a line
        are ordered by ``x0`` and concatenated, inserting a single space when
        a clear horizontal gap (more than a quarter of the span's font size,
        at least 1 pt) separates two neighbors. Whitespace is compressed: runs
        collapse to single spaces, line edges are stripped and empty lines
        dropped. ``sort`` selects the ordering strategy; only ``"visual"``
        (the default) is supported and any other value raises ``ValueError``.

        >>> import pdfspine
        >>> page = pdfspine.open().new_page(width=300, height=200)
        >>> lines = page.insert_text((50, 100), "Hello", fontsize=12)
        >>> page.text_in_rect(pdfspine.Rect(0, 80, 300, 120))
        'Hello'
        >>> page.text_in_rect(pdfspine.Rect(0, 0, 300, 50))
        ''
        """
        if sort != "visual":
            raise ValueError(
                f"text_in_rect: unsupported sort mode {sort!r} (only 'visual')"
            )
        rx0, ry0, rx1, ry1 = _rt(rect)
        if rx1 < rx0:
            rx0, rx1 = rx1, rx0
        if ry1 < ry0:
            ry0, ry1 = ry1, ry0

        # (y0, x0, x1, y1, text, size) per selected span.
        selected: list[tuple[float, float, float, float, str, float]] = []
        for block in self.get_text("dict")["blocks"]:
            if block.get("type") != 0:
                continue
            for line in block.get("lines", ()):
                for span in line.get("spans", ()):
                    text = span.get("text", "")
                    bbox = span.get("bbox")
                    if not text or bbox is None:
                        continue
                    x0, y0, x1, y1 = (float(v) for v in bbox)
                    cx = (x0 + x1) / 2.0
                    cy = (y0 + y1) / 2.0
                    if rx0 <= cx <= rx1 and ry0 <= cy <= ry1:
                        size = float(span.get("size", 0.0) or 0.0)
                        selected.append((y0, x0, x1, y1, text, size))
        selected.sort(key=lambda s: (s[0], s[1]))

        # Regroup into visual lines: a span belongs to a line when its
        # vertical center falls inside the line's growing y-band.
        bands: list[list] = []  # [y0, y1, spans]
        for span in selected:
            y0, _x0, _x1, y1, _text, _size = span
            cy = (y0 + y1) / 2.0
            for band in bands:
                if band[0] <= cy <= band[1]:
                    band[0] = min(band[0], y0)
                    band[1] = max(band[1], y1)
                    band[2].append(span)
                    break
            else:
                bands.append([y0, y1, [span]])
        bands.sort(key=lambda band: (band[0], min(s[1] for s in band[2])))

        out_lines: list[str] = []
        for _y0, _y1, spans in bands:
            spans.sort(key=lambda s: s[1])
            parts: list[str] = []
            reach: float | None = None
            for _sy0, x0, x1, _sy1, text, size in spans:
                if reach is not None and x0 - reach > max(1.0, 0.25 * size):
                    parts.append(" ")
                parts.append(text)
                reach = x1 if reach is None else max(reach, x1)
            normalized = " ".join("".join(parts).split())
            if normalized:
                out_lines.append(normalized)
        return "\n".join(out_lines)

    def filled_rectangles(
        self, *, include_white: bool = False
    ) -> tuple[FilledRectangle, ...]:
        """The page's filled vector rectangles, typed (pdfspine-original
        extension).

        Filters :meth:`get_drawings` down to fill paths (``type`` ``"f"`` or
        ``"fs"``) whose geometry is purely rectangular — every path item is a
        ``("re", Rect)`` — and yields one
        :class:`~pdfspine.models.FilledRectangle` per rectangle item, in
        drawing order, carrying the path's fill color. White fills (every
        color component within ``1e-3`` of 1.0) are dropped unless
        ``include_white=True``. Stroke-only paths and fills with
        non-rectangular geometry are never returned.

        >>> import pdfspine
        >>> page = pdfspine.open().new_page(width=300, height=200)
        >>> page.draw_rect(pdfspine.Rect(10, 10, 50, 40), fill=(1, 0, 0))
        >>> page.filled_rectangles()
        (FilledRectangle(rect=Rect(10.0, 10.0, 50.0, 40.0), fill=(1.0, 0.0, 0.0)),)
        """
        out: list[FilledRectangle] = []
        for drawing in self.get_drawings():
            if drawing.get("type") not in ("f", "fs"):
                continue
            fill = drawing.get("fill")
            if fill is None:
                continue
            fill_color = tuple(float(c) for c in fill)
            if (
                not include_white
                and fill_color
                and all(abs(c - 1.0) <= 1e-3 for c in fill_color)
            ):
                continue
            items = drawing.get("items") or []
            rects = [item[1] for item in items if item and item[0] == "re"]
            if not rects or len(rects) != len(items):
                continue
            out.extend(FilledRectangle(rect=Rect(r), fill=fill_color) for r in rects)
        return tuple(out)

    def get_label(self) -> str:
        """The page's label under ``/PageLabels`` (PyMuPDF ``page.get_label``)."""
        return self._page.get_label()

    def set_rotation(self, rotation: int) -> None:
        """Sets the page rotation (PyMuPDF ``page.set_rotation``)."""
        self._page.set_rotation(int(rotation))

    def set_mediabox(self, rect) -> None:
        """Sets the ``/MediaBox`` (PyMuPDF ``page.set_mediabox``)."""
        self._page.set_mediabox(_rt(rect))

    def set_cropbox(self, rect) -> None:
        """Sets the ``/CropBox``, clipped to the media box (PyMuPDF ``page.set_cropbox``)."""
        self._page.set_cropbox(_rt(rect))

    def set_artbox(self, rect) -> None:
        """Sets the ``/ArtBox`` (PyMuPDF ``page.set_artbox``)."""
        self._page.set_artbox(_rt(rect))

    def set_bleedbox(self, rect) -> None:
        """Sets the ``/BleedBox`` (PyMuPDF ``page.set_bleedbox``)."""
        self._page.set_bleedbox(_rt(rect))

    def set_trimbox(self, rect) -> None:
        """Sets the ``/TrimBox`` (PyMuPDF ``page.set_trimbox``)."""
        self._page.set_trimbox(_rt(rect))

    def insert_font(
        self,
        fontname="helv",
        fontfile=None,
        fontbuffer=None,
        set_simple=False,
        wmode=0,
        encoding=0,
    ) -> int:
        """Register a named Core14 or standalone TrueType font, returning its xref.

        Registration preserves existing exact names and writes no page content.
        New embedded fonts use horizontal Identity-H with full cmap coverage;
        CFF/collections and nondefault simple/wmode/encoding are unsupported.
        """
        if not isinstance(fontname, str):
            raise TypeError("fontname must be a string")
        name = fontname.removeprefix("/")
        if not name or any(
            ch.isspace() or ord(ch) < 32 or ch in "()<>[]{}/%#" for ch in name
        ):
            raise ValueError("bad fontname")
        if self._parent is not None and self._parent.is_closed:
            raise ValueError("document closed")
        existing = self._page.existing_font(name)
        if existing is not None:
            return existing
        import os

        source = os.fspath(fontfile) if fontfile is not None else None
        return self._page.insert_font(
            name, source, fontbuffer, bool(set_simple), int(wmode), int(encoding)
        )

    # --- content insertion (PRD §8.8) ---
    def insert_text(
        self,
        point,
        text: str,
        *,
        fontname: str = "helv",
        fontsize: float = 11.0,
        color=(0, 0, 0),
        fontfile=None,
        oc: int = 0,
        **_ignored,
    ) -> int:
        """Writes ``text`` at ``point`` (PyMuPDF ``page.insert_text``).

        Returns the number of lines written. A non-zero ``oc`` (an OCG / OCMD
        xref) wraps the text in an ``/OC /MCn BDC`` … ``EMC`` marked-content
        section. Extra PyMuPDF kwargs (``rotate``/``render_mode``/``encoding``/…)
        are accepted and ignored.
        """
        return self._page.insert_text(
            _pt(point),
            text,
            fontname=fontname,
            fontsize=float(fontsize),
            color=_color(color),
            fontfile=fontfile,
            oc=int(oc),
        )

    def insert_textbox(
        self,
        rect,
        text: str,
        *,
        fontname: str = "helv",
        fontsize: float = 11.0,
        color=(0, 0, 0),
        align: int = 0,
        fontfile=None,
        oc: int = 0,
        **_ignored,
    ) -> float:
        """Fills ``rect`` with wrapped ``text`` (PyMuPDF ``page.insert_textbox``).

        Returns the remaining vertical space (negative if overflowed). A
        non-zero ``oc`` wraps the text in optional content.
        """
        return self._page.insert_textbox(
            _rt(rect),
            text,
            fontname=fontname,
            fontsize=float(fontsize),
            color=_color(color),
            align=int(align),
            fontfile=fontfile,
            oc=int(oc),
        )

    def insert_image(
        self,
        rect,
        *,
        stream=None,
        filename=None,
        pixmap=None,
        width: int = 0,
        height: int = 0,
        oc: int = 0,
        **_ignored,
    ) -> None:
        """Places an image in ``rect`` (PyMuPDF ``page.insert_image``).

        Supply the image as ``stream=`` bytes or ``filename=`` (read to bytes).
        A JPEG stream is detected automatically; pass ``width=``/``height=`` for
        raw RGB pixel data. A non-zero ``oc`` (an OCG / OCMD xref) becomes the
        image XObject's ``/OC``. ``pixmap=`` is not yet supported.
        """
        if pixmap is not None:
            raise PdfUnsupportedError(
                "Page.insert_image(pixmap=...) is not implemented yet; "
                "pass stream= bytes or filename=."
            )
        if stream is None and filename is not None:
            with __import__("builtins").open(os.fspath(filename), "rb") as fh:
                stream = fh.read()
        if stream is None:
            raise ValueError("insert_image() requires stream= or filename=")
        if width and height:
            self._page.insert_image(
                _rt(rect),
                stream=bytes(stream),
                width=int(width),
                height=int(height),
                oc=int(oc),
            )
        else:
            self._page.insert_image(_rt(rect), stream=bytes(stream), oc=int(oc))

    # --- vector drawing (PRD §8.8) ---
    # The one-shot ``draw_*`` take the Rust fast path; a non-zero ``oc`` (an
    # OCG / OCMD xref wrapping the drawing in optional content) routes through
    # ``new_shape()`` so the block is emitted by ``Shape.finish(oc=)``.
    def draw_line(
        self, p1, p2, *, color=(0, 0, 0), width: float = 1.0, oc: int = 0, **_ignored
    ):
        """Draws a line segment (PyMuPDF ``page.draw_line``)."""
        if oc:
            shape = self.new_shape()
            shape.draw_line(p1, p2)
            shape.finish(color=color, width=float(width), oc=oc)
            shape.commit()
            return
        self._page.draw_line(_pt(p1), _pt(p2), color=_color(color), width=float(width))

    def draw_rect(
        self,
        rect,
        *,
        color=(0, 0, 0),
        fill=None,
        width: float = 1.0,
        oc: int = 0,
        **_ignored,
    ):
        """Draws a rectangle (PyMuPDF ``page.draw_rect``)."""
        if oc:
            shape = self.new_shape()
            shape.draw_rect(rect)
            shape.finish(color=color, fill=fill, width=float(width), oc=oc)
            shape.commit()
            return
        self._page.draw_rect(
            _rt(rect), color=_color(color), fill=_color(fill), width=float(width)
        )

    def draw_circle(
        self,
        center,
        radius,
        *,
        color=(0, 0, 0),
        fill=None,
        width: float = 1.0,
        oc: int = 0,
        **_ignored,
    ):
        """Draws a circle (PyMuPDF ``page.draw_circle``)."""
        if oc:
            shape = self.new_shape()
            shape.draw_circle(center, radius)
            shape.finish(color=color, fill=fill, width=float(width), oc=oc)
            shape.commit()
            return
        self._page.draw_circle(
            _pt(center),
            float(radius),
            color=_color(color),
            fill=_color(fill),
            width=float(width),
        )

    def draw_oval(
        self,
        rect,
        *,
        color=(0, 0, 0),
        fill=None,
        width: float = 1.0,
        oc: int = 0,
        **_ignored,
    ):
        """Draws an ellipse inscribed in ``rect`` (PyMuPDF ``page.draw_oval``)."""
        if oc:
            shape = self.new_shape()
            shape.draw_oval(rect)
            shape.finish(color=color, fill=fill, width=float(width), oc=oc)
            shape.commit()
            return
        self._page.draw_oval(
            _rt(rect), color=_color(color), fill=_color(fill), width=float(width)
        )

    def draw_bezier(
        self,
        p1,
        p2,
        p3,
        p4,
        *,
        color=(0, 0, 0),
        width: float = 1.0,
        oc: int = 0,
        **_ignored,
    ):
        """Draws a cubic Bézier curve (PyMuPDF ``page.draw_bezier``)."""
        if oc:
            shape = self.new_shape()
            shape.draw_bezier(p1, p2, p3, p4)
            shape.finish(color=color, width=float(width), oc=oc)
            shape.commit()
            return
        self._page.draw_bezier(
            _pt(p1), _pt(p2), _pt(p3), _pt(p4), color=_color(color), width=float(width)
        )

    def draw_polyline(
        self, points, *, color=(0, 0, 0), width: float = 1.0, oc: int = 0, **_ignored
    ):
        """Draws a connected polyline (PyMuPDF ``page.draw_polyline``)."""
        if oc:
            shape = self.new_shape()
            shape.draw_polyline(points)
            shape.finish(color=color, width=float(width), oc=oc)
            shape.commit()
            return
        self._page.draw_polyline(
            [_pt(p) for p in points], color=_color(color), width=float(width)
        )

    def draw_curve(
        self,
        p1,
        p2,
        p3,
        *,
        color=(0, 0, 0),
        fill=None,
        width: float = 1.0,
        closePath: bool = False,
        oc: int = 0,
        **_ignored,
    ) -> Point:  # noqa: N803
        """Draws a special Bézier curve from ``p1`` to ``p3`` with control points
        derived from ``p2`` (PyMuPDF ``page.draw_curve``)."""
        shape = self.new_shape()
        q = shape.draw_curve3(p1, p2, p3)
        shape.finish(
            color=color, fill=fill, width=float(width), closePath=closePath, oc=oc
        )
        shape.commit()
        return q

    def draw_quad(
        self,
        quad,
        *,
        color=(0, 0, 0),
        fill=None,
        width: float = 1.0,
        oc: int = 0,
        **_ignored,
    ) -> Point:
        """Draws a quadrilateral (PyMuPDF ``page.draw_quad``)."""
        ul_x, ul_y, ur_x, ur_y, ll_x, ll_y, lr_x, lr_y = _quad(quad)
        q_obj = Quad((ul_x, ul_y), (ur_x, ur_y), (ll_x, ll_y), (lr_x, lr_y))
        shape = self.new_shape()
        q = shape.draw_quad(q_obj)
        shape.finish(color=color, fill=fill, width=float(width), oc=oc)
        shape.commit()
        return q

    def draw_sector(
        self,
        center,
        point,
        beta,
        *,
        color=(0, 0, 0),
        fill=None,
        fullSector: bool = True,
        width: float = 1.0,  # noqa: N803
        closePath: bool = False,
        oc: int = 0,
        **_ignored,
    ) -> Point:  # noqa: N803
        """Draws a circle sector / pie wedge from ``point`` sweeping ``beta``
        degrees around ``center`` (PyMuPDF ``page.draw_sector``)."""
        shape = self.new_shape()
        q = shape.draw_sector(_pt(center), _pt(point), beta, fullSector=fullSector)
        shape.finish(
            color=color, fill=fill, width=float(width), closePath=closePath, oc=oc
        )
        shape.commit()
        return q

    def draw_squiggle(
        self,
        p1,
        p2,
        breadth: float = 2,
        *,
        color=(0, 0, 0),
        width: float = 1.0,
        oc: int = 0,
        **_ignored,
    ) -> Point:
        """Draws a wavy / squiggly line from ``p1`` to ``p2`` (PyMuPDF
        ``page.draw_squiggle``)."""
        shape = self.new_shape()
        q = shape.draw_squiggle(_pt(p1), _pt(p2), breadth=float(breadth))
        shape.finish(color=color, width=float(width), oc=oc)
        shape.commit()
        return q

    def draw_zigzag(
        self,
        p1,
        p2,
        breadth: float = 2,
        *,
        color=(0, 0, 0),
        width: float = 1.0,
        oc: int = 0,
        **_ignored,
    ) -> Point:
        """Draws a zig-zag line from ``p1`` to ``p2`` (PyMuPDF ``page.draw_zigzag``)."""
        shape = self.new_shape()
        q = shape.draw_zigzag(_pt(p1), _pt(p2), breadth=float(breadth))
        shape.finish(color=color, width=float(width), oc=oc)
        shape.commit()
        return q

    def new_shape(self) -> Shape:
        """Builds a reusable :class:`Shape` for this page (PyMuPDF ``page.new_shape``)."""
        return Shape(self._page.new_shape(), page=self, doc=self._parent)

    # --- annotations (PRD §8.8) ---
    def add_text_annot(
        self, point, text: str, *, icon: str = "Note", **_ignored
    ) -> Annot:
        """Adds a sticky-note text annotation (PyMuPDF ``page.add_text_annot``)."""
        return Annot(
            self._page.add_text_annot(_pt(point), text, icon=icon), parent=self
        )

    def add_freetext_annot(
        self,
        rect,
        text: str,
        *,
        fontsize: float = 11.0,
        text_color=(0, 0, 0),
        fill_color=None,
        align: int = 0,
        **_ignored,
    ) -> Annot:
        """Adds a free-text annotation (PyMuPDF ``page.add_freetext_annot``)."""
        return Annot(
            self._page.add_freetext_annot(
                _rt(rect),
                text,
                fontsize=float(fontsize),
                text_color=_color(text_color),
                fill_color=_color(fill_color),
                align=int(align),
            ),
            parent=self,
        )

    def add_highlight_annot(
        self, quads=None, *, start=None, stop=None, clip=None, **_ignored
    ) -> Annot:
        """Adds a highlight annotation over ``quads`` (PyMuPDF ``page.add_highlight_annot``)."""
        return Annot(self._page.add_highlight_annot(_quads(quads)), parent=self)

    def add_underline_annot(
        self, quads=None, *, start=None, stop=None, clip=None, **_ignored
    ) -> Annot:
        """Adds an underline annotation over ``quads`` (PyMuPDF ``page.add_underline_annot``)."""
        return Annot(self._page.add_underline_annot(_quads(quads)), parent=self)

    def add_strikeout_annot(
        self, quads=None, *, start=None, stop=None, clip=None, **_ignored
    ) -> Annot:
        """Adds a strike-out annotation over ``quads`` (PyMuPDF ``page.add_strikeout_annot``)."""
        return Annot(self._page.add_strikeout_annot(_quads(quads)), parent=self)

    def add_squiggly_annot(
        self, quads=None, *, start=None, stop=None, clip=None, **_ignored
    ) -> Annot:
        """Adds a squiggly-underline annotation over ``quads`` (PyMuPDF ``page.add_squiggly_annot``)."""
        return Annot(self._page.add_squiggly_annot(_quads(quads)), parent=self)

    def add_rect_annot(self, rect, *, color=(0, 0, 0), fill=None, **_ignored) -> Annot:
        """Adds a rectangle annotation (PyMuPDF ``page.add_rect_annot``)."""
        return Annot(
            self._page.add_rect_annot(
                _rt(rect), color=_color(color), fill=_color(fill)
            ),
            parent=self,
        )

    def add_circle_annot(
        self, rect, *, color=(0, 0, 0), fill=None, **_ignored
    ) -> Annot:
        """Adds a circle/ellipse annotation (PyMuPDF ``page.add_circle_annot``)."""
        return Annot(
            self._page.add_circle_annot(
                _rt(rect), color=_color(color), fill=_color(fill)
            ),
            parent=self,
        )

    def add_line_annot(self, p1, p2, *, color=(0, 0, 0), **_ignored) -> Annot:
        """Adds a line annotation from ``p1`` to ``p2`` (PyMuPDF ``page.add_line_annot``)."""
        return Annot(
            self._page.add_line_annot(_pt(p1), _pt(p2), color=_color(color)),
            parent=self,
        )

    def add_polygon_annot(
        self, points, *, color=(0, 0, 0), fill=None, **_ignored
    ) -> Annot:
        """Adds a polygon annotation through ``points`` (PyMuPDF ``page.add_polygon_annot``)."""
        return Annot(
            self._page.add_polygon_annot(
                [_pt(p) for p in points], color=_color(color), fill=_color(fill)
            ),
            parent=self,
        )

    def add_polyline_annot(self, points, *, color=(0, 0, 0), **_ignored) -> Annot:
        """Adds a polyline annotation through ``points`` (PyMuPDF ``page.add_polyline_annot``)."""
        return Annot(
            self._page.add_polyline_annot(
                [_pt(p) for p in points], color=_color(color)
            ),
            parent=self,
        )

    def add_ink_annot(self, handwriting, *, color=(0, 0, 0), **_ignored) -> Annot:
        """Adds a free-hand ink annotation (PyMuPDF ``page.add_ink_annot``).

        ``handwriting`` is a list of strokes; each stroke is a list of points.
        """
        strokes = [[_pt(p) for p in stroke] for stroke in handwriting]
        return Annot(
            self._page.add_ink_annot(strokes, color=_color(color)), parent=self
        )

    def add_stamp_annot(self, rect, *, stamp: str = "Approved", **_ignored) -> Annot:
        """Adds a rubber-stamp annotation (PyMuPDF ``page.add_stamp_annot``)."""
        return Annot(self._page.add_stamp_annot(_rt(rect), stamp=stamp), parent=self)

    def add_caret_annot(self, point) -> Annot:
        """Adds a ``/Caret`` (text-insertion marker) at ``point`` (PyMuPDF
        ``page.add_caret_annot``)."""
        return Annot(self._page.add_caret_annot(_pt(point)), parent=self)

    def add_widget(self, widget: Widget) -> Annot:
        """Adds a form field ``/Widget`` described by ``widget`` (PyMuPDF
        ``page.add_widget``).

        ``widget`` is a :class:`Widget` built from scratch (``Widget()`` then
        attribute assignment). The field is created on this page and registered
        in the catalog ``/AcroForm``; the resulting annotation is returned."""
        rect = widget.rect
        if rect is None:
            raise ValueError("widget.rect must be set before add_widget")
        value = widget.field_value
        if value is True:
            value = "Yes"
        elif value in (False, None):
            value = ""
        core = self._page.add_widget(
            _rt(rect),
            str(widget.field_name or ""),
            int(widget.field_type),
            field_value=str(value),
            field_flags=int(widget.field_flags or 0),
            choice_values=[str(v) for v in (widget.choice_values or [])],
            text_color=tuple(widget.text_color)
            if widget.text_color
            else (0.0, 0.0, 0.0),
            text_font=str(widget.text_font or "Helv"),
            text_fontsize=float(widget.text_fontsize or 0.0),
        )
        return Annot(core, parent=self)

    def add_file_annot(
        self,
        point,
        buffer,
        filename: str,
        *,
        ufilename=None,
        desc=None,
        icon=None,
        **_ignored,
    ) -> Annot:
        """Adds a file-attachment annotation (PyMuPDF ``page.add_file_annot``)."""
        return Annot(
            self._page.add_file_annot(_pt(point), bytes(buffer), filename, desc=desc),
            parent=self,
        )

    def add_redact_annot(self, quad, *, text=None, fill=None, **_ignored) -> Annot:
        """Adds a redaction annotation over ``quad`` (PyMuPDF ``page.add_redact_annot``)."""
        return Annot(
            self._page.add_redact_annot(
                _rt(_rect_from_corners(_quad(quad))), fill=_color(fill), text=text
            ),
            parent=self,
        )

    def annots(self, types=None) -> Iterator[Annot]:
        """Iterates the page's annotations (PyMuPDF ``page.annots``).

        When ``types`` is given (a sequence of PyMuPDF annotation-type ints), only
        annotations of those types are yielded.
        """
        cores = self._page.annots()
        for i, core in enumerate(cores):
            annot = Annot(core, parent=self, siblings=cores, index=i)
            if types is None or annot.type[0] in types:
                yield annot

    @property
    def first_annot(self) -> Annot | None:
        """The first annotation, or ``None`` (PyMuPDF ``page.first_annot``)."""
        cores = self._page.annots()
        if not cores:
            return None
        return Annot(cores[0], parent=self, siblings=cores, index=0)

    def annot_xrefs(self) -> list[int]:
        """The xrefs of the page's annotations (PyMuPDF ``page.annot_xrefs``)."""
        return self._page.annot_xrefs()

    def annot_names(self) -> list[str]:
        """The ``/NM`` names of the page's annotations (PyMuPDF ``page.annot_names``)."""
        return self._page.annot_names()

    def delete_annot(self, annot) -> None:
        """Deletes an annotation (PyMuPDF ``page.delete_annot``).

        Accepts an :class:`Annot` or a bare ``xref`` int.
        """
        xref = annot.xref if isinstance(annot, Annot) else int(annot)
        self._page.delete_annot(xref)

    def load_annot(self, ident) -> Annot:
        """Loads an annotation by name (``/NM``) or xref (PyMuPDF ``page.load_annot``).

        ``ident`` is the annotation name (:class:`str`) or its ``xref``
        (:class:`int`). Raises if ``ident`` is neither, or no matching annotation
        exists on this page.
        """
        if isinstance(ident, str):
            for annot in self.annots():
                if annot.info["id"] == ident:
                    return annot
            raise ValueError(f"annot name {ident!r} is not an annot of this page")
        if isinstance(ident, int) and not isinstance(ident, bool):
            for annot in self.annots():
                if annot.xref == ident:
                    return annot
            raise ValueError(f"xref {ident} is not an annot of this page")
        raise ValueError("identifier must be a string or integer")

    def apply_redactions(self, *args, **kwargs) -> int:
        """Applies pending redaction annotations (PyMuPDF ``page.apply_redactions``).

        Returns the number of redactions applied. PyMuPDF's ``images``/``graphics``/
        ``text`` kwargs are accepted and ignored.
        """
        return self._page.apply_redactions(*args, **kwargs)

    # --- vector + widget inventory (PRD §8.6) ---
    def get_drawings(self, **_ignored) -> list[dict]:
        """The page's vector drawings (PyMuPDF ``page.get_drawings``).

        Each drawing is a dict with a :class:`Rect` ``rect`` and an ``items`` list
        of path segments whose points are :class:`Point` (and rects :class:`Rect`),
        matching PyMuPDF's shapes.
        """
        return [self._wrap_drawing(d) for d in self._page.get_drawings()]

    def get_cdrawings(self, **_ignored) -> list[dict]:
        """The page's vector drawings as raw dicts (PyMuPDF ``page.get_cdrawings``).

        Like :meth:`get_drawings` but leaves geometry as plain tuples (faster).
        """
        return self._page.get_cdrawings()

    def cluster_drawings(
        self, clip=None, drawings=None, x_tolerance: float = 3, y_tolerance: float = 3
    ) -> list[Rect]:
        """Joins the rectangles of neighboring vector-graphic items (PyMuPDF
        ``page.cluster_drawings``).

        Identifies clusters of line-art items (lines, curves, rectangles) that sit
        close enough — within ``x_tolerance``/``y_tolerance`` — to form a common
        drawing (table grids, charts, …), returning one wrapping :class:`Rect` per
        cluster. ``clip`` restricts the considered area; ``drawings`` reuses a
        prior :meth:`get_drawings` result. Only clusters wider and taller than the
        tolerances are returned.
        """
        parea = self.rect if clip is None else Rect(clip)
        delta_x = x_tolerance
        delta_y = y_tolerance
        if drawings is None:
            drawings = self.get_drawings()

        def are_neighbors(r1: Rect, r2: Rect) -> bool:
            rr1_x0, rr1_x1 = (r1.x0, r1.x1) if r1.x1 > r1.x0 else (r1.x1, r1.x0)
            rr1_y0, rr1_y1 = (r1.y0, r1.y1) if r1.y1 > r1.y0 else (r1.y1, r1.y0)
            rr2_x0, rr2_x1 = (r2.x0, r2.x1) if r2.x1 > r2.x0 else (r2.x1, r2.x0)
            rr2_y0, rr2_y1 = (r2.y0, r2.y1) if r2.y1 > r2.y0 else (r2.y1, r2.y0)
            return not (
                rr1_x1 < rr2_x0 - delta_x
                or rr1_x0 > rr2_x1 + delta_x
                or rr1_y1 < rr2_y0 - delta_y
                or rr1_y0 > rr2_y1 + delta_y
            )

        paths = [
            p
            for p in drawings
            if p["rect"].x0 >= parea.x0
            and p["rect"].x1 <= parea.x1
            and p["rect"].y0 >= parea.y0
            and p["rect"].y1 <= parea.y1
        ]
        prects = sorted((p["rect"] for p in paths), key=lambda r: (r.y1, r.x0))

        new_rects: list[Rect] = []
        while prects:
            r = Rect(prects[0])
            repeat = True
            while repeat:
                repeat = False
                for i in range(len(prects) - 1, 0, -1):
                    if are_neighbors(prects[i], r):
                        r |= prects[i].tl
                        r |= prects[i].br
                        del prects[i]
                        repeat = True
            new_rects.append(r)
            del prects[0]
            prects = sorted(set(prects), key=lambda r: (r.y1, r.x0))

        new_rects = sorted(set(new_rects), key=lambda r: (r.y1, r.x0))
        return [r for r in new_rects if r.width > delta_x and r.height > delta_y]

    @staticmethod
    def _wrap_drawing(d: dict) -> dict:
        """Converts a core drawing dict's geometry to PyMuPDF value types."""
        out = dict(d)
        if "rect" in out and out["rect"] is not None:
            out["rect"] = _rect(out["rect"])
        items = out.get("items")
        if items:
            new_items = []
            for it in items:
                op = it[0]
                if op == "l":
                    new_items.append(("l", Point(*it[1]), Point(*it[2])))
                elif op == "c":
                    new_items.append(
                        (
                            "c",
                            Point(*it[1]),
                            Point(*it[2]),
                            Point(*it[3]),
                            Point(*it[4]),
                        )
                    )
                elif op == "re":
                    new_items.append(("re", _rect(it[1])))
                else:
                    new_items.append(it)
            out["items"] = new_items
        return out

    def widgets(self) -> list[Widget]:
        """The page's form-field widgets (PyMuPDF ``page.widgets``)."""
        ws = [Widget(w) for w in self._page.widgets()]
        for a, b in zip(ws, ws[1:]):
            a.next = b
        return ws

    def load_widget(self, xref: int) -> Widget:
        """Loads a form-field widget by its ``xref`` (PyMuPDF ``page.load_widget``)."""
        for widget in self.widgets():
            if widget.xref == int(xref):
                return widget
        raise ValueError(f"xref {int(xref)} is not a widget of this page")

    def delete_widget(self, widget: Widget) -> "Widget | None":
        """Deletes a form-field widget and returns the next one (PyMuPDF
        ``page.delete_widget``).

        Like PyMuPDF, the next widget on the page (the deleted widget's
        :attr:`Widget.next`) is returned, or ``None`` if it was the last.
        """
        nextwidget = widget.next
        self.delete_annot(widget.xref)
        return nextwidget

    @property
    def first_widget(self) -> Widget | None:
        """The first form-field widget, or ``None`` (PyMuPDF ``page.first_widget``).

        The returned widget's :attr:`Widget.next` chain links the remaining page
        widgets, matching PyMuPDF's linked-list traversal.
        """
        ws = self.widgets()
        return ws[0] if ws else None

    # PyMuPDF deprecated camelCase aliases.
    def getPixmap(self, *args, **kw) -> Pixmap:  # noqa: N802
        return self.get_pixmap(*args, **kw)

    def getTextPageOCR(self, *args, **kw) -> TextPage:  # noqa: N802
        return self.get_textpage_ocr(*args, **kw)

    def getDisplayList(self) -> "DisplayList":  # noqa: N802
        return self.get_displaylist()

    def findTables(self, **kw) -> "TableFinder":  # noqa: N802
        return self.find_tables(**kw)

    def getSVGimage(self, *args, **kw) -> str:  # noqa: N802
        return self.get_svg_image(*args, **kw)

    def getImages(self, full: bool = False) -> list[tuple]:  # noqa: N802
        return self.get_images(full)

    def getLinks(self) -> list[dict]:  # noqa: N802
        return self.get_links()

    def setRotation(self, rotation: int) -> None:  # noqa: N802
        self.set_rotation(rotation)

    def insertText(self, *args, **kw) -> int:  # noqa: N802
        return self.insert_text(*args, **kw)

    def insertTextbox(self, *args, **kw) -> float:  # noqa: N802
        return self.insert_textbox(*args, **kw)

    def insertImage(self, *args, **kw):  # noqa: N802
        return self.insert_image(*args, **kw)

    def drawLine(self, *args, **kw):  # noqa: N802
        return self.draw_line(*args, **kw)

    def drawRect(self, *args, **kw):  # noqa: N802
        return self.draw_rect(*args, **kw)

    def drawCircle(self, *args, **kw):  # noqa: N802
        return self.draw_circle(*args, **kw)

    def drawOval(self, *args, **kw):  # noqa: N802
        return self.draw_oval(*args, **kw)

    def drawBezier(self, *args, **kw):  # noqa: N802
        return self.draw_bezier(*args, **kw)

    def drawPolyline(self, *args, **kw):  # noqa: N802
        return self.draw_polyline(*args, **kw)

    def newShape(self) -> Shape:  # noqa: N802
        return self.new_shape()

    def addTextAnnot(self, *args, **kw) -> Annot:  # noqa: N802
        return self.add_text_annot(*args, **kw)

    def addFreetextAnnot(self, *args, **kw) -> Annot:  # noqa: N802
        return self.add_freetext_annot(*args, **kw)

    def addHighlightAnnot(self, *args, **kw) -> Annot:  # noqa: N802
        return self.add_highlight_annot(*args, **kw)

    def addUnderlineAnnot(self, *args, **kw) -> Annot:  # noqa: N802
        return self.add_underline_annot(*args, **kw)

    def addStrikeoutAnnot(self, *args, **kw) -> Annot:  # noqa: N802
        return self.add_strikeout_annot(*args, **kw)

    def addSquigglyAnnot(self, *args, **kw) -> Annot:  # noqa: N802
        return self.add_squiggly_annot(*args, **kw)

    def addRectAnnot(self, *args, **kw) -> Annot:  # noqa: N802
        return self.add_rect_annot(*args, **kw)

    def addCircleAnnot(self, *args, **kw) -> Annot:  # noqa: N802
        return self.add_circle_annot(*args, **kw)

    def addLineAnnot(self, *args, **kw) -> Annot:  # noqa: N802
        return self.add_line_annot(*args, **kw)

    def addPolygonAnnot(self, *args, **kw) -> Annot:  # noqa: N802
        return self.add_polygon_annot(*args, **kw)

    def addPolylineAnnot(self, *args, **kw) -> Annot:  # noqa: N802
        return self.add_polyline_annot(*args, **kw)

    def addInkAnnot(self, *args, **kw) -> Annot:  # noqa: N802
        return self.add_ink_annot(*args, **kw)

    def addStampAnnot(self, *args, **kw) -> Annot:  # noqa: N802
        return self.add_stamp_annot(*args, **kw)

    def addFileAnnot(self, *args, **kw) -> Annot:  # noqa: N802
        return self.add_file_annot(*args, **kw)

    def addRedactAnnot(self, *args, **kw) -> Annot:  # noqa: N802
        return self.add_redact_annot(*args, **kw)

    def applyRedactions(self, *args, **kw) -> int:  # noqa: N802
        return self.apply_redactions(*args, **kw)

    def getDrawings(self, **kw) -> list[dict]:  # noqa: N802
        return self.get_drawings(**kw)

    def getCdrawings(self, **kw) -> list[dict]:  # noqa: N802
        return self.get_cdrawings(**kw)

    def deleteAnnot(self, annot) -> None:  # noqa: N802
        self.delete_annot(annot)

    @property
    def firstAnnot(self) -> Annot | None:  # noqa: N802
        return self.first_annot

    @property
    def firstWidget(self) -> Widget | None:  # noqa: N802
        return self.first_widget

    def refresh(self) -> None:
        """Re-syncs this page handle after annot/link/widget edits (PyMuPDF
        ``page.refresh``). Re-fetches the page from the live store in place so a
        stale handle sees the latest object; a no-op for a parentless page."""
        parent = self._parent
        if parent is None:
            return
        self._page = parent.reload_page(self.number)._page

    def remove_rotation(self) -> Matrix:
        """Bakes the page rotation into the content stream, resetting ``/Rotate``
        to 0 while preserving the visual appearance (PyMuPDF
        ``page.remove_rotation``). Returns the inverse of the applied derotation
        matrix (the identity when the page is already upright)."""
        rot = self.rotation
        if rot == 0:  # 已经正立，无需改动
            return Matrix(1, 0, 0, 1, 0, 0)
        mb = self.mediabox
        if rot == 90:  # 去旋前先水平平移内容
            mat0 = Matrix(1, 0, 0, 1, mb.y1 - mb.x1 - mb.x0 - mb.y0, 0)
        elif rot == 270:  # 去旋前先垂直平移内容
            mat0 = Matrix(1, 0, 0, 1, 0, mb.x1 - mb.y1 - mb.y0 - mb.x0)
        else:  # rot == 180
            mat0 = Matrix(1, 0, 0, 1, -2 * mb.x0, -2 * mb.y0)
        mat = mat0 * self.derotation_matrix
        # 把 derotation 矩阵作为 `cm` 前缀写到内容流最前面（合并为单一流，视觉等价）。
        cmd = " ".join(f"{v:g}" for v in tuple(mat)).encode("ascii") + b" cm "
        parent = self._parent
        assert parent is not None
        xref = parent.get_new_xref()
        parent.update_stream(xref, cmd + self.read_contents(), new=True)
        self.set_contents(xref)
        if rot in (90, 270):  # 交换 x / y 边界
            self.set_mediabox(Rect(mb.y0, mb.x0, mb.y1, mb.x1))
        self.set_rotation(0)
        inv = ~mat  # derotation 矩阵的逆(PyMuPDF 的返回值)
        # pdfspine 的 Annot.rect / Widget.rect / link["from"] 与内容流同处 PDF 用户空间，
        # 所以注释矩形要和内容一样用 mat 变换(PyMuPDF 的 rect 是 y 向下的页面坐标，
        # 才用 inv);/AP /N 的 /Matrix 也叠加 mat，让外观原样跟着内容走。这里的
        # annots() 已包含控件注释，故控件矩形不再单独回写(Widget.rect 只读)。
        for annot in self.annots():
            if annot.type[0] == PDF_ANNOT_LINK:
                continue  # 链接走下面的 delete / insert 循环
            annot.set_rect(annot.rect * mat)
            if not annot.apn_bbox().is_infinite:  # 有单一 /AP /N 流时外观随内容变换
                annot.set_apn_matrix(annot.apn_matrix() * mat)
        for link in self.get_links():
            moved = link["from"] * mat
            self.delete_link(link)
            link["from"] = moved
            try:  # 非法链接保持删除态
                self.insert_link(link)
            except Exception:
                pass
        return inv

    def write_text(
        self,
        rect=None,
        writers=None,
        overlay: bool = True,
        color=None,
        opacity=None,
        keep_proportion: bool = True,
        rotate: int = 0,
        oc: int = 0,
        **_ignored,
    ) -> None:
        """Renders one or more :class:`TextWriter` objects onto this page (PyMuPDF
        ``page.write_text``). A single writer with no ``rect``/``rotate`` draws
        directly; otherwise the writers are composed on a scratch page and placed
        into ``rect`` (their union when ``rect`` is ``None``)."""
        if not writers:
            raise ValueError("need at least one TextWriter")
        if isinstance(writers, TextWriter):
            if rotate == 0 and rect is None:
                writers.write_text(
                    self, opacity=opacity, color=color, overlay=overlay, oc=oc
                )
                return
            writers = (writers,)
        clip = writers[0].text_rect
        textdoc = open()
        try:
            tpage = textdoc.new_page(width=self.rect.width, height=self.rect.height)
            for writer in writers:
                clip |= writer.text_rect
                writer.write_text(tpage, opacity=opacity, color=color)
            if rect is None:
                rect = clip
            self.show_pdf_page(
                rect,
                textdoc,
                0,
                overlay=overlay,
                keep_proportion=keep_proportion,
                rotate=rotate,
                clip=clip,
                oc=oc,
            )
        finally:
            textdoc.close()

    def __repr__(self) -> str:
        return f"<pdfspine.Page number={self.number}>"

    _DEFERRED = _deferred_members("Page")

    def __getattr__(self, name: str):
        if name in Page._DEFERRED:
            _raise_deferred("Page", name)
        raise AttributeError(f"'Page' object has no attribute {name!r}")


class linkDest:  # noqa: N801 — PyMuPDF spells it linkDest
    """A resolved link destination (PyMuPDF ``fitz.linkDest``).

    A lightweight value object carrying the PyMuPDF destination fields most code
    reads: ``kind``, ``page`` (for GoTo), ``uri`` (for URI), ``dest`` (the named
    destination string) and the ``flags``.
    """

    __slots__ = ("kind", "page", "uri", "dest", "named", "flags", "is_uri", "is_map")

    # PyMuPDF link-kind constants.
    LINK_NONE = 0
    LINK_GOTO = 1
    LINK_URI = 2

    def __init__(self, core_link: "_core.Link") -> None:
        self.kind = core_link.kind
        self.page = core_link.page
        self.uri = core_link.uri
        self.dest = core_link.dest
        self.named = core_link.dest
        self.flags = core_link.flags
        self.is_uri = self.kind == self.LINK_URI
        self.is_map = self.kind == self.LINK_GOTO

    def __repr__(self) -> str:
        return f"linkDest(kind={self.kind}, page={self.page}, uri={self.uri!r})"


class Link:
    """A page link annotation (PyMuPDF ``fitz.Link``).

    Wraps a Rust ``_core.Link``, exposing rect/kind/uri/page/dest and the
    ``next`` chain so existing ``link = page.first_link; while link: …`` loops
    work unchanged.
    """

    __slots__ = ("_link", "_page")

    def __init__(self, core_link: "_core.Link", page: "Page") -> None:
        self._link = core_link
        self._page = page

    @property
    def rect(self) -> Rect:
        """The link source rectangle (PyMuPDF ``link.rect``)."""
        return _rect(self._link.rect)

    @property
    def kind(self) -> int:
        """The link kind (0 none / 1 goto / 2 uri) (PyMuPDF ``link.kind``)."""
        return self._link.kind

    @property
    def uri(self) -> str:
        """The external URI, or ``""`` (PyMuPDF ``link.uri``)."""
        return self._link.uri

    @property
    def page(self) -> int:
        """The destination page index for a GoTo link, else ``-1`` (PyMuPDF
        ``link.page``)."""
        return self._link.page

    @property
    def dest(self) -> linkDest:
        """The resolved :class:`linkDest` (PyMuPDF ``link.dest``)."""
        return linkDest(self._link)

    @property
    def is_external(self) -> bool:
        """Whether the link targets an external URI (PyMuPDF ``link.is_external``)."""
        return self._link.is_external

    @property
    def border(self) -> dict:
        """``{"width": w, "dashes": [...], "style": ...}`` (PyMuPDF ``link.border``)."""
        h, v, w = self._link.border
        return {"width": w, "dashes": [], "style": "S", "clouds": -1}

    @property
    def colors(self) -> dict:
        """``{"stroke": (r,g,b)|None, "fill": None}`` (PyMuPDF ``link.colors``)."""
        return {"stroke": self._link.color, "fill": None}

    @property
    def flags(self) -> int:
        """The annotation flags ``/F`` (PyMuPDF ``link.flags``)."""
        return self._link.flags

    @property
    def xref(self) -> int:
        """The link annotation object number (PyMuPDF ``link.xref``)."""
        return self._link.xref

    @property
    def linkDest(self) -> linkDest:  # noqa: N802 — PyMuPDF attribute name
        """The resolved :class:`linkDest` (PyMuPDF ``link.linkDest``)."""
        return linkDest(self._link)

    def set_border(self, border=None, *, width=None, **_ignored) -> None:
        """Sets the link border by re-inserting the annotation (PyMuPDF
        ``link.set_border``). Buffered: re-emits the same target with a new rect.

        Only the geometry/target are persisted by the core link writer; the
        border width is accepted for API compatibility.
        """
        # The core link writer does not yet round-trip border widths; this is a
        # no-op accepted for compatibility (raising would break callers).
        return None

    def set_colors(self, colors=None, *, stroke=None, fill=None, **_ignored) -> None:
        """Sets link colors (PyMuPDF ``link.set_colors``). Accepted for API
        compatibility; the core link writer does not round-trip link colors."""
        return None

    def set_flags(self, flags: int) -> None:
        """Sets link flags (PyMuPDF ``link.set_flags``). Accepted for API
        compatibility."""
        return None

    @property
    def next(self) -> "Link | None":
        """The next link on the page, or ``None`` (PyMuPDF ``link.next``)."""
        core = self._link.next
        return Link(core, self._page) if core is not None else None

    def __repr__(self) -> str:
        return f"<pdfspine.Link kind={self._link.kind} xref={self._link.xref}>"


class Outline:
    """A document outline (bookmark) tree node (PyMuPDF ``fitz.Outline``).

    Wraps a Rust ``_core.Outline``; ``next``/``down`` walk the tree so
    ``ol = doc.outline; while ol: … ol = ol.next`` works unchanged.
    """

    __slots__ = ("_node",)

    def __init__(self, core_node: "_core.Outline") -> None:
        self._node = core_node

    @property
    def title(self) -> str:
        """The bookmark title (PyMuPDF ``outline.title``)."""
        return self._node.title

    @property
    def page(self) -> int:
        """The target page index, or ``-1`` (PyMuPDF ``outline.page``)."""
        return self._node.page

    @property
    def uri(self) -> str | None:
        """The external URI, or ``None`` (PyMuPDF ``outline.uri``)."""
        return self._node.uri

    @property
    def is_external(self) -> bool:
        """Whether the destination is external (PyMuPDF ``outline.is_external``)."""
        return self._node.is_external

    @property
    def is_open(self) -> bool:
        """Whether the item is expanded (PyMuPDF ``outline.is_open``)."""
        return self._node.is_open

    @property
    def dest(self) -> linkDest:
        """The resolved destination (PyMuPDF ``outline.dest``)."""
        return _OutlineDest(self._node)

    @property
    def destination(self) -> linkDest:
        """Alias for :attr:`dest` (PyMuPDF ``outline.destination``)."""
        return _OutlineDest(self._node)

    @property
    def x(self) -> float:
        """The destination x-coordinate (PyMuPDF ``outline.x``); ``0`` if none."""
        return 0.0

    @property
    def y(self) -> float:
        """The destination y-coordinate (PyMuPDF ``outline.y``); ``0`` if none."""
        return 0.0

    @property
    def next(self) -> "Outline | None":
        """The next sibling, or ``None`` (PyMuPDF ``outline.next``)."""
        core = self._node.next
        return Outline(core) if core is not None else None

    @property
    def down(self) -> "Outline | None":
        """The first child, or ``None`` (PyMuPDF ``outline.down``)."""
        core = self._node.down
        return Outline(core) if core is not None else None

    def __repr__(self) -> str:
        return f"<pdfspine.Outline title={self._node.title!r}>"


class _OutlineDest:
    """A resolved destination for an :class:`Outline` node."""

    __slots__ = ("kind", "page", "uri", "is_external", "named")

    def __init__(self, node: "_core.Outline") -> None:
        self.uri = node.uri
        self.is_external = node.is_external
        self.page = node.page
        self.kind = linkDest.LINK_URI if node.is_external else linkDest.LINK_GOTO
        self.named = None

    def __repr__(self) -> str:
        return f"_OutlineDest(kind={self.kind}, page={self.page}, uri={self.uri!r})"


class Colorspace:
    """A colorspace (PyMuPDF ``fitz.Colorspace``).

    Three device colorspaces are supported, matching PyMuPDF's
    ``csGRAY``/``csRGB``/``csCMYK`` singletons.
    """

    __slots__ = ("n", "_name")

    def __init__(self, type_: int) -> None:
        """``type_`` is the PyMuPDF ``CS_*`` constant (1=RGB, 2=GRAY, 3=CMYK)."""
        if type_ == CS_GRAY:
            self.n, self._name = 1, "DeviceGray"
        elif type_ == CS_RGB:
            self.n, self._name = 3, "DeviceRGB"
        elif type_ == CS_CMYK:
            self.n, self._name = 4, "DeviceCMYK"
        else:
            raise ValueError(f"unsupported colorspace type: {type_}")

    @property
    def name(self) -> str:
        """The colorspace name (PyMuPDF ``cs.name``)."""
        return self._name

    @property
    def is_gray(self) -> bool:
        """Whether this is a grayscale colorspace."""
        return self.n == 1

    def __repr__(self) -> str:
        return f"Colorspace({self._name})"

    def __eq__(self, other) -> bool:
        return (
            isinstance(other, Colorspace)
            and other.n == self.n
            and other._name == self._name
        )

    def __hash__(self) -> int:
        return hash((self.n, self._name))


# The three device-colorspace singletons (CS_* constants live in .constants and
# are imported at module top; values match PyMuPDF 1.27 exactly).
csGRAY = Colorspace(CS_GRAY)  # noqa: N816 — PyMuPDF spelling
csRGB = Colorspace(CS_RGB)  # noqa: N816
csCMYK = Colorspace(CS_CMYK)  # noqa: N816


class TextWriter:
    """An accumulating text emitter (PyMuPDF ``fitz.TextWriter``).

    Collects ``append``/``fill_textbox`` calls, then renders them onto a page via
    :meth:`write_text`. Backed by the page content emitter / font metrics.
    """

    __slots__ = (
        "page_rect",
        "opacity",
        "color",
        "_segments",
        "last_point",
        "_font",
        "_fontsize",
    )

    def __init__(self, page_rect, opacity: float = 1.0, color=None) -> None:
        self.page_rect = _rect(page_rect)
        self.opacity = float(opacity)
        self.color = _color(color) if color is not None else (0.0, 0.0, 0.0)
        # Each segment: (point, text, fontname, fontsize, color).
        self._segments: list[tuple] = []
        self.last_point = Point(0.0, 0.0)
        self._font = None
        self._fontsize = 11.0

    @property
    def text_rect(self) -> Rect:
        """The bounding rect of all appended text (PyMuPDF ``tw.text_rect``)."""
        if not self._segments:
            return Rect(0.0, 0.0, 0.0, 0.0)
        x0 = min(s[0][0] for s in self._segments)
        y0 = min(s[0][1] - s[3] for s in self._segments)
        x1 = max(s[0][0] + _text_width(s[1], s[2], s[3]) for s in self._segments)
        y1 = max(s[0][1] for s in self._segments)
        return Rect(x0, y0, x1, y1)

    def append(
        self, pos, text, font=None, fontsize: float = 11.0, *, language=None, **_ignored
    ):
        """Appends ``text`` starting at ``pos`` (PyMuPDF ``tw.append``).

        Returns ``(self, last_point)`` mirroring PyMuPDF's return shape.
        """
        p = _pt(pos)
        fontname = _font_name(font)
        self._segments.append((p, str(text), fontname, float(fontsize), self.color))
        adv = _text_width(str(text), fontname, float(fontsize))
        self.last_point = Point(p[0] + adv, p[1])
        return (self, self.last_point)

    def appendv(self, pos, text, font=None, fontsize: float = 11.0, **_ignored):
        """Appends ``text`` vertically (PyMuPDF ``tw.appendv``).

        Each character is stacked downward by ``fontsize``.
        """
        p = _pt(pos)
        fontname = _font_name(font)
        x, y = p
        for ch in str(text):
            self._segments.append(((x, y), ch, fontname, float(fontsize), self.color))
            y += float(fontsize)
        self.last_point = Point(x, y)
        return (self, self.last_point)

    def fill_textbox(
        self, rect, text, *, font=None, fontsize: float = 11.0, align=0, **_ignored
    ):
        """Wraps and fills ``text`` into ``rect`` (PyMuPDF ``tw.fill_textbox``).

        Greedy word-wrap at ``rect`` width; returns the list of lines that did
        not fit (empty when everything fit).
        """
        r = _rt(rect)
        fontname = _font_name(font)
        width = r[2] - r[0]
        line_h = float(fontsize) * 1.2
        words = str(text).split()
        lines: list[str] = []
        cur = ""
        for w in words:
            trial = w if not cur else cur + " " + w
            if _text_width(trial, fontname, float(fontsize)) <= width or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        y = r[1] + float(fontsize)
        overflow: list[str] = []
        for line in lines:
            if y > r[3]:
                overflow.append(line)
                continue
            self._segments.append(
                ((r[0], y), line, fontname, float(fontsize), self.color)
            )
            self.last_point = Point(
                r[0] + _text_width(line, fontname, float(fontsize)), y
            )
            y += line_h
        return overflow

    def write_text(
        self, page, *, opacity=None, color=None, overlay=True, oc: int = 0, **_ignored
    ) -> None:
        """Renders the accumulated text onto ``page`` (PyMuPDF ``tw.write_text``).
        A non-zero ``oc`` (an OCG / OCMD xref) wraps every segment in optional
        content."""
        col = _color(color) if color is not None else None
        for (px, py), text, fontname, fontsize, seg_color in self._segments:
            page.insert_text(
                (px, py),
                text,
                fontname=fontname,
                fontsize=fontsize,
                color=(col if col is not None else seg_color),
                oc=oc,
            )

    # PyMuPDF alias.
    def writeText(self, page, **kw) -> None:  # noqa: N802
        self.write_text(page, **kw)

    def clean_rtl(self, text: str) -> str:
        """Returns ``text`` unchanged (PyMuPDF ``tw.clean_rtl`` reverses RTL runs;
        the pure-Rust core stores text logical-order and does not reshape)."""
        return text

    def __repr__(self) -> str:
        return f"<pdfspine.TextWriter segments={len(self._segments)}>"


def _font_name(font) -> str:
    """The base-14 font name for a ``Font``/string/``None``."""
    if font is None:
        return "helv"
    if isinstance(font, str):
        return font
    name = getattr(font, "name", None)
    return name if isinstance(name, str) else "helv"


def _text_width(text: str, fontname: str, fontsize: float) -> float:
    """The advance width of ``text`` via core font metrics."""
    try:
        return _core.Font(fontname).text_length(text, fontsize)
    except Exception:
        return len(text) * fontsize * 0.5


class Document:
    """A parsed document (PyMuPDF ``fitz.Document``)."""

    __slots__ = ("_doc", "_name", "_closed", "_layout_unavailable")

    def __init__(self, core_doc: "_core.Document", name: str | None = None) -> None:
        self._doc = core_doc
        # PyMuPDF ``doc.name`` is the file path for a path-opened document and
        # ``None`` for a stream-opened / new document.
        self._name = name
        self._closed = False
        # Set when reading_order="auto" found the ONNX layout unavailable.
        self._layout_unavailable = False

    # --- pages ---
    @property
    def page_count(self) -> int:
        """The number of pages (PyMuPDF ``doc.page_count``)."""
        return self._doc.page_count

    def __len__(self) -> int:
        return self._doc.page_count

    def load_page(self, index: int = 0) -> Page:
        """Loads the page at zero-based ``index`` (PyMuPDF ``load_page``)."""
        if index < 0:
            index += self._doc.page_count
        return Page(self._doc.load_page(index), self)

    def __getitem__(self, index: int) -> Page:
        return Page(self._doc[index], self)

    def __iter__(self) -> Iterator[Page]:
        for i in range(self._doc.page_count):
            yield Page(self._doc.load_page(i), self)

    def pages(self, *_args, **_kwargs) -> Iterator[Page]:
        """Yields every page in order (PyMuPDF ``doc.pages``)."""
        for i in range(self._doc.page_count):
            yield Page(self._doc.load_page(i), self)

    def reload_page(self, page) -> Page:
        """Re-fetches a page from the live store (PyMuPDF ``doc.reload_page``).

        Accepts a :class:`Page` (its ``number`` is used) or an int index.
        """
        index = page.number if isinstance(page, Page) else int(page)
        return Page(self._doc.reload_page(index), self)

    def page_xref(self, pno: int) -> int:
        """The object number of page ``pno`` (PyMuPDF ``doc.page_xref``)."""
        if pno < 0:
            pno += self._doc.page_count
        return self._doc.page_xref(pno)

    def get_page_xobjects(self, pno: int) -> list[tuple]:
        """The XObjects on page ``pno`` (PyMuPDF ``doc.get_page_xobjects``).

        Each entry is ``(xref, name, type, bbox, matrix, referencer)``.
        """
        if pno < 0:
            pno += self._doc.page_count
        out = []
        for xref, name, kind, bbox, matrix, ref in self._doc.get_page_xobjects(pno):
            out.append((xref, name, kind, _rect(bbox), Matrix(*matrix), ref))
        return out

    def resolve_link(self, uri: str = "", *, chapters: int = 0) -> int | None:
        """Resolves a link/destination spec to a 0-based page index, or ``None``
        (PyMuPDF ``doc.resolve_link``)."""
        _ = chapters
        return self._doc.resolve_link(str(uri))

    def fullcopy_page(self, pno: int, to: int = -1) -> None:
        """Deep-copies page ``pno`` and inserts the copy at ``to`` (PyMuPDF
        ``doc.fullcopy_page``); ``to == -1`` appends."""
        self._doc.fullcopy_page(int(pno), int(to))

    @property
    def chapter_count(self) -> int:
        """The chapter count — always 1 for PDF (PyMuPDF ``doc.chapter_count``)."""
        return self._doc.chapter_count

    def chapter_page_count(self, chapter: int) -> int:
        """The page count of ``chapter`` (PyMuPDF ``doc.chapter_page_count``)."""
        return self._doc.chapter_page_count(chapter)

    @property
    def last_location(self) -> tuple[int, int]:
        """The last ``(chapter, page)`` location (PyMuPDF ``doc.last_location``)."""
        return self._doc.last_location

    # --- document facts ---
    @property
    def is_pdf(self) -> bool:
        return self._doc.is_pdf

    @property
    def is_repaired(self) -> bool:
        return self._doc.is_repaired

    @property
    def version_count(self) -> int:
        """The number of cross-reference revisions — the ``startxref``/``/Prev``
        chain length (PyMuPDF ``doc.version_count``). ``1`` for a freshly authored
        or fully rewritten PDF; ``+1`` per appended incremental update."""
        return self._doc.version_count

    @property
    def is_encrypted(self) -> bool:
        return self._doc.is_encrypted

    @property
    def needs_pass(self) -> bool:
        return self._doc.needs_pass

    @property
    def permissions(self) -> int:
        return self._doc.permissions

    def authenticate(self, password) -> bool:
        """Authenticates ``password`` (str or bytes). Returns True on success."""
        return self._doc.authenticate(password)

    # --- text convenience ---
    def get_page_text(
        self,
        pno: int,
        option: str = "text",
        *,
        flags: int | None = None,
        sort: bool = False,
    ):
        """Extracts text from page ``pno`` (PyMuPDF ``Document.get_page_text``)."""
        return self._doc.get_page_text(pno, option, flags=flags, sort=sort)

    @property
    def metadata(self) -> dict[str, str] | None:
        """The document metadata dict with PyMuPDF keys (PRD §9.5), or ``None``
        while the document is still locked (matches PyMuPDF)."""
        return self._doc.metadata()

    # --- low-level xref read API ---
    def xref_length(self) -> int:
        return self._doc.xref_length()

    def xref_object(self, xref: int) -> str:
        return self._doc.xref_object(xref)

    def xref_get_key(self, xref: int, key: str):
        return self._doc.xref_get_key(xref, key)

    def xref_is_stream(self, xref: int) -> bool:
        return self._doc.xref_is_stream(xref)

    def xref_stream(self, xref: int) -> bytes:
        return self._doc.xref_stream(xref)

    def xref_is_font(self, xref: int) -> bool:
        """Whether object ``xref`` is a font dictionary (PyMuPDF
        ``doc.xref_is_font``)."""
        return self._doc.xref_is_font(int(xref))

    def xref_is_image(self, xref: int) -> bool:
        """Whether object ``xref`` is an image XObject (PyMuPDF
        ``doc.xref_is_image``)."""
        return self._doc.xref_is_image(int(xref))

    def xref_set_key(self, xref: int, key: str, value: str) -> None:
        """Sets dictionary key ``key`` of object ``xref`` to the PDF value parsed
        from ``value`` (PyMuPDF ``doc.xref_set_key``); ``"null"`` removes it."""
        self._doc.xref_set_key(int(xref), str(key), str(value))

    def xref_copy(self, source: int, target: int, *, keep=None) -> None:
        """Copies object ``source`` onto object ``target`` (PyMuPDF
        ``doc.xref_copy``)."""
        del keep
        self._doc.xref_copy(int(source), int(target))

    def xref_stream_raw(self, xref: int) -> bytes:
        """The raw (still filter-encoded) stream body of object ``xref`` (PyMuPDF
        ``doc.xref_stream_raw``); cf. :meth:`xref_stream` which decodes."""
        return self._doc.xref_stream_raw(int(xref))

    def is_stream(self, xref: int) -> bool:
        """Whether object ``xref`` is a stream (PyMuPDF ``doc.is_stream``)."""
        return self._doc.is_stream(int(xref))

    def xref_get_keys(self, xref: int) -> tuple:
        """The dictionary keys of object ``xref`` (PyMuPDF ``doc.xref_get_keys``),
        as a tuple of names without the leading slash."""
        return tuple(self._doc.xref_get_keys(int(xref)))

    def xref_is_xobject(self, xref: int) -> bool:
        """Whether object ``xref`` is a Form XObject (``/Subtype /Form``; PyMuPDF
        ``doc.xref_is_xobject`` — image XObjects use :meth:`xref_is_image`)."""
        return self._doc.xref_is_xobject(int(xref))

    def pdf_catalog(self) -> int:
        """The ``/Catalog`` (``/Root``) object's xref number (PyMuPDF
        ``doc.pdf_catalog``)."""
        return self._doc.pdf_catalog()

    def pdf_trailer(self, compressed: bool = False, ascii: bool = False) -> str:
        """The trailer dictionary as a string (PyMuPDF ``doc.pdf_trailer``)."""
        return self._doc.pdf_trailer(bool(compressed), bool(ascii))

    def get_new_xref(self) -> int:
        """Allocates a new, empty xref slot and returns its number (PyMuPDF
        ``doc.get_new_xref``)."""
        return self._doc.get_new_xref()

    def update_object(self, xref: int, text: str, page=None) -> None:
        """Replaces object ``xref``'s definition from a PDF-syntax string (PyMuPDF
        ``doc.update_object``). A dict update on a stream keeps the stream body."""
        self._doc.update_object(int(xref), str(text), page)

    def update_stream(
        self, xref: int, stream=None, new: bool = True, compress: bool = True
    ) -> None:
        """Sets object ``xref``'s stream body (PyMuPDF ``doc.update_stream``).
        ``stream`` is the decoded payload (``bytes`` or ``str``); ``new=True``
        allows promoting a plain dict object into a stream."""
        if stream is None:
            stream = b""
        self._doc.update_stream(int(xref), stream, bool(new), bool(compress))

    def resolve_names(self) -> dict:
        """Every named destination resolved to a dict (PyMuPDF
        ``doc.resolve_names``): ``{name: {"page": int, "to": (x, y),
        "zoom": float}}`` for ``/XYZ`` dests, else ``{"page": int,
        "dest": str}``."""
        return self._doc.resolve_names()

    def page_annot_xrefs(self, pno: int) -> list[tuple[int, int, str]]:
        """The annotations on page ``pno`` as ``(xref, type, id)`` tuples
        (PyMuPDF ``doc.page_annot_xrefs``): the annotation's ``xref``, its
        PyMuPDF integer annot-type code, and its ``/NM`` id (``""`` if none).
        Includes ``/Popup`` annotations, matching fitz's raw-``/Annots`` dump."""
        return [
            (xref, _ANNOT_TYPE_INT.get(subtype, -1), nm)
            for (xref, subtype, nm) in self._doc.page_annot_xrefs(int(pno))
        ]

    # --- catalog state / viewer prefs (PRD §C batch-5) -------------------

    @property
    def pagelayout(self) -> str:
        """The catalog ``/PageLayout`` (PyMuPDF ``doc.pagelayout``); defaults to
        ``"SinglePage"`` when absent."""
        return self._doc.pagelayout()

    def set_pagelayout(self, pagelayout: str) -> None:
        """Sets the catalog ``/PageLayout`` (PyMuPDF ``doc.set_pagelayout``)."""
        self._doc.set_pagelayout(str(pagelayout))

    @property
    def pagemode(self) -> str:
        """The catalog ``/PageMode`` (PyMuPDF ``doc.pagemode``); defaults to
        ``"UseNone"`` when absent."""
        return self._doc.pagemode()

    def set_pagemode(self, pagemode: str) -> None:
        """Sets the catalog ``/PageMode`` (PyMuPDF ``doc.set_pagemode``)."""
        self._doc.set_pagemode(str(pagemode))

    @property
    def language(self) -> str | None:
        """The catalog ``/Lang`` (PyMuPDF ``doc.language``), or ``None`` when
        absent."""
        return self._doc.language()

    def set_language(self, language: str | None = None) -> None:
        """Sets the catalog ``/Lang`` (PyMuPDF ``doc.set_language``). The tag is
        normalized to MuPDF's compact ISO-639 form; ``None`` / an empty / invalid
        tag removes ``/Lang``."""
        self._doc.set_language("" if language is None else str(language))

    @property
    def markinfo(self) -> dict:
        """The catalog ``/MarkInfo`` dict (PyMuPDF ``doc.markinfo``): the keys
        ``Marked``/``UserProperties``/``Suspects`` mapped to bools, or ``{}`` when
        there is no ``/MarkInfo``."""
        mi = self._doc.markinfo()
        if mi is None:
            return {}
        marked, user_properties, suspects = mi
        return {
            "Marked": marked,
            "UserProperties": user_properties,
            "Suspects": suspects,
        }

    def set_markinfo(self, markinfo: dict) -> bool:
        """Sets the catalog ``/MarkInfo`` dict (PyMuPDF ``doc.set_markinfo``).
        Missing keys default to ``False``; all three are written."""
        self._doc.set_markinfo(
            bool(markinfo.get("Marked", False)),
            bool(markinfo.get("UserProperties", False)),
            bool(markinfo.get("Suspects", False)),
        )
        return True

    def need_appearances(self, value: bool | None = None) -> bool | None:
        """Gets or sets the form ``/NeedAppearances`` flag (PyMuPDF
        ``doc.need_appearances``). Returns ``None`` when the document has no
        ``/AcroForm``; otherwise the (possibly just-set) flag."""
        if value is not None:
            self._doc.set_need_appearances(bool(value))
        if not self._doc.has_acroform():
            return None
        return self._doc.need_appearances()

    def get_sigflags(self) -> int:
        """The form ``/SigFlags`` integer, or ``-1`` when there is no
        ``/AcroForm`` (PyMuPDF ``doc.get_sigflags``)."""
        return self._doc.get_sigflags()

    @property
    def FormFonts(self) -> list[str]:  # noqa: N802 — PyMuPDF spelling
        """The font resource names in /AcroForm /DR /Font (PyMuPDF ``doc.FormFonts``)."""
        return list(self._doc.form_fonts())

    def xref_xml_metadata(self) -> int:
        """The object number of the catalog ``/Metadata`` XMP stream, or ``0``
        when absent (PyMuPDF ``doc.xref_xml_metadata``)."""
        return self._doc.xref_xml_metadata()

    def can_save_incrementally(self) -> bool:
        """Whether the document can be saved incrementally (PyMuPDF
        ``doc.can_save_incrementally``)."""
        return self._doc.can_save_incrementally()

    @property
    def is_dirty(self) -> bool:
        """Whether there are unsaved changes (PyMuPDF ``doc.is_dirty``)."""
        return self._doc.is_dirty()

    @property
    def is_closed(self) -> bool:
        """Whether the document has been closed (PyMuPDF ``doc.is_closed``)."""
        return self._closed

    @property
    def is_reflowable(self) -> bool:
        """Whether the document reflows (PyMuPDF ``doc.is_reflowable``); always
        ``False`` for a PDF."""
        return False

    @property
    def is_fast_webaccess(self) -> bool:
        """Whether the document is linearized / "fast web view" (PyMuPDF
        ``doc.is_fast_webaccess``)."""
        return self._doc.is_fast_webaccess()

    @property
    def name(self) -> str | None:
        """The file path the document was opened from, or ``None`` for a
        stream-opened / new document (PyMuPDF ``doc.name``)."""
        return self._name

    def subset_fonts(self, *args, **kwargs) -> int:
        """Reports the number of subsettable embedded fonts (PyMuPDF
        ``doc.subset_fonts``). Actual glyph subsetting is deferred; this never
        modifies the document and never raises."""
        return self._doc.subset_fonts(*args, **kwargs)

    def subset(self, *args, **kwargs) -> None:
        """Subsets the document's embedded fonts (PyMuPDF font-subset path).

        Mirrors PyMuPDF's MuPDF-backed subsetting entry point: it scans the
        embedded fonts and returns ``None`` (the MuPDF ``pdf_subset_fonts2``
        return convention). Glyph-level rewriting is deferred, so the document
        is never corrupted; this never raises."""
        self._doc.subset_fonts(*args, **kwargs)
        return None

    # --- extract_image (PRD §8.10) ---
    def extract_image(self, xref: int) -> dict:
        """The image XObject ``xref`` as a PyMuPDF-shaped dict (PyMuPDF
        ``doc.extract_image``): ``ext``, ``colorspace``, ``bpc``, ``width``,
        ``height``, ``n``, ``smask``, ``image`` (bytes)."""
        return self._doc.extract_image(int(xref))

    def get_page_pixmap(self, pno: int, **kw) -> Pixmap:
        """Renders page ``pno`` to a :class:`Pixmap` (PyMuPDF
        ``doc.get_page_pixmap``)."""
        return self.load_page(int(pno)).get_pixmap(**kw)

    def get_page_images(self, pno: int, full: bool = False) -> list[tuple]:
        """The images on page ``pno`` as PyMuPDF tuples (PyMuPDF
        ``doc.get_page_images``)."""
        return self.load_page(int(pno)).get_images(full=full)

    def get_page_fonts(self, pno: int, full: bool = False) -> list[tuple]:
        """The fonts on page ``pno`` as PyMuPDF tuples (PyMuPDF
        ``doc.get_page_fonts``)."""
        return self.load_page(int(pno)).get_fonts(full=full)

    def search_page_for(self, pno: int, text: str, **kw) -> list:
        """Searches page ``pno`` for ``text`` (PyMuPDF ``doc.search_page_for``).

        Returns a list of :class:`Quad` (``quads=True``) or :class:`Rect`."""
        return self.load_page(int(pno)).search_for(text, **kw)

    def to_html(self) -> str:
        """Returns all pages as a complete, browser-openable HTML5 document."""
        metadata = self.metadata or {}
        title = metadata.get("title", "").strip()
        if not title and self.name:
            title = os.path.basename(self.name)
        escaped_title = html.escape(title or "PDF document", quote=True)
        fragments = "\n".join(page.get_text("html") for page in self)
        body = f"{fragments}\n" if fragments else ""
        return (
            "<!doctype html>\n"
            "<html>\n"
            "<head>\n"
            '  <meta charset="utf-8">\n'
            '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"  <title>{escaped_title}</title>\n"
            "</head>\n"
            "<body>\n"
            f"{body}"
            "</body>\n"
            "</html>\n"
        )

    def save_html(self, path: str | os.PathLike[str]) -> None:
        """Writes :meth:`to_html` to ``path`` using UTF-8."""
        with builtins.open(
            os.fspath(path), "w", encoding="utf-8", newline="\n"
        ) as output:
            output.write(self.to_html())

    def get_text_layer_report(self) -> dict:
        """pdfspine 扩展：逐页调用 :meth:`Page.get_text_layer_profile` 的文档级汇总。

        返回 dict：

        - ``pages_total``：页数；
        - ``kinds``：``{kind: 页数}``，只含出现过的 kind；
        - ``needs_ocr`` / ``garbled`` / ``blank``：对应页的页号列表，升序。

        页号为 0 基，与 :attr:`Page.number` 及 ``doc[i]`` 下标一致。
        """
        kinds: dict[str, int] = {}
        needs_ocr: list[int] = []
        garbled: list[int] = []
        blank: list[int] = []
        for index in range(len(self)):
            profile = self[index].get_text_layer_profile()
            kind = profile["kind"]
            kinds[kind] = kinds.get(kind, 0) + 1
            if profile["needs_ocr"]:
                needs_ocr.append(index)
            if kind == "garbled":
                garbled.append(index)
            elif kind == "blank":
                blank.append(index)
        return {
            "pages_total": len(self),
            "kinds": kinds,
            "needs_ocr": needs_ocr,
            "garbled": garbled,
            "blank": blank,
        }

    def to_markdown(
        self,
        pages: Sequence[int] | None = None,
        *,
        page_separator: str = "\n\n-----\n\n",
        clip=None,
        tables: bool = True,
        table_strategy: str = "lines",
        heading_levels: int = 3,
        heading_ratio: float = 1.15,
        bold_headings: bool = True,
        emphasis: bool = True,
        images: bool = False,
        table_format: Literal["gfm", "html"] = "gfm",
        ocr: Literal["never", "auto"] = "never",
        ocr_dpi: int = 150,
        reading_order: Literal["auto", "engine", "coords", "layout"] = "auto",
        layout_options: Mapping[str, object] | None = None,
    ) -> str:
        """The document (or the 0-based ``pages`` given, in that order) as one
        Markdown string (pdfspine-original extension).

        Renders every page like :meth:`Page.to_markdown` with the same
        options (``table_format`` / ``ocr`` / ``ocr_dpi`` / ``reading_order`` /
        ``layout_options`` included, ``ocr`` decided per page; with
        ``reading_order="auto"`` the ONNX layout fallback is probed once, so
        after the first page falls back to ``"engine"`` the rest follow
        without retrying), except that the heading scale — body size and the
        size → level mapping — is computed once over all selected pages, so
        a level means the same thing on every page. Non-empty page fragments
        are joined with ``page_separator`` (a horizontal rule by default);
        empty pages contribute nothing. Returns ``""`` when no page has
        content, otherwise text ending with a single newline.
        """
        options = MarkdownOptions(
            tables=tables,
            table_strategy=table_strategy,
            heading_levels=heading_levels,
            heading_ratio=heading_ratio,
            bold_headings=bold_headings,
            emphasis=emphasis,
            images=images,
            table_format=table_format,
            ocr=ocr,
            ocr_dpi=ocr_dpi,
            reading_order=reading_order,
        )
        indices = range(len(self)) if pages is None else [int(p) for p in pages]
        sources = []
        order = options.reading_order
        for index in indices:
            page = self[index]
            data, regions, used = page._markdown_source(
                clip, options, layout_options, order=order
            )
            if order == "auto" and used == "engine":
                order = "engine"
            sources.append((page.number, data, regions))
        scale = compute_heading_scale((data for _, data, _ in sources), options)
        fragments = [
            render_page(data, regions, scale, options, page_number=number).strip()
            for number, data, regions in sources
        ]
        body = page_separator.join(fragment for fragment in fragments if fragment)
        return f"{body}\n" if body else ""

    def save_markdown(
        self,
        path: str | os.PathLike[str],
        pages: Sequence[int] | None = None,
        *,
        page_separator: str = "\n\n-----\n\n",
        clip=None,
        tables: bool = True,
        table_strategy: str = "lines",
        heading_levels: int = 3,
        heading_ratio: float = 1.15,
        bold_headings: bool = True,
        emphasis: bool = True,
        images: bool = False,
        table_format: Literal["gfm", "html"] = "gfm",
        ocr: Literal["never", "auto"] = "never",
        ocr_dpi: int = 150,
        reading_order: Literal["auto", "engine", "coords", "layout"] = "auto",
        layout_options: Mapping[str, object] | None = None,
    ) -> None:
        """Writes :meth:`to_markdown` (same arguments) to ``path`` using
        UTF-8 and ``\\n`` newlines; I/O errors propagate."""
        markdown = self.to_markdown(
            pages,
            page_separator=page_separator,
            clip=clip,
            tables=tables,
            table_strategy=table_strategy,
            heading_levels=heading_levels,
            heading_ratio=heading_ratio,
            bold_headings=bold_headings,
            emphasis=emphasis,
            images=images,
            table_format=table_format,
            ocr=ocr,
            ocr_dpi=ocr_dpi,
            reading_order=reading_order,
            layout_options=layout_options,
        )
        with builtins.open(
            os.fspath(path), "w", encoding="utf-8", newline="\n"
        ) as output:
            output.write(markdown)

    def extractImage(self, xref: int) -> dict:  # noqa: N802
        return self.extract_image(xref)

    # --- save (PRD §8.7 / §8.4) ---
    def save(
        self,
        filename: str | os.PathLike[str],
        *,
        garbage: int = 0,
        deflate: bool = False,
        incremental: bool = False,
        encryption: int | None = None,
        owner_pw: str | None = None,
        user_pw: str | None = None,
        permissions: int = -1,
        **_ignored,
    ) -> None:
        """Saves the document (PyMuPDF ``doc.save``).

        ``garbage`` 0–4, ``deflate`` compresses streams, ``incremental`` appends,
        ``encryption`` selects a method (``PDF_ENCRYPT_*``).
        """
        self._doc.save(
            os.fspath(filename),
            garbage=garbage,
            deflate=deflate,
            incremental=incremental,
            encryption=encryption,
            owner_pw=owner_pw,
            user_pw=user_pw,
            permissions=permissions,
        )

    def tobytes(
        self,
        *,
        garbage: int = 0,
        deflate: bool = False,
        incremental: bool = False,
        encryption: int | None = None,
        owner_pw: str | None = None,
        user_pw: str | None = None,
        permissions: int = -1,
        **_ignored,
    ) -> bytes:
        """Serializes the document to bytes (PyMuPDF ``doc.tobytes``/``write``)."""
        return self._doc.tobytes(
            garbage=garbage,
            deflate=deflate,
            incremental=incremental,
            encryption=encryption,
            owner_pw=owner_pw,
            user_pw=user_pw,
            permissions=permissions,
        )

    write = tobytes

    def convert_to_pdf(
        self, from_page: int = 0, to_page: int = -1, rotate: int = 0
    ) -> bytes:
        """Converts the document to PDF and returns the bytes (PyMuPDF
        ``doc.convert_to_pdf``).

        pdfspine documents are already PDF-backed — an image opened via
        :func:`open` is converted to a single-page PDF at open time — so this
        serializes the live document to PDF bytes that reparse cleanly via
        :func:`open`. The ``from_page`` / ``to_page`` / ``rotate`` arguments are
        accepted for PyMuPDF compatibility.
        """
        _ = (from_page, to_page, rotate)
        return self.tobytes()

    def pdfocr_tobytes(
        self,
        *,
        compress: bool = True,
        language: str = "eng",
        tessdata: str | None = None,
        dpi: int = 300,
        engine: str = "paddle",
    ) -> bytes:
        """Produces a searchable OCR "sandwich" PDF as bytes (PyMuPDF
        ``doc.pdfocr_tobytes``).

        Each page is rendered, OCR'd via the selected ``engine``, and rebuilt
        with the page image plus an invisible OCR text layer, so the result is
        selectable / searchable. ``dpi`` (an pdfspine extension) tunes the
        recognition resolution.

        ``engine`` selects the backend: ``"paddle"`` (default; pdfspine's
        pure-Rust PaddleOCR, stronger on CJK and requiring no external binary) or
        ``"tesseract"`` (the system Tesseract CLI kept for PyMuPDF compatibility).
        ``tessdata`` is ignored by PaddleOCR. Raises
        ``PdfUnsupportedError`` if the selected engine is unavailable.
        """
        if engine == "paddle":
            _ensure_ocr_models_env()
        return self._doc.pdfocr_tobytes(
            compress=compress,
            language=language,
            tessdata=tessdata,
            dpi=dpi,
            engine=engine,
        )

    def pdfocr_save(
        self,
        filename: str | os.PathLike[str],
        *,
        compress: bool = True,
        language: str = "eng",
        tessdata: str | None = None,
        dpi: int = 300,
        engine: str = "paddle",
    ) -> None:
        """Writes a searchable OCR "sandwich" PDF to ``filename`` (PyMuPDF
        ``doc.pdfocr_save``). See :meth:`pdfocr_tobytes` for ``engine``."""
        if engine == "paddle":
            _ensure_ocr_models_env()
        self._doc.pdfocr_save(
            os.fspath(filename),
            compress=compress,
            language=language,
            tessdata=tessdata,
            dpi=dpi,
            engine=engine,
        )

    def ez_save(self, filename: str | os.PathLike[str], **kwargs) -> None:
        """PyMuPDF ``ez_save`` — save with garbage collection + deflate defaults."""
        kwargs.setdefault("garbage", 3)
        kwargs.setdefault("deflate", True)
        self.save(filename, **kwargs)

    def saveIncr(self, filename: str | os.PathLike[str] | None = None) -> None:  # noqa: N802
        """PyMuPDF deprecated alias: incremental save."""
        if filename is None:
            raise ValueError("saveIncr() requires the original filename")
        self._doc.saveIncr(os.fspath(filename))

    # --- metadata write (PRD §8.9) ---
    def set_metadata(self, metadata: dict) -> None:
        """Writes the ``/Info`` metadata dict (PyMuPDF ``doc.set_metadata``)."""
        self._doc.set_metadata(
            {k: ("" if v is None else str(v)) for k, v in metadata.items()}
        )

    def setMetadata(self, metadata: dict) -> None:  # noqa: N802
        self.set_metadata(metadata)

    def get_xml_metadata(self) -> str:
        """The catalog XMP metadata string (PyMuPDF ``doc.get_xml_metadata``)."""
        return self._doc.get_xml_metadata()

    def set_xml_metadata(self, xml: str) -> None:
        """Sets the catalog XMP metadata stream (PyMuPDF ``doc.set_xml_metadata``)."""
        self._doc.set_xml_metadata(xml)

    def del_xml_metadata(self) -> None:
        """Removes the catalog XMP metadata stream (PyMuPDF
        ``doc.del_xml_metadata``)."""
        self._doc.del_xml_metadata()

    # --- TOC (PRD §8.9) ---
    @property
    def outline(self) -> Outline | None:
        """The document outline tree, or ``None`` (PyMuPDF ``doc.outline``)."""
        core = self._doc.outline
        return Outline(core) if core is not None else None

    def get_toc(self, simple: bool = True) -> list[list]:
        """The outline as ``[[level, title, page], …]`` (PyMuPDF ``doc.get_toc``)."""
        return [list(row) for row in self._doc.get_toc(simple)]

    def get_outline_xrefs(self) -> list[int]:
        """The outline-item object numbers in document order (PyMuPDF
        ``doc.get_outline_xrefs``). Empty when there is no outline."""
        return self._doc.get_outline_xrefs()

    def getToC(self, simple: bool = True) -> list[list]:  # noqa: N802
        return self.get_toc(simple)

    def set_toc(self, toc: list) -> None:
        """Builds the ``/Outlines`` tree (PyMuPDF ``doc.set_toc``). Raises on a
        level jump."""
        self._doc.set_toc([list(row) for row in toc])

    def setToC(self, toc: list) -> None:  # noqa: N802
        self.set_toc(toc)

    def set_toc_item(
        self,
        idx: int,
        dest_dict: dict | None = None,
        kind: int | None = None,
        pno: int | None = None,
        uri: str | None = None,
        title: str | None = None,
        to=None,
        filename: str | None = None,
        zoom: float = 0,
    ) -> None:
        """Updates the outline item at index ``idx`` (PyMuPDF ``doc.set_toc_item``).

        Mirrors PyMuPDF: changes the item's title and/or link destination in
        place (no full ``/Outlines`` rebuild). ``kind`` selects the link kind
        (``LINK_GOTO`` 1, ``LINK_URI`` 2); ``kind=LINK_NONE`` (0) deletes the
        item via :meth:`del_toc_item`. With ``kind=None`` only the title is
        updated (a no-op when ``title`` is also ``None``). A ``dest_dict``
        (as produced by ``get_toc(False)``) outranks the other parameters."""
        xref = self._doc.get_outline_xrefs()[idx]
        page_xref = 0
        if isinstance(dest_dict, dict):
            if dest_dict["kind"] == 1:  # LINK_GOTO
                pno = dest_dict["page"]
                page_xref = self.page_xref(pno)
                page_height = self.page_cropbox(pno).height
                to = dest_dict.get("to", Point(72, 36))
                to = Point(to)
                to.y = page_height - to.y
                dest_dict["to"] = to
            action = self._dest_action(page_xref, dest_dict)
            if not action.startswith("/A"):
                raise ValueError("bad bookmark dest")
            color = dest_dict.get("color")
            if color:
                color = tuple(float(c) for c in color)
                if len(color) != 3 or min(color) < 0 or max(color) > 1:
                    raise ValueError("bad color value")
            flags = int(bool(dest_dict.get("italic", False))) + 2 * int(
                bool(dest_dict.get("bold", False))
            )
            self._doc.update_toc_item(
                int(xref),
                action=action[2:],
                title=title,
                flags=flags,
                collapse=dest_dict.get("collapse"),
                color=color,
            )
            return None

        if kind == 0:  # LINK_NONE → delete
            return self.del_toc_item(idx)
        if kind is None and title is None:  # no-op
            return None
        if kind is None:  # title-only update
            self._doc.update_toc_item(int(xref), action=None, title=title)
            return None

        if kind == 1:  # LINK_GOTO
            if pno is None or pno not in range(1, self.page_count + 1):
                raise ValueError("bad page number")
            page_xref = self.page_xref(pno - 1)
            page_height = self.page_cropbox(pno - 1).height
            if to is None:
                to = Point(72, page_height - 36)
            else:
                to = Point(to)
                to.y = page_height - to.y

        ddict = {
            "kind": kind,
            "to": to,
            "uri": uri,
            "page": pno,
            "file": filename,
            "zoom": zoom,
        }
        action = self._dest_action(page_xref, ddict)
        if action == "" or not action.startswith("/A"):
            raise ValueError("bad bookmark dest")
        self._doc.update_toc_item(int(xref), action=action[2:], title=title)
        return None

    def setTocItem(self, idx: int, **kw) -> None:  # noqa: N802
        return self.set_toc_item(idx, **kw)

    def del_toc_item(self, idx: int) -> None:
        """Deletes (neutralizes) the outline item at index ``idx`` (PyMuPDF
        ``doc.del_toc_item``). The item is kept in the tree but its destination
        is removed and it is dimmed grey, exactly like PyMuPDF."""
        xref = self._doc.get_outline_xrefs()[idx]
        self._doc.remove_toc_item(int(xref))

    @staticmethod
    def _dest_action(page_xref: int, ddict: dict) -> str:
        """The PDF ``/A`` action body for a bookmark destination (PyMuPDF
        ``getDestStr``). Supports ``LINK_GOTO`` / ``LINK_URI``; other kinds
        yield ``""``."""
        kind = ddict.get("kind", 0)
        if kind == 0:  # LINK_NONE
            return ""
        if kind == 1:  # LINK_GOTO
            to = ddict.get("to") or Point(0, 0)
            left, top = to[0], to[1]
            zoom = ddict.get("zoom", 0) or 0
            return f"/A<</S/GoTo/D[{page_xref} 0 R/XYZ {left:g} {top:g} {zoom:g}]>>"
        if kind == 2:  # LINK_URI
            return f"/A<</S/URI/URI({ddict['uri']})>>"
        return ""

    # --- page ops + merge (PRD §8.7) ---
    def insert_pdf(
        self,
        docsrc: "Document",
        from_page: int | None = None,
        to_page: int | None = None,
        start_at: int | None = None,
        **_ignored,
    ) -> None:
        """Inserts pages from ``docsrc`` (PyMuPDF ``doc.insert_pdf``)."""
        self._doc.insert_pdf(
            docsrc._doc, from_page=from_page, to_page=to_page, start_at=start_at
        )

    def insertPDF(self, docsrc: "Document", **kwargs) -> None:  # noqa: N802
        self.insert_pdf(docsrc, **kwargs)

    def new_page(
        self, pno: int = -1, width: float = 595.0, height: float = 842.0
    ) -> Page:
        """Inserts a blank page, returning it (PyMuPDF ``doc.new_page``)."""
        return Page(self._doc.new_page(pno, width, height), self)

    def newPage(
        self, pno: int = -1, width: float = 595.0, height: float = 842.0
    ) -> Page:  # noqa: N802
        return self.new_page(pno, width, height)

    def delete_page(self, pno: int = -1) -> None:
        """Deletes the page at ``pno`` (PyMuPDF ``doc.delete_page``)."""
        if pno < 0:
            pno += self._doc.page_count
        self._doc.delete_page(pno)

    def select(self, pages: list[int]) -> None:
        """Keeps only ``pages`` in order (PyMuPDF ``doc.select``)."""
        self._doc.select([int(p) for p in pages])

    def copy_page(self, pno: int, to: int = -1) -> None:
        """Reference-copies page ``pno`` in front of page ``to`` (PyMuPDF
        ``doc.copy_page``); ``to == -1`` (or out of range) appends.

        This is a *shallow* copy — the new page shares the source's content and
        resources. For an independent deep copy use :meth:`fullcopy_page`.
        """
        count = self._doc.page_count
        if pno < 0:
            pno += count
        # PyMuPDF: insert the copy in front of page ``to`` (the new page becomes
        # page ``to``); ``to == -1`` / out-of-range appends at the end.
        target = count if to < 0 or to >= count else to
        self._doc.copy_page(int(pno), int(target))

    def move_page(self, pno: int, to: int = -1) -> None:
        """Moves page ``pno`` in front of page ``to`` (PyMuPDF ``doc.move_page``);
        ``to == -1`` (or out of range) moves it to the end."""
        count = self._doc.page_count
        if pno < 0:
            pno += count
        if to < 0 or to >= count:
            target = count  # append (clamped to post-removal length)
        else:
            # PyMuPDF inserts in front of original page ``to`` then removes the
            # original ``pno``; when ``pno`` precedes ``to`` that removal shifts
            # the final position down by one.
            target = to - 1 if pno < to else to
        self._doc.move_page(int(pno), int(target))

    def delete_pages(self, *args, **kw) -> None:
        """Deletes multiple pages (PyMuPDF ``doc.delete_pages``).

        Accepts the same forms as PyMuPDF:

        * ``delete_pages(from_page, to_page)`` / ``delete_pages(from_page=a,
          to_page=b)`` — the inclusive range ``a..=b``;
        * ``delete_pages(numbers)`` / ``delete_pages(numbers=[...])`` — an
          explicit list/tuple/range of page numbers;
        * ``delete_pages(n)`` — a single page.

        Negative page numbers count from the end. Pages are kept via
        :meth:`select` of the complement, so the operation is order-preserving.
        """
        count = self._doc.page_count

        def _norm(n: int) -> int:
            n = int(n)
            return n + count if n < 0 else n

        numbers: list[int]
        if "numbers" in kw:
            numbers = [_norm(n) for n in kw["numbers"]]
        elif "from_page" in kw or "to_page" in kw:
            frm = _norm(kw.get("from_page", 0))
            to = _norm(kw.get("to_page", count - 1))
            numbers = list(range(frm, to + 1))
        elif len(args) == 1 and isinstance(args[0], (list, tuple, range)):
            numbers = [_norm(n) for n in args[0]]
        elif len(args) == 2:
            frm, to = _norm(args[0]), _norm(args[1])
            numbers = list(range(frm, to + 1))
        elif len(args) == 1:
            numbers = [_norm(args[0])]
        else:
            raise ValueError(
                "delete_pages: expected (from, to), a list, or numbers=[...]"
            )

        drop = {n for n in numbers if 0 <= n < count}
        keep = [i for i in range(count) if i not in drop]
        self._doc.select(keep)

    def insert_page(
        self,
        pno: int,
        text=None,
        fontsize: float = 11,
        width: float = 595,
        height: float = 842,
        fontname: str = "helv",
        fontfile: str | None = None,
        color=None,
        **_ignored,
    ) -> int:
        """Inserts a new blank page in front of page ``pno`` (PyMuPDF
        ``doc.insert_page``); ``pno == -1`` appends.

        Optionally draws ``text`` (a string or list of strings, one per line)
        starting near the top-left. Returns the number of text lines inserted
        (``0`` when ``text`` is ``None``), matching PyMuPDF.
        """
        page = self.new_page(pno, width=width, height=height)
        if text is None:
            return 0
        lines = (
            text
            if isinstance(text, (list, tuple))
            else str(text).splitlines() or [str(text)]
        )
        page.insert_text(
            Point(50, 72),
            "\n".join(str(line) for line in lines),
            fontsize=fontsize,
            fontname=fontname,
            fontfile=fontfile,
            color=(0, 0, 0) if color is None else color,
        )
        return len(lines)

    def get_page_label(self, pno: int) -> str:
        """The page label of physical page ``pno`` (PyMuPDF helper)."""
        return self._doc.get_page_label(pno)

    def get_label(self, pno: int) -> str:
        """The computed ``/PageLabels`` label of page ``pno`` (PyMuPDF
        ``doc.get_page_label`` equivalent at the document level)."""
        if pno < 0:
            pno += self._doc.page_count
        return self._doc.get_page_label(int(pno))

    def get_page_labels(self) -> list[dict]:
        """The ``/Root /PageLabels`` rules (PyMuPDF ``doc.get_page_labels``).

        Returns a list of dicts ``{"startpage": int, "prefix": str, "style":
        str, "firstpagenum": int}``, one per number-tree range, sorted by start
        page. Empty when the document has no page labels.
        """
        return [
            {
                "startpage": start,
                "prefix": prefix,
                "style": style,
                "firstpagenum": first,
            }
            for start, style, prefix, first in self._doc.get_page_labels()
        ]

    def get_page_numbers(self, label: str, only_one: bool = False) -> list[int]:
        """The 0-based page numbers whose computed label equals ``label`` (PyMuPDF
        ``doc.get_page_numbers``). With ``only_one`` stops after the first hit."""
        out: list[int] = []
        for i in range(self._doc.page_count):
            if self._doc.get_page_label(i) == label:
                out.append(i)
                if only_one:
                    break
        return out

    def set_page_labels(self, labels) -> None:
        """Writes ``/Root /PageLabels`` (PyMuPDF ``doc.set_page_labels``).

        ``labels`` is a list of range dicts, each with ``startpage`` (0-based),
        ``prefix`` (str, optional), ``style`` (one of ``"D"``/``"r"``/``"R"``/
        ``"a"``/``"A"`` or ``""``), and ``firstpagenum`` (int, default 1). An
        empty list removes the labels.
        """
        specs = []
        for entry in labels:
            start = int(entry.get("startpage", 0))
            style = entry.get("style", "D")
            style = None if style in ("", None) else str(style)
            prefix = str(entry.get("prefix", "") or "")
            first = int(entry.get("firstpagenum", 1))
            specs.append((start, style, prefix, first))
        self._doc.set_page_labels(specs)

    def get_char_widths(self, xref: int, *_args, **_kwargs) -> list[tuple[int, float]]:
        """The glyph widths of font object ``xref`` (PyMuPDF ``doc.get_char_widths``).

        Returns ``(glyph_id, width)`` pairs where ``width`` is em-relative
        (``/Widths`` value divided by 1000)."""
        return self._doc.get_char_widths(int(xref))

    def extract_font(
        self, xref: int = 0, info_only: int = 0, named: object = None
    ) -> tuple[str, str, str, bytes] | dict:
        """Extracts the embedded font program + metadata for font object ``xref``
        (PyMuPDF ``doc.extract_font``).

        Returns ``(basefont, ext, type, buffer)`` — the ``/BaseFont`` name, the
        font-program format tag (``ttf`` / ``cff`` / ``cid`` / ``otf`` / ``pfa``
        / ``n/a``), the font ``/Subtype``, and the decoded font program bytes.
        ``buffer`` is empty when ``info_only`` is set, when the font is not
        embedded, or when ``xref`` is not a font (which yields
        ``("", "", "", b"")``). With ``named`` truthy, returns a dict
        ``{"name", "ext", "type", "content"}`` instead."""
        basefont, ext, ftype, buffer = self._doc.extract_font(
            int(xref), bool(info_only)
        )
        if named:
            return {"name": basefont, "ext": ext, "type": ftype, "content": buffer}
        return (basefont, ext, ftype, buffer)

    def extractFont(  # noqa: N802
        self, xref: int = 0, info_only: int = 0, named: object = None
    ) -> tuple[str, str, str, bytes] | dict:
        return self.extract_font(xref, info_only, named)

    def page_cropbox(self, pno: int) -> Rect:
        """The ``/CropBox`` of page ``pno`` as a :class:`Rect` (PyMuPDF ``doc.page_cropbox``)."""
        if pno < 0:
            pno += self._doc.page_count
        return _rect(self._doc.page_cropbox(pno))

    def page_mediabox(self, pno: int) -> Rect:
        """The ``/MediaBox`` of page ``pno`` as a :class:`Rect` (PyMuPDF ``doc.page_mediabox``)."""
        if pno < 0:
            pno += self._doc.page_count
        return _rect(self._doc.page_mediabox(pno))

    # --- undo/redo journal (PyMuPDF ``doc.journal_*``) ---
    def journal_enable(self) -> None:
        """Enables the undo/redo journal, recording the baseline state
        (PyMuPDF ``doc.journal_enable``)."""
        self._doc.journal_enable()

    def journal_is_enabled(self) -> bool:
        """Whether the journal is enabled (PyMuPDF ``doc.journal_is_enabled``)."""
        return self._doc.journal_is_enabled()

    def journal_save_state(self) -> None:
        """Records the current state as a journal checkpoint."""
        self._doc.journal_save_state()

    def journal_can_undo(self) -> bool:
        """Whether an undo is possible (PyMuPDF ``doc.journal_can_do`` undo)."""
        return self._doc.journal_can_undo()

    def journal_can_redo(self) -> bool:
        """Whether a redo is possible (PyMuPDF ``doc.journal_can_do`` redo)."""
        return self._doc.journal_can_redo()

    def journal_can_do(self) -> dict[str, bool]:
        """``{"undo": bool, "redo": bool}`` (PyMuPDF ``doc.journal_can_do``)."""
        return {
            "undo": self._doc.journal_can_undo(),
            "redo": self._doc.journal_can_redo(),
        }

    def journal_undo(self) -> bool:
        """Reverts to the previous checkpoint (PyMuPDF ``doc.journal_undo``)."""
        return self._doc.journal_undo()

    def journal_redo(self) -> bool:
        """Re-applies the next checkpoint (PyMuPDF ``doc.journal_redo``)."""
        return self._doc.journal_redo()

    # --- AcroForm forms (PRD §8.8) ---
    @property
    def is_form_pdf(self) -> bool:
        """Whether the document has an AcroForm (PyMuPDF ``doc.is_form_pdf``)."""
        return self._doc.is_form_pdf

    def form_field_names(self) -> list[str]:
        """The fully-qualified names of all form fields (PyMuPDF helper)."""
        return self._doc.form_field_names()

    def form_fill(self, name: str, value) -> None:
        """Sets the value of the form field ``name`` (PyMuPDF helper)."""
        self._doc.form_fill(name, value)

    def form_flatten(self) -> None:
        """Flattens (bakes) all form fields into page content (PyMuPDF helper)."""
        self._doc.form_flatten()

    # --- embedded files (PRD §8.9) ---
    def embfile_add(
        self,
        name: str,
        buffer,
        filename: str | None = None,
        ufilename: str | None = None,
        desc: str | None = None,
        **_ignored,
    ) -> None:
        """Embeds a file in the document (PyMuPDF ``doc.embfile_add``)."""
        self._doc.embfile_add(
            name,
            bytes(buffer),
            filename=filename,
            ufilename=ufilename,
            desc=desc,
        )

    def embfile_get(self, name: str) -> bytes:
        """The bytes of the embedded file ``name`` (PyMuPDF ``doc.embfile_get``)."""
        return self._doc.embfile_get(name)

    def embfile_del(self, name: str) -> None:
        """Deletes the embedded file ``name`` (PyMuPDF ``doc.embfile_del``)."""
        self._doc.embfile_del(name)

    def embfile_names(self) -> list[str]:
        """The names of all embedded files (PyMuPDF ``doc.embfile_names``)."""
        return self._doc.embfile_names()

    def embfile_count(self) -> int:
        """The number of embedded files (PyMuPDF ``doc.embfile_count``)."""
        return self._doc.embfile_count()

    def embfile_info(self, name: str) -> dict:
        """The metadata of the embedded file ``name`` (PyMuPDF ``doc.embfile_info``)."""
        return self._doc.embfile_info(name)

    def embfile_upd(
        self,
        item,
        buffer=None,
        filename: str | None = None,
        ufilename: str | None = None,
        desc: str | None = None,
        **_ignored,
    ) -> None:
        """Updates an item of the embedded-files array (PyMuPDF ``doc.embfile_upd``).

        ``item`` is the name or the zero-based index. Only the supplied
        parameters change; the rest are left as-is. The item's
        ``/Params/ModDate`` is stamped with the current time, matching fitz.
        """
        from .helpers import get_pdf_now

        names = self._doc.embfile_names()
        if isinstance(item, int):
            if not 0 <= item < len(names):
                raise ValueError(f"{item!r} not in EmbeddedFiles array.")
            name = names[item]
        else:
            name = str(item)
            if name not in names:
                raise ValueError(f"{name!r} not in EmbeddedFiles array.")
        self._doc.embfile_upd(
            name,
            None if buffer is None else bytes(buffer),
            filename=filename,
            ufilename=ufilename,
            desc=desc,
            mod_date=get_pdf_now(),
        )

    # --- sanitize / bake (PRD §8.8) ---
    def scrub(
        self,
        *,
        attached_files: bool = True,
        clean_pages: bool = True,
        embedded_files: bool = True,
        hidden_text: bool = True,
        javascript: bool = True,
        metadata: bool = True,
        redactions: bool = True,
        redact_images: int = 0,
        remove_links: bool = False,
        reset_fields: bool = True,
        reset_responses: bool = True,
        thumbnails: bool = True,
        xml_metadata: bool = True,
        **_ignored,
    ) -> None:
        """Removes sensitive content (PyMuPDF ``doc.scrub``).

        PyMuPDF's full set of toggles is accepted; the ones the core implements are
        metadata, javascript, attached/embedded files, links and XMP metadata.
        """
        self._doc.scrub(
            metadata=metadata,
            javascript=javascript,
            attached_files=(attached_files or embedded_files),
            remove_links=remove_links,
            xml_metadata=xml_metadata,
        )

    def bake(self, *, annots: bool = True, widgets: bool = True, **_ignored) -> None:
        """Bakes annotations and/or form widgets into page content (PyMuPDF ``doc.bake``)."""
        self._doc.bake(annots=annots, widgets=widgets)

    # --- optional content / layers (PRD §7, M7) ---
    def get_ocgs(self) -> dict[int, dict]:
        """The optional-content groups keyed by ``xref`` (PyMuPDF ``doc.get_ocgs``).

        Each value is a dict with ``name``, ``intent`` (list), ``on``, ``locked``.
        """
        return self._doc.get_ocgs()

    def layer_ui_configs(self) -> list[dict]:
        """The layer-panel UI configuration rows (PyMuPDF ``doc.layer_ui_configs``).

        Each row is a dict with ``number``, ``text``, ``depth``, ``type``
        (``"checkbox"``/``"label"``), ``on``, ``locked``.
        """
        return self._doc.layer_ui_configs()

    def ocg_state(self, xref: int) -> bool:
        """Whether the OCG ``xref`` is ON in the default config (layer state)."""
        return self._doc.ocg_state(int(xref))

    def get_layer(self, config: int = -1) -> dict:
        """The current ON/OFF/locked layer state (PyMuPDF ``doc.get_layer``).

        Returns a dict with ``on``/``off``/``locked`` xref lists for the default
        configuration (``config`` is accepted for compatibility).
        """
        on, off, locked = [], [], []
        for xref, info in self._doc.get_ocgs().items():
            (on if info["on"] else off).append(xref)
            if info["locked"]:
                locked.append(xref)
        return {"on": on, "off": off, "locked": locked}

    def set_layer(
        self,
        config: int = -1,
        *,
        on: list[int] | None = None,
        off: list[int] | None = None,
        locked: list[int] | None = None,
        **_ignored,
    ) -> None:
        """Bulk-sets layer visibility (PyMuPDF ``doc.set_layer``): ``on`` xrefs
        turned ON, ``off`` xrefs OFF (``config``/``locked`` accepted)."""
        self._doc.set_layer(
            on=[int(x) for x in (on or [])],
            off=[int(x) for x in (off or [])],
        )

    def add_ocg(
        self,
        name: str,
        config: int | None = None,
        *,
        on: bool = True,
        intent: str = "View",
        usage: str | None = None,
        **_ignored,
    ) -> int:
        """Adds an optional-content group, returning its ``xref`` (PyMuPDF
        ``doc.add_ocg``).

        ``config`` may be a string UI-label group (PyMuPDF also accepts an int
        config index, which is ignored here); ``on`` the initial visibility;
        ``intent`` the ``/Intent`` name.
        """
        cfg = config if isinstance(config, str) else None
        return self._doc.add_ocg(name, config=cfg, on=bool(on), intent=intent)

    def set_oc(self, xref: int, ocg: int) -> None:
        """Binds object ``xref`` to OCG ``ocg`` via its ``/OC`` entry (PyMuPDF
        ``doc.set_oc``)."""
        self._doc.set_oc(int(xref), int(ocg))

    # --- optional content: layer configurations / OCMDs ---
    def _require_open_for_layers(self) -> None:
        if self._closed:
            raise ValueError("document closed")

    def get_layers(self) -> list[dict]:
        """The alternate layer configurations in ``/OCProperties /Configs``
        (PyMuPDF ``doc.get_layers``).

        Each entry is a dict with ``number`` (the ``switch_layer`` argument),
        ``name`` and ``creator`` (``""`` when absent). The default
        configuration ``/D`` is not listed; a document without configurations
        yields ``[]``.
        """
        self._require_open_for_layers()
        return self._doc.get_layers()

    def add_layer(
        self, name: str, creator: str | None = None, on: list[int] | None = None
    ) -> None:
        """Appends an alternate layer configuration (PyMuPDF ``doc.add_layer``).

        The configuration gets ``/BaseState /OFF`` and turns ON only the OCG
        xrefs in ``on`` that exist in ``/OCGs`` (unknown xrefs are dropped).
        """
        self._require_open_for_layers()
        on_xrefs = [int(x) for x in on] if on else []
        self._doc.add_layer(
            str(name),
            creator=None if creator is None else str(creator),
            on=on_xrefs,
        )

    def switch_layer(self, config: int, as_default: int | bool = 0) -> None:
        """Activates layer configuration ``config`` (a ``get_layers`` number)
        for rendering / text extraction (PyMuPDF ``doc.switch_layer``).

        In-memory only unless ``as_default`` is truthy, which rewrites ``/D``
        from that configuration and deletes ``/Configs``. A negative ``config``
        is a no-op; with no configurations, ``config >= 1`` raises
        ``ValueError``.
        """
        self._require_open_for_layers()
        config = int(config)
        count = self._doc.layer_config_count()
        if count == 0:
            if config < 1:
                return
            raise ValueError("bad layer number")
        if config < 0:
            return
        if config >= count:
            raise ValueError("Illegal Layer config")
        self._doc.switch_layer(config)
        if as_default:
            self._doc.set_layer_config_as_default()

    def set_layer_ui_config(self, number: int | str, action: int = 0) -> None:
        """Sets (``action`` 0), toggles (1) or clears (2) the layer-panel row
        ``number`` of ``layer_ui_configs()`` — an index or a row ``text`` —
        in memory only (PyMuPDF ``doc.set_layer_ui_config``).

        Label rows and locked rows are ignored; switching a radio-box row ON
        clears its ``/RBGroups`` siblings.
        """
        self._require_open_for_layers()
        if isinstance(number, str):
            select = [
                ui["number"] for ui in self.layer_ui_configs() if ui["text"] == number
            ]
            if not select:
                raise ValueError(f"bad OCG '{number}'.")
            number = select[0]
        try:
            self._doc.set_layer_ui_config(int(number), int(action))
        except ValueError:
            raise ValueError("Out of range UI entry selected") from None

    def get_oc(self, xref: int) -> int:
        """The ``/OC`` (OCG or OCMD) xref of image / form XObject ``xref``, or
        0 when it has none (PyMuPDF ``doc.get_oc``)."""
        if self._closed or self.is_encrypted:
            raise ValueError("document close or encrypted")
        xref = int(xref)
        if not 0 < xref < self.xref_length():
            raise ValueError("bad xref")
        try:
            return self._doc.get_oc(xref)
        except ValueError:
            raise ValueError(f"bad object type at xref {xref}") from None

    def get_ocmd(self, xref: int) -> dict:
        """The definition of the OCMD ``xref`` (PyMuPDF ``doc.get_ocmd``): a
        dict with ``xref``, ``ocgs`` (xref list or ``None``), ``policy``
        (``"AnyOn"`` … or ``None``) and ``ve`` (a nested ``["and", 5, ["not",
        6]]`` list or ``None``)."""
        self._require_open_for_layers()
        xref = int(xref)
        if not 0 < xref < self.xref_length():
            raise ValueError("bad xref")
        try:
            return self._doc.get_ocmd(xref)
        except ValueError:
            raise ValueError("bad object type") from None

    def set_ocmd(
        self,
        xref: int = 0,
        ocgs: list[int] | None = None,
        policy: str | None = None,
        ve: list | None = None,
    ) -> int:
        """Creates (``xref == 0``) or replaces an Optional Content Membership
        Dictionary and returns its xref (PyMuPDF ``doc.set_ocmd``).

        ``ocgs`` lists OCG xrefs, ``policy`` is ``"AnyOn"`` (default) /
        ``"AllOn"`` / ``"AnyOff"`` / ``"AllOff"``, and ``ve`` is a visibility
        expression such as ``["and", 5, ["not", 6]]``. A replace writes the
        whole dictionary (omitted entries are dropped).
        """
        self._require_open_for_layers()
        all_ocgs = set(self.get_ocgs().keys())

        def ve_maker(expr: object) -> list:
            if not isinstance(expr, (list, tuple)) or len(expr) < 2:
                raise ValueError(f"bad 've' format: {expr}")
            head = expr[0]
            op = head.lower() if isinstance(head, str) else ""
            if op not in ("and", "or", "not"):
                raise ValueError(f"bad operand: {head}")
            if op == "not" and len(expr) != 2:
                raise ValueError(f"bad 've' format: {expr}")
            out: list = [op]
            for x in expr[1:]:
                if type(x) is int:
                    if x not in all_ocgs:
                        raise ValueError(f"bad OCG {x}")
                    out.append(x)
                else:
                    out.append(ve_maker(x))
            return out

        ocg_list: list[int] | None = None
        if ocgs and isinstance(ocgs, (list, tuple)):
            bad = set(ocgs).difference(all_ocgs)
            if bad:
                raise ValueError(f"bad OCGs: {bad}")
            ocg_list = [int(x) for x in ocgs]
        pol: str | None = None
        if policy:
            key = str(policy).lower()
            pols = {
                "anyon": "AnyOn",
                "allon": "AllOn",
                "anyoff": "AnyOff",
                "alloff": "AllOff",
            }
            if key not in pols:
                raise ValueError(f"bad policy: {key}")
            pol = pols[key]
        ve_norm = ve_maker(ve) if ve else None
        try:
            return self._doc.set_ocmd(int(xref), ocgs=ocg_list, policy=pol, ve=ve_norm)
        except ValueError:
            raise ValueError("bad xref or not an OCMD") from None

    # --- PyMuPDF deprecated camelCase aliases (OCG) ---
    def getOCGs(self) -> dict[int, dict]:  # noqa: N802
        return self.get_ocgs()

    def layerUIConfigs(self) -> list[dict]:  # noqa: N802
        return self.layer_ui_configs()

    def getLayer(self, config: int = -1) -> dict:  # noqa: N802
        return self.get_layer(config)

    def setLayer(self, *args, **kw) -> None:  # noqa: N802
        return self.set_layer(*args, **kw)

    def addOCG(self, *args, **kw) -> int:  # noqa: N802
        return self.add_ocg(*args, **kw)

    def setOC(self, xref: int, ocg: int) -> None:  # noqa: N802
        return self.set_oc(xref, ocg)

    # --- PyMuPDF deprecated camelCase aliases ---
    @property
    def isFormPDF(self) -> bool:  # noqa: N802
        return self.is_form_pdf

    def embfileAdd(self, *args, **kw) -> None:  # noqa: N802
        return self.embfile_add(*args, **kw)

    def embfileGet(self, name: str) -> bytes:  # noqa: N802
        return self.embfile_get(name)

    def embfileDel(self, name: str) -> None:  # noqa: N802
        return self.embfile_del(name)

    def embfileNames(self) -> list[str]:  # noqa: N802
        return self.embfile_names()

    def embfileCount(self) -> int:  # noqa: N802
        return self.embfile_count()

    def embfileInfo(self, name: str) -> dict:  # noqa: N802
        return self.embfile_info(name)

    def close(self) -> None:
        """Releases the document (drops the underlying Rust handle)."""
        self._doc = None  # type: ignore[assignment]
        self._closed = True

    def __enter__(self) -> "Document":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def insert_file(
        self,
        infile,
        from_page: int = -1,
        to_page: int = -1,
        start_at: int = -1,
        rotate: int = -1,
        links: bool = True,
        annots: bool = True,
        show_progress: int = 0,
        final: int = 1,
        **_ignored,
    ) -> None:
        """Inserts pages from an image / PDF source into this PDF (PyMuPDF
        ``doc.insert_file``). ``infile`` may be a :class:`Pixmap`, a
        :class:`Document`, raster image / PDF bytes, or a path to one. Non-image,
        non-PDF inputs raise :class:`~pdfspine._core.PdfUnsupportedError`
        (the in-scope subset per COMPAT.toml)."""
        close_src = True
        if isinstance(infile, Pixmap):
            src = _open_image_bytes(infile.tobytes("png"), None)
        elif isinstance(infile, Document):
            src, close_src = infile, False
        elif isinstance(infile, (bytes, bytearray)):
            src = open(stream=bytes(infile))
        else:  # 路径 / PathLike——交给 open() 判别（图片转 PDF，未知输入报错）
            src = open(infile)
        try:
            self.insert_pdf(
                src,
                from_page=None if from_page < 0 else from_page,
                to_page=None if to_page < 0 else to_page,
                start_at=None if start_at < 0 else start_at,
            )
        finally:
            if close_src:
                src.close()

    def __repr__(self) -> str:
        return f"<pdfspine.Document page_count={self.page_count}>"

    _DEFERRED = _deferred_members("Document")

    def __getattr__(self, name: str):
        if name in Document._DEFERRED:
            _raise_deferred("Document", name)
        raise AttributeError(f"'Document' object has no attribute {name!r}")


# A minimal, empty PDF used as the seed for ``open()`` with no arguments
# (PyMuPDF ``fitz.open()`` returns a new, empty PDF).
_BLANK_PDF = (
    b"%PDF-1.7\n"
    b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\n"
    b"trailer<</Root 1 0 R>>\n"
    b"%%EOF"
)


# File extensions PyMuPDF treats as raster image inputs (``fitz.open`` opens
# these by converting each frame to a one-page PDF; PRD §8.10).
_IMAGE_SUFFIXES = frozenset(
    {".png", ".jpg", ".jpeg", ".jpe", ".jfif", ".bmp", ".gif", ".webp", ".tif", ".tiff"}
)


def _open_image_bytes(data: bytes, name: str | None) -> Document:
    """Converts raster ``data`` to a single-/multi-page PDF :class:`Document`.

    Raises :class:`~pdfspine._core.PdfUnsupportedError` for genuinely non-image
    input (matching PyMuPDF ``fitz.open`` on an unknown stream)."""
    return Document(_core.open_bytes(_core.image_to_pdf(bytes(data))), name=name)


def open(
    filename: str | os.PathLike[str] | None = None,
    *,
    stream: bytes | None = None,
    filetype: str | None = None,
) -> Document:
    """Opens a document (PyMuPDF ``fitz.open``).

    Pass a path positionally, or in-memory bytes via ``stream=``. Called with no
    arguments, returns a new, empty PDF (PyMuPDF ``fitz.open()``). A raster image
    input (PNG/JPEG/BMP/GIF/WEBP/TIFF — by ``filetype``, path suffix, or content
    sniff) is transparently converted to a single-/multi-page PDF, matching
    PyMuPDF (PRD §8.10). The heavy parse runs with the GIL released in the Rust
    core (PRD §9.4).
    """
    ft = filetype.lower().lstrip(".") if filetype else None
    image_hint = ft is not None and f".{ft}" in _IMAGE_SUFFIXES
    if stream is not None:
        data = bytes(stream)
        if image_hint or not data.startswith(b"%PDF"):
            try:
                return _open_image_bytes(data, None)
            except PdfError:
                if image_hint:
                    raise
        return Document(_core.open_bytes(data))
    if filename is None:
        return Document(_core.open_bytes(_BLANK_PDF))
    path = os.fspath(filename)
    if image_hint or os.path.splitext(path)[1].lower() in _IMAGE_SUFFIXES:
        with builtins.open(path, "rb") as fh:
            return _open_image_bytes(fh.read(), path)
    return Document(_core.open(path), name=path)


# File suffixes ``markdown_to_pdf`` accepts as Markdown *files* (the empty
# string admits suffix-less paths like ``README``).
_MARKDOWN_SUFFIXES = frozenset({"", ".md", ".markdown", ".txt"})


def _font_bytes(
    value: str | os.PathLike[str] | bytes | bytearray | None, param: str
) -> bytes | None:
    """Coerces a ``font=`` / ``cjk_font=`` argument to raw font-program bytes.

    Accepts ``bytes``/``bytearray`` (used as-is) or a filesystem path
    (``str``/``os.PathLike``, read binary). Raises ``TypeError`` for any other
    type; an unreadable path raises the usual ``OSError``."""
    if value is None:
        return None
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if isinstance(value, (str, os.PathLike)):
        with builtins.open(os.fspath(value), "rb") as fh:
            return fh.read()
    raise TypeError(
        f"{param} must be a TTF/OTF file path (str/os.PathLike) or "
        f"bytes/bytearray, got {type(value).__name__}"
    )


def markdown_to_pdf(
    md_or_path: str | os.PathLike[str],
    *,
    font: str | os.PathLike[str] | bytes | bytearray | None = None,
    cjk_font: str | os.PathLike[str] | bytes | bytearray | None = None,
    base_dir: str | os.PathLike[str] | None = None,
    page_width: float | None = None,
    page_height: float | None = None,
    margins: float | tuple[float, float, float, float] | None = None,
    body_font_size: float | None = None,
    links: bool = True,
    toc: bool = True,
) -> Document:
    """Renders Markdown to a new PDF :class:`Document` (pdfspine original
    extension — not part of the PyMuPDF surface).

    Supports CommonMark plus the GFM extensions: tables, strikethrough and
    task lists; headings H1–H6, nested ordered/unordered lists, blockquotes,
    code blocks, horizontal rules, inline bold/italic/code and links (blue
    text plus a clickable ``/Link`` annotation). Layout is deterministic: the
    same input and options always produce the same PDF bytes.

    ``links`` (default ``True``) writes a ``/Link`` annotation over every link
    run: ``[text](https://…)`` and ``<autolinks>`` become URI actions;
    ``[text](#anchor)`` becomes a GoTo destination at the target heading's
    page and top edge (read back with :meth:`Page.get_links`). Anchors match
    GitHub-style heading slugs — lower-case, spaces → ``-``, punctuation
    dropped, duplicates suffixed ``-1``, ``-2``, … — or an explicit ``{#id}``
    heading attribute; an anchor that matches no heading gets no annotation.
    ``toc`` (default ``True``) writes the heading hierarchy as the PDF
    bookmark tree (:meth:`Document.get_toc`); a level jump such as ``#`` →
    ``###`` is normalized to one step. With both switched off — or for a
    document without links and headings — the output bytes are unchanged.

    >>> import pdfspine
    >>> doc = pdfspine.markdown_to_pdf(
    ...     "# Intro\\n\\nSee [Usage](#usage) or [docs](https://example.com).\\n\\n"
    ...     "## Usage\\n"
    ... )
    >>> doc.get_toc()
    [[1, 'Intro', 1], [2, 'Usage', 1]]
    >>> [(l["kind"], l.get("uri", l.get("page"))) for l in doc[0].get_links()]
    [(1, 0), (2, 'https://example.com')]

    ``md_or_path`` may be Markdown text or a file path. It is treated as a
    **file** only when, after ``os.fspath``, it names an existing regular file
    whose suffix is ``.md``/``.markdown``/``.txt`` or empty (e.g. ``README``);
    the file is then read as UTF-8 and, unless ``base_dir`` is given, the
    file's parent directory becomes the image base directory. Anything else —
    including a path that does not exist — is used verbatim as Markdown text.

    Fonts default to the built-in Base-14 set (Helvetica body/headings,
    Courier code; nothing embedded). ``font`` — a TTF/OTF path or its bytes —
    replaces the body/heading face (embedded once, subset). ``cjk_font`` is a
    **per-character fallback** for characters the active face cannot encode,
    e.g. Chinese (pass a CJK-capable TTF such as PingFang or Noto Sans CJK).
    Without ``cjk_font``, CJK characters degrade to missing glyphs (``?``) —
    never an error (PRD-NEXT §9, CJK Option A).

    Images (``![alt](src)``) load from local paths and ``data:`` URIs only —
    remote URLs are rejected, and **no network access** ever happens. Relative
    paths resolve against ``base_dir``; without one (and when ``md_or_path``
    is text, not a file) only absolute paths and ``data:`` URIs are accepted.

    ``page_width``/``page_height`` are in points (default A4, 595.32 ×
    841.92). ``margins`` is a single number for all four sides or a ``(top,
    right, bottom, left)`` 4-tuple (default 72). ``body_font_size`` defaults
    to 11; headings scale from it.

    Raises ``ValueError`` for a malformed ``margins``, ``TypeError`` for wrong
    argument types, ``OSError`` for an unreadable file path, and a typed
    :class:`~pdfspine._core.PdfError` subclass for unusable geometry, bad
    image data or an unparseable font program.
    """
    if not isinstance(md_or_path, (str, os.PathLike)):
        raise TypeError(
            f"md_or_path must be Markdown text (str) or a file path "
            f"(str/os.PathLike), got {type(md_or_path).__name__}"
        )
    source = os.fsdecode(os.fspath(md_or_path))
    md = source  # default: the argument is literal Markdown text
    if os.path.splitext(source)[1].lower() in _MARKDOWN_SUFFIXES and os.path.isfile(
        source
    ):
        with builtins.open(source, "r", encoding="utf-8") as fh:
            md = fh.read()
        if base_dir is None:
            base_dir = os.path.dirname(source) or "."

    margin_top = margin_right = margin_bottom = margin_left = None
    if margins is not None:
        if isinstance(margins, (int, float)):
            margin_top = margin_right = margin_bottom = margin_left = float(margins)
        else:
            try:
                margin_top, margin_right, margin_bottom, margin_left = (
                    float(v) for v in margins
                )
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    "margins must be a single number or a "
                    "(top, right, bottom, left) 4-tuple"
                ) from exc

    pdf = _core.markdown_to_pdf(
        md,
        page_width=page_width,
        page_height=page_height,
        margin_top=margin_top,
        margin_right=margin_right,
        margin_bottom=margin_bottom,
        margin_left=margin_left,
        body_font_size=body_font_size,
        font=_font_bytes(font, "font"),
        cjk_font=_font_bytes(cjk_font, "cjk_font"),
        base_dir=None if base_dir is None else os.fsdecode(os.fspath(base_dir)),
        links=bool(links),
        toc=bool(toc),
    )
    return Document(_core.open_bytes(pdf))
