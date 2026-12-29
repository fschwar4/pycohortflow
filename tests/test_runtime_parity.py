"""Tests for the rules that plot_cfd and the Interactive Generator share.

Labels, line wrapping, ``N`` validation and the gap in text mode follow the
same rules in Python and in ``docs/_static/js/cohortflow.js``.  The last test
runs the JS helpers in Node.js, when it is installed, and compares their
output with Python's.
"""

import json
import shutil
import subprocess
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.patches import FancyBboxPatch

matplotlib.use("Agg")  # non-interactive backend for CI

from pycohortflow import plot_cfd
from pycohortflow.cfd import _node_labels
from pycohortflow.cfd_util import _exclusion_lines, load_style_config, wrap_lines

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _texts(ax):
    """Return the strings of all texts drawn on *ax*."""
    return [t.get_text() for t in ax.texts]


def _exclusion_texts(ax):
    """Return the exclusion texts (the only italic texts in a diagram)."""
    return [t.get_text() for t in ax.texts if t.get_fontstyle() == "italic"]


@pytest.fixture(autouse=True)
def _close_figures():
    """Close every figure a test opened."""
    yield
    plt.close("all")


# ---------------------------------------------------------------------------
# Wrapping
# ---------------------------------------------------------------------------


class TestWrapLines:
    """wrap_lines breaks lines at the same places as the JS wrapLines."""

    def test_no_break_at_hyphens(self):
        """Verify a hyphenated word is kept whole."""
        assert wrap_lines("Lost to follow-up", 15) == ["Lost to", "follow-up"]

    def test_whitespace_runs_collapse(self):
        """Verify runs of spaces, tabs and newlines become single spaces."""
        assert wrap_lines("two  spaces\tand\nlines", 40) == ["two spaces and lines"]

    def test_non_breaking_space_keeps_words_together(self):
        """Verify U+00A0 does not separate words."""
        assert wrap_lines("10 mg dose daily", 6) == ["10 mg", "dose", "daily"]

    def test_whitespace_only_is_empty(self):
        """Verify whitespace-only input gives no lines."""
        assert wrap_lines(" \t\n", 10) == []

    def test_long_word_gets_own_line(self):
        """Verify a word longer than the width is not split."""
        assert wrap_lines("a Supercalifragilistic b", 5) == ["a", "Supercalifragilistic", "b"]

    def test_line_of_exact_width_fits(self):
        """Verify a line may be exactly as long as the width."""
        assert wrap_lines("exactly ten", 11) == ["exactly ten"]
        assert wrap_lines("exactly ten", 10) == ["exactly", "ten"]


# ---------------------------------------------------------------------------
# Labels
# ---------------------------------------------------------------------------


class TestNodeLabels:
    """Headings, descriptions and exclusion labels follow one set of rules."""

    @pytest.mark.parametrize(
        ("node", "expected"),
        [
            ({}, ("Step 2", "", "Excluded")),
            ({"heading": None, "description": None}, ("Step 2", "", "Excluded")),
            ({"heading": "   "}, ("Step 2", "", "Excluded")),
            ({"heading": " Screened ", "description": " Text "}, ("Screened", "Text", "Excluded")),
            ({"exclusion_description": None}, ("Step 2", "", "Excluded")),
            ({"exclusion_description": ""}, ("Step 2", "", "")),
            ({"exclusion_description": "  Declined  "}, ("Step 2", "", "Declined")),
        ],
    )
    def test_node_labels(self, node, expected):
        """Verify defaults, None handling and stripping."""
        assert _node_labels(1, node) == expected

    def test_empty_exclusion_label_shows_count_only(self):
        """Verify ``exclusion_description=""`` leaves only the count."""
        _, ax = plot_cfd([{"N": 100}, {"N": 70, "exclusion_description": ""}])
        assert _exclusion_texts(ax) == ["(n = 30)"]

    def test_empty_exclusion_label_with_reasons(self):
        """Verify the reason list keeps its total when the label is empty."""
        reasons = [{"label": "Declined", "n": 30}]
        data = [{"N": 100}, {"N": 70, "exclusion_description": "", "exclusion_reasons": reasons}]
        _, ax = plot_cfd(data)
        assert _exclusion_texts(ax) == ["(n = 30)\n• Declined (n = 30)"]

    def test_none_labels_render_defaults(self):
        """Verify None heading, description and exclusion label render the defaults."""
        data = [
            {"heading": None, "description": None, "N": 100},
            {"heading": "  ", "exclusion_description": None, "N": 70},
        ]
        _, ax = plot_cfd(data)
        texts = _texts(ax)
        assert "Step 1" in texts
        assert "Step 2" in texts
        assert "(n = 100)" in texts
        assert _exclusion_texts(ax) == ["Excluded\n(n = 30)"]


# ---------------------------------------------------------------------------
# N values
# ---------------------------------------------------------------------------


class TestNumpyN:
    """NumPy numbers are accepted for ``N``, as in the generator's JSON."""

    @pytest.mark.parametrize("dtype", [np.int64, np.int32, np.uint16])
    def test_numpy_integers(self, dtype):
        """Verify NumPy integer counts render like Python ints."""
        _, ax = plot_cfd([{"N": dtype(100)}, {"N": dtype(70)}])
        texts = _texts(ax)
        assert "(n = 100)" in texts
        assert "(n = 70)" in texts
        assert _exclusion_texts(ax) == ["Excluded\n(n = 30)"]

    def test_numpy_float(self):
        """Verify a NumPy float count is accepted."""
        _, ax = plot_cfd([{"N": np.float64(100.0)}, {"N": np.float64(70.0)}])
        assert "(n = 100.0)" in _texts(ax)

    def test_numpy_bool_rejected(self):
        """Verify a NumPy bool is rejected like a Python bool."""
        with pytest.raises(TypeError, match="must be a non-negative number"):
            plot_cfd([{"N": np.bool_(True)}])


# ---------------------------------------------------------------------------
# Gap in text mode
# ---------------------------------------------------------------------------


def _main_box_ys(ax):
    """Return the bottom y of every main box drawn on *ax*."""
    width = load_style_config("white")["layout"]["main_box_width"]
    return [
        p.get_y()
        for p in ax.patches
        if isinstance(p, FancyBboxPatch) and p.get_width() == pytest.approx(width)
    ]


def test_text_mode_keeps_box_mode_spacing(tmp_path):
    """Verify text mode leaves the same gaps between boxes as box mode."""
    reasons = [{"label": f"Reason {k}", "n": 5} for k in range(6)]
    data = [{"N": 100}, {"N": 70, "exclusion_reasons": reasons}, {"N": 60}]
    toml = tmp_path / "text_mode.toml"
    toml.write_text('[exclusion]\nmode = "text"\n', encoding="utf-8")

    _, ax_box = plot_cfd(data, style="white")
    _, ax_text = plot_cfd(data, style="white", style_config_path=toml)

    assert len(_main_box_ys(ax_box)) == 3
    assert _main_box_ys(ax_text) == pytest.approx(_main_box_ys(ax_box))


# ---------------------------------------------------------------------------
# Python against the JS helpers (Node.js)
# ---------------------------------------------------------------------------

_JS_MODULE = Path(__file__).resolve().parents[1] / "docs" / "_static" / "js" / "cohortflow.js"

_NODE_SCRIPT = """
const m = await import(process.argv[1]);
let input = "";
for await (const chunk of process.stdin) input += chunk;
const { texts, nodes } = JSON.parse(input);
process.stdout.write(JSON.stringify({
  wrap: texts.map(([t, w]) => m.wrapLines(t, w)),
  exclusion: texts.map(([t, w]) => m.exclusionLines(t, 7, [{ label: t, n: 7 }], w)),
  labels: nodes.map((d, i) => {
    const l = m.nodeLabels(i, d);
    return [l.heading, l.description, l.exclusionDescription];
  }),
}));
"""

_PARITY_TEXTS = [
    ["A rather long description text", 15],
    ["Declined to participate / Lost to follow-up", 30],
    ["self-reported non-adherence to protocol", 12],
    ["two  spaces   between\twords\nand lines", 12],
    ["  leading and trailing  ", 10],
    ["Supercalifragilisticexpialidocious word", 10],
    ["keep together please now", 12],
    ["form\ffeed\vvtab\rcr", 8],
    ["Emoji \U0001f9ea\U0001f9ea\U0001f9ea counts as one each", 12],
    ["", 10],
    ["   ", 10],
    ["exactly ten", 10],
    ["a b c d e f g h i j k", 3],
]

_PARITY_NODES = [
    {},
    {"heading": None, "description": None, "exclusion_description": None},
    {"heading": "  ", "description": "  ", "exclusion_description": "  "},
    {"heading": " Screened ", "description": " Text ", "exclusion_description": " Declined "},
    {"exclusion_description": ""},
]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
def test_js_helpers_match_python():
    """Verify wrapLines, exclusionLines and nodeLabels give Python's results."""
    payload = json.dumps({"texts": _PARITY_TEXTS, "nodes": _PARITY_NODES})
    result = subprocess.run(
        [shutil.which("node"), "--input-type=module", "-e", _NODE_SCRIPT, _JS_MODULE.as_uri()],
        input=payload,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=True,
    )
    expected = {
        "wrap": [wrap_lines(t, w) for t, w in _PARITY_TEXTS],
        "exclusion": [_exclusion_lines(t, 7, [(t, 7)], w) for t, w in _PARITY_TEXTS],
        "labels": [list(_node_labels(i, d)) for i, d in enumerate(_PARITY_NODES)],
    }
    assert json.loads(result.stdout) == expected
