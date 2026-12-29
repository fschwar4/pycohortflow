"""Tests for structured exclusion reasons (the ``exclusion_reasons`` node key)."""

import json
import math

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.patches import FancyBboxPatch

matplotlib.use("Agg")  # non-interactive backend for CI

from pycohortflow import export, plot_and_export, plot_cfd
from pycohortflow.cfd_util import load_style_config

# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------


@pytest.fixture
def reasons_data():
    """Provide a two-step cohort whose exclusion of 30 has two reasons.

    Returns:
        list[dict]: Cohort data with ``exclusion_reasons`` on the second node.

    """
    return [
        {"heading": "Assessed", "N": 100},
        {
            "heading": "Randomised",
            "N": 70,
            "exclusion_reasons": [
                {"label": "Declined", "n": 20},
                {"label": "Moved away", "n": 10},
            ],
        },
    ]


def _with_reasons(reasons, n_prev=100, n_curr=70, **extra):
    """Build a two-step cohort with *reasons* on the second node."""
    return [
        {"heading": "A", "N": n_prev},
        {"heading": "B", "N": n_curr, "exclusion_reasons": reasons, **extra},
    ]


def _exclusion_texts(ax):
    """Return the exclusion texts (the only italic texts in a diagram)."""
    return [t for t in ax.texts if t.get_fontstyle() == "italic"]


def _exclusion_box_heights(ax, style="white"):
    """Return the heights of the exclusion boxes drawn on *ax*."""
    width = load_style_config(style)["layout"]["exclusion_box_width"]
    return [
        p.get_height()
        for p in ax.patches
        if isinstance(p, FancyBboxPatch) and p.get_width() == pytest.approx(width)
    ]


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


class TestRendering:
    """The reasons appear with their counts in every built-in style."""

    @pytest.mark.parametrize("style", ["white", "colorful"])
    def test_box_lists_reasons_below_total(self, reasons_data, style):
        """Verify the exclusion box shows the total as heading and one bullet per reason."""
        fig, ax = plot_cfd(reasons_data, style=style)
        (text,) = _exclusion_texts(ax)
        assert text.get_text() == "Excluded (n = 30)\n• Declined (n = 20)\n• Moved away (n = 10)"
        plt.close(fig)

    def test_box_left_aligns_reason_lines(self, reasons_data):
        """Verify the block is centred in the box but its lines share a left edge."""
        fig, ax = plot_cfd(reasons_data, style="white")
        (text,) = _exclusion_texts(ax)
        assert text.get_horizontalalignment() == "center"
        # No public getter exists; Text stores the value set by multialignment=.
        assert text._multialignment == "left"
        plt.close(fig)

    def test_minimal_style_lists_reasons_as_side_text(self, reasons_data):
        """Verify the minimal style lists the reasons in its side text, without a box."""
        fig, ax = plot_cfd(reasons_data, style="minimal")
        (text,) = _exclusion_texts(ax)
        assert text.get_text() == "Excluded (n = 30)\n• Declined (n = 20)\n• Moved away (n = 10)"
        assert text.get_horizontalalignment() == "left"
        n_boxes = sum(isinstance(p, FancyBboxPatch) for p in ax.patches)
        assert n_boxes == len(reasons_data)
        plt.close(fig)

    def test_description_is_heading(self, reasons_data):
        """Verify exclusion_description replaces "Excluded" as the heading of the list."""
        reasons_data[1]["exclusion_description"] = "Not randomised"
        fig, ax = plot_cfd(reasons_data)
        (text,) = _exclusion_texts(ax)
        assert text.get_text().splitlines()[0] == "Not randomised (n = 30)"
        plt.close(fig)

    def test_long_label_wraps_with_hanging_indent(self):
        """Verify a long label wraps under its bullet and keeps its count on one line."""
        label = "Withdrew consent after the baseline visit had been completed"
        data = _with_reasons([{"label": label, "n": 30}])
        fig, ax = plot_cfd(data)
        (text,) = _exclusion_texts(ax)
        lines = text.get_text().splitlines()
        assert lines[1].startswith("• ")
        assert all(line.startswith("   ") for line in lines[2:])
        assert lines[-1].endswith("(n = 30)")
        assert sum("(n = 30)" in line for line in lines) == 2  # heading and reason
        plt.close(fig)

    def test_reasons_make_the_box_taller(self, reasons_data):
        """Verify the exclusion box grows with the number of reason lines."""
        plain = [dict(d) for d in reasons_data]
        del plain[1]["exclusion_reasons"]
        fig_r, ax_r = plot_cfd(reasons_data)
        fig_p, ax_p = plot_cfd(plain)
        (h_reasons,) = _exclusion_box_heights(ax_r)
        (h_plain,) = _exclusion_box_heights(ax_p)
        assert h_reasons > h_plain
        plt.close(fig_r)
        plt.close(fig_p)

    def test_numpy_counts_accepted(self):
        """Verify NumPy integer counts (e.g. from value_counts()) are accepted."""
        data = _with_reasons(
            [{"label": "Declined", "n": np.int64(20)}, {"label": "Moved", "n": np.int64(10)}]
        )
        fig, ax = plot_cfd(data)
        (text,) = _exclusion_texts(ax)
        assert "• Declined (n = 20)" in text.get_text()
        plt.close(fig)

    def test_labels_are_stripped(self):
        """Verify surrounding whitespace in a label is removed."""
        fig, ax = plot_cfd(_with_reasons([{"label": "  Declined  ", "n": 30}]))
        (text,) = _exclusion_texts(ax)
        assert "• Declined (n = 30)" in text.get_text().splitlines()
        plt.close(fig)


class TestBackwardCompatibility:
    """Nodes without structured reasons render exactly as before."""

    def test_description_only_unchanged(self):
        """Verify a free-text exclusion keeps the label and the total on separate lines."""
        data = [{"N": 100}, {"N": 80, "exclusion_description": "Not eligible"}]
        fig, ax = plot_cfd(data)
        (text,) = _exclusion_texts(ax)
        assert text.get_text() == "Not eligible\n(n = 20)"
        assert text._multialignment is None  # centred lines, as before
        plt.close(fig)

    @pytest.mark.parametrize("empty", [None, [], ()])
    def test_empty_reasons_same_as_absent(self, empty):
        """Verify None or an empty list renders like a node without the key."""
        data = [{"N": 100}, {"N": 80, "exclusion_reasons": empty}]
        fig, ax = plot_cfd(data)
        (text,) = _exclusion_texts(ax)
        assert text.get_text() == "Excluded\n(n = 20)"
        plt.close(fig)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


class TestSumCheck:
    """The reason counts must add up to the computed exclusion."""

    def test_missing_reasons_raise(self):
        """Verify counts below the exclusion raise and suggest an explicit remainder."""
        data = _with_reasons([{"label": "Declined", "n": 20}])
        with pytest.raises(ValueError, match="add up to 20, but 30") as exc:
            plot_cfd(data)
        assert "N went from 100 to 70" in str(exc.value)
        assert '{"label": "Reason not recorded", "n": 10}' in str(exc.value)

    def test_explicit_remainder_passes(self):
        """Verify the suggested remainder entry makes the counts add up."""
        data = _with_reasons(
            [{"label": "Declined", "n": 20}, {"label": "Reason not recorded", "n": 10}]
        )
        fig, ax = plot_cfd(data)
        plt.close(fig)

    def test_decimal_counts_ignore_floating_point_noise(self):
        """Verify decimal counts that add up pass and are shown without noise."""
        data = _with_reasons(
            [{"label": "Declined", "n": 0.1}, {"label": "Moved", "n": 0.2}], n_prev=10.0, n_curr=9.7
        )
        fig, ax = plot_cfd(data)
        (text,) = _exclusion_texts(ax)
        assert text.get_text() == "Excluded (n = 0.3)\n• Declined (n = 0.1)\n• Moved (n = 0.2)"
        plt.close(fig)

    def test_missing_decimal_count_raises(self):
        """Verify a real decimal gap still raises and names the missing count."""
        data = _with_reasons([{"label": "Declined", "n": 0.2}], n_prev=10.0, n_curr=9.7)
        with pytest.raises(ValueError, match=r"add up to 0\.2, but 0\.3 .*\"n\": 0\.1}"):
            plot_cfd(data)

    def test_large_whole_counts_are_compared_exactly(self):
        """Verify the tolerance never hides a missing participant."""
        reasons = [{"label": "Declined", "n": 2_999_999_998}]
        data = _with_reasons(reasons, n_prev=3_000_000_000, n_curr=1)
        with pytest.raises(ValueError, match="for the 1 without one"):
            plot_cfd(data)

    def test_excess_reasons_raise(self):
        """Verify counts above the exclusion raise (overlapping reasons)."""
        data = _with_reasons([{"label": "Declined", "n": 20}, {"label": "Moved", "n": 20}])
        with pytest.raises(ValueError, match="add up to 40, but only 30"):
            plot_cfd(data)

    def test_reasons_without_exclusion_raise(self):
        """Verify positive counts on a step whose N did not change raise."""
        data = _with_reasons([{"label": "Declined", "n": 5}], n_prev=70, n_curr=70)
        with pytest.raises(ValueError, match="add up to 5, but only 0"):
            plot_cfd(data)

    def test_zero_counts_without_exclusion_pass(self):
        """Verify zero counts on a step without exclusion pass (nothing is drawn)."""
        data = _with_reasons([{"label": "Declined", "n": 0}], n_prev=70, n_curr=70)
        fig, ax = plot_cfd(data)
        assert _exclusion_texts(ax) == []
        plt.close(fig)

    def test_first_node_rejects_reasons(self):
        """Verify the first node, which has no exclusion, rejects reasons."""
        data = [{"N": 100, "exclusion_reasons": [{"label": "Declined", "n": 0}]}]
        with pytest.raises(ValueError, match="first step"):
            plot_cfd(data)


class TestMalformedReasons:
    """Malformed reason lists raise TypeError or ValueError with the node and entry."""

    @pytest.mark.parametrize(
        "reasons, error, match",
        [
            ({"label": "Declined", "n": 30}, TypeError, "must be a list"),
            ("Declined", TypeError, "must be a list"),
            (["Declined"], TypeError, "reason 0: expected an entry"),
            ([("Declined", 30)], TypeError, "reason 0: expected an entry"),
            ([{"n": 30}], TypeError, "reason 0: 'label' must be a non-empty string"),
            ([{"label": 5, "n": 30}], TypeError, "'label' must be a non-empty string"),
            ([{"label": "  ", "n": 30}], ValueError, "'label' must be a non-empty string"),
            ([{"label": "Declined"}], TypeError, "'n' must be a non-negative number"),
            ([{"label": "Declined", "n": "30"}], TypeError, "'n' must be a non-negative"),
            ([{"label": "Declined", "n": True}], TypeError, "'n' must be a non-negative"),
            ([{"label": "Declined", "n": -1}], ValueError, "'n' must be a non-negative"),
            ([{"label": "Declined", "n": math.nan}], ValueError, "'n' must be a non-negative"),
        ],
    )
    def test_malformed(self, reasons, error, match):
        """Verify each malformed shape raises the documented error."""
        with pytest.raises(error, match=match):
            plot_cfd(_with_reasons(reasons))

    def test_message_names_node_and_entry(self):
        """Verify the message points at the offending node and entry."""
        reasons = [{"label": "Declined", "n": 20}, {"label": "", "n": 10}]
        with pytest.raises(ValueError, match="Node 1, exclusion reason 1:"):
            plot_cfd(_with_reasons(reasons))


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


class TestExport:
    """export() and plot_and_export() carry the reasons to the Interactive Generator."""

    def test_reasons_roundtrip(self, reasons_data):
        """Verify exclusion_reasons reaches the cohort JSON unchanged."""
        result = export(reasons_data)
        parsed = json.loads(result["cohort_json"])
        assert parsed["data"][1]["exclusion_reasons"] == reasons_data[1]["exclusion_reasons"]

    def test_numpy_counts_serialise_as_ints(self):
        """Verify NumPy counts become plain JSON integers."""
        data = _with_reasons([{"label": "Declined", "n": np.int64(30)}])
        parsed = json.loads(export(data)["cohort_json"])
        assert parsed["data"][1]["exclusion_reasons"] == [{"label": "Declined", "n": 30}]

    def test_plot_and_export_rejects_bad_sum_before_writing(self, tmp_path):
        """Verify a failed sum check leaves no figure or export files behind."""
        data = _with_reasons([{"label": "Declined", "n": 20}])
        with pytest.raises(ValueError, match="add up to"):
            plot_and_export(data, out_dir=tmp_path, name="study")
        assert list(tmp_path.iterdir()) == []

    def test_plot_and_export_writes_reasons(self, reasons_data, tmp_path):
        """Verify the written .cohort.json carries the reasons."""
        fig, ax, result = plot_and_export(reasons_data, out_dir=tmp_path, name="study")
        parsed = json.loads(result["json_path"].read_text(encoding="utf-8"))
        assert parsed["data"][1]["exclusion_reasons"] == reasons_data[1]["exclusion_reasons"]
        plt.close(fig)
