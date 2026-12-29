"""Main plotting function for cohort flow diagrams.

This module contains the public :func:`plot_cfd` function
which renders a vertical flow chart from a simple Python list of cohort
steps.
"""

import numbers

import matplotlib.patches as patches
import matplotlib.pyplot as plt

from pycohortflow.cfd_util import (
    _exclusion_lines,
    apply_kwarg_overrides,
    gradient_palette,
    load_style_config,
    resolve_color,
    save_figure,
    wrap_lines,
)

__all__ = ["plot_cfd"]


def _plain_count(n):
    """Return *n* as a Python ``int`` when it is an integer of any type.

    Fixed-width NumPy integers overflow in sums and wrap around in
    differences (``np.uint16(50) - np.uint16(100)`` is 65486); Python
    integers do neither.  Other numbers are returned unchanged.
    """
    return int(n) if isinstance(n, numbers.Integral) else n


def _excluded(n_prev, n_curr):
    """Return ``n_prev - n_curr`` without binary floating-point noise.

    Rounding to nine decimals turns ``10.0 - 9.7`` into 0.3 instead of
    0.3000000000000007; integers are unaffected.  The Interactive Generator
    (``excluded`` in ``docs/_static/js/cohortflow.js``) does the same.
    """
    return round(n_prev - n_curr, 9)


def _check_exclusion_reasons(i, node, n_prev, n_curr):
    """Validate the optional ``exclusion_reasons`` of node *i*.

    The reason counts must add up to the computed exclusion
    (``n_prev - n_curr``); no unspecified remainder is allowed.  Decimal
    counts (e.g. weighted cohorts) may differ by floating-point noise.  The
    Interactive Generator (``docs/_static/js/cohortflow.js``) applies the
    same rules with the same messages.

    Args:
        i (int): Index of the node in the data list.
        node (dict): The cohort node.
        n_prev (int | float): ``N`` of the previous node (``n_curr`` for
            the first node).
        n_curr (int | float): ``N`` of this node.

    Returns:
        list[tuple[str, int | float]]: ``(label, n)`` pairs in input order,
        labels stripped; empty when the key is absent, ``None`` or ``[]``.

    Raises:
        TypeError: If the value is not a list, an entry is not a dict, a
            label is not a string or a count is not a number.
        ValueError: If the first node has reasons, a label is blank, a
            count is negative, or the counts do not add up to the
            exclusion.

    """
    reasons = node.get("exclusion_reasons")
    if reasons is None:
        return []
    if not isinstance(reasons, (list, tuple)):
        raise TypeError(
            f"Node {i}: 'exclusion_reasons' must be a list of entries with 'label' and 'n'."
        )
    if not reasons:
        return []
    if i == 0:
        raise ValueError(
            "Node 0 is the first step and has no exclusion, so it cannot have 'exclusion_reasons'."
        )

    pairs = []
    for j, reason in enumerate(reasons):
        where = f"Node {i}, exclusion reason {j}"
        if not isinstance(reason, dict):
            raise TypeError(f"{where}: expected an entry with 'label' and 'n'.")
        label = reason.get("label")
        if not isinstance(label, str):
            raise TypeError(f"{where}: 'label' must be a non-empty string.")
        if not label.strip():
            raise ValueError(f"{where}: 'label' must be a non-empty string.")
        n = reason.get("n")
        # numbers.Real also accepts NumPy integers, e.g. from value_counts().
        if not isinstance(n, numbers.Real) or isinstance(n, bool):
            raise TypeError(f"{where}: 'n' must be a non-negative number.")
        if not n >= 0:  # also rejects NaN, which would slip past the sum check
            raise ValueError(f"{where}: 'n' must be a non-negative number.")
        pairs.append((label.strip(), _plain_count(n)))

    total = round(sum(n for _, n in pairs), 9)
    n_excluded = _excluded(n_prev, n_curr)
    # Below 0.5, so that whole numbers which differ are never taken as equal.
    tolerance = min(1e-9 * max(1, n_prev), 0.5)
    if total < n_excluded - tolerance:
        missing = _excluded(n_excluded, total)
        raise ValueError(
            f"Node {i}: the exclusion reasons add up to {total}, but {n_excluded} "
            f"participants were excluded (N went from {n_prev} to {n_curr}). "
            f"Every excluded participant needs a reason: for the {missing} without one, "
            f'add a reason such as {{"label": "Reason not recorded", "n": {missing}}}.'
        )
    if total > n_excluded + tolerance:
        raise ValueError(
            f"Node {i}: the exclusion reasons add up to {total}, but only {n_excluded} "
            f"participants were excluded (N went from {n_prev} to {n_curr}). "
            "Count each excluded participant under exactly one reason."
        )
    return pairs


def _node_labels(i, node):
    """Return the heading, description and exclusion label of node *i*.

    ``None`` counts as missing.  A missing or blank heading becomes
    ``"Step <i + 1>"`` and a missing exclusion label ``"Excluded"``; a given
    exclusion label is used as is, so ``""`` shows only the count.  The
    Interactive Generator (``nodeLabels`` in
    ``docs/_static/js/cohortflow.js``) applies the same rules.

    Args:
        i (int): Index of the node in the data list.
        node (dict): The cohort node.

    Returns:
        tuple[str, str, str]: Heading, description (``""`` when absent) and
        exclusion label, each stripped of surrounding whitespace.

    """
    heading = (node.get("heading") or "").strip() or f"Step {i + 1}"
    desc = (node.get("description") or "").strip()
    excl_desc = node.get("exclusion_description")
    excl_desc = "Excluded" if excl_desc is None else excl_desc.strip()
    return heading, desc, excl_desc


def plot_cfd(
    data,
    ax=None,
    save_dir=None,
    img_name=None,
    save_format="png",
    figure_title=None,
    style="white",
    style_config_path=None,
    transparent=False,
    verbose=False,
    **kwargs,
):
    """Draw a vertical cohort flow diagram.

    Each element of *data* represents one step (node) in the cohort
    pipeline.  The function automatically calculates exclusion counts,
    lays out boxes and arrows, and applies a colour gradient.

    Args:
        data (list[dict]): Ordered list of cohort nodes.  Every dictionary
            **must** contain an ``"N"`` key (a number; NumPy integers
            and floats are accepted) with the remaining participant
            count.  Optional keys:

            * ``"heading"`` (``str``) – Title shown inside the box
              (defaults to ``"Step <i>"``).
            * ``"description"`` (``str``) – Body text below the title.
            * ``"exclusion_description"`` (``str``) – Label for the
              side-exclusion box (defaults to ``"Excluded"`` when missing
              or ``None``; ``""`` shows only the count).
            * ``"exclusion_reasons"`` (``list[dict]``) – Structured
              reasons for the exclusion, e.g.
              ``[{"label": "Declined", "n": 12}, ...]``.  Each reason is
              drawn as a bullet with its count below the exclusion label,
              which then carries the total.  The counts must add up to the
              computed exclusion (previous ``N`` minus ``N``); list
              exclusions without a known reason explicitly, e.g. as
              ``{"label": "Reason not recorded", "n": 3}``.  Not allowed
              on the first node.
            * ``"color"`` (``str``) – Override colour for this node's
              main box (hex string or Matplotlib colour name).
            * ``"exclusion_color"`` (``str``) – Override colour for the
              exclusion box.
            * ``"heading_fontweight"`` (``str``) – Per-node override for
              the box heading weight, e.g. ``"bold"`` or ``"normal"``.
              Defaults to the style's ``[text] heading_fontweight``.

        ax (matplotlib.axes.Axes | None): An existing Matplotlib axes
            object to draw on.  When provided the function does **not**
            create a new figure; instead it renders the diagram into the
            given axes and returns ``(ax.figure, ax)``.  This is useful
            for embedding the flow chart in a subplot layout.  When
            ``None`` (default) a new figure and axes are created
            automatically.
        save_dir (str | os.PathLike | None): Directory for saved images.
            Only used when *img_name* is also provided.
        img_name (str | None): Base file name (no extension) to save the
            figure.  When ``None`` the figure is **not** written to disk.
        save_format (str | list[str]): Image format(s).  Defaults to
            ``"png"``.  Pass a list for multiple formats, e.g.
            ``["png", "svg"]``.
        figure_title (str | None): Optional title rendered above the
            diagram.  Applied as the axes title via
            :meth:`~matplotlib.axes.Axes.set_title`.
        style (str): Name of the built-in style to use.  ``"white"``
            (default) produces boxes with no background colour;
            ``"colorful"`` applies pastel gradients; ``"minimal"``
            renders white boxes with normal-weight headings and italic
            side text instead of exclusion boxes.  See :doc:`customise`
            for details.
        style_config_path (str | os.PathLike | None): Path to a custom
            TOML file that selectively overrides the chosen built-in
            style.  See :doc:`customise` for details.
        transparent (bool): If ``True``, the figure and axes backgrounds
            are set to transparent.  Useful for embedding the diagram in
            slides or posters.  Defaults to ``False``.
        verbose (bool): If ``True``, print a ``Saved: <path>`` line to
            stdout for every file written when *img_name* is provided.
            Defaults to ``False`` (silent).
        **kwargs: Ad-hoc overrides.  Currently recognised keys:

            * ``dpi`` (``int``) – Figure resolution (ignored when *ax*
              is provided).
            * ``figsize`` (``tuple[float, float]``) – ``(width, height)``
              in inches (ignored when *ax* is provided).
            * ``main_palette`` (``list[str]``) – Explicit list of hex
              colours for main boxes.
            * ``exclusion_palette`` (``list[str]``) – Explicit list of hex
              colours for exclusion boxes.

    Returns:
        tuple[matplotlib.figure.Figure, matplotlib.axes.Axes]: The
        Matplotlib figure and axes objects so that callers can further
        customise the plot.  When *ax* is provided the returned figure
        is ``ax.figure``.

    Raises:
        TypeError: If an ``N`` is not a number, or ``exclusion_reasons``
            is malformed (not a list of dicts with a string ``"label"``
            and a numeric ``"n"``).
        ValueError: If *data* is empty, a node has a higher ``N`` than
            the preceding node, the ``exclusion_reasons`` counts do not
            add up to the computed exclusion, or *style* is not
            recognised.

    Example:
        >>> from pycohortflow import plot_cfd
        >>> data = [
        ...     {"heading": "Registered", "N": 350},
        ...     {"heading": "Screened", "N": 150,
        ...      "exclusion_description": "Not eligible"},
        ...     {"heading": "Analysed", "N": 120,
        ...      "exclusion_description": "Lost to follow-up"},
        ... ]
        >>> fig, ax = plot_cfd(data, figure_title="Study")

        Drawing into an existing axes (e.g. a subplot):

        >>> import matplotlib.pyplot as plt
        >>> fig, axes = plt.subplots(1, 2, figsize=(20, 8))
        >>> plot_cfd(data, ax=axes[0], figure_title="Left")
        >>> plot_cfd(data, ax=axes[1], style="colorful")

    """
    if not data:
        raise ValueError("data must contain at least one cohort node.")

    for i, node in enumerate(data):
        if "N" not in node:
            raise ValueError(
                f"Node {i} is missing the required 'N' key. "
                "Every cohort step must include an 'N' field with the participant count."
            )
        # numbers.Real also covers NumPy integers and floats (np.bool_ is not Real).
        if not isinstance(node["N"], numbers.Real) or isinstance(node["N"], bool):
            raise TypeError(
                f"Node {i} has N={node['N']!r} (type {type(node['N']).__name__}). "
                "'N' must be a non-negative number."
            )
        if node["N"] < 0:
            raise ValueError(
                f"Node {i} has a negative N value ({node['N']}). 'N' must be a non-negative number."
            )

    # ── 1. Load Configuration ──────────────────────────────────────────
    cfg = load_style_config(style=style, custom_config_path=style_config_path)
    # ``figsize``/``dpi`` from kwargs flow into cfg here so that export.py
    # can serialise the resolved config back to TOML.  plot_cfd itself
    # also re-reads ``figsize`` from kwargs directly below — keep both
    # paths in sync; do not "simplify" this call away.
    apply_kwarg_overrides(cfg, kwargs)

    layout = cfg["layout"]
    geom = cfg["box_geometry"]
    txt = cfg["text"]
    lines = cfg["lines"]
    colors = cfg["colors"]
    exclusion_mode = cfg.get("exclusion", {}).get("mode", "box")

    # Colour palettes
    main_palette = kwargs.get("main_palette") or gradient_palette(
        colors["main_start"], colors["main_end"], len(data)
    )
    excl_palette = kwargs.get("exclusion_palette") or gradient_palette(
        colors["exclusion_start"], colors["exclusion_end"], len(data)
    )

    # ── 2. Data Processing & Sizing ────────────────────────────────────
    processed_nodes = []
    counts = [_plain_count(node["N"]) for node in data]

    for i, node in enumerate(data):
        n_curr = counts[i]
        n_prev = counts[i - 1] if i > 0 else n_curr
        n_excluded = _excluded(n_prev, n_curr)

        if n_curr > n_prev:
            raise ValueError(f"Node {i} has more patients ({n_curr}) than previous step.")

        reasons = _check_exclusion_reasons(i, node, n_prev, n_curr)

        heading, desc, excl_desc = _node_labels(i, node)

        # Wrap text
        title_lines = wrap_lines(heading, width=layout["main_title_width"])
        body_lines = [f"(n = {n_curr})"]
        if desc:
            body_lines.append("")
            body_lines.extend(wrap_lines(desc, width=layout["main_text_width"]))

        # Height calculation
        main_h_calc = (
            geom["padding"]
            + geom["title_line_height"] * max(1, len(title_lines))
            + geom["title_body_gap"]
            + geom["body_line_height"] * max(1, len(body_lines))
        )
        main_h = max(geom["min_main_height"], main_h_calc)

        excl_lines = _exclusion_lines(
            excl_desc, n_excluded, reasons, layout["exclusion_text_width"]
        )

        excl_h_calc = geom["padding"] + geom["body_line_height"] * max(1, len(excl_lines))
        excl_h = max(geom["min_exclusion_height"], excl_h_calc)

        # Colour resolution
        main_color_raw = node.get("color", main_palette[i])
        excl_color_raw = node.get("exclusion_color", excl_palette[i])

        # Per-node heading weight override; falls back to the style default.
        heading_weight = node.get("heading_fontweight", txt["heading_fontweight"])

        processed_nodes.append(
            {
                "n": n_curr,
                "excl_n": n_excluded,
                "title_lines": title_lines,
                "body_lines": body_lines,
                "excl_lines": excl_lines,
                "has_reasons": bool(reasons),
                "color": resolve_color(
                    main_color_raw, main_palette[i], colors["allow_named_colors"]
                ),
                "excl_color": resolve_color(
                    excl_color_raw, excl_palette[i], colors["allow_named_colors"]
                ),
                "main_h": main_h,
                "excl_h": excl_h,
                "heading_fontweight": heading_weight,
            }
        )

    # ── 3. Geometry Calculation ────────────────────────────────────────
    transition_gaps = []
    for i in range(1, len(processed_nodes)):
        node = processed_nodes[i]
        req_gap = node["excl_h"] + 2 * geom["clearance"] if node["excl_n"] > 0 else 0
        transition_gaps.append(max(layout["base_gap"], req_gap))

    centers_y = [layout["top_margin"] + processed_nodes[0]["main_h"] / 2]
    for i in range(1, len(processed_nodes)):
        prev = centers_y[-1]
        gap = transition_gaps[i - 1]
        curr_h = processed_nodes[i]["main_h"]
        prev_h = processed_nodes[i - 1]["main_h"]
        centers_y.append(prev + (prev_h / 2) + gap + (curr_h / 2))

    total_height = centers_y[-1] + processed_nodes[-1]["main_h"] / 2 + layout["bottom_margin"]

    # Horizontal centres
    center_x = 0.0
    excl_x = center_x + (
        layout["main_box_width"] / 2 + layout["side_gap"] + layout["exclusion_box_width"] / 2
    )

    # ── 4. Plotting ────────────────────────────────────────────────────
    if ax is None:
        # Create a new figure and axes
        figsize = kwargs.get("figsize")
        if figsize is None:
            if exclusion_mode == "text":
                # No exclusion box on the right — budget only for the
                # main column plus the italic side text region.
                width = (
                    layout["main_box_width"]
                    + 2 * layout["x_padding"]
                    + geom["clearance"]
                    + layout["exclusion_box_width"]
                ) * 1.5
            else:
                width = (excl_x + layout["exclusion_box_width"]) * 1.5
            figsize = (
                max(cfg["figure"]["figsize_width"], width),
                max(cfg["figure"]["figsize_height"], total_height),
            )

        fig, ax = plt.subplots(figsize=figsize, dpi=cfg["figure"]["dpi"])
    else:
        # Use the provided axes; derive the figure from it
        fig = ax.figure

    # Transparent background
    if transparent:
        fig.patch.set_alpha(0.0)
        ax.patch.set_alpha(0.0)

    ax.invert_yaxis()
    ax.axis("off")

    if figure_title:
        ax.set_title(
            figure_title,
            fontsize=cfg["figure"]["title_fontsize"],
            fontweight=cfg["figure"]["title_fontweight"],
            pad=cfg["figure"]["title_pad"],
        )

    for i, node in enumerate(processed_nodes):
        y_pos = centers_y[i]

        # ── Main box ──
        box = patches.FancyBboxPatch(
            (center_x - layout["main_box_width"] / 2, y_pos - node["main_h"] / 2),
            layout["main_box_width"],
            node["main_h"],
            boxstyle=(f"round,pad={geom['pad_factor']},rounding_size={geom['corner_radius']}"),
            edgecolor="black",
            facecolor=node["color"],
            linewidth=lines["box_linewidth"],
            zorder=2,
        )
        ax.add_patch(box)

        # ── Text ──
        text_y = y_pos - node["main_h"] / 2 + geom["text_top_padding"]
        ax.text(
            center_x,
            text_y,
            "\n".join(node["title_lines"]),
            ha="center",
            va="top",
            fontsize=txt["fontsize_title"],
            fontweight=node["heading_fontweight"],
            zorder=3,
        )

        body_y = (
            text_y
            + geom["title_line_height"] * max(1, len(node["title_lines"]))
            + geom["title_body_gap"]
        )
        ax.text(
            center_x,
            body_y,
            "\n".join(node["body_lines"]),
            ha="center",
            va="top",
            fontsize=txt["fontsize_main"],
            zorder=3,
        )

        # ── Arrow from previous box ──
        if i > 0:
            prev_btm = centers_y[i - 1] + processed_nodes[i - 1]["main_h"] / 2
            curr_top = y_pos - node["main_h"] / 2
            ax.annotate(
                "",
                xy=(center_x, curr_top),
                xytext=(center_x, prev_btm),
                arrowprops=dict(
                    arrowstyle="->",
                    lw=lines["connector_linewidth"],
                    color="black",
                ),
                zorder=1,
            )

            # ── Exclusion: box vs. text ──
            if node["excl_n"] > 0:
                mid_y = (prev_btm + curr_top) / 2

                if exclusion_mode == "text":
                    # Plain italic side text, no box / no horizontal
                    # arrow. Anchored just to the right of the vertical
                    # arrow (which runs along center_x).
                    text_x = center_x + geom["clearance"]
                    ax.text(
                        text_x,
                        mid_y,
                        "\n".join(node["excl_lines"]),
                        ha="left",
                        va="center",
                        fontsize=txt["fontsize_exclusion"],
                        fontstyle="italic",
                        zorder=3,
                    )
                else:
                    excl_left = excl_x - layout["exclusion_box_width"] / 2

                    ebox = patches.FancyBboxPatch(
                        (excl_left, mid_y - node["excl_h"] / 2),
                        layout["exclusion_box_width"],
                        node["excl_h"],
                        boxstyle=(
                            f"round,pad={geom['pad_factor']},rounding_size={geom['corner_radius']}"
                        ),
                        edgecolor="black",
                        facecolor=node["excl_color"],
                        linewidth=lines["box_linewidth"],
                        zorder=2,
                    )
                    ax.add_patch(ebox)

                    # Horizontal arrow
                    ax.annotate(
                        "",
                        xy=(excl_x, mid_y),
                        xytext=(center_x, mid_y),
                        arrowprops=dict(
                            arrowstyle="-|>",
                            lw=lines["connector_linewidth"],
                            color="black",
                            mutation_scale=lines["arrow_mutation_scale"],
                            patchB=ebox,
                            shrinkA=0,
                            shrinkB=0,
                        ),
                        zorder=1,
                    )

                    # A reason list reads as a list only when its lines
                    # share a left edge: centre the block in the box but
                    # left-align its lines.
                    ax.text(
                        excl_x,
                        mid_y,
                        "\n".join(node["excl_lines"]),
                        ha="center",
                        va="center",
                        multialignment="left" if node["has_reasons"] else None,
                        fontsize=txt["fontsize_exclusion"],
                        fontstyle="italic",
                        zorder=3,
                    )

    # ── Set axis limits ──
    left_lim = center_x - layout["main_box_width"] / 2 - layout["x_padding"]
    if exclusion_mode == "text":
        # No exclusion box on the right — only the italic side text
        # needs horizontal space (clearance to the right of the
        # centerline, plus roughly one exclusion_box_width of room
        # for wrapped text, plus padding).
        right_lim = (
            center_x + geom["clearance"] + layout["exclusion_box_width"] + layout["x_padding"]
        )
    else:
        right_lim = excl_x + layout["exclusion_box_width"] / 2 + layout["x_padding"]
    ax.set_xlim(left_lim, right_lim)
    ax.set_ylim(total_height, 0)

    # In text mode, re-anchor the figure title above the main column so
    # it aligns with the boxes. Matplotlib's default centers the title
    # on the axes midpoint, which still sits to the right of center_x
    # because of the room reserved for the italic side text.
    if figure_title and exclusion_mode == "text":
        ax.title.set_x((center_x - left_lim) / (right_lim - left_lim))

    if img_name:
        save_figure(fig, save_dir, img_name, save_format, verbose=verbose)

    return fig, ax
