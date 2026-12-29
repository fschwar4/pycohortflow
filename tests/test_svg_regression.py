"""Regression test: the built-in styles keep rendering the same diagram.

The README states that the same input renders the same diagram on any
machine, and that box and arrow positions stay the same across Matplotlib
releases while text can shift by a few points.  Each built-in style renders the example cohort
to SVG; the SVG is reduced to a normalised list of drawing primitives
and compared with a baseline in ``tests/baselines/``.

Why SVG and not PNG: raster output depends on the FreeType version,
hinting and anti-aliasing of each machine.  The SVG is written with
``svg.fonttype = "none"`` (text stays text), from Matplotlib's built-in
defaults (``rcdefaults()``), so it depends only on the layout.

Normalisation keeps what defines the diagram and drops what does not:

* ``<path>``: commands and coordinates, fill, stroke, stroke width and
  opacities.  The closing vertex that older Matplotlib releases wrote
  before ``z`` is dropped.
* ``<text>``: content, position, font size, weight, style and anchor,
  grouped per text artist.  The font family is dropped: it comes from
  rcParams and the installed fonts, not from pycohortflow.
* Metadata, ids, clip paths and grouping are dropped.

Tolerances, measured with Matplotlib 3.5, 3.8, 3.10 and 3.11:

* Geometry (canvas, boxes, arrows) is identical across these
  releases: 0.01 pt.
* Text x positions differ by under 0.01 pt (kerning): 0.05 pt.
* Text y positions: Matplotlib 3.11 changed the line spacing of
  multi-line text (about +0.08 x font size per line, plus a shift of the
  first line), which moves the last line of a four-line block by 3.4 pt.
  Line *i* of a block may therefore move by ``(0.15 + 0.1 * i)`` times
  the font size.

Regenerate the baselines after an intended change of the rendering::

    pytest tests/test_svg_regression.py --update-baselines
"""

from __future__ import annotations

import io
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # non-interactive backend for CI

import matplotlib.pyplot as plt
import pytest

from pycohortflow import plot_cfd
from pycohortflow.cfd_util import _BUILTIN_STYLES
from tests.cohorts import EXAMPLE

BASELINE_DIR = Path(__file__).resolve().parent / "baselines"

#: rcParams on top of Matplotlib's defaults for a machine-independent SVG.
SVG_RC = {"svg.fonttype": "none", "svg.hashsalt": "pycohortflow-regression"}

GEOMETRY_TOL = 0.01  # pt
TEXT_X_TOL = 0.05  # pt
TEXT_Y_TOL_FIRST = 0.15  # x font size, first line of a block
TEXT_Y_TOL_PER_LINE = 0.1  # x font size, added per further line

_SVG_NS = "{http://www.w3.org/2000/svg}"
_NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
_PATH_TOKEN = re.compile(rf"[MLQCZz]|{_NUMBER}")
_TRANSLATE = re.compile(rf"translate\(\s*({_NUMBER})[\s,]+({_NUMBER})\s*\)")


# ---------------------------------------------------------------------------
# Rendering and normalisation
# ---------------------------------------------------------------------------


def render_svg(style):
    """Render the example cohort with *style* and return the SVG text."""
    with matplotlib.rc_context():
        matplotlib.rcdefaults()
        matplotlib.rcParams.update(SVG_RC)
        fig, _ = plot_cfd(EXAMPLE, style=style, figure_title="Cohort Flow Diagram")
        buffer = io.StringIO()
        fig.savefig(buffer, format="svg", metadata={"Date": None})
        plt.close(fig)
    return buffer.getvalue()


def _style(attr):
    pairs = (part.split(":", 1) for part in (attr or "").split(";") if ":" in part)
    return {key.strip(): value.strip() for key, value in pairs}


def _path_commands(d):
    commands = []
    start = None
    for token in _PATH_TOKEN.findall(d):
        if token in "MLQCZz":
            if token in "Zz":
                last = commands[-1] if commands else None
                if last and last[0] == "L" and start and _same_point(last[1:], start):
                    commands.pop()  # explicit closing vertex (older Matplotlib)
            commands.append([token.upper()])
        else:
            commands[-1].append(round(float(token), 3))
            if commands[-1][0] == "M" and len(commands[-1]) == 3:
                start = commands[-1][1:]
    return commands


def _same_point(a, b):
    return all(abs(x - y) < 1e-6 for x, y in zip(a, b))


def _font(style):
    """Return ``(size, weight, slant)`` from a text style (long or shorthand)."""
    size = style.get("font-size")
    weight = style.get("font-weight", "normal")
    slant = style.get("font-style", "normal")
    if "font" in style:  # shorthand, e.g. "700 12px 'sans-serif'" (older Matplotlib)
        for token in style["font"].split():
            if token.endswith("px"):
                size = token
                break
            if token in ("italic", "oblique"):
                slant = token
            elif token not in ("normal",):
                weight = token
    bold = weight == "bold" or (weight.isdigit() and int(weight) >= 600)
    return round(float(str(size).rstrip("px")), 3), "bold" if bold else "normal", slant


def _text_line(el):
    if el.get("x") is not None:
        x, y = float(el.get("x")), float(el.get("y"))
    else:
        match = _TRANSLATE.search(el.get("transform", ""))
        x, y = float(match.group(1)), float(match.group(2))
    return {
        "text": el.text or "",
        "x": round(x, 3),
        "y": round(y, 3),
        "anchor": _style(el.get("style")).get("text-anchor", "start"),
    }


def normalise_svg(svg_text):
    """Reduce an SVG written by Matplotlib to comparable drawing primitives.

    Args:
        svg_text: SVG document as a string.

    Returns:
        dict: ``{"size": [w, h], "paths": [...], "texts": [...]}``.

    """
    root = ET.fromstring(svg_text)
    paths = []
    texts = []

    def walk(el, block):
        tag = el.tag.replace(_SVG_NS, "")
        if tag in ("metadata", "defs", "clipPath", "style"):
            return
        if tag == "g" and (el.get("id") or "").startswith("text_"):
            block = {"lines": []}
            texts.append(block)
        if tag == "path":
            style = _style(el.get("style"))
            paths.append(
                {
                    "d": _path_commands(el.get("d", "")),
                    "fill": style.get("fill", "#000000"),
                    "stroke": style.get("stroke", "none"),
                    "stroke-width": style.get("stroke-width", "1"),
                    "opacity": [style.get("fill-opacity", "1"), style.get("stroke-opacity", "1")],
                }
            )
        elif tag == "text":
            if block is None:  # text outside a text artist group
                block = {"lines": []}
                texts.append(block)
            size, weight, slant = _font(_style(el.get("style")))
            block.update(size=size, weight=weight, style=slant)
            block["lines"].append(_text_line(el))
        for child in el:
            walk(child, block)

    walk(root, None)
    size = [round(float(root.get(k).rstrip("pt")), 3) for k in ("width", "height")]
    return {"size": size, "paths": paths, "texts": [t for t in texts if t["lines"]]}


# ---------------------------------------------------------------------------
# Comparison
# ---------------------------------------------------------------------------


def compare(actual, expected):
    """Return a list of differences between two normalised SVGs (empty if equal)."""
    problems = []

    def close(a, b, tol):
        return abs(a - b) <= tol

    for a, b in zip(actual["size"], expected["size"]):
        if not close(a, b, GEOMETRY_TOL):
            problems.append(f"canvas size {actual['size']} != {expected['size']}")
            break

    if len(actual["paths"]) != len(expected["paths"]):
        problems.append(f"{len(actual['paths'])} paths != {len(expected['paths'])}")
    for i, (a, b) in enumerate(zip(actual["paths"], expected["paths"])):
        if {k: v for k, v in a.items() if k != "d"} != {k: v for k, v in b.items() if k != "d"}:
            problems.append(f"path {i}: style {a} != {b}")
        commands_a = [c[0] for c in a["d"]]
        commands_b = [c[0] for c in b["d"]]
        if commands_a != commands_b:
            problems.append(f"path {i}: commands {commands_a} != {commands_b}")
            continue
        for ca, cb in zip(a["d"], b["d"]):
            if not all(close(x, y, GEOMETRY_TOL) for x, y in zip(ca[1:], cb[1:])):
                problems.append(f"path {i}: {ca} != {cb}")
                break

    if len(actual["texts"]) != len(expected["texts"]):
        problems.append(f"{len(actual['texts'])} text blocks != {len(expected['texts'])}")
    for a, b in zip(actual["texts"], expected["texts"]):
        label = " / ".join(line["text"] for line in b["lines"])
        for key in ("size", "weight", "style"):
            if a[key] != b[key]:
                problems.append(f"text {label!r}: {key} {a[key]!r} != {b[key]!r}")
        texts_a = [line["text"] for line in a["lines"]]
        texts_b = [line["text"] for line in b["lines"]]
        if texts_a != texts_b:
            problems.append(f"text lines {texts_a} != {texts_b}")
            continue
        for i, (la, lb) in enumerate(zip(a["lines"], b["lines"])):
            y_tol = (TEXT_Y_TOL_FIRST + TEXT_Y_TOL_PER_LINE * i) * b["size"]
            if la["anchor"] != lb["anchor"]:
                problems.append(f"text {lb['text']!r}: anchor {la['anchor']} != {lb['anchor']}")
            if not close(la["x"], lb["x"], TEXT_X_TOL):
                problems.append(f"text {lb['text']!r}: x {la['x']} != {lb['x']}")
            if not close(la["y"], lb["y"], y_tol):
                problems.append(f"text {lb['text']!r}: y {la['y']} != {lb['y']} (± {y_tol:.2f})")
    return problems


def format_baseline(content):
    """Serialise a baseline as JSON with one path or text block per line."""
    lines = ["{"]
    items = list(content.items())
    for n, (key, value) in enumerate(items):
        comma = "," if n < len(items) - 1 else ""
        if isinstance(value, list) and value and isinstance(value[0], dict):
            lines.append(f"  {json.dumps(key)}: [")
            rows = [f"    {json.dumps(v)}" for v in value]
            lines.append(",\n".join(rows))
            lines.append(f"  ]{comma}")
        else:
            lines.append(f"  {json.dumps(key)}: {json.dumps(value)}{comma}")
    lines.append("}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("style", sorted(_BUILTIN_STYLES))
def test_style_renders_like_baseline(style, request, tmp_path):
    """Verify a built-in style renders the example cohort like its baseline."""
    svg_text = render_svg(style)
    actual = normalise_svg(svg_text)
    baseline = BASELINE_DIR / f"svg_{style}.json"

    if request.config.getoption("--update-baselines"):
        BASELINE_DIR.mkdir(exist_ok=True)
        content = {
            "_comment": (
                "Normalised SVG of the example cohort (tests/test_svg_regression.py). "
                "Regenerate: pytest tests/test_svg_regression.py --update-baselines"
            ),
            "_matplotlib": matplotlib.__version__,
            **actual,
        }
        baseline.write_text(format_baseline(content), encoding="utf-8")
        pytest.skip(f"baseline written: {baseline}")

    assert baseline.exists(), (
        f"{baseline.name} is missing; create it with "
        "`pytest tests/test_svg_regression.py --update-baselines`."
    )
    expected = json.loads(baseline.read_text(encoding="utf-8"))
    problems = compare(actual, expected)
    if problems:
        rendered = tmp_path / f"{style}.svg"
        rendered.write_text(svg_text, encoding="utf-8")
        shown = "\n  ".join(problems[:15])
        more = f"\n  ... and {len(problems) - 15} more" if len(problems) > 15 else ""
        pytest.fail(
            f"style {style!r} renders differently from {baseline.name} "
            f"(baseline from Matplotlib {expected.get('_matplotlib')}, "
            f"now {matplotlib.__version__}); rendered SVG: {rendered}\n  {shown}{more}"
        )


def test_rendering_is_deterministic():
    """Verify two renderings in one process produce the identical SVG text."""
    assert render_svg("colorful") == render_svg("colorful")


def test_baseline_format_round_trips():
    """Verify the one-line-per-primitive baseline format is valid JSON."""
    content = {"_comment": "x", "_matplotlib": "0", **normalise_svg(render_svg("minimal"))}
    assert json.loads(format_baseline(content)) == content


def test_normalise_drops_closing_vertex():
    """Verify the explicit closing vertex before ``z`` is dropped."""
    assert _path_commands("M 0 0 L 1 0 L 1 1 L 0 0 z") == [
        ["M", 0.0, 0.0],
        ["L", 1.0, 0.0],
        ["L", 1.0, 1.0],
        ["Z"],
    ]


def test_normalise_reads_shorthand_font():
    """Verify the ``font:`` shorthand of older Matplotlib releases is understood."""
    assert _font(_style("font: 700 12px 'sans-serif'")) == (12.0, "bold", "normal")
    assert _font(_style("font: italic 9px 'sans-serif'")) == (9.0, "normal", "italic")
    assert _font(_style("font-weight: 700; font-size: 12px")) == (12.0, "bold", "normal")


def test_compare_detects_a_moved_box():
    """Verify the comparison reports a box moved by more than the tolerance."""
    reference = normalise_svg(render_svg("white"))
    moved = json.loads(json.dumps(reference))
    box = next(p for p in moved["paths"] if p["stroke"] != "none" and len(p["d"]) > 8)
    box["d"][0][1] += 0.5
    assert compare(reference, reference) == []
    assert any("path" in problem for problem in compare(moved, reference))
