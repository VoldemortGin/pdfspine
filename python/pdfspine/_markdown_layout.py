"""Layout-model regrouping for Markdown export (``reading_order="layout"``).

Takes the page's ``get_text("dict")`` data (engine order) and the
:class:`~pdfspine._onnx.LayoutBlock` list from ``Page.find_layout`` (page
points) and returns a new ``dict`` for ``render_page``. Two private block
keys steer the renderer:

* ``"_heading_level"`` — every line of the block is a heading: an ``int``
  level (``doc_title`` -> 1) or ``"bold"`` (``paragraph_title`` and other
  titles: the bold-heading level of the page's ``HeadingScale``). A level
  from the font-size rule still wins.
* ``"_region"`` — the region number; ``render_page`` never joins adjacent
  blocks of different regions when either holds a forced heading line (so
  neighbouring titles stay apart); other blocks go through ``_joinable``
  (lists continue across regions, a wrapped title within one region joins).
"""

from __future__ import annotations

from typing import Any, Sequence

from ._markdown import _line_from_dict
from ._onnx import LayoutBlock, _block_words, reading_order_boxes

DEFAULT_STRATEGY = "regions"


def apply_layout(
    data: dict[str, Any], blocks: Sequence[LayoutBlock], *, strategy: str
) -> dict[str, Any]:
    """Regroups ``data`` by the layout ``blocks`` with the named strategy.

    ``"regions"`` (default): each text line belongs to the smallest layout
    block holding its center; lines whose smallest block is ``abandon``
    (headers, footers, page numbers) are dropped. The regions holding lines
    are ordered by recursive XY-cut over their bboxes (the model's
    ``read_order`` is not used) and keep their lines in engine order. Lines
    in no block (orphans) form one pseudo-block per run inside an engine
    block, emitted right after the region of the previous claimed line in
    engine order (page top when there is none); image blocks follow the same
    rule.

    ``"titles"``: engine block order kept; lines in a ``title`` region (first
    claim in model order) become their own block, ``abandon`` lines dropped.
    The input ``data`` is not modified.
    """
    if strategy == "regions":
        return _apply_regions(data, blocks)
    if strategy == "titles":
        return _apply_titles(data, blocks)
    raise ValueError(f"unknown layout strategy {strategy!r}")


def _title_level(layout: LayoutBlock | None) -> int | str | None:
    if layout is None or layout.label != "title":
        return None
    return 1 if layout.raw_label == "doc_title" else "bold"


def _area(box: Sequence[float]) -> float:
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def _union(lines: Sequence[dict[str, Any]]) -> list[float]:
    boxes = [[float(v) for v in line["bbox"]] for line in lines]
    return [
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    ]


def _owner(line: dict[str, Any], boxes: Sequence[tuple[float, ...]]) -> int | None:
    """Index of the smallest box holding the line's center, else ``None``."""
    x0, y0, x1, y1 = (float(v) for v in line["bbox"])
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    inside = [
        i for i, b in enumerate(boxes) if b[0] <= cx <= b[2] and b[1] <= cy <= b[3]
    ]
    return min(inside, key=lambda i: _area(boxes[i])) if inside else None


def _apply_regions(
    data: dict[str, Any], blocks: Sequence[LayoutBlock]
) -> dict[str, Any]:
    boxes = [tuple(float(v) for v in layout.bbox) for layout in blocks]
    # region index -> [(engine block index, line)] in engine order
    parts: dict[int, list[tuple[int, dict[str, Any]]]] = {}
    # orphan units: [engine block index, lines, previous region, open]
    orphans: list[list[Any]] = []
    images: list[tuple[dict[str, Any], int | None]] = []
    prev: int | None = None
    for b, block in enumerate(data.get("blocks", ())):
        if block.get("type") != 0:
            images.append((block, prev))
            continue
        for line in block.get("lines", ()):
            if _line_from_dict(line) is None:
                continue
            k = _owner(line, boxes)
            if k is None:
                if orphans and orphans[-1][0] == b and orphans[-1][3]:
                    orphans[-1][1].append(line)
                else:
                    orphans.append([b, [line], prev, True])
                continue
            if blocks[k].label == "abandon":
                continue
            if orphans:
                orphans[-1][3] = False
            parts.setdefault(k, []).append((b, line))
            prev = k

    keys = list(parts)
    width = float(data.get("width", 0.0) or 0.0)
    height = float(data.get("height", 0.0) or 0.0)
    order = [
        keys[i]
        for i in reading_order_boxes(
            [boxes[k] for k in keys], (0.0, 0.0, width, height)
        )
    ]
    source = data.get("blocks", ())
    region = len(blocks)
    out: list[dict[str, Any]] = []

    def attach(anchor: int | None) -> None:
        nonlocal region
        for b, lines, after, _ in orphans:
            if after == anchor:
                out.append(
                    {
                        **source[b],
                        "lines": lines,
                        "bbox": _union(lines),
                        "_region": region,
                    }
                )
                region += 1
        out.extend(block for block, after in images if after == anchor)

    attach(None)
    for k in order:
        level = _title_level(blocks[k])
        runs: list[tuple[int, list[dict[str, Any]]]] = []
        for b, line in parts[k]:
            if runs and runs[-1][0] == b:
                runs[-1][1].append(line)
            else:
                runs.append((b, [line]))
        for b, lines in runs:
            piece = {**source[b], "lines": lines, "bbox": _union(lines), "_region": k}
            if level is not None:
                piece["_heading_level"] = level
            out.append(piece)
        attach(k)
    return {**data, "blocks": out}


def _claims(
    data: dict[str, Any], blocks: Sequence[LayoutBlock]
) -> dict[tuple[int, int], int]:
    """``(block index, line index)`` -> index of the layout block claiming it."""
    items = [
        {"bbox": [float(v) for v in line["bbox"]], "ref": (b, i)}
        for b, block in enumerate(data.get("blocks", ()))
        if block.get("type") == 0
        for i, line in enumerate(block.get("lines", ()))
        if line.get("bbox")
    ]
    used: set[int] = set()
    claims: dict[tuple[int, int], int] = {}
    for k, layout in enumerate(blocks):
        for item in _block_words(layout.bbox, items, used):
            claims[item["ref"]] = k
    return claims


def _apply_titles(
    data: dict[str, Any], blocks: Sequence[LayoutBlock]
) -> dict[str, Any]:
    claims = _claims(data, blocks)
    out: list[dict[str, Any]] = []
    for b, block in enumerate(data.get("blocks", ())):
        if block.get("type") != 0:
            out.append(block)
            continue
        # Consecutive kept lines with the same claiming title region form one
        # output block; a title region inside a body block splits it.
        runs: list[tuple[int | None, list[dict[str, Any]]]] = []
        for i, line in enumerate(block.get("lines", ())):
            k = claims.get((b, i))
            if k is not None and blocks[k].label == "abandon":
                continue
            key = k if k is not None and _title_level(blocks[k]) is not None else None
            if runs and runs[-1][0] == key:
                runs[-1][1].append(line)
            else:
                runs.append((key, [line]))
        for key, lines in runs:
            piece = {**block, "lines": lines}
            if key is not None:
                piece["_heading_level"] = _title_level(blocks[key])
                piece["_region"] = key
            out.append(piece)
    return {**data, "blocks": out}
