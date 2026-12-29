"""Export cohort data and resolved style for the Interactive Generator.

This module serialises a :func:`pycohortflow.plot_cfd` invocation into
the inputs of the generator (``docs/generator.rst``), so a
Python-rendered figure can be reproduced in the browser without
re-running Python.

Three files are produced:

* ``<basename>.bundle.json`` — everything in one file; open it with the
  generator's *Load Bundle* button.
* ``<basename>.cohort.json`` — the data alone; paste into the *Cohort
  data (JSON)* textarea.
* ``<basename>.style.toml`` — the style alone; paste into the *TOML
  overrides* textarea.

The cohort JSON wraps the data list in an envelope with a ``_meta`` block so
``figure_title`` and ``transparent`` round-trip too::

    {
      "_meta": {
        "pycohortflow_version": "0.1.4",
        "exported_at": "2026-05-04T...",
        "figure_title": "My Study",
        "transparent": false
      },
      "data": [ {"heading": "...", "N": 350}, ... ]
    }

The Interactive Generator's JS reads ``_meta.figure_title`` and
``_meta.transparent`` on paste and auto-populates the matching inputs.
For backwards compatibility the JS also accepts a bare list (legacy
form) without an envelope.

The bundle is that envelope plus a format marker and the style::

    {
      "format": "pycohortflow-bundle",
      "format_version": 1,
      "_meta": { ... },
      "data": [ ... ],
      "style": {"base": "white", "toml": "<contents of the .style.toml file>"}
    }

``format_version`` describes this container only, not the schema of
``data``: the generator hands ``data`` on unread, so a new node key needs
no new version.  The reader is ``docs/_static/js/bundle.js``.
"""

from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import tomli_w

from pycohortflow.cfd_util import (
    _package_version,
    apply_kwarg_overrides,
    load_style_config,
    resolve_color,
)

__all__ = ["export"]

#: Marker and version of the bundle container.  ``docs/_static/js/bundle.js``
#: checks both; increase the version when an older reader would misread the file.
BUNDLE_FORMAT = "pycohortflow-bundle"
BUNDLE_FORMAT_VERSION = 1


def _resolve_full_config(
    style: str,
    style_config_path: str | Path | None,
    kwargs: dict[str, Any],
) -> dict[str, Any]:
    """Build the resolved config that ``plot_cfd`` would render with.

    Delegates to :func:`pycohortflow.cfd_util.apply_kwarg_overrides`,
    which is the single source of truth for kwargs that map onto TOML
    config keys.  Kwargs without a TOML equivalent (``main_palette``,
    ``exclusion_palette``, ``transparent``, ``figure_title``) are
    handled elsewhere — they are NOT written into the TOML.
    """
    cfg = load_style_config(style=style, custom_config_path=style_config_path)
    apply_kwarg_overrides(cfg, kwargs)
    return cfg


def _bake_colours_into_data(
    data: list[dict[str, Any]],
    kwargs: dict[str, Any],
    allow_named_colors: bool = True,
) -> list[dict[str, Any]]:
    """Return a deep copy of *data* with its colours baked in as hex.

    ``main_palette``/``exclusion_palette`` kwargs to ``plot_cfd`` have
    no TOML equivalent (the TOML schema only carries gradient
    start/end colours).  To keep the JS-side rendering identical, we
    inject the matplotlib-resolved colour as a per-node ``"color"`` /
    ``"exclusion_color"`` entry in the exported JSON.

    Existing per-node overrides take precedence over the palette,
    matching :func:`plot_cfd`'s own colour-resolution semantics (``None``
    counts as missing).  Every colour is written as ``#rrggbb``: a browser
    does not know all Matplotlib colour specifications (``"xkcd:sky blue"``,
    ``"0.5"``, RGB tuples), and ``"C0"`` depends on the rcParams of the
    session that drew the figure.  The original input list is never
    mutated; nested mutable values inside each node are deep-copied so
    callers can mutate the result without affecting their input.
    """
    palettes = {
        "color": kwargs.get("main_palette") or [],
        "exclusion_color": kwargs.get("exclusion_palette") or [],
    }

    baked: list[dict[str, Any]] = []
    for i, node in enumerate(data):
        new_node = copy.deepcopy(node)
        for key, palette in palettes.items():
            colour = new_node.get(key)
            if colour is None and i < len(palette):
                colour = palette[i]
            if colour is not None:
                new_node[key] = resolve_color(colour, colour, allow_named_colors)
        baked.append(new_node)
    return baked


class _DataJSONEncoder(json.JSONEncoder):
    """Tolerant JSON encoder for cohort data.

    Falls back to ``.item()`` for numpy/pandas scalars and ``str()``
    for :class:`pathlib.Path` (since users sometimes pass paths in
    description fields).
    """

    def default(self, obj: Any) -> Any:
        if isinstance(obj, Path):
            return str(obj)
        # numpy / pandas scalars: int64, float64, bool_, etc. all expose .item()
        item = getattr(obj, "item", None)
        if callable(item):
            try:
                return item()
            except (TypeError, ValueError):
                pass
        return super().default(obj)


def export(
    data: list[dict[str, Any]],
    *,
    style: str = "white",
    style_config_path: str | Path | None = None,
    figure_title: str | None = None,
    transparent: bool = False,
    out_dir: str | Path | None = None,
    basename: str | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Export cohort *data* and the resolved style for the Interactive Generator.

    The arguments mirror :func:`plot_cfd`: pass the same combination
    you used when plotting and the export captures exactly that
    rendering.

    Args:
        data: Ordered list of cohort node dicts (same shape as
            :func:`plot_cfd` accepts).  The list is not mutated.  Every
            node key, ``exclusion_reasons`` included, is copied to the
            JSON unchanged, except that colours become ``#rrggbb``; the
            generator applies the same checks as :func:`plot_cfd`.
        style: Name of the built-in style used as the base.  One of
            ``"white"``, ``"colorful"``, ``"minimal"``.
        style_config_path: Optional path to a custom TOML style file
            that overrides the built-in style.
        figure_title: Optional figure title.  When non-``None`` it is
            written to the JSON ``_meta.figure_title`` field; the JS
            generator auto-populates the title input on paste.
        transparent: Background-transparency flag.  Always written to
            ``_meta.transparent``; the JS generator auto-populates the
            transparent checkbox on paste.
        out_dir: Directory to write the three files into.  Created if
            missing.  When ``None``, no files are written and only the
            in-memory strings are returned.
        basename: File-name stem for the exported files.  Paired with
            *out_dir*.  Required to write to disk.
        **kwargs: Same ad-hoc overrides accepted by :func:`plot_cfd`.
            ``dpi`` and ``figsize`` are baked into the TOML's
            ``[figure]`` section; ``main_palette`` /
            ``exclusion_palette`` are baked into per-node ``"color"`` /
            ``"exclusion_color"`` entries in the data JSON.  All per-node
            colours are written as ``#rrggbb``, so Matplotlib colour
            names reach the browser as the colour Python drew.

    Returns:
        A dict with these keys:

        * ``"bundle_json"`` (``str``) — data, style and metadata in one
          JSON document, for the generator's *Load Bundle* button.
        * ``"cohort_json"`` (``str``) — the JSON contents to paste into
          the *Cohort data (JSON)* textarea.
        * ``"style_toml"`` (``str``) — the TOML contents to paste into
          the *TOML overrides* textarea.
        * ``"json_path"`` (:class:`pathlib.Path` | ``None``) — the
          file path written, or ``None`` when no files were requested.
        * ``"toml_path"`` (:class:`pathlib.Path` | ``None``) — same.
        * ``"bundle_path"`` (:class:`pathlib.Path` | ``None``) — same.

    Raises:
        ValueError: If *style* is not a recognised built-in style, if a
            colour is invalid (as in :func:`plot_cfd`), or if exactly one
            of *out_dir* / *basename* is provided (both or neither, never
            just one).

    Example:
        Export and round-trip in Python::

            >>> from pycohortflow import export
            >>> data = [{"heading": "Registered", "N": 350}, {"heading": "Final", "N": 100}]
            >>> result = export(data, style="colorful", figure_title="My Study")
            >>> "_meta" in result["cohort_json"]
            True
            >>> "[figure]" in result["style_toml"]
            True

        Write the files to disk alongside the figure::

            >>> from pycohortflow import plot_cfd, export
            >>> fig, ax = plot_cfd(data, style="colorful", save_dir="out", img_name="study")
            >>> export(data, style="colorful", out_dir="out", basename="study")  # doctest: +SKIP

    """
    if (out_dir is None) != (basename is None):
        raise ValueError(
            "out_dir and basename must be provided together (or both omitted "
            "to return strings only)."
        )

    # 1. Resolve the full TOML config (this also validates `style`).
    cfg = _resolve_full_config(style, style_config_path, kwargs)
    for key in ("main_start", "main_end", "exclusion_start", "exclusion_end"):
        cfg["colors"][key] = resolve_color(cfg["colors"][key], None)
    style_toml = tomli_w.dumps(cfg)

    # 2. Bake palette kwargs and per-node colours in as hex.
    baked_data = _bake_colours_into_data(data, kwargs, cfg["colors"]["allow_named_colors"])

    # 3. Wrap the data in the envelope with metadata.
    envelope = {
        "_meta": {
            "pycohortflow_version": _package_version(),
            "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "figure_title": figure_title,
            "transparent": bool(transparent),
        },
        "data": baked_data,
    }
    cohort_json = json.dumps(envelope, indent=2, ensure_ascii=False, cls=_DataJSONEncoder)

    # 4. Combine both into one bundle.  The style travels as the TOML text
    #    itself, so the generator receives the same style by either route.
    bundle = {
        "format": BUNDLE_FORMAT,
        "format_version": BUNDLE_FORMAT_VERSION,
        **envelope,
        "style": {"base": style, "toml": style_toml},
    }
    bundle_json = json.dumps(bundle, indent=2, ensure_ascii=False, cls=_DataJSONEncoder)

    result: dict[str, Any] = {
        "cohort_json": cohort_json,
        "style_toml": style_toml,
        "bundle_json": bundle_json,
        "json_path": None,
        "toml_path": None,
        "bundle_path": None,
    }

    if out_dir is not None and basename is not None:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        json_path = out / f"{basename}.cohort.json"
        toml_path = out / f"{basename}.style.toml"
        bundle_path = out / f"{basename}.bundle.json"
        json_path.write_text(cohort_json + "\n", encoding="utf-8")
        toml_path.write_text(style_toml, encoding="utf-8")
        bundle_path.write_text(bundle_json + "\n", encoding="utf-8")
        result["json_path"] = json_path
        result["toml_path"] = toml_path
        result["bundle_path"] = bundle_path

    return result
