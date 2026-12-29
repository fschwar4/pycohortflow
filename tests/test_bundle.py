"""The bundle file: written by ``export()``, read by the generator's *Load Bundle*.

The reading side is ``docs/_static/js/bundle.js``, run in Node.js through
``tests/js/generator_harness.mjs`` (see ``tests/test_js_parity.py``).  The
page script in ``docs/generator.rst`` only assigns the values returned by
``readBundle`` to the inputs and renders them.
"""

import json

import matplotlib

matplotlib.use("Agg")  # non-interactive backend for CI

import matplotlib.pyplot as plt
import pytest

from pycohortflow import export, plot_cfd
from tests.cohorts import EXAMPLE
from tests.test_js_parity import (
    BOX_STYLES,
    STYLES,
    assert_points_close,
    js_scene,
    python_scene,
    render_js,
    run_generator,
)


def read_bundle(node, text):
    """Return what the generator's ``readBundle`` makes of *text*."""
    (result,) = run_generator(node, [{"op": "readBundle", "text": text, "styles": STYLES}])
    return result["value"]


def make_bundle(**changes):
    """Return a small valid bundle as a dict; a change to ``None`` removes the key."""
    bundle = json.loads(export([{"heading": "A", "N": 1}])["bundle_json"])
    bundle.update(changes)
    return {key: value for key, value in bundle.items() if value is not None}


# ---------------------------------------------------------------------------
# Writer
# ---------------------------------------------------------------------------


class TestWriter:
    """``export()`` puts the contents of the export pair into one document."""

    @pytest.mark.parametrize("style", STYLES)
    def test_bundle_holds_the_pair(self, style):
        """Verify the bundle is the cohort envelope plus marker, version and style."""
        result = export(EXAMPLE, style=style, figure_title="Study", transparent=True, dpi=72)
        bundle = json.loads(result["bundle_json"])
        assert bundle.pop("format") == "pycohortflow-bundle"
        assert bundle.pop("format_version") == 1
        assert bundle.pop("style") == {"base": style, "toml": result["style_toml"]}
        assert bundle == json.loads(result["cohort_json"])
        assert bundle["_meta"]["figure_title"] == "Study"
        assert bundle["_meta"]["transparent"] is True


# ---------------------------------------------------------------------------
# Reader
# ---------------------------------------------------------------------------


class TestReader:
    """``readBundle`` turns a bundle into input values or a clear error."""

    @pytest.mark.parametrize("style", STYLES)
    def test_inputs_equal_the_pasted_pair(self, node_executable, style):
        """Verify loading a bundle gives the same inputs as pasting the pair."""
        result = export(EXAMPLE, style=style, figure_title='Süd "A" → B', transparent=True)
        inputs = read_bundle(node_executable, result["bundle_json"])
        assert json.loads(inputs.pop("data")) == json.loads(result["cohort_json"])
        assert inputs == {
            "style": style,
            "title": 'Süd "A" → B',
            "transparent": True,
            "toml": result["style_toml"],
        }

    @pytest.mark.parametrize("meta", [None, {}, {"figure_title": None, "transparent": False}])
    def test_missing_metadata_clears_the_inputs(self, node_executable, meta):
        """Verify title and transparency are reset, not left as they were."""
        inputs = read_bundle(node_executable, json.dumps(make_bundle(_meta=meta)))
        assert (inputs["title"], inputs["transparent"]) == ("", False)

    @pytest.mark.parametrize("data", [[], {"arms": [{"id": "a", "nodes": [{"N": 1}]}]}, "text"])
    def test_data_is_passed_on_unread(self, node_executable, data):
        """Verify any ``data`` reaches the generator's own parser unchanged."""
        inputs = read_bundle(node_executable, json.dumps(make_bundle(data=data)))
        assert json.loads(inputs["data"])["data"] == data

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            ("not json", "not valid JSON"),
            ("", "not valid JSON"),
            ("null", "not a pycohortflow bundle"),
            ("[1, 2]", "not a pycohortflow bundle"),
            (export(EXAMPLE)["cohort_json"], "not a pycohortflow bundle"),
            (json.dumps(make_bundle(format_version=2)), "format version 2, but this page reads"),
            (json.dumps(make_bundle(format_version=None)), "format version undefined"),
            (json.dumps(make_bundle(data=None)), 'no "data"'),
            (json.dumps(make_bundle(style=None)), "no known built-in style"),
            (json.dumps(make_bundle(style={"base": "x", "toml": ""})), "colorful, minimal, white"),
            (json.dumps(make_bundle(style={"base": "white"})), "no TOML text"),
        ],
    )
    def test_unusable_file(self, node_executable, text, message):
        """Verify a file that is not a usable bundle gives a message saying why."""
        assert message in read_bundle(node_executable, text)["error"]


# ---------------------------------------------------------------------------
# Round trip: Python → bundle → generator
# ---------------------------------------------------------------------------


class TestRoundTrip:
    """A figure loaded from its bundle matches the figure ``plot_cfd`` draws."""

    @staticmethod
    def _round_trip(node, data, **kwargs):
        inputs = read_bundle(node, export(data, **kwargs)["bundle_json"])
        # The same call as generate() in docs/generator.rst.
        svg = render_js(
            node,
            json.loads(inputs["data"])["data"],
            style=inputs["style"],
            figureTitle=inputs["title"].strip() or None,
            transparent=inputs["transparent"],
            customToml=inputs["toml"].strip() or None,
        )
        fig, ax = plot_cfd(data, **kwargs)
        py = python_scene(fig, ax)
        plt.close(fig)
        return py, js_scene(svg, py.main()[0])

    @pytest.mark.parametrize("style", BOX_STYLES)
    def test_figure_matches(self, node_executable, style):
        """Verify boxes, texts, colours, title and background survive the bundle."""
        py, js = self._round_trip(
            node_executable,
            EXAMPLE,
            style=style,
            figure_title="Study",
            transparent=True,
            main_palette=["#112233", "tab:blue", "xkcd:sky blue", "0.5"],
        )
        assert [t.lines for t in js.texts] == [t.lines for t in py.texts]
        assert [b.fill for b in js.boxes] == [b.fill for b in py.boxes]
        assert js.title["text"] == py.title["text"] == "Study"
        assert js.background is py.background is False
        for j, p in zip(js.boxes, py.boxes):
            assert_points_close((j.x, j.y, j.w, j.h), (p.x, p.y, p.w, p.h), f"{p.kind} box")

    def test_custom_style_file(self, node_executable, tmp_path):
        """Verify the values of a custom TOML file reach the generator."""
        toml_file = tmp_path / "custom.toml"
        toml_file.write_text(
            '[colors]\nmain_start = "xkcd:sky blue"\n\n[box_geometry]\npad_factor = 0.1\n',
            encoding="utf-8",
        )
        py, js = self._round_trip(node_executable, EXAMPLE, style_config_path=toml_file)
        assert [b.fill for b in js.boxes] == [b.fill for b in py.boxes]
        assert js.main()[0].fill == "#75bbfd"
        for j, p in zip(js.boxes, py.boxes):
            assert_points_close((j.x, j.y, j.w, j.h), (p.x, p.y, p.w, p.h), f"{p.kind} box")
