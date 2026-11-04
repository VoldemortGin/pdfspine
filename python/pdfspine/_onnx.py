"""Optional ONNX vision backend: PP-DocLayout layout + SLANet-plus tables.

The two networks only predict *where* things are (layout regions, table cells).
Every character of text comes from the PDF text layer through pdfspine's native
word coordinates; the models never regenerate text. A page with no text layer
is OCR'd automatically when ``OnnxOptions.ocr_if_no_text`` is true (default).

Both models are Apache-2.0 (PaddleX/PaddleOCR upstream, ONNX exports published
by RapidAI). The layout detector is a PP-DocLayout RT-DETR: ``PP-DocLayoutV3``
(25 classes, 800x800, a per-box reading-order key and a dedicated
``vision_footnote`` class) by default, with the faster ``PP-DocLayout-L``
(23 classes, 640x640) available through ``OnnxOptions.layout_variant``. The
YOLO-based detector used before 2026-09-08
was dropped because its upstream repository, PyPI package and ONNX metadata all
declare AGPL-3.0; the evidence is in ``docs/table-structure-models-survey.md``
section 4.1.

Runtime dependencies (``onnxruntime``, ``numpy``, ``Pillow``) are imported
lazily, so importing :mod:`pdfspine` has no ML dependency and never loads a
model. Model weights are not shipped in the wheel: they are resolved from
``PDFSPINE_ONNX_MODELS`` or explicit ``OnnxOptions`` paths at call time.

Pre/post-processing follows RapidAI's ``rapid_layout`` (PP-DocLayout) and
``rapid_table`` (SLANet-plus) reference implementations: the page is resized to
the model's square input, scaled to ``[0, 1]`` RGB (no mean/std), and fed as
``image`` / ``im_shape`` / ``scale_factor``; the RT-DETR head returns
``(class_id, score, x0, y0, x1, y1)`` rows already in original-image pixels.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, fields
from html import escape
import math
import os
from pathlib import Path
import re
import threading
from typing import Any, Mapping, Sequence

from ._core import PdfUnsupportedError
from ._tatr import (
    _RenderedPage,
    _TableCrop,
    _TatrTableFinderRecord,
    _TatrTableRecord,
    _area,
    _box4,
    _crop_box_to_page,
    _image_box_to_page,
    _intersection_area,
    _intersects_clip,
    _iob,
    _make_crop,
    _page_box_to_image,
    _render_page,
)
from .geometry import Rect


MODELS_ENV = "PDFSPINE_ONNX_MODELS"

# The two PP-DocLayout variants (PaddleX RT-DETR heads, Apache-2.0). ``auto``
# picks the variant from the model file name, defaulting to PP-DocLayoutV3.
LAYOUT_VARIANTS: tuple[str, ...] = ("pp_doclayout_l", "pp_doclayoutv3")
LAYOUT_MODEL_FILES: dict[str, str] = {
    "pp_doclayout_l": "pp_doclayout_l.onnx",
    "pp_doclayoutv3": "pp_doc_layoutv3.onnx",
}
LAYOUT_MODEL_URLS: dict[str, str] = {
    "pp_doclayout_l": (
        "https://www.modelscope.cn/models/RapidAI/RapidDoc/resolve/v1.0.0/"
        "layout/PP-DocLayout-L/pp_doclayout_l.onnx"
    ),
    "pp_doclayoutv3": (
        "https://www.modelscope.cn/models/RapidAI/RapidLayout/resolve/v1.2.0/"
        "onnx/pp_doc_layout/pp_doc_layoutv3.onnx"
    ),
}
# Square input edge each variant was exported with. The real value is read back
# from the session's static ``image`` input shape; this is the fallback used
# before the session exists and for exports with a dynamic spatial dimension.
LAYOUT_INPUT_SIZES: dict[str, int] = {"pp_doclayout_l": 640, "pp_doclayoutv3": 800}
DEFAULT_LAYOUT_VARIANT = "pp_doclayoutv3"
LAYOUT_MODEL_FILE = LAYOUT_MODEL_FILES[DEFAULT_LAYOUT_VARIANT]
LAYOUT_MODEL_URL = LAYOUT_MODEL_URLS[DEFAULT_LAYOUT_VARIANT]

TABLE_MODEL_FILE = "slanet-plus.onnx"
TABLE_MODEL_URL = "https://www.modelscope.cn/models/RapidAI/RapidTable/resolve/v2.0.0/slanet-plus.onnx"

# PP-DocLayout-L classes, in class-id order. The RapidAI export also embeds this
# list in the ONNX metadata (``character``, one name per line); when present,
# the embedded list wins over this fallback.
PP_DOCLAYOUT_L_LABELS: tuple[str, ...] = (
    "paragraph_title",
    "image",
    "text",
    "number",
    "abstract",
    "content",
    "figure_title",
    "formula",
    "table",
    "table_title",
    "reference",
    "doc_title",
    "footnote",
    "header",
    "algorithm",
    "footer",
    "seal",
    "chart_title",
    "chart",
    "formula_number",
    "header_image",
    "footer_image",
    "aside_text",
)

# PP-DocLayoutV3 classes, in class-id order (alphabetical upstream). Adds
# ``vision_footnote`` (a note attached to a table/figure) and splits formulas
# into display/inline; it has no ``table_title`` — table and figure captions
# share ``figure_title``.
PP_DOCLAYOUTV3_LABELS: tuple[str, ...] = (
    "abstract",
    "algorithm",
    "aside_text",
    "chart",
    "content",
    "display_formula",
    "doc_title",
    "figure_title",
    "footer",
    "footer_image",
    "footnote",
    "formula_number",
    "header",
    "header_image",
    "image",
    "inline_formula",
    "number",
    "paragraph_title",
    "reference",
    "reference_content",
    "seal",
    "table",
    "text",
    "vertical_text",
    "vision_footnote",
)

# Back-compatible alias: the default variant's class list.
LAYOUT_LABELS: tuple[str, ...] = PP_DOCLAYOUTV3_LABELS

LAYOUT_LABELS_BY_VARIANT: dict[str, tuple[str, ...]] = {
    "pp_doclayout_l": PP_DOCLAYOUT_L_LABELS,
    "pp_doclayoutv3": PP_DOCLAYOUTV3_LABELS,
}

# PP-DocLayout class -> pdfspine layout label. The downstream vocabulary
# (`LayoutBlock.label`, `get_layout_html()`) is unchanged, so the HTML mapping
# and every consumer keep working; ``LayoutBlock.raw_label`` keeps the model's
# own class name. Anything not listed passes through unchanged.
LAYOUT_LABEL_MAP: dict[str, str] = {
    # body text and text-like regions
    "text": "plain text",
    "abstract": "plain text",
    "content": "plain text",
    "reference": "plain text",
    "reference_content": "plain text",
    "aside_text": "plain text",
    "algorithm": "plain text",
    "vertical_text": "plain text",
    # headings
    "paragraph_title": "title",
    "doc_title": "title",
    # graphics
    "image": "figure",
    "chart": "figure",
    "seal": "figure",
    "figure_title": "figure_caption",
    "chart_title": "figure_caption",
    # tables
    "table": "table",
    "table_title": "table_caption",
    # PP-DocLayout-L has no separate table footnote class; ``footnote`` is the
    # closest approximation (overridden for PP-DocLayoutV3 below).
    "footnote": "table_footnote",
    "vision_footnote": "table_footnote",
    # furniture that never carries body text
    "header": "abandon",
    "footer": "abandon",
    "number": "abandon",
    "header_image": "abandon",
    "footer_image": "abandon",
    # formulas
    "formula": "isolate_formula",
    "display_formula": "isolate_formula",
    "inline_formula": "isolate_formula",
    "formula_number": "formula_caption",
}

# PP-DocLayoutV3 has a dedicated ``vision_footnote`` for notes attached to a
# table or figure, so its ``footnote`` really is a page footnote: keep it as
# body text (rendered with a ``footnote`` CSS class).
LAYOUT_LABEL_MAP_V3: dict[str, str] = {**LAYOUT_LABEL_MAP, "footnote": "plain text"}

LAYOUT_LABEL_MAPS: dict[str, dict[str, str]] = {
    "pp_doclayout_l": LAYOUT_LABEL_MAP,
    "pp_doclayoutv3": LAYOUT_LABEL_MAP_V3,
}

# SLANet-plus structure vocabulary. Source: RapidAI RapidTable v2.0.0
# ``slanet-plus.onnx`` metadata key ``character`` (48 entries, identical to
# PaddleOCR's ``table_structure_dict_ch.txt`` with ``merge_no_span_structure``).
# The decoder prepends ``<sos>`` and appends ``<eos>``, giving the 50 classes of
# the structure output. When the loaded model carries its own ``character``
# metadata that list is used instead.
SLANET_STRUCTURE_DICT: tuple[str, ...] = (
    "<thead>",
    "</thead>",
    "<tbody>",
    "</tbody>",
    "<tr>",
    "</tr>",
    "<td",
    ">",
    "</td>",
    *(f' colspan="{n}"' for n in range(2, 21)),
    *(f' rowspan="{n}"' for n in range(2, 21)),
    "<td></td>",
)
_SOS = "<sos>"
_EOS = "<eos>"
_TD_TOKENS = frozenset({"<td", "<td></td>", "<td>"})

_IMAGENET_MEAN = (0.485, 0.456, 0.406)
_IMAGENET_STD = (0.229, 0.224, 0.225)

_TEXT_LABELS = {
    "title": "h2",
    "plain text": "p",
}
_CLASSED_LABELS = {
    "table_caption",
    "figure_caption",
    "table_footnote",
}
_FORMULA_LABELS = {"isolate_formula", "formula_caption"}
# Raw model classes that keep their own CSS class even though they normalise to
# a generic label (PP-DocLayoutV3 page footnotes become ``plain text``).
_RAW_CSS_LABELS = {"footnote"}


@dataclass(frozen=True)
class OnnxOptions:
    """Validated options for the opt-in ONNX layout/table backend."""

    dpi: int = 144
    layout_model: str | None = None
    table_model: str | None = None
    providers: str | tuple[str, ...] = "auto"
    layout_variant: str = "auto"
    layout_size: int | None = None
    layout_threshold: float = 0.5
    layout_nms_iou: float | None = 0.6
    table_size: int = 488
    table_min_score: float = 0.0
    channel_order: str = "bgr"
    crop_padding: int = 10
    # skip_layout=True skips the layout detector entirely and treats the
    # ``find_tables(clip=...)`` clip as the single table region (TSR-only
    # evaluation on gold crops); ``clip`` is then required.
    skip_layout: bool = False
    cell_postprocess: bool = True
    band_word_assignment: bool = False
    merge_symbol_columns: bool = True
    strip_dot_leaders: bool = True
    verify_spans: bool = False
    ocr_if_no_text: bool = True
    ocr_engine: str = "paddle"
    ocr_language: str = "eng"

    def __post_init__(self) -> None:
        for name in ("dpi", "table_size", "crop_padding"):
            if type(getattr(self, name)) is not int:
                raise TypeError(f"ONNX {name} must be an int")
        if self.layout_size is not None and type(self.layout_size) is not int:
            raise TypeError("ONNX layout_size must be an int or None")
        for name in ("layout_threshold", "table_min_score"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"ONNX {name} must be a real number")
            object.__setattr__(self, name, float(value))
        if self.layout_nms_iou is not None:
            value = self.layout_nms_iou
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError("ONNX layout_nms_iou must be a real number or None")
            object.__setattr__(self, "layout_nms_iou", float(value))
        for name in ("layout_model", "table_model"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, (str, os.PathLike)):
                raise TypeError(f"ONNX {name} must be a path or None")
            if value is not None:
                object.__setattr__(self, name, os.fspath(value))
        for name in ("channel_order", "layout_variant", "ocr_engine", "ocr_language"):
            if not isinstance(getattr(self, name), str):
                raise TypeError(f"ONNX {name} must be a string")
        object.__setattr__(self, "channel_order", self.channel_order.casefold().strip())
        object.__setattr__(
            self, "layout_variant", self.layout_variant.casefold().strip()
        )
        if isinstance(self.providers, str):
            object.__setattr__(self, "providers", self.providers.strip())
        elif isinstance(self.providers, Sequence) and all(
            isinstance(item, str) for item in self.providers
        ):
            object.__setattr__(self, "providers", tuple(self.providers))
        else:
            raise TypeError("ONNX providers must be 'auto' or a sequence of strings")
        for name in (
            "ocr_if_no_text",
            "skip_layout",
            "cell_postprocess",
            "band_word_assignment",
            "merge_symbol_columns",
            "strip_dot_leaders",
            "verify_spans",
        ):
            if type(getattr(self, name)) is not bool:
                raise TypeError(f"ONNX {name} must be a bool")
        self._validate()

    @classmethod
    def from_mapping(cls, value: Mapping[str, object] | None) -> "OnnxOptions":
        if value is None:
            return cls()
        if not isinstance(value, Mapping):
            raise TypeError("vision_options must be a mapping or None")
        known = {field.name for field in fields(cls)}
        unknown = sorted((key for key in value if key not in known), key=str)
        if unknown:
            raise TypeError(
                "unknown ONNX option(s): " + ", ".join(str(k) for k in unknown)
            )
        return cls(**dict(value))  # type: ignore[arg-type]

    def _validate(self) -> None:
        if not 36 <= self.dpi <= 600:
            raise ValueError("ONNX dpi must be between 36 and 600")
        if self.layout_size is not None and (
            self.layout_size < 32 or self.layout_size % 32
        ):
            raise ValueError("ONNX layout_size must be a positive multiple of 32")
        if self.layout_variant not in ("auto", *LAYOUT_VARIANTS):
            raise ValueError(
                "ONNX layout_variant must be 'auto' or one of "
                + ", ".join(repr(name) for name in LAYOUT_VARIANTS)
            )
        if self.table_size < 32:
            raise ValueError("ONNX table_size must be at least 32 pixels")
        for name in ("layout_threshold", "table_min_score"):
            value = getattr(self, name)
            if not math.isfinite(value) or not 0.0 <= value <= 1.0:
                raise ValueError(f"ONNX {name} must be in [0, 1]")
        if self.layout_nms_iou is not None and not 0.0 <= self.layout_nms_iou <= 1.0:
            raise ValueError("ONNX layout_nms_iou must be in [0, 1] or None")
        if self.channel_order not in {"bgr", "rgb"}:
            raise ValueError("ONNX channel_order must be 'bgr' or 'rgb'")
        if not 0 <= self.crop_padding <= 20:
            raise ValueError("ONNX crop_padding must be between 0 and 20 pixels")
        if isinstance(self.providers, str) and self.providers != "auto":
            raise ValueError(
                "ONNX providers must be 'auto' or a sequence of provider names"
            )
        if not isinstance(self.providers, str) and not self.providers:
            raise ValueError("ONNX providers sequence must not be empty")
        if not self.ocr_engine.strip() or not self.ocr_language.strip():
            raise ValueError("ONNX OCR engine and language must not be empty")


@dataclass(frozen=True)
class LayoutBlock:
    """One layout region in page coordinates (pdfspine extra; not in PyMuPDF).

    ``label`` is pdfspine's normalised class: ``title``, ``plain text``,
    ``abandon``, ``figure``, ``figure_caption``, ``table``, ``table_caption``,
    ``table_footnote``, ``isolate_formula`` or ``formula_caption``.
    ``raw_label`` is the PP-DocLayout class the model actually predicted (for
    example ``paragraph_title``, ``aside_text``, ``vision_footnote``); see
    :data:`LAYOUT_LABEL_MAP` for the mapping. It equals ``label`` when the model
    class needs no translation.
    """

    bbox: Rect
    label: str
    score: float
    raw_label: str = ""

    def __post_init__(self) -> None:
        if not self.raw_label:
            object.__setattr__(self, "raw_label", self.label)


# --------------------------------------------------------------------------- #
# Model file resolution and runtime cache
# --------------------------------------------------------------------------- #
def _variant_from_name(name: str) -> str:
    """Guess the PP-DocLayout variant from a model file name."""

    stem = os.path.basename(name).casefold()
    if "v3" in stem:
        return "pp_doclayoutv3"
    if "doclayout_l" in stem or "doclayout-l" in stem:
        return "pp_doclayout_l"
    return DEFAULT_LAYOUT_VARIANT


def _layout_variant(options: OnnxOptions) -> str:
    """Resolve ``layout_variant``: explicit value, else the file name, else V3."""

    if options.layout_variant != "auto":
        return options.layout_variant
    if options.layout_model:
        return _variant_from_name(options.layout_model)
    return DEFAULT_LAYOUT_VARIANT


def _model_paths(options: OnnxOptions) -> tuple[Path, Path]:
    """Resolve the two model files (existence is checked when they are loaded)."""

    root = os.environ.get(MODELS_ENV)
    base = Path(root).expanduser() if root else None

    def resolve(explicit: str | None, filename: str) -> Path:
        if explicit:
            return Path(explicit).expanduser()
        if base is not None:
            return base / filename
        return Path(filename)

    return (
        resolve(options.layout_model, LAYOUT_MODEL_FILES[_layout_variant(options)]),
        resolve(options.table_model, TABLE_MODEL_FILE),
    )


def _missing_model(
    kind: str, path: Path, variant: str = DEFAULT_LAYOUT_VARIANT
) -> PdfUnsupportedError:
    filename, url = (
        (LAYOUT_MODEL_FILES[variant], LAYOUT_MODEL_URLS[variant])
        if kind == "layout"
        else (TABLE_MODEL_FILE, TABLE_MODEL_URL)
    )
    return PdfUnsupportedError(
        f"The ONNX {kind} model was not found at {os.fspath(path)!r}. Download "
        f"{filename} from {url} into a directory and point {MODELS_ENV} at it, "
        f"or pass vision_options={{'{kind}_model': '/path/to/{filename}'}}. "
        "Model weights are never included in the pdfspine wheel."
    )


def _missing_runtime(exc: BaseException) -> PdfUnsupportedError:
    return PdfUnsupportedError(
        "The ONNX vision backend needs the optional runtime. Install it with "
        "`pip install 'pdfspine[onnx]'` (onnxruntime, numpy, Pillow). The base "
        f"pdfspine wheel intentionally does not include it ({type(exc).__name__}: {exc})."
    )


def _resolve_providers(
    requested: str | tuple[str, ...], available: Sequence[str]
) -> tuple[str, ...]:
    """Pick execution providers: CUDA when installed, CPU otherwise."""

    if requested == "auto":
        if "CUDAExecutionProvider" in available:
            return ("CUDAExecutionProvider", "CPUExecutionProvider")
        return ("CPUExecutionProvider",)
    missing = [name for name in requested if name not in available]
    if missing:
        raise PdfUnsupportedError(
            "ONNX execution provider(s) not available in this onnxruntime build: "
            + ", ".join(missing)
            + f" (available: {', '.join(available) or 'none'})"
        )
    return tuple(requested)


def _labels_from_metadata(metadata: Mapping[str, str]) -> tuple[str, ...] | None:
    names = metadata.get("names")
    if names:
        try:
            parsed = ast.literal_eval(names)
        except (ValueError, SyntaxError):
            parsed = None
        if isinstance(parsed, dict) and parsed:
            return tuple(str(parsed[key]) for key in sorted(parsed))
        if isinstance(parsed, (list, tuple)) and parsed:
            return tuple(str(item) for item in parsed)
    character = metadata.get("character")
    if character:
        lines = [line for line in character.split("\n") if line]
        if lines:
            return tuple(lines)
    return None


class _OnnxRuntime:
    """Lazily created onnxruntime sessions for both models, shared per process."""

    def __init__(
        self,
        layout_path: Path,
        table_path: Path,
        providers: str | tuple[str, ...],
        layout_variant: str = DEFAULT_LAYOUT_VARIANT,
    ) -> None:
        try:
            import numpy
            import onnxruntime
            from PIL import Image  # noqa: F401  (validated here, used lazily)
        except (ImportError, ModuleNotFoundError, OSError) as exc:
            raise _missing_runtime(exc) from exc
        self._np = numpy
        self._ort = onnxruntime
        self._paths = {"layout": layout_path, "table": table_path}
        self._sessions: dict[str, Any] = {}
        self._lock = threading.Lock()
        self.providers = _resolve_providers(
            providers, tuple(onnxruntime.get_available_providers())
        )
        self.layout_variant = layout_variant
        self._layout_labels: tuple[str, ...] = LAYOUT_LABELS_BY_VARIANT.get(
            layout_variant, PP_DOCLAYOUTV3_LABELS
        )
        self._label_map: dict[str, str] = LAYOUT_LABEL_MAPS.get(
            layout_variant, LAYOUT_LABEL_MAP_V3
        )
        self._layout_size = LAYOUT_INPUT_SIZES.get(layout_variant, 800)
        self._structure_dict: tuple[str, ...] = SLANET_STRUCTURE_DICT
        self.metadata: dict[str, Any] = {
            "backend": "onnx",
            "layout_model": os.fspath(layout_path),
            "layout_variant": layout_variant,
            "table_model": os.fspath(table_path),
            "providers": list(self.providers),
            "preprocessing": (
                f"pp-doclayout-{self._layout_size}-rgb/slanet-plus-488-imagenet"
            ),
        }

    def _session(self, kind: str) -> Any:
        with self._lock:
            session = self._sessions.get(kind)
            if session is not None:
                return session
            path = self._paths[kind]
            if not path.is_file():
                raise _missing_model(kind, path, self.layout_variant)
            options = self._ort.SessionOptions()
            options.log_severity_level = 3
            session = self._ort.InferenceSession(
                os.fspath(path), sess_options=options, providers=list(self.providers)
            )
            custom = dict(session.get_modelmeta().custom_metadata_map)
            embedded = _labels_from_metadata(custom)
            if embedded is not None:
                if kind == "layout":
                    self._layout_labels = embedded
                else:
                    self._structure_dict = embedded
            if kind == "layout":
                size = _input_edge(session)
                if size is not None:
                    self._layout_size = size
                    self.metadata["preprocessing"] = (
                        f"pp-doclayout-{size}-rgb/slanet-plus-488-imagenet"
                    )
            self._sessions[kind] = session
            return session

    @property
    def layout_labels(self) -> tuple[str, ...]:
        return self._layout_labels

    @property
    def layout_label_map(self) -> dict[str, str]:
        return self._label_map

    @property
    def structure_dict(self) -> tuple[str, ...]:
        return self._structure_dict

    def detect_layout(self, image: Any, options: OnnxOptions) -> list[dict[str, Any]]:
        session = self._session("layout")
        np = self._np
        size = options.layout_size or self._layout_size
        array, scale_factor = _layout_input(image, size, np)
        names = {spec.name for spec in session.get_inputs()}
        if "image" not in names:
            raise PdfUnsupportedError(
                "Unexpected PP-DocLayout inputs; expected an 'image' input, got "
                + (", ".join(sorted(names)) or "none")
            )
        feeds: dict[str, Any] = {"image": array}
        if "im_shape" in names:
            feeds["im_shape"] = np.asarray(
                [[float(size), float(size)]], dtype=np.float32
            )
        if "scale_factor" in names:
            feeds["scale_factor"] = np.asarray([scale_factor], dtype=np.float32)
        outputs = session.run(None, feeds)
        output = outputs[0]
        if output.ndim == 3:
            output = output[0]
        count = None
        if len(outputs) > 1:
            flat = outputs[1].reshape(-1)
            if flat.size:
                count = int(flat[0])
        return _decode_layout(
            output.tolist(),
            image.size,
            options.layout_threshold,
            self._layout_labels,
            self._label_map,
            options.layout_nms_iou,
            count,
        )

    def recognize_table(
        self, image: Any, options: OnnxOptions
    ) -> tuple[list[str], list[list[float]], list[float]]:
        session = self._session("table")
        np = self._np
        array = _table_input(image, options.table_size, options.channel_order, np)
        outputs = session.run(None, {session.get_inputs()[0].name: array})
        bbox_preds, structure_probs = _split_table_outputs(outputs)
        scale = float(max(image.size))
        return _decode_structure(
            structure_probs[0].tolist(),
            bbox_preds[0].tolist(),
            self._structure_dict,
            scale,
        )


@dataclass(frozen=True)
class _RuntimeSpec:
    layout_path: str
    table_path: str
    providers: str | tuple[str, ...]
    layout_variant: str = DEFAULT_LAYOUT_VARIANT


_MODEL_CACHE: dict[_RuntimeSpec, _OnnxRuntime] = {}
_MODEL_CACHE_LOCK = threading.Lock()


def _cached_runtime(spec: _RuntimeSpec) -> _OnnxRuntime:
    with _MODEL_CACHE_LOCK:
        cached = _MODEL_CACHE.get(spec)
        if cached is not None:
            return cached
        runtime = _OnnxRuntime(
            Path(spec.layout_path),
            Path(spec.table_path),
            spec.providers,
            spec.layout_variant,
        )
        if len(_MODEL_CACHE) >= 4:
            _MODEL_CACHE.pop(next(iter(_MODEL_CACHE)))
        _MODEL_CACHE[spec] = runtime
        return runtime


def clear_model_cache() -> None:
    """Drop cached onnxruntime sessions (mainly useful in tests)."""

    with _MODEL_CACHE_LOCK:
        _MODEL_CACHE.clear()


def _get_runtime(options: OnnxOptions) -> _OnnxRuntime:
    layout_path, table_path = _model_paths(options)
    return _cached_runtime(
        _RuntimeSpec(
            os.fspath(layout_path),
            os.fspath(table_path),
            options.providers,
            _layout_variant(options),
        )
    )


# --------------------------------------------------------------------------- #
# PP-DocLayout pre/post-processing
# --------------------------------------------------------------------------- #
def _input_edge(session: Any) -> int | None:
    """Read the static square edge of the session's ``image`` input, if any."""

    for spec in session.get_inputs():
        if spec.name != "image":
            continue
        shape = list(getattr(spec, "shape", ()) or ())
        if len(shape) != 4:
            return None
        height, width = shape[2], shape[3]
        if isinstance(height, int) and isinstance(width, int) and height == width > 0:
            return int(height)
        return None
    return None


def _layout_input(image: Any, size: int, np: Any) -> tuple[Any, tuple[float, float]]:
    """Resize to ``size``x``size`` RGB in ``[0, 1]``, NCHW float32.

    PP-DocLayout is a PaddleDetection RT-DETR export: it only rescales to
    ``[0, 1]`` (no ImageNet mean/std, no letterbox) and recovers the original
    image size inside the head as ``im_shape / scale_factor``. The returned
    ``scale_factor`` is PaddleDetection's ``(resize_h / h, resize_w / w)``
    order, so the predicted boxes come back in original-image pixels.
    """

    from PIL import Image

    width, height = image.size
    if width <= 0 or height <= 0:
        raise PdfUnsupportedError("Cannot run layout detection on an empty page image")
    resized = image.convert("RGB").resize((size, size), Image.BILINEAR)
    array = np.asarray(resized, dtype=np.float32) / 255.0
    array = np.ascontiguousarray(array.transpose(2, 0, 1))[None]
    return array, (size / float(height), size / float(width))


def _nms(
    boxes: list[dict[str, Any]], iou_threshold: float, per_class: bool = True
) -> list[dict[str, Any]]:
    """Greedy NMS, by default only between boxes of the same model class.

    RT-DETR has no NMS of its own and emits the top-k (query, class) pairs, so
    a same-class pass removes the duplicate boxes it produces.
    """

    kept: list[dict[str, Any]] = []
    for candidate in sorted(boxes, key=lambda b: -float(b["score"])):
        suppressed = False
        for existing in kept:
            if per_class and existing.get("raw_label") != candidate.get("raw_label"):
                continue
            inter = _intersection_area(candidate["bbox"], existing["bbox"])
            union = _area(candidate["bbox"]) + _area(existing["bbox"]) - inter
            if union > 0 and inter / union >= iou_threshold:
                suppressed = True
                break
        if not suppressed:
            kept.append(candidate)
    return kept


def _decode_layout(
    rows: Sequence[Sequence[float]],
    image_size: tuple[int, int],
    threshold: float,
    labels: Sequence[str],
    label_map: Mapping[str, str] | None = None,
    nms_iou: float | None = None,
    count: int | None = None,
) -> list[dict[str, Any]]:
    """Decode PP-DocLayout RT-DETR rows ``[cls, score, x0, y0, x1, y1(, order)]``.

    Coordinates are already in original-image pixels. Rows with a negative
    class id are the head's padding and are skipped. PP-DocLayoutV3 adds a
    seventh column: a monotonically increasing reading-order key, kept as
    ``read_order``.
    """

    width, height = image_size
    if count is not None and 0 <= count < len(rows):
        rows = rows[:count]
    mapping = label_map if label_map is not None else LAYOUT_LABEL_MAP
    results: list[dict[str, Any]] = []
    for row in rows:
        if len(row) < 6:
            continue
        class_id = int(row[0])
        if class_id < 0:
            continue
        score = float(row[1])
        if not math.isfinite(score) or score < threshold:
            continue
        raw_label = labels[class_id] if class_id < len(labels) else str(class_id)
        bbox = (
            max(0.0, min(float(width), float(row[2]))),
            max(0.0, min(float(height), float(row[3]))),
            max(0.0, min(float(width), float(row[4]))),
            max(0.0, min(float(height), float(row[5]))),
        )
        if _area(bbox) <= 0:
            continue
        item: dict[str, Any] = {
            "label": mapping.get(raw_label, raw_label),
            "raw_label": raw_label,
            "score": score,
            "bbox": bbox,
        }
        if len(row) >= 7:
            order = float(row[6])
            if math.isfinite(order):
                item["read_order"] = order
        results.append(item)
    if nms_iou is not None:
        results = _nms(results, nms_iou)
    results.sort(key=lambda item: -float(item["score"]))
    return results


# --------------------------------------------------------------------------- #
# SLANet-plus pre/post-processing
# --------------------------------------------------------------------------- #
def _table_input(image: Any, size: int, channel_order: str, np: Any) -> Any:
    """Resize the long side to ``size``, ImageNet-normalise, zero-pad, NCHW."""

    from PIL import Image

    width, height = image.size
    ratio = size / max(width, height)
    new_width = max(1, int(width * ratio))
    new_height = max(1, int(height * ratio))
    resized = image.convert("RGB").resize((new_width, new_height), Image.BILINEAR)
    array = np.asarray(resized, dtype=np.float32) / 255.0
    if channel_order == "bgr":
        array = array[:, :, ::-1]
    mean = np.asarray(_IMAGENET_MEAN, dtype=np.float32)
    std = np.asarray(_IMAGENET_STD, dtype=np.float32)
    array = (array - mean) / std
    canvas = np.zeros((size, size, 3), dtype=np.float32)
    canvas[:new_height, :new_width, :] = array
    return np.ascontiguousarray(canvas.transpose(2, 0, 1))[None]


def _split_table_outputs(outputs: Sequence[Any]) -> tuple[Any, Any]:
    """Identify (bbox_preds, structure_probs) by their last dimension, not index."""

    bbox_preds = None
    structure_probs = None
    for output in outputs:
        last = int(output.shape[-1])
        if last == 8 and bbox_preds is None:
            bbox_preds = output
        elif last > 8 and structure_probs is None:
            structure_probs = output
    if bbox_preds is None or structure_probs is None:
        shapes = [tuple(int(v) for v in output.shape) for output in outputs]
        raise PdfUnsupportedError(
            "Unexpected SLANet-plus outputs; expected one [*, *, 8] bbox tensor and "
            f"one [*, *, N] structure tensor, got shapes {shapes}"
        )
    return bbox_preds, structure_probs


def _decode_structure(
    structure_probs: Sequence[Sequence[float]],
    bbox_preds: Sequence[Sequence[float]],
    dictionary: Sequence[str],
    scale: float,
) -> tuple[list[str], list[list[float]], list[float]]:
    """Greedy-decode structure tokens; one axis-aligned box per ``<td`` token.

    ``structure_probs`` is ``[L, len(dictionary) + 2]`` (``<sos>`` first,
    ``<eos>`` last), ``bbox_preds`` is ``[L, 8]`` normalised quad corners.
    Boxes are returned in crop pixels (``normalised * scale``).
    """

    characters = [_SOS, *dictionary, _EOS]
    eos_index = len(characters) - 1
    tokens: list[str] = []
    boxes: list[list[float]] = []
    scores: list[float] = []
    for step, probs in enumerate(structure_probs):
        best = 0
        best_prob = float(probs[0]) if probs else 0.0
        for index, prob in enumerate(probs):
            value = float(prob)
            if value > best_prob:
                best, best_prob = index, value
        if best == eos_index and step > 0:
            break
        if best == 0 or best >= len(characters):
            continue
        token = characters[best]
        if token in _TD_TOKENS:
            quad = (
                [float(v) for v in bbox_preds[step]] if step < len(bbox_preds) else []
            )
            boxes.append(_quad_to_rect(quad, scale))
        tokens.append(token)
        scores.append(best_prob)
    return tokens, boxes, scores


def _quad_to_rect(quad: Sequence[float], scale: float) -> list[float]:
    if len(quad) >= 8:
        xs = [float(quad[i]) * scale for i in range(0, 8, 2)]
        ys = [float(quad[i]) * scale for i in range(1, 8, 2)]
    elif len(quad) == 4:
        xs = [float(quad[0]) * scale, float(quad[2]) * scale]
        ys = [float(quad[1]) * scale, float(quad[3]) * scale]
    else:
        return [0.0, 0.0, 0.0, 0.0]
    return [min(xs), min(ys), max(xs), max(ys)]


def _span_value(token: str, name: str) -> int | None:
    prefix = f' {name}="'
    if token.startswith(prefix) and token.endswith('"'):
        digits = token[len(prefix) : -1]
        if digits.isdecimal():
            return max(1, int(digits))
    return None


def _structure_to_cells(
    tokens: Sequence[str],
    boxes: Sequence[Sequence[float]],
    scores: Sequence[float] | None = None,
    *,
    _strict: bool = False,
) -> list[dict[str, Any]]:
    """Turn the HTML structure tokens into grid cells with row/column spans."""

    from ._tatr import _STRICT_MAX_GRID_SLOTS

    max_row = max_column = 0
    cells: list[dict[str, Any]] = []
    occupied: set[tuple[int, int]] = set()
    row = -1
    column = 0
    in_header = False
    box_index = 0
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token == "<thead>":
            in_header = True
        elif token == "</thead>":
            in_header = False
        elif token == "<tr>":
            row += 1
            column = 0
        elif token in _TD_TOKENS:
            invalid_span = False
            colspan = rowspan = 1
            score = (
                float(scores[index])
                if scores is not None and index < len(scores)
                else 1.0
            )
            if token == "<td":
                cursor = index + 1
                while cursor < len(tokens) and tokens[cursor] != ">":
                    attribute = tokens[cursor]
                    if _strict and any(
                        attribute.startswith(f" {name}=")
                        for name in ("colspan", "rowspan")
                    ):
                        digits = attribute.partition('="')[2].removesuffix('"')
                        if not digits.isdecimal() or not 1 <= int(digits) <= 10000:
                            invalid_span = True
                            cursor += 1
                            continue
                    value = _span_value(attribute, "colspan")
                    if value is not None:
                        colspan = value
                    value = _span_value(attribute, "rowspan")
                    if value is not None:
                        rowspan = value
                    cursor += 1
                if _strict and cursor >= len(tokens):
                    invalid_span = True
                index = cursor
            if row < 0:
                row = 0
            while (row, column) in occupied:
                column += 1
            max_row, max_column = (
                max(max_row, row + rowspan),
                max(max_column, column + colspan),
            )
            if _strict and (
                max_row * max_column > _STRICT_MAX_GRID_SLOTS
                or invalid_span
                or rowspan * colspan > _STRICT_MAX_GRID_SLOTS
                or len(occupied) + rowspan * colspan > _STRICT_MAX_GRID_SLOTS
            ):
                # Preserve one invalid final candidate without allocating its
                # untrusted occupied grid. The public permissive path is unchanged.
                invalid_span = True
                rowspan = colspan = 1
            rows = list(range(row, row + rowspan))
            columns = list(range(column, column + colspan))
            occupied.update((r, c) for r in rows for c in columns)
            bbox = list(boxes[box_index]) if box_index < len(boxes) else None
            box_index += 1
            cells.append(
                {
                    "row_nums": [] if _strict and invalid_span else rows,
                    "column_nums": [] if _strict and invalid_span else columns,
                    "bbox": bbox,
                    "header": in_header,
                    "score": score,
                    "cell_text": "",
                }
            )
            column += colspan
        index += 1
    if _strict:
        return cells
    return [
        cell for cell in cells if cell["bbox"] is not None and _area(cell["bbox"]) > 0
    ]


# --------------------------------------------------------------------------- #
# Text-layer words -> cells / blocks
# --------------------------------------------------------------------------- #
def _group_lines(words: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Cluster words into visual lines by vertical overlap, left-to-right."""

    ordered = sorted(
        words, key=lambda w: ((w["bbox"][1] + w["bbox"][3]) / 2.0, w["bbox"][0])
    )
    lines: list[list[dict[str, Any]]] = []
    for word in ordered:
        y0, y1 = word["bbox"][1], word["bbox"][3]
        if lines:
            line = lines[-1]
            ly0 = min(w["bbox"][1] for w in line)
            ly1 = max(w["bbox"][3] for w in line)
            overlap = min(y1, ly1) - max(y0, ly0)
            if overlap > 0.5 * min(y1 - y0, ly1 - ly0):
                line.append(word)
                continue
        lines.append([word])
    for line in lines:
        line.sort(key=lambda w: w["bbox"][0])
    return lines


def _lines_text(words: list[dict[str, Any]]) -> list[str]:
    return [" ".join(str(w["text"]) for w in line) for line in _group_lines(words)]


def _rect_distance(point: tuple[float, float], rect: Sequence[float]) -> float:
    dx = max(rect[0] - point[0], 0.0, point[0] - rect[2])
    dy = max(rect[1] - point[1], 0.0, point[1] - rect[3])
    return math.hypot(dx, dy)


def _assign_words(
    cells: list[dict[str, Any]], tokens: Sequence[Mapping[str, Any]]
) -> float:
    """Assign each text-layer word to the cell it overlaps most; fill ``cell_text``.

    Returns the fraction of words that landed in a cell (0.0 when none).
    """

    buckets: dict[int, list[dict[str, Any]]] = {}
    assigned = 0
    for token in tokens:
        tb = _box4(token["bbox"])
        token_area = _area(tb)
        best_index = -1
        best_overlap = 0.0
        for index, cell in enumerate(cells):
            overlap = _intersection_area(tb, cell["bbox"])
            if overlap > best_overlap:
                best_index, best_overlap = index, overlap
        if best_index < 0 or token_area <= 0 or best_overlap / token_area < 0.5:
            cx = (tb[0] + tb[2]) / 2.0
            cy = (tb[1] + tb[3]) / 2.0
            best_index = -1
            for index, cell in enumerate(cells):
                bx0, by0, bx1, by1 = cell["bbox"]
                if bx0 <= cx <= bx1 and by0 <= cy <= by1:
                    best_index = index
                    break
            if best_index < 0 and cells:
                # Every crop word belongs to the table: never drop text-layer
                # words, fall back to the nearest cell (rect distance).
                best_index = min(
                    range(len(cells)),
                    key=lambda i: _rect_distance((cx, cy), cells[i]["bbox"]),
                )
        if best_index < 0:
            continue
        assigned += 1
        buckets.setdefault(best_index, []).append(dict(token))
    for index, cell in enumerate(cells):
        cell["_words"] = buckets.get(index, [])
        cell["cell_text"] = "\n".join(_lines_text(buckets.get(index, [])))
    return assigned / len(tokens) if tokens else 0.0


# --------------------------------------------------------------------------- #
# Cell post-processing
# --------------------------------------------------------------------------- #
# Symbols that financial tables typeset in a column of their own. SLANet-plus
# reliably predicts such a column as a real grid column; FinTabNet.c gold (and
# every other human annotation) keeps "$ 1,234" as one cell. ``_LEFT_SYMBOLS``
# belong to the cell on their left ("82 %", "(1,234 )"), the rest to the cell on
# their right. Dashes are deliberately absent: an em-dash column is a real
# value column meaning "nil".
_LEFT_SYMBOLS = frozenset("%)]}")
_RIGHT_SYMBOLS = frozenset("$€£¥₩₹([{")
_SYMBOL_CHARS = _LEFT_SYMBOLS | _RIGHT_SYMBOLS
# Dotted leaders ("Revenue . . . . 1,234") tokenise either as one long run of
# dots or as a string of single-dot words.
_DOT_RUN = re.compile(r"[.·•…]{3,}")
_DOT_TOKEN = re.compile(r"^[.·•…]+$")


def _strip_dot_leaders(line: str) -> str:
    """Remove dotted-leader runs from one line of cell text.

    Runs of three or more dots are deleted inside a token; whole tokens made of
    dots are dropped when the line holds three or more of them (the ``. . . .``
    spelling) or when they sit at either end of the line (a leader clipped by
    the crop boundary). An interior lone dot is kept, so a decimal point
    tokenised on its own never merges two numbers.
    """

    tokens = [token for token in (_DOT_RUN.sub("", t) for t in line.split()) if token]
    dots = [index for index, token in enumerate(tokens) if _DOT_TOKEN.match(token)]
    if len(dots) >= 3:
        tokens = [t for index, t in enumerate(tokens) if index not in set(dots)]
    else:
        while tokens and _DOT_TOKEN.match(tokens[0]):
            tokens.pop(0)
        while tokens and _DOT_TOKEN.match(tokens[-1]):
            tokens.pop()
    return " ".join(tokens)


def _apply_cell_text(cells: Sequence[dict[str, Any]], *, strip_leaders: bool) -> None:
    """Rebuild ``cell_text`` from each cell's assigned words."""

    for cell in cells:
        words = list(cell.get("_words") or ())
        lines = _lines_text(words)
        if strip_leaders:
            lines = [text for text in map(_strip_dot_leaders, lines) if text]
        cell["cell_text"] = "\n".join(lines)


def _cell_bands(
    cells: Sequence[Mapping[str, Any]], *, axis: int
) -> tuple[list[tuple[float, float]], list[tuple[float, float] | None]]:
    """Contiguous bands and their text cores for one grid axis.

    ``axis=1`` returns row bands (y), ``axis=0`` column bands (x). The first
    element is a gap-free partition of the crop — band ``i`` runs from the
    midpoint between band ``i-1``'s core and its own to the midpoint before
    band ``i+1`` — and the second is each band's *core*, the extent actually
    covered by cell boxes (``None`` when the grid index has no cell at all).
    """

    key = "row_nums" if axis else "column_nums"
    low, high = (1, 3) if axis else (0, 2)
    count = max((max(cell[key]) for cell in cells), default=-1) + 1
    if count <= 0:
        return [], []
    cores: list[tuple[float, float] | None] = []
    for index in range(count):
        single = [cell for cell in cells if list(cell[key]) == [index]]
        source = single or [cell for cell in cells if index in cell[key]]
        cores.append(
            (
                min(cell["bbox"][low] for cell in source),
                max(cell["bbox"][high] for cell in source),
            )
            if source
            else None
        )
    filled: list[tuple[float, float]] = []
    previous = (0.0, 0.0)
    for core in cores:
        previous = core if core is not None else (previous[1], previous[1])
        filled.append(previous)
    edges: list[float] = []
    for index in range(1, count):
        edge = (filled[index - 1][1] + filled[index][0]) / 2.0
        edges.append(max(edge, edges[-1]) if edges else edge)
    bands = [
        (
            edges[index - 1] if index else -math.inf,
            edges[index] if index < len(edges) else math.inf,
        )
        for index in range(count)
    ]
    return bands, cores


def _band_index(
    value: float, bands: Sequence[tuple[float, float]], cores: Sequence[Any]
) -> int:
    """Index of the band holding ``value``, biased downwards inside a gap.

    A value inside a band's core takes that band. A value in the whitespace
    between two cores takes the *following* band: SLANet-plus boxes hug the
    last line of a multi-line cell, so the extra lines of a two-line row label
    sit above their own row and would otherwise be stolen by the row above.
    """

    for index, core in enumerate(cores):
        if core is not None and core[0] <= value <= core[1]:
            return index
    for index, core in enumerate(cores):
        if core is not None and value < core[0]:
            return index
    for index, (low, high) in enumerate(bands):
        if low <= value < high:
            return index
    return max(len(bands) - 1, 0)


def _assign_words_bands(
    cells: list[dict[str, Any]], tokens: Sequence[Mapping[str, Any]]
) -> float:
    """Assign words to cells by row band x column band instead of nearest box.

    Words are first grouped into visual lines; the whole line picks a row (so a
    wrapped row label is not split across two rows), each word picks its column
    independently. Returns the fraction of words that landed in a cell.
    """

    if not cells:
        return 0.0
    row_bands, row_cores = _cell_bands(cells, axis=1)
    column_bands, column_cores = _cell_bands(cells, axis=0)
    if not row_bands or not column_bands:
        return _assign_words(cells, tokens)
    by_slot: dict[tuple[int, int], int] = {}
    for index, cell in enumerate(cells):
        for row in cell["row_nums"]:
            for column in cell["column_nums"]:
                by_slot.setdefault((int(row), int(column)), index)
    buckets: dict[int, list[dict[str, Any]]] = {}
    assigned = 0
    for line in _group_lines([dict(token) for token in tokens]):
        boxes = [_box4(word["bbox"]) for word in line]
        centre = (min(b[1] for b in boxes) + max(b[3] for b in boxes)) / 2.0
        row = _band_index(centre, row_bands, row_cores)
        for word, box in zip(line, boxes):
            column = _band_index((box[0] + box[2]) / 2.0, column_bands, column_cores)
            index = by_slot.get((row, column))
            if index is None:
                index = next(
                    (
                        by_slot[(row, other)]
                        for other in sorted(
                            range(len(column_bands)),
                            key=lambda c: abs(c - column),
                        )
                        if (row, other) in by_slot
                    ),
                    None,
                )
            if index is None:
                centre_point = ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0)
                index = min(
                    range(len(cells)),
                    key=lambda i: _rect_distance(centre_point, cells[i]["bbox"]),
                )
            assigned += 1
            buckets.setdefault(index, []).append(word)
    for index, cell in enumerate(cells):
        cell["_words"] = buckets.get(index, [])
    return assigned / len(tokens) if tokens else 0.0


def _split_unsupported_spans(
    cells: list[dict[str, Any]], tokens: Sequence[Mapping[str, Any]]
) -> bool:
    """Break up merged cells whose covered slots hold text of their own.

    A genuine ``rowspan``/``colspan`` swallows empty grid slots. When a covered
    band carries words that lie outside the merged cell's own box, the merge is
    a structure-model hallucination and the cell is split back into one cell per
    band. Returns ``True`` when anything changed.
    """

    changed = False
    for axis, key, other_key in (
        (1, "row_nums", "column_nums"),
        (0, "column_nums", "row_nums"),
    ):
        bands, cores = _cell_bands(cells, axis=axis)
        if not bands:
            continue
        low, high = (1, 3) if axis else (0, 2)
        other_low, other_high = (0, 2) if axis else (1, 3)
        for cell in list(cells):
            indexes = sorted(int(v) for v in cell[key])
            if len(indexes) < 2:
                continue
            box = _box4(cell["bbox"])
            anchor = max(
                indexes,
                key=lambda i: min(box[high], bands[i][1]) - max(box[low], bands[i][0]),
            )
            others = [i for i in indexes if i != anchor and cores[i] is not None]
            if not any(
                _band_has_foreign_words(
                    tokens, bands[i], (box[other_low], box[other_high]), box, axis
                )
                for i in others
            ):
                continue
            # One piece per band, sized by the band's own text extent. A band
            # whose only cell is this one has no extent of its own, so the
            # pieces would overlap: leave such a span alone.
            slices = [cores[i] or (box[low], box[high]) for i in indexes]
            if any(hi - lo <= 0 for lo, hi in slices) or any(
                left[1] > right[0]
                for left, right in zip(sorted(slices), sorted(slices)[1:])
            ):
                continue
            cells.remove(cell)
            for index, (lo, hi) in zip(indexes, slices):
                piece = dict(cell)
                piece[key] = [index]
                piece[other_key] = list(cell[other_key])
                piece["bbox"] = (
                    [box[0], lo, box[2], hi] if axis else [lo, box[1], hi, box[3]]
                )
                piece["_words"] = []
                cells.append(piece)
            changed = True
    return changed


def _band_has_foreign_words(
    tokens: Sequence[Mapping[str, Any]],
    band: tuple[float, float],
    across: tuple[float, float],
    box: Sequence[float],
    axis: int,
) -> bool:
    """True when ``band`` x ``across`` holds a word centre outside ``box``."""

    for token in tokens:
        tb = _box4(token["bbox"])
        centre = ((tb[0] + tb[2]) / 2.0, (tb[1] + tb[3]) / 2.0)
        along, sideways = (centre[1], centre[0]) if axis else (centre[0], centre[1])
        if not band[0] <= along < band[1] or not across[0] <= sideways <= across[1]:
            continue
        if not (box[0] <= centre[0] <= box[2] and box[1] <= centre[1] <= box[3]):
            return True
    return False


def _symbol_column(cells: Sequence[Mapping[str, Any]], column: int) -> str | None:
    """``"left"``/``"right"`` when every word in ``column`` is a bare symbol."""

    seen = False
    direction = "right"
    for cell in cells:
        if list(cell["column_nums"]) != [column]:
            continue
        text = "".join(str(word["text"]) for word in cell.get("_words") or ())
        text = "".join(text.split())
        if not text:
            continue
        if any(character not in _SYMBOL_CHARS for character in text):
            return None
        seen = True
        if any(character in _LEFT_SYMBOLS for character in text):
            direction = "left"
    return direction if seen else None


def _merge_column(cells: list[dict[str, Any]], column: int, direction: str) -> bool:
    """Fold grid ``column`` into its neighbour, renumbering the columns."""

    target = column + 1 if direction == "right" else column - 1
    last = max(max(cell["column_nums"]) for cell in cells)
    if not 0 <= target <= last:
        return False
    pairs: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
    for cell in cells:
        if list(cell["column_nums"]) != [column]:
            continue
        partner = next(
            (
                other
                for other in cells
                if other is not cell
                and target in other["column_nums"]
                and list(other["row_nums"]) == list(cell["row_nums"])
            ),
            None,
        )
        if partner is None and (cell.get("_words") or cell.get("cell_text")):
            return False  # would drop text: leave the column alone
        pairs.append((cell, partner))
    if not pairs:
        return False
    for cell, partner in pairs:
        if partner is not None:
            partner["bbox"] = [
                min(partner["bbox"][0], cell["bbox"][0]),
                min(partner["bbox"][1], cell["bbox"][1]),
                max(partner["bbox"][2], cell["bbox"][2]),
                max(partner["bbox"][3], cell["bbox"][3]),
            ]
            partner["_words"] = list(partner.get("_words") or ()) + list(
                cell.get("_words") or ()
            )
            partner["column_nums"] = sorted(
                set(partner["column_nums"]) | set(cell["column_nums"])
            )
        cells.remove(cell)
    shift = column + 1 if direction == "right" else column
    for cell in cells:
        cell["column_nums"] = sorted(
            {(c - 1 if c >= shift else c) for c in cell["column_nums"]}
        )
    return True


def _merge_symbol_columns(cells: list[dict[str, Any]]) -> int:
    """Repeatedly fold symbol-only columns into their neighbour."""

    merged = 0
    while cells:
        last = max(max(cell["column_nums"]) for cell in cells)
        if last < 1:
            break
        for column in range(last + 1):
            direction = _symbol_column(cells, column)
            if direction is not None and _merge_column(cells, column, direction):
                merged += 1
                break
        else:
            break
    return merged


def _postprocess_cells(
    cells: list[dict[str, Any]],
    tokens: Sequence[Mapping[str, Any]],
    options: OnnxOptions,
) -> float:
    """Fill ``cell_text`` from the text layer and clean up the predicted grid."""

    enabled = options.cell_postprocess
    # The overlap rule runs first even when the band rule is on: it is the one
    # that keeps a lone "$" out of the neighbouring number's cell, which is what
    # makes a symbol-only column recognisable. Band assignment then runs on the
    # cleaned-up grid, where the merged column is wide enough to catch the
    # right-aligned percentages that used to land in the "$" column.
    coverage = _assign_words(cells, tokens)
    if enabled and options.merge_symbol_columns:
        _merge_symbol_columns(cells)
    split = enabled and options.verify_spans and _split_unsupported_spans(cells, tokens)
    if enabled and options.band_word_assignment:
        coverage = _assign_words_bands(cells, tokens)
    elif split:
        coverage = _assign_words(cells, tokens)
    _apply_cell_text(cells, strip_leaders=enabled and options.strip_dot_leaders)
    for cell in cells:
        cell.pop("_words", None)
    return coverage


def _grid_boxes(
    cells: Sequence[Mapping[str, Any]],
) -> tuple[
    list[tuple[float, float, float, float]], list[tuple[float, float, float, float]]
]:
    """Approximate row/column bands from the union of cell boxes.

    SLANet-plus predicts cells only, so ``Table.rows`` / ``Table.cols`` are
    derived from single-span cells (falling back to any cell touching the
    index). ``cells`` / ``spans`` / ``to_html()`` do not depend on this.
    """

    if not cells:
        return [], []
    row_count = max(max(c["row_nums"]) for c in cells) + 1
    col_count = max(max(c["column_nums"]) for c in cells) + 1
    all_x0 = min(c["bbox"][0] for c in cells)
    all_x1 = max(c["bbox"][2] for c in cells)
    all_y0 = min(c["bbox"][1] for c in cells)
    all_y1 = max(c["bbox"][3] for c in cells)
    row_boxes: list[tuple[float, float, float, float]] = []
    for row in range(row_count):
        single = [c for c in cells if list(c["row_nums"]) == [row]]
        source = single or [c for c in cells if row in c["row_nums"]]
        if not source:
            continue
        row_boxes.append(
            (
                all_x0,
                min(c["bbox"][1] for c in source),
                all_x1,
                max(c["bbox"][3] for c in source),
            )
        )
    column_boxes: list[tuple[float, float, float, float]] = []
    for column in range(col_count):
        single = [c for c in cells if list(c["column_nums"]) == [column]]
        source = single or [c for c in cells if column in c["column_nums"]]
        if not source:
            continue
        column_boxes.append(
            (
                min(c["bbox"][0] for c in source),
                all_y0,
                max(c["bbox"][2] for c in source),
                all_y1,
            )
        )
    return row_boxes, column_boxes


class _OnnxTableRecord(_TatrTableRecord):
    """A :class:`_TatrTableRecord` whose ``source`` is ``"onnx"``."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.source = "onnx"


def _recognize_gold_crop(
    page: Any,
    bbox: Any,
    *,
    options: Mapping[str, object] | None = None,
    padding: int = 0,
    _runtime: Any = None,
) -> Any:
    """Table-model-only recognition, with lossless final-cell diagnostics."""
    from ._tatr import (
        _CropRecognition,
        _final_cells,
        _gold_crop,
        _gold_options,
        _tsr_call,
    )

    config = OnnxOptions.from_mapping(_gold_options(options))
    rendered, crop, crop_metadata = _gold_crop(page, bbox, config, padding)
    runtime = _runtime if _runtime is not None else _get_runtime(config)
    metadata = dict(getattr(runtime, "metadata", {}))
    metadata.update(crop_metadata)
    metadata["executed_model_roles"] = ["table"]
    tokens, boxes, scores = _tsr_call(
        "recognition", runtime.recognize_table, crop.image, config
    )
    score = sum(scores) / len(scores) if scores else 0.0
    metadata["structure_confidence"] = float(score)
    if score < config.table_min_score:
        return _CropRecognition([], metadata, "empty")
    cells = _tsr_call(
        "postprocess", _structure_to_cells, tokens, boxes, scores, _strict=True
    )
    raw, reasons = _tsr_call("postprocess", _final_cells, cells)
    if reasons:
        metadata["raw_structure_tokens"] = list(tokens)
    if not reasons:
        _tsr_call("word-assignment", _assign_words, raw, crop.tokens)
        for cell in raw:
            cell["bbox"] = list(_crop_box_to_page(cell["bbox"], crop, rendered))
    return _CropRecognition(
        raw,
        metadata,
        "invalid" if reasons else "valid" if raw else "empty",
        tuple(reasons),
    )


def _table_from_region(
    detection: Mapping[str, Any],
    rendered: _RenderedPage,
    runtime: Any,
    options: OnnxOptions,
) -> _OnnxTableRecord | None:
    crop: _TableCrop | None = _make_crop(
        rendered, {"bbox": detection["bbox"], "label": "table"}, options.crop_padding
    )
    if crop is None:
        return None
    tokens, boxes, scores = runtime.recognize_table(crop.image, options)
    cells = _structure_to_cells(tokens, boxes, scores)
    if not cells:
        return None
    structure_score = sum(scores) / len(scores) if scores else 0.0
    if structure_score < options.table_min_score:
        return None
    _postprocess_cells(cells, crop.tokens, options)
    for cell in cells:
        cell["bbox"] = _crop_box_to_page(cell["bbox"], crop, rendered)
    row_boxes, column_boxes = _grid_boxes(cells)
    confidence = min(float(detection.get("score", 0.0)), structure_score)
    metadata = dict(getattr(runtime, "metadata", {"backend": "onnx"}))
    metadata.update(
        {
            "detection_bbox": list(
                _image_box_to_page(_box4(detection["bbox"]), rendered)
            ),
            "recognition_crop_bbox": list(
                _image_box_to_page(_box4(crop.bbox), rendered)
            ),
            "geometry_source": "slanet-plus-cells",
            "structure_tokens": len(tokens),
            "page_rotation": rendered.rotation,
        }
    )
    record = _OnnxTableRecord(
        cells,
        row_boxes,
        column_boxes,
        confidence,
        rendered.text_source,
        metadata,
        rotated=bool(rendered.rotation % 180),
        has_text_source=bool(rendered.tokens),
    )
    return record if record.spans else None


# --------------------------------------------------------------------------- #
# Public entry points
# --------------------------------------------------------------------------- #
def _prepare(
    page: Any, options: Mapping[str, object] | None, runtime: Any
) -> tuple[OnnxOptions, Any, _RenderedPage]:
    config = OnnxOptions.from_mapping(options)
    resolved = runtime if runtime is not None else _get_runtime(config)
    rendered = _render_page(page, config)
    return config, resolved, rendered


def find_tables(
    page: Any,
    *,
    clip: Any = None,
    options: Mapping[str, object] | None = None,
    _runtime: Any = None,
) -> _TatrTableFinderRecord:
    """PP-DocLayout table regions -> SLANet-plus cells -> text-layer words.

    With ``skip_layout=True`` the layout model is never loaded (sessions are
    lazy), so only ``slanet-plus.onnx`` is needed and ``clip`` is the sole
    table region.
    """

    config, runtime, rendered = _prepare(page, options, _runtime)
    if _area(rendered.page_bbox) <= 0:
        return _TatrTableFinderRecord([])
    if config.skip_layout:
        if clip is None:
            raise ValueError("ONNX skip_layout requires clip=")
        detections: list[dict[str, Any]] = [
            {
                "label": "table",
                "raw_label": "table",
                "score": 1.0,
                "bbox": _page_box_to_image(_box4(clip), rendered),
            }
        ]
    else:
        detections = runtime.detect_layout(rendered.image, config)
    tables: list[_TatrTableRecord] = []
    for detection in detections:
        if detection.get("label") != "table":
            continue
        table = _table_from_region(detection, rendered, runtime, config)
        if table is not None and _intersects_clip(table, clip):
            tables.append(table)
    tables.sort(key=lambda table: (table.bbox[1], table.bbox[0]))
    return _TatrTableFinderRecord(tables)


def _xy_groups(
    items: list[tuple[LayoutBlock, dict[str, Any]]], axis: int, min_gap: float
) -> list[list[tuple[LayoutBlock, dict[str, Any]]]]:
    """Split ``items`` at every empty projection band wider than ``min_gap``.

    ``axis`` 0 projects on x (column cut), 1 on y (row cut). Zero-extent and
    overlapping boxes are handled by sweeping with the running maximum end.
    """

    def span(item: tuple[LayoutBlock, dict[str, Any]]) -> tuple[float, float]:
        rect = item[0].bbox
        return (rect.x0, rect.x1) if axis == 0 else (rect.y0, rect.y1)

    ordered = sorted(items, key=span)
    groups: list[list[tuple[LayoutBlock, dict[str, Any]]]] = [[ordered[0]]]
    reach = span(ordered[0])[1]
    for item in ordered[1:]:
        start, end = span(item)
        if start - reach > min_gap:
            groups.append([])
        groups[-1].append(item)
        reach = max(reach, end)
    return groups


def _reading_order(
    blocks: list[tuple[LayoutBlock, dict[str, Any]]],
    page_bbox: tuple[float, float, float, float],
) -> list[tuple[LayoutBlock, dict[str, Any]]]:
    """Recursive XY-cut: order blocks by splitting on empty projection bands.

    A region is cut into columns first (empty vertical band wider than 1 % of
    the page width, left to right); only when there is none is it cut into rows
    (any empty horizontal band, top to bottom), and consecutive rows whose union
    still has a column gutter stay together as one column band. Each part
    recurses; a part that cannot be cut is sorted top-to-bottom, left-to-right.
    So a two-column page is read left column then right column even where the
    columns' rows line up, while a full-width block has no gutter and closes the
    band above it. Blocks with a non-finite box are appended last in input
    order, so no block is ever dropped.
    """

    def finite(block: LayoutBlock) -> bool:
        rect = block.bbox
        return all(math.isfinite(v) for v in (rect.x0, rect.y0, rect.x1, rect.y1))

    def reading_key(item: tuple[LayoutBlock, dict[str, Any]]) -> tuple[float, float]:
        return (item[0].bbox.y0, item[0].bbox.x0)

    usable = [item for item in blocks if finite(item[0])]
    stray = [item for item in blocks if not finite(item[0])]
    width = page_bbox[2] - page_bbox[0]
    if width <= 0 or not usable:
        return sorted(usable, key=reading_key) + stray
    min_gap = 0.01 * width

    def cut(
        region: list[tuple[LayoutBlock, dict[str, Any]]],
    ) -> list[tuple[LayoutBlock, dict[str, Any]]]:
        if len(region) < 2:
            return list(region)
        columns = _xy_groups(region, 0, min_gap)
        if len(columns) > 1:
            return [item for column in columns for item in cut(column)]
        rows = _xy_groups(region, 1, 0.0)
        if len(rows) == 1:
            return sorted(region, key=reading_key)
        # Consecutive rows whose union still splits into columns are one column
        # band: its columns are read whole, left to right, not row by row.
        runs: list[list[tuple[LayoutBlock, dict[str, Any]]]] = [rows[0]]
        for row in rows[1:]:
            merged = runs[-1] + row
            if len(_xy_groups(merged, 0, min_gap)) > 1:
                runs[-1] = merged
            else:
                runs.append(row)
        if len(runs) == 1:
            return sorted(region, key=reading_key)
        return [item for run in runs for item in cut(run)]

    return cut(usable) + stray


def reading_order_boxes(
    bboxes: Sequence[Sequence[float]],
    page_bbox: tuple[float, float, float, float],
) -> list[int]:
    """Indices of ``bboxes`` (``x0, y0, x1, y1``) in :func:`_reading_order`'s
    recursive XY-cut order within ``page_bbox``."""
    items = [
        (LayoutBlock(Rect(*(float(v) for v in box[:4])), "plain text", 0.0), {"i": i})
        for i, box in enumerate(bboxes)
    ]
    return [int(info["i"]) for _, info in _reading_order(items, page_bbox)]


def _layout_blocks(
    rendered: _RenderedPage, runtime: Any, config: OnnxOptions
) -> list[tuple[LayoutBlock, dict[str, Any]]]:
    blocks: list[tuple[LayoutBlock, dict[str, Any]]] = []
    for detection in runtime.detect_layout(rendered.image, config):
        page_box = _image_box_to_page(_box4(detection["bbox"]), rendered)
        if _area(page_box) <= 0:
            continue
        label = str(detection["label"])
        block = LayoutBlock(
            Rect(*page_box),
            label,
            float(detection.get("score", 0.0)),
            str(detection.get("raw_label") or label),
        )
        blocks.append((block, dict(detection)))
    # PP-DocLayoutV3 predicts a reading-order key per box; when every block has
    # one it beats the geometric band rule (it handles column changes mid-page).
    if blocks and all("read_order" in detection for _, detection in blocks):
        return sorted(
            blocks,
            key=lambda item: (
                float(item[1]["read_order"]),
                item[0].bbox.y0,
                item[0].bbox.x0,
            ),
        )
    return _reading_order(blocks, rendered.page_bbox)


def find_layout(
    page: Any,
    *,
    options: Mapping[str, object] | None = None,
    _runtime: Any = None,
) -> list[LayoutBlock]:
    """Detect layout regions with PP-DocLayout, in reading order (page points)."""

    config, runtime, rendered = _prepare(page, options, _runtime)
    if _area(rendered.page_bbox) <= 0:
        return []
    return [block for block, _ in _layout_blocks(rendered, runtime, config)]


def _page_words(rendered: _RenderedPage) -> list[dict[str, Any]]:
    words: list[dict[str, Any]] = []
    for token in rendered.tokens:
        copied = dict(token)
        copied["bbox"] = list(_image_box_to_page(_box4(token["bbox"]), rendered))
        words.append(copied)
    return words


def _block_words(
    bbox: Rect, words: Sequence[Mapping[str, Any]], used: set[int]
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    for index, word in enumerate(words):
        if index in used:
            continue
        x0, y0, x1, y1 = word["bbox"]
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        if bbox.x0 <= cx <= bbox.x1 and bbox.y0 <= cy <= bbox.y1:
            used.add(index)
            selected.append(dict(word))
    return selected


def _bbox_attr(rect: Rect) -> str:
    return " ".join(f"{value:.2f}" for value in (rect.x0, rect.y0, rect.x1, rect.y1))


def get_layout_html(
    page: Any,
    *,
    options: Mapping[str, object] | None = None,
    _runtime: Any = None,
) -> str:
    """Semantic HTML for one page; text layer, else OCR fallback."""

    config, runtime, rendered = _prepare(page, options, _runtime)
    if _area(rendered.page_bbox) <= 0:
        return ""
    words = _page_words(rendered)
    used: set[int] = set()
    ordered = _layout_blocks(rendered, runtime, config)
    # Tables fill their cells geometrically from every word of their recognition
    # crop, so they claim those words first; an overlapping text block never
    # repeats them.
    tables: dict[int, _OnnxTableRecord | None] = {}
    table_words: dict[int, list[dict[str, Any]]] = {}
    for index, (block, detection) in enumerate(ordered):
        if block.label != "table":
            continue
        table = _table_from_region(detection, rendered, runtime, config)
        tables[index] = table
        if table is None:
            table_words[index] = _block_words(block.bbox, words, used)
            continue
        crop_bbox = _box4(table.metadata["recognition_crop_bbox"])
        used.update(
            i for i, word in enumerate(words) if _iob(word["bbox"], crop_bbox) >= 0.5
        )
    parts: list[str] = []
    for index, (block, detection) in enumerate(ordered):
        label = block.label
        if label == "abandon":
            _block_words(block.bbox, words, used)
            continue
        if label == "table":
            table = tables[index]
            if table is not None:
                parts.append(table.to_html())
            elif table_words[index]:
                text = "\n".join(_lines_text(table_words[index]))
                parts.append(f'<pre class="table">{escape(text)}</pre>')
            continue
        if label == "figure":
            _block_words(block.bbox, words, used)
            parts.append(f'<figure data-bbox="{_bbox_attr(block.bbox)}"></figure>')
            continue
        block_words = _block_words(block.bbox, words, used)
        if not block_words:
            continue
        text = escape(" ".join(_lines_text(block_words)))
        if block.raw_label in _RAW_CSS_LABELS:
            parts.append(f'<p class="{escape(block.raw_label)}">{text}</p>')
        elif label in _TEXT_LABELS:
            tag = _TEXT_LABELS[label]
            parts.append(f"<{tag}>{text}</{tag}>")
        elif label in _FORMULA_LABELS:
            parts.append(f'<p class="formula">{text}</p>')
        else:
            css = label if label in _CLASSED_LABELS else label.replace(" ", "_")
            parts.append(f'<p class="{escape(css)}">{text}</p>')
    # Text-layer words outside every detected block are never dropped: they
    # are appended verbatim so downstream consumers keep the full page text.
    leftover = [word for index, word in enumerate(words) if index not in used]
    if leftover:
        text = "\n".join(_lines_text(leftover))
        parts.append(f'<pre class="unclaimed">{escape(text)}</pre>')
    return "\n".join(parts) + ("\n" if parts else "")


__all__ = [
    "DEFAULT_LAYOUT_VARIANT",
    "LAYOUT_INPUT_SIZES",
    "LAYOUT_LABELS",
    "LAYOUT_LABELS_BY_VARIANT",
    "LAYOUT_LABEL_MAP",
    "LAYOUT_LABEL_MAPS",
    "LAYOUT_LABEL_MAP_V3",
    "LAYOUT_MODEL_FILE",
    "LAYOUT_MODEL_FILES",
    "LAYOUT_MODEL_URL",
    "LAYOUT_MODEL_URLS",
    "LAYOUT_VARIANTS",
    "MODELS_ENV",
    "PP_DOCLAYOUTV3_LABELS",
    "PP_DOCLAYOUT_L_LABELS",
    "SLANET_STRUCTURE_DICT",
    "TABLE_MODEL_FILE",
    "TABLE_MODEL_URL",
    "LayoutBlock",
    "OnnxOptions",
    "clear_model_cache",
    "find_layout",
    "find_tables",
    "get_layout_html",
]
