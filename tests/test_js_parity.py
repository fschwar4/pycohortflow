"""Python/JavaScript parity: ``plot_cfd`` against the Interactive Generator.

The paper states that the same input format and the same TOML schema
drive both runtimes, "so a diagram designed in either can be reproduced
exactly in the other".  These tests render the same cohort and style
with :func:`pycohortflow.plot_cfd` and with the generator's ``plotCfd``
(``docs/_static/js/``, run headless in Node.js through
``tests/js/generator_harness.mjs``) and compare structure, not pixels:
the number of boxes, the texts and counts, fonts, colours, and the
positions and sizes of boxes, arrows and text anchors in layout units.

The generator draws at a fixed scale (pixels per layout unit) and adds a
title band at the top.  Both renderings are therefore expressed in
``plot_cfd``'s data coordinates, aligned on the first main box: its
top-left corner gives the offset, its width the scale.

Where the two runtimes differ today, the test is marked
``xfail(strict=True)`` and the reason names the difference.  Such a test
documents a place where the claim does not hold; once the difference is
fixed it passes, the strict marker turns that into a failure, and the
marker has to be removed.

The tests need ``node`` (Node.js 18 or newer) on PATH and are
skipped without it, unless pytest runs with ``--require-node`` (as CI
does).
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # non-interactive backend for CI

import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import pytest
from matplotlib.patches import Circle, FancyBboxPatch
from matplotlib.text import Annotation

from pycohortflow import export, plot_cfd
from pycohortflow.cfd_util import _BUILTIN_STYLES, gradient_palette, load_style_config
from tests.cohorts import EXAMPLE

try:
    import tomllib  # Python 3.11+
except ImportError:
    import tomli as tomllib  # Python < 3.11

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "tests" / "js" / "generator_harness.mjs"
STYLE_DIR = ROOT / "src" / "pycohortflow" / "styles"

STYLES = sorted(_BUILTIN_STYLES)
BOX_STYLES = ["colorful", "white"]  # [exclusion] mode = "box"

#: Layout positions agree to floating-point noise when the rules match.
TOL = 1e-6

#: The generator converts font sizes from points to CSS pixels by 1.33.
PX_PER_PT = 1.33
#: The generator's line height for text blocks (CSS px per px font size).
JS_LINE_HEIGHT = 1.2

# ---------------------------------------------------------------------------
# Cohorts
# ---------------------------------------------------------------------------

COHORTS = {
    "example": EXAMPLE,
    "single": [{"heading": "Total", "N": 200}],
    # A step without exclusions (same N) uses the base gap, no side box.
    "no_exclusion": [
        {"heading": "Enrolled", "N": 80},
        {"heading": "Allocated", "N": 80},
        {"heading": "Analysed", "N": 64, "exclusion_description": "Withdrew"},
    ],
    # Headings and descriptions that wrap onto several lines.
    "long_text": [
        {
            "heading": "Patients assessed for eligibility at all sites",
            "description": (
                "Adults referred by primary care or emergency departments "
                "between January and December"
            ),
            "N": 1000,
        },
        {
            "heading": "Randomised",
            "N": 640,
            "exclusion_description": (
                "Excluded: did not meet the inclusion criteria, declined, or other reasons"
            ),
        },
    ],
    # Per-node overrides of colour and heading weight.
    "overrides": [
        {"heading": "A", "N": 100, "color": "#cce5ff", "heading_fontweight": "normal"},
        {
            "heading": "B",
            "N": 70,
            "exclusion_description": "Out",
            "color": "steelblue",
            "exclusion_color": "#ffd6d6",
        },
        {
            "heading": "C",
            "N": 50,
            "exclusion_description": "Lost",
            "exclusion_color": "lightcoral",
            "heading_fontweight": "bold",
        },
    ],
}

# ---------------------------------------------------------------------------
# Known differences (strict xfails, see module docstring)
# ---------------------------------------------------------------------------

BODY_TEXT_OFFSET = pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason=(
        "plot_cfd starts the body text title_line_height (0.42) per heading "
        "line below the heading; the generator uses its own font line height "
        "(fontsize_title * 1.33 * 1.2 / 100 = 0.19 per line), so the body "
        "text sits about 0.23 layout units per heading line higher in the "
        "browser."
    ),
)


# ---------------------------------------------------------------------------
# Harness
# ---------------------------------------------------------------------------


def run_generator(node, requests):
    """Run *requests* through the generator in Node.js and return the results.

    Args:
        node: Path of the ``node`` executable.
        requests: List of request dicts (see ``generator_harness.mjs``).

    Returns:
        list: One ``{"value": ..., "console": [...]}`` dict per request.

    Raises:
        RuntimeError: If the harness fails.  Not an ``AssertionError``, so
            that a broken harness never counts as an expected failure.

    """
    payload = {"cssColors": mcolors.CSS4_COLORS, "requests": requests}
    proc = subprocess.run(
        [node, str(HARNESS)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"generator harness failed (Node.js 18+ needed):\n{proc.stderr}")
    return json.loads(proc.stdout)


def render_js(node, data, **options):
    """Render *data* with the generator's ``plotCfd`` and return the SVG tree.

    Raises:
        RuntimeError: If the generator logged a warning or error, e.g.
            because it fell back to its hard-coded default style.

    """
    (result,) = run_generator(node, [{"op": "render", "data": data, "options": options}])
    if result["console"]:
        raise RuntimeError(f"generator logged: {result['console']}")
    return result["value"]


# ---------------------------------------------------------------------------
# Scenes: the comparable structure of one rendering
# ---------------------------------------------------------------------------


@dataclass
class Box:
    """The drawn outline (padding included) of a box in layout units."""

    kind: str  # "main" or "exclusion"
    x: float
    y: float
    w: float
    h: float
    fill: str


@dataclass
class TextBlock:
    """One text artist (Python) or text group (generator)."""

    lines: tuple
    x: float
    top: float | None  # top of the first line (va="top" / hanging baseline)
    centre: float | None  # vertical centre of the block (va="center")
    anchor: str  # "center" or "left"
    size: float  # points (Python) or CSS px (generator)
    bold: bool
    italic: bool


@dataclass
class Scene:
    """Everything the parity tests compare for one rendering."""

    boxes: list
    texts: list
    arrows: list  # ((x0, y0), (x1, y1))
    title: dict | None
    extent: tuple | None  # (left, top, right, bottom) of the drawing area
    background: bool
    scale: float = 1.0  # drawing units (px for the generator) per layout unit

    def main(self):
        """Return the main boxes."""
        return [b for b in self.boxes if b.kind == "main"]

    def exclusion(self):
        """Return the exclusion boxes."""
        return [b for b in self.boxes if b.kind == "exclusion"]


def _is_bold(weight):
    if isinstance(weight, str):
        return weight in ("bold", "heavy", "extra bold", "black", "semibold", "demibold")
    return weight >= 600


def _visible_end(point, other, boxes):
    """Return where an arrow end becomes visible.

    Matplotlib draws the arrows below the boxes, so the part of an arrow
    inside a box outline is hidden: move *point* towards *other* onto the
    outline of the box that covers it.
    """
    x, y = point
    for b in boxes:
        if b.x <= x <= b.x + b.w and b.y <= y <= b.y + b.h:
            if other[0] == x:
                y = b.y + b.h if other[1] > y else b.y
            else:
                x = b.x + b.w if other[0] > x else b.x
            break
    return x, y


def python_scene(fig, ax):
    """Extract the scene of a ``plot_cfd`` rendering in data coordinates."""
    boxes = []
    for patch in ax.patches:
        if isinstance(patch, FancyBboxPatch):
            ext = patch.get_path().get_extents()
            boxes.append(
                Box(
                    kind="main" if abs(ext.x0 + ext.width / 2) < TOL else "exclusion",
                    x=float(ext.x0),
                    y=float(ext.y0),
                    w=float(ext.width),
                    h=float(ext.height),
                    fill=mcolors.to_hex(patch.get_facecolor()),
                )
            )

    texts = []
    arrows = []
    for t in ax.texts:
        if isinstance(t, Annotation):
            start, end = tuple(t.xyann), tuple(t.xy)
            arrows.append((_visible_end(start, end, boxes), _visible_end(end, start, boxes)))
            continue
        x, y = t.get_position()
        va = t.get_verticalalignment()
        texts.append(
            TextBlock(
                lines=tuple(t.get_text().split("\n")),
                x=x,
                top=y if va == "top" else None,
                centre=y if va == "center" else None,
                anchor=t.get_horizontalalignment(),
                size=t.get_fontsize(),
                bold=_is_bold(t.get_fontweight()),
                italic=t.get_fontstyle() == "italic",
            )
        )

    title = None
    if ax.get_title():
        title = {
            "text": ax.get_title(),
            "size": ax.title.get_fontsize(),
            "bold": _is_bold(ax.title.get_fontweight()),
        }
    left, right = ax.get_xlim()
    bottom, top = ax.get_ylim()
    return Scene(
        boxes=boxes,
        texts=texts,
        arrows=arrows,
        title=title,
        extent=(left, top, right, bottom),
        background=fig.patch.get_alpha() in (None, 1.0),
    )


def _walk(node, parent=None):
    yield node, parent
    for child in node["children"]:
        yield from _walk(child, node)


def js_scene(svg, ref_box):
    """Extract the scene of a generator rendering in ``plot_cfd`` coordinates.

    Args:
        svg: SVG tree returned by the harness.
        ref_box: First main box of the Python scene; the generator's first
            main box is mapped onto it (offset and scale).

    """
    nodes = list(_walk(svg))
    rects = [n for n, _ in nodes if n["tag"] == "rect" and "stroke" in n["attrs"]]
    first = rects[0]["attrs"]
    scale = float(first["width"]) / ref_box.w  # px per layout unit
    x_px0, y_px0 = float(first["x"]), float(first["y"])

    def to_x(px):
        return ref_box.x + (float(px) - x_px0) / scale

    def to_y(px):
        return ref_box.y + (float(px) - y_px0) / scale

    boxes = []
    for rect in rects:
        a = rect["attrs"]
        x, y = to_x(a["x"]), to_y(a["y"])
        w, h = float(a["width"]) / scale, float(a["height"]) / scale
        boxes.append(
            Box(
                kind="main" if abs(x + w / 2) < TOL else "exclusion",
                x=x,
                y=y,
                w=w,
                h=h,
                fill=a["fill"],
            )
        )

    texts = []
    arrows = []
    title = None
    for node, parent in nodes:
        a = node["attrs"]
        if node["tag"] == "g" and "font-family" in a:
            first_line = node["children"][0]["attrs"]
            size = float(first_line["font-size"])
            top = to_y(first_line["y"])
            n_lines = len(node["children"])
            texts.append(
                TextBlock(
                    lines=tuple(c["text"] for c in node["children"]),
                    x=to_x(first_line["x"]),
                    top=top,
                    centre=top + n_lines * size * JS_LINE_HEIGHT / 2 / scale,
                    anchor={"middle": "center", "start": "left"}[a["text-anchor"]],
                    size=size,
                    bold=_is_bold(first_line["font-weight"]),
                    italic=first_line["font-style"] == "italic",
                )
            )
        elif node["tag"] == "g" and a.get("stroke") == "#000":
            line = next(c for c in node["children"] if c["tag"] == "line")["attrs"]
            polygon = next(c for c in node["children"] if c["tag"] == "polygon")["attrs"]
            tip_x, tip_y = polygon["points"].split()[0].split(",")
            arrows.append(((to_x(line["x1"]), to_y(line["y1"])), (to_x(tip_x), to_y(tip_y))))
        elif node["tag"] == "text" and parent is svg:
            title = {
                "text": node["text"],
                "size": float(a["font-size"]),
                "bold": _is_bold(a.get("font-weight", "normal")),
            }

    background = any(n["tag"] == "rect" and "stroke" not in n["attrs"] for n in svg["children"])
    width, height = float(svg["attrs"]["width"]), float(svg["attrs"]["height"])
    return Scene(
        boxes=boxes,
        texts=texts,
        arrows=arrows,
        title=title,
        extent=(to_x(0), to_y(0), to_x(width), to_y(height)),
        background=background,
        scale=scale,
    )


def render_both(node, data, style, *, toml_text=None, tmp_path=None, **kwargs):
    """Render *data* in both runtimes and return ``(py_scene, js_scene, fig, ax, svg)``.

    Args:
        node: Path of ``node``.
        data: Cohort data.
        style: Built-in style name.
        toml_text: Optional TOML overrides, applied in both runtimes.
        tmp_path: Directory for the TOML file (required with *toml_text*).
        **kwargs: ``figure_title`` and ``transparent``.

    """
    style_path = None
    if toml_text is not None:
        style_path = tmp_path / "overrides.toml"
        style_path.write_text(toml_text, encoding="utf-8")
    fig, ax = plot_cfd(data, style=style, style_config_path=style_path, **kwargs)
    py = python_scene(fig, ax)
    options = {"style": style, "customToml": toml_text}
    if kwargs.get("figure_title"):
        options["figureTitle"] = kwargs["figure_title"]
    if kwargs.get("transparent"):
        options["transparent"] = True
    svg = render_js(node, data, **options)
    js = js_scene(svg, py.main()[0])
    return py, js, fig, ax, svg


@pytest.fixture
def both(node_executable):
    """Yield the ``render_both`` helper bound to ``node``; close figures afterwards."""
    figures = []

    def _render(data, style, **kwargs):
        result = render_both(node_executable, data, style, **kwargs)
        figures.append(result[2])
        return result

    yield _render
    for fig in figures:
        plt.close(fig)


def assert_points_close(actual, expected, what):
    """Assert two sequences of numbers agree within :data:`TOL`."""
    assert len(actual) == len(expected), f"{what}: {len(actual)} != {len(expected)}"
    for a, e in zip(actual, expected):
        assert a == pytest.approx(e, abs=TOL), f"{what}: {actual} != {expected}"


def text_pairs(py, js, kind):
    """Pair the Python and generator text blocks of one *kind*.

    Both runtimes emit, per box, the heading, the body and (from the
    second box on, if there are exclusions) the exclusion text, in that
    order.

    Args:
        py: Python scene.
        js: Generator scene.
        kind: ``"heading"``, ``"body"`` or ``"exclusion"``.

    Returns:
        list[tuple[TextBlock, TextBlock]]: ``(python, generator)`` pairs.

    """
    assert [t.lines for t in js.texts] == [t.lines for t in py.texts]
    pairs = []
    n_top = 0
    for p, j in zip(py.texts, js.texts):
        if p.centre is not None:
            this = "exclusion"
        else:
            this = "heading" if n_top % 2 == 0 else "body"
            n_top += 1
        if this == kind:
            pairs.append((p, j))
    return pairs


def expected_counts(data):
    """Return the ``(n = ...)`` lines a cohort should show, in drawing order."""
    counts = []
    for i, node in enumerate(data):
        counts.append(f"(n = {node['N']})")
        if i > 0 and data[i - 1]["N"] > node["N"]:
            counts.append(f"(n = {data[i - 1]['N'] - node['N']})")
    return counts


# ---------------------------------------------------------------------------
# Style layer: TOML parser and resolved configuration
# ---------------------------------------------------------------------------


class TestStyleLayer:
    """Both runtimes read the same TOML files into the same configuration."""

    @pytest.mark.parametrize("style", STYLES)
    def test_toml_parser_reads_builtin_style(self, node_executable, style):
        """Verify the generator's TOML parser reads a built-in style like tomllib."""
        text = (STYLE_DIR / _BUILTIN_STYLES[style]).read_text(encoding="utf-8")
        (result,) = run_generator(node_executable, [{"op": "parseToml", "text": text}])
        assert result["value"] == tomllib.loads(text)

    @pytest.mark.parametrize("style", STYLES)
    def test_toml_parser_reads_export_output(self, node_executable, style):
        """Verify the generator parses the TOML written by ``export()`` like tomllib."""
        text = export(EXAMPLE, style=style, dpi=300, figsize=(9, 7))["style_toml"]
        (result,) = run_generator(node_executable, [{"op": "parseToml", "text": text}])
        assert result["value"] == tomllib.loads(text)

    @pytest.mark.parametrize("style", STYLES)
    def test_resolved_config_matches(self, node_executable, style):
        """Verify loadStyleConfig and load_style_config resolve the same values.

        An empty console also proves the generator read the style file
        and did not fall back to its hard-coded defaults.
        """
        (result,) = run_generator(
            node_executable, [{"op": "loadStyle", "options": {"style": style}}]
        )
        assert result["console"] == []
        assert result["value"] == load_style_config(style)

    def test_custom_toml_overrides_match(self, node_executable, tmp_path):
        """Verify the same TOML overrides resolve to the same configuration."""
        overrides = (
            "[layout]\nmain_box_width = 3.4  # wider boxes\n\n"
            '[colors]\nmain_start = "#cce5ff"\nmain_end = "#d4edda"\n\n'
            '[exclusion]\nmode = "text"\n'
        )
        path = tmp_path / "overrides.toml"
        path.write_text(overrides, encoding="utf-8")
        (result,) = run_generator(
            node_executable,
            [{"op": "loadStyle", "options": {"style": "white", "customToml": overrides}}],
        )
        assert result["console"] == []
        assert result["value"] == load_style_config("white", path)


# ---------------------------------------------------------------------------
# Structure: boxes, texts, counts, fonts, colours
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("cohort", sorted(COHORTS))
@pytest.mark.parametrize("style", STYLES)
class TestStructure:
    """The same elements, texts, counts, fonts and colours in both runtimes."""

    def test_same_boxes(self, both, style, cohort):
        """Verify both draw the same number of main and exclusion boxes."""
        py, js, *_ = both(COHORTS[cohort], style)
        assert len(js.main()) == len(py.main()) == len(COHORTS[cohort])
        assert len(js.exclusion()) == len(py.exclusion())

    def test_same_texts(self, both, style, cohort):
        """Verify both show the same text blocks, line by line, in the same order."""
        py, js, *_ = both(COHORTS[cohort], style)
        assert [t.lines for t in js.texts] == [t.lines for t in py.texts]

    def test_same_counts(self, both, style, cohort):
        """Verify both print the same participant and exclusion counts."""
        py, js, *_ = both(COHORTS[cohort], style)

        def counts(scene):
            return [ln for t in scene.texts for ln in t.lines if ln.startswith("(n = ")]

        assert counts(py) == counts(js) == expected_counts(COHORTS[cohort])

    def test_same_fonts(self, both, style, cohort):
        """Verify weight, style and size of each text block match.

        The generator sizes text in CSS pixels, 1.33 per point.
        """
        py, js, *_ = both(COHORTS[cohort], style)
        assert [(t.bold, t.italic) for t in js.texts] == [(t.bold, t.italic) for t in py.texts]
        for j, p in zip(js.texts, py.texts):
            assert j.size == pytest.approx(p.size * PX_PER_PT)

    def test_same_colours(self, both, style, cohort):
        """Verify every box is filled with the same colour."""
        py, js, *_ = both(COHORTS[cohort], style)
        assert [b.fill for b in js.boxes] == [b.fill for b in py.boxes]


@pytest.mark.parametrize("transparent", [False, True])
def test_background_matches(both, transparent):
    """Verify ``transparent`` removes the background in both runtimes."""
    py, js, *_ = both(EXAMPLE, "white", transparent=transparent)
    assert py.background is js.background is (not transparent)


# ---------------------------------------------------------------------------
# Layout: positions and sizes in layout units
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("cohort", sorted(COHORTS))
@pytest.mark.parametrize("style", STYLES)
class TestLayout:
    """Boxes, arrows and text anchors sit at the same layout positions."""

    def test_box_geometry(self, both, style, cohort):
        """Verify position and size of every box outline, padding included."""
        py, js, *_ = both(COHORTS[cohort], style)
        assert [b.kind for b in js.boxes] == [b.kind for b in py.boxes]
        for j, p in zip(js.boxes, py.boxes):
            assert_points_close((j.x, j.y, j.w, j.h), (p.x, p.y, p.w, p.h), f"{p.kind} box")

    def test_arrows(self, both, style, cohort):
        """Verify the visible start and end of every connector arrow."""
        py, js, *_ = both(COHORTS[cohort], style)
        assert len(js.arrows) == len(py.arrows)
        for j, p in zip(js.arrows, py.arrows):
            assert_points_close((*j[0], *j[1]), (*p[0], *p[1]), "arrow")

    def test_drawing_area(self, both, style, cohort):
        """Verify the drawing area (axes limits / SVG canvas) around the boxes."""
        py, js, *_ = both(COHORTS[cohort], style)
        assert_points_close(js.extent, py.extent, "drawing area")

    def test_heading_anchor(self, both, style, cohort):
        """Verify the anchor (centre x, top y) of each box heading."""
        py, js, *_ = both(COHORTS[cohort], style)
        pairs = text_pairs(py, js, "heading")
        assert len(pairs) == len(COHORTS[cohort])
        for p, j in pairs:
            assert j.anchor == p.anchor
            assert_points_close((j.x, j.top), (p.x, p.top), f"heading {p.lines}")

    def test_exclusion_text_anchor(self, both, style, cohort):
        """Verify the anchor (x and vertical centre) of each exclusion text."""
        py, js, *_ = both(COHORTS[cohort], style)
        data = COHORTS[cohort]
        pairs = text_pairs(py, js, "exclusion")
        assert len(pairs) == sum(1 for a, b in zip(data, data[1:]) if b["N"] < a["N"])
        for p, j in pairs:
            assert j.anchor == p.anchor
            assert_points_close((j.x, j.centre), (p.x, p.centre), f"exclusion {p.lines}")


@BODY_TEXT_OFFSET
@pytest.mark.parametrize("style", BOX_STYLES)
def test_body_text_anchor(both, style):
    """Verify the anchor (centre x, top y) of each box's body text."""
    py, js, *_ = both(EXAMPLE, style)
    pairs = text_pairs(py, js, "body")
    assert len(pairs) == len(EXAMPLE)
    for p, j in pairs:
        assert_points_close((j.x, j.top), (p.x, p.top), f"body {p.lines}")


# ---------------------------------------------------------------------------
# Round trip: Python export → generator
# ---------------------------------------------------------------------------


class TestExportRoundTrip:
    """``export()`` output pasted into the generator reproduces the Python figure."""

    @staticmethod
    def _round_trip(node, data, style, **kwargs):
        exp = export(data, style=style, **kwargs)
        envelope = json.loads(exp["cohort_json"])
        meta = envelope["_meta"]
        options = {"style": style, "customToml": exp["style_toml"]}
        if meta.get("figure_title"):
            options["figureTitle"] = meta["figure_title"]
        if meta.get("transparent"):
            options["transparent"] = True
        fig, ax = plot_cfd(data, style=style, **kwargs)
        py = python_scene(fig, ax)
        plt.close(fig)
        js = js_scene(render_js(node, envelope["data"], **options), py.main()[0])
        return py, js

    @pytest.mark.parametrize("style", BOX_STYLES)
    def test_round_trip(self, node_executable, style):
        """Verify boxes, texts and colours survive the export → generator path."""
        py, js = self._round_trip(
            node_executable, EXAMPLE, style, figure_title="Study", dpi=300, figsize=(10, 8)
        )
        assert [t.lines for t in js.texts] == [t.lines for t in py.texts]
        assert [b.fill for b in js.boxes] == [b.fill for b in py.boxes]
        assert js.title["text"] == py.title["text"]
        for j, p in zip(js.boxes, py.boxes):
            assert_points_close((j.x, j.y, j.w, j.h), (p.x, p.y, p.w, p.h), f"{p.kind} box")

    def test_round_trip_bakes_palettes(self, node_executable):
        """Verify ``main_palette``/``exclusion_palette`` reach the generator as colours."""
        main = ["#112233", "#445566", "#778899", "#aabbcc"]
        excl = ["#ffeeee", "#ffdddd", "#ffcccc", "#ffbbbb"]
        py, js = self._round_trip(
            node_executable, EXAMPLE, "white", main_palette=main, exclusion_palette=excl
        )
        assert [b.fill for b in js.boxes] == [b.fill for b in py.boxes]
        assert [b.fill for b in py.main()] == main

    @pytest.mark.parametrize(
        ("colour", "expected"),
        [
            ("tab:blue", "#1f77b4"),
            ("C1", "#ff7f0e"),
            ("xkcd:sky blue", "#75bbfd"),
            ("0.5", "#808080"),
            ((0.2, 0.4, 0.6), "#336699"),
            ("#11223380", "#112233"),
        ],
    )
    def test_round_trip_with_any_colour(self, node_executable, colour, expected):
        """Verify every Matplotlib colour specification survives the round trip."""
        data = [dict(d) for d in EXAMPLE]
        data[0]["color"] = colour
        data[1]["exclusion_color"] = colour
        py, js = self._round_trip(node_executable, data, "white")
        assert [b.fill for b in js.boxes] == [b.fill for b in py.boxes]
        assert js.main()[0].fill == js.exclusion()[0].fill == expected

    def test_round_trip_with_named_style_colours(self, node_executable, tmp_path):
        """Verify Matplotlib colour names in a custom TOML survive the round trip."""
        toml_file = tmp_path / "names.toml"
        toml_file.write_text(
            '[colors]\nmain_start = "xkcd:sky blue"\nmain_end = "tab:green"\n', encoding="utf-8"
        )
        py, js = self._round_trip(node_executable, EXAMPLE, "white", style_config_path=toml_file)
        assert [b.fill for b in js.boxes] == [b.fill for b in py.boxes]
        assert js.main()[0].fill == "#75bbfd"


# ---------------------------------------------------------------------------
# Single settings and further known differences
# ---------------------------------------------------------------------------


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason=(
        "plot_cfd maps layout units to the figure non-uniformly: the figure "
        "is at least [figure] figsize_width x figsize_height inches and the "
        "axes use aspect 'auto', so for the example cohort one layout unit "
        "is about 1.5 times wider than tall.  The generator draws 100 px per "
        "unit in both directions.  Box proportions and text size relative to "
        "the boxes therefore differ between the two figures."
    ),
)
@pytest.mark.parametrize("style", STYLES)
def test_rendered_proportions(both, style):
    """Verify box aspect ratio and text size relative to the box on paper."""
    py, js, fig, ax, svg = both(EXAMPLE, style)
    p_box, j_box = py.main()[0], js.main()[0]
    (x0, y0), (x1, y1) = ax.transData.transform(
        [(p_box.x, p_box.y), (p_box.x + p_box.w, p_box.y + p_box.h)]
    )
    py_w, py_h = abs(x1 - x0), abs(y1 - y0)  # display pixels at fig.dpi
    py_heading_px = py.texts[0].size * fig.dpi / 72
    assert j_box.w / j_box.h == pytest.approx(py_w / py_h, rel=0.02)
    js_box_h_px = j_box.h * js.scale
    assert js.texts[0].size / js_box_h_px == pytest.approx(py_heading_px / py_h, rel=0.05)


@pytest.mark.parametrize("size", [8, 16, 60])
def test_title_fits_above_the_first_box(both, tmp_path, size):
    """Verify the generator neither cuts the title off nor draws it over a box."""
    toml_text = f"[figure]\ntitle_fontsize = {size}\ntitle_pad = 0\n"
    *_, svg = both(EXAMPLE, "white", toml_text=toml_text, tmp_path=tmp_path, figure_title="Tg")
    title = next(c for c in svg["children"] if c["tag"] == "text")["attrs"]
    rects = [n for n, _ in _walk(svg) if n["tag"] == "rect" and "stroke" in n["attrs"]]
    px, baseline = float(title["font-size"]), float(title["y"])
    assert baseline - px >= 0
    assert baseline + 0.25 * px <= float(rects[0]["attrs"]["y"])


def test_title_font(both, tmp_path):
    """Verify the figure title uses ``title_fontsize`` and ``title_fontweight``."""
    toml_text = '[figure]\ntitle_fontsize = 20\ntitle_fontweight = "normal"\n'
    py, js, *_ = both(EXAMPLE, "white", toml_text=toml_text, tmp_path=tmp_path, figure_title="T")
    assert (py.title["size"], py.title["bold"]) == (20, False)
    assert js.title["size"] == pytest.approx(py.title["size"] * PX_PER_PT)
    assert js.title["bold"] is py.title["bold"]


@pytest.mark.parametrize("size", ["xx-small", "small", "medium", "large", "xx-large", "smaller"])
def test_named_font_sizes(both, tmp_path, size):
    """Verify Matplotlib's named font sizes give the same sizes in both runtimes."""
    toml_text = (
        f'[figure]\ntitle_fontsize = "{size}"\n\n'
        f'[text]\nfontsize_title = "{size}"\nfontsize_main = "{size}"\n'
        f'fontsize_exclusion = "{size}"\n'
    )
    py, js, *_ = both(EXAMPLE, "white", toml_text=toml_text, tmp_path=tmp_path, figure_title="T")
    assert js.title["size"] == pytest.approx(py.title["size"] * PX_PER_PT)
    assert [t.size for t in js.texts] == pytest.approx([t.size * PX_PER_PT for t in py.texts])
    for j, p in zip(js.boxes, py.boxes):
        assert_points_close((j.x, j.y, j.w, j.h), (p.x, p.y, p.w, p.h), f"{p.kind} box")


@pytest.mark.parametrize("value", ['"huge"', '""', "0", "-4"])
def test_unusable_title_size_falls_back(node_executable, value):
    """Verify the generator draws an unusable title size as 16 pt, never as NaN."""
    options = {"figureTitle": "T", "customToml": f"[figure]\ntitle_fontsize = {value}\n"}
    svg = render_js(node_executable, EXAMPLE, **options)
    title = next(c for c in svg["children"] if c["tag"] == "text")["attrs"]
    assert float(title["font-size"]) == pytest.approx(16 * PX_PER_PT)
    assert "NaN" not in json.dumps(svg)


def test_hyphenated_text_wraps_the_same(both):
    """Verify text with a hyphen at the wrap width wraps the same way."""
    excl = "Patients were lost to follow-up"
    data = [
        {"heading": "Randomised", "N": 100},
        {"heading": "Analysed", "N": 90, "exclusion_description": excl},
    ]
    py, js, *_ = both(data, "white")
    assert [t.lines for t in js.texts] == [t.lines for t in py.texts]


def test_empty_exclusion_description(both):
    """Verify ``exclusion_description = ""`` is treated the same way."""
    data = [{"heading": "A", "N": 100}, {"heading": "B", "N": 60, "exclusion_description": ""}]
    py, js, *_ = both(data, "white")
    assert [t.lines for t in js.texts] == [t.lines for t in py.texts]


def test_gradient_palette(node_executable):
    """Verify both runtimes build the same gradients for 2 to 12 boxes."""
    colors = load_style_config("colorful")["colors"]
    pairs = [
        (colors["main_start"], colors["main_end"]),
        (colors["exclusion_start"], colors["exclusion_end"]),
        ("#000000", "#ffffff"),
        ("#ffd6d6", "#102031"),
    ]
    requests = [
        {"op": "gradientPalette", "start": s, "end": e, "n": n}
        for s, e in pairs
        for n in range(2, 13)
    ]
    results = run_generator(node_executable, requests)
    expected = [gradient_palette(r["start"], r["end"], r["n"]) for r in requests]
    assert [r["value"] for r in results] == expected


def test_css_colour_names(both):
    """Verify CSS colour names (any case) give the same fill in both runtimes.

    The harness takes its CSS colour table from Matplotlib, which uses
    the CSS values; this checks the generator's colour path, not the table.
    """
    data = [
        {"heading": "A", "N": 10, "color": "SteelBlue"},
        {"heading": "B", "N": 5, "color": "#abc", "exclusion_color": "lightcoral"},
    ]
    py, js, *_ = both(data, "white")
    assert [b.fill for b in js.boxes] == [b.fill for b in py.boxes]
    assert py.boxes[0].fill == "#4682b4"


XKCD_NAMES = pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason=(
        "The generator knows CSS colours, Matplotlib's one-letter names, "
        "'tab:' colours and the default cycle ('C0', ...).  'xkcd:' names and "
        "grey levels ('0.5') typed into the browser turn white; export() "
        "writes them as hex."
    ),
)


@pytest.mark.parametrize(
    "name",
    [
        *["tab:blue", "tab:grey", "C1", "C12", "r", "g", "c", "k"],
        pytest.param("xkcd:sky blue", marks=XKCD_NAMES),
        pytest.param("0.5", marks=XKCD_NAMES),
    ],
)
def test_matplotlib_colour_names(both, name):
    """Verify a Matplotlib colour name gives the same fill in both runtimes."""
    py, js, *_ = both([{"heading": "A", "N": 10, "color": name}], "white")
    assert js.boxes[0].fill == py.boxes[0].fill


def test_no_junction_dots(both, tmp_path):
    """Verify neither runtime draws a dot, even if an old style file asks for one."""
    toml_text = "[lines]\njunction_radius = 0.1\n"
    *_, ax, svg = both(EXAMPLE, "white", toml_text=toml_text, tmp_path=tmp_path)
    assert not any(isinstance(patch, Circle) for patch in ax.patches)
    assert not any(n["tag"] == "circle" for n, _ in _walk(svg))


@pytest.mark.parametrize("pad", [0, 0.1])
def test_box_padding(both, tmp_path, pad):
    """Verify ``pad_factor`` moves the box outlines and arrow ends alike."""
    toml_text = f"[box_geometry]\npad_factor = {pad}\n"
    py, js, *_ = both(EXAMPLE, "white", toml_text=toml_text, tmp_path=tmp_path)
    for j, p in zip(js.boxes, py.boxes):
        assert_points_close((j.x, j.y, j.w, j.h), (p.x, p.y, p.w, p.h), f"{p.kind} box")
    for j, p in zip(js.arrows, py.arrows):
        assert_points_close((*j[0], *j[1]), (*p[0], *p[1]), "arrow")
