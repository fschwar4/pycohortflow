Development
===========

This page covers setting up a local development environment, running the
test suite, linting, and deploying new versions.  How to report bugs,
request features, ask questions and open a pull request is described in
`CONTRIBUTING.md <https://github.com/fschwar4/pycohortflow/blob/main/CONTRIBUTING.md>`_;
everyone taking part follows the
`Code of Conduct <https://github.com/fschwar4/pycohortflow/blob/main/CODE_OF_CONDUCT.md>`_.
Security problems are reported privately as described in the
`security policy <https://github.com/fschwar4/pycohortflow/blob/main/SECURITY.md>`_.

Local Development Setup
-----------------------

1. **Clone the repository:**

   .. code-block:: bash

      git clone https://github.com/fschwar4/pycohortflow.git
      cd pycohortflow

2. **Create and activate a virtual environment** (recommended):

   .. code-block:: bash

      python -m venv .venv
      source .venv/bin/activate   # Linux / macOS
      .venv\Scripts\activate      # Windows

3. **Install the package in editable mode with all development extras:**

   .. code-block:: bash

      pip install -e ".[dev,docs]"

   This installs the package itself (so ``import pycohortflow`` works),
   plus pytest, pytest-cov, build, twine, Sphinx and the documentation
   theme.  Ruff is not part of the extras: it runs through pre-commit
   (see `Pre-commit Hooks`_).

4. **Install Node.js 18 or newer** (optional, for the Python/JavaScript
   parity tests): ``node`` must be on ``PATH``.  No npm packages are
   needed.  Without Node.js these tests are skipped.

Project Layout
--------------

.. code-block:: text

   pycohortflow/
   ├── src/pycohortflow/          # package source
   │   ├── __init__.py            # public API, plot_and_export, __version__
   │   ├── cfd.py                 # plot_cfd (main plotting function)
   │   ├── cfd_util.py            # colour, text & config helpers
   │   ├── export.py              # export → .bundle.json, .cohort.json, .style.toml
   │   └── styles/                # built-in TOML style files
   │       ├── __init__.py
   │       ├── default_style_white.toml
   │       ├── default_style_colorful.toml
   │       └── default_style_minimal.toml
   ├── tests/                     # pytest test suite
   │   ├── conftest.py            # --require-node, --update-baselines
   │   ├── cohorts.py             # example cohort shared by tests
   │   ├── test_cfd.py
   │   ├── test_cfd_util.py
   │   ├── test_export.py
   │   ├── test_bundle.py         # .bundle.json → "Load Bundle"
   │   ├── test_js_parity.py      # plot_cfd vs Interactive Generator
   │   ├── test_svg_regression.py # built-in styles vs SVG baselines
   │   ├── test_styles_sync.py    # both copies of the styles identical
   │   ├── test_roadmap_sync.py   # README roadmap matches docs/roadmap.rst
   │   ├── baselines/             # normalised SVG baselines (JSON)
   │   └── js/
   │       └── generator_harness.mjs  # runs the generator in Node.js
   ├── examples/
   │   └── example_cfd.ipynb      # example notebook (run in CI by nbmake)
   ├── docs/                      # Sphinx documentation
   │   └── _static/
   │       ├── js/                # Interactive Generator (plain JavaScript)
   │       └── styles/            # copies of the built-in TOML styles
   ├── scripts/
   │   └── sync_roadmap.py        # docs/roadmap.rst → README.md
   ├── paper/                     # Quarto sources of the OSF preprint
   ├── .github/
   │   ├── workflows/             # CI and documentation deployment
   │   ├── ISSUE_TEMPLATE/        # bug report and feature request forms
   │   ├── pull_request_template.md  # pull request checklist
   │   └── dependabot.yml         # monthly hook and action updates
   ├── .pre-commit-config.yaml    # hooks for commits and the CI lint job
   ├── pyproject.toml             # project metadata & build config
   ├── CONTRIBUTING.md            # issues, getting help, pull requests
   ├── CODE_OF_CONDUCT.md         # Contributor Covenant 3.0
   ├── SECURITY.md                # how to report a vulnerability
   ├── CHANGELOG.md               # release history (Keep a Changelog)
   ├── CITATION.cff               # citation metadata ("Cite this repository")
   ├── .zenodo.json               # Zenodo release metadata
   ├── AGENTS.md                  # instructions for coding agents
   └── MANIFEST.in                # sdist inclusion rules

Running the Tests
-----------------

Run the unit tests and the example notebook:

.. code-block:: bash

   pytest -v --nbmake

``--nbmake`` executes ``examples/example_cfd.ipynb`` end to end with all
built-in styles.  Without the flag, ``pytest -v`` runs the unit tests
only.

CI runs the same tests with two more options, which also work locally:

.. code-block:: bash

   pytest -v --nbmake --require-node --cov --cov-report=term-missing

- ``--require-node`` makes the parity tests fail instead of skip when
  ``node`` is not on ``PATH``.
- ``--cov`` measures line and branch coverage of the ``pycohortflow``
  package (pytest-cov; settings in ``[tool.coverage.*]`` of
  ``pyproject.toml``).  The coverage is reported, not enforced: there is
  no minimum yet.  The example notebook runs in its own Jupyter kernel
  and does not count towards it.

All tests use the ``Agg`` Matplotlib backend so they work without a
display (headless CI environments).

``tests/test_runtime_parity.py`` also runs the Interactive Generator's
text helpers (``docs/_static/js/cohortflow.js``) in Node.js and compares
their output with Python's; without ``node`` on the ``PATH`` that test is
skipped.

You can run a specific test file or class:

.. code-block:: bash

   pytest tests/test_cfd.py -v
   pytest tests/test_cfd_util.py::TestColourHelpers -v

Python/JavaScript parity tests
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

``tests/test_js_parity.py`` renders the same cohorts and styles with
``plot_cfd`` and with the Interactive Generator and compares their
structure: boxes, texts, counts, fonts, colours, and positions and sizes
in layout units.  The generator's own modules (``docs/_static/js/``) run
in Node.js through ``tests/js/generator_harness.mjs``, which stands in
for the three browser APIs they use (SVG elements, a canvas for colour
parsing, ``fetch`` for the style files).

Differences between the two runtimes that exist today are marked
``xfail(strict=True)``, and each reason names the difference.  When a
difference is fixed, its test passes, the strict marker turns that into
a failure, and the marker must be removed.

SVG regression baselines
^^^^^^^^^^^^^^^^^^^^^^^^

``tests/test_svg_regression.py`` renders the example cohort with each
built-in style to SVG (text kept as text, Matplotlib's default
rcParams), reduces the SVG to a normalised list of paths and texts, and
compares it with ``tests/baselines/svg_<style>.json``.  Box and arrow
geometry must match to 0.01 pt; text positions have a tolerance that
absorbs the line-spacing change of Matplotlib 3.11.  The test passes with
Matplotlib 3.5 to 3.11.

After an intended change to the rendering, regenerate the baselines and
review the diff before committing them:

.. code-block:: bash

   pytest tests/test_svg_regression.py --update-baselines
   git diff tests/baselines/

Linting and Formatting
----------------------

The project uses `Ruff <https://docs.astral.sh/ruff/>`_ for both linting
and formatting.  The configuration lives in ``pyproject.toml``.  Ruff runs
through pre-commit (see below), and its version is pinned in one place,
``rev:`` in ``.pre-commit-config.yaml``, so local commits, CI and the fix
command all use the same Ruff:

.. code-block:: bash

   # Check lint and formatting (exactly as in CI; also runs the other hooks)
   pre-commit run --all-files

   # Auto-fix lint issues, then auto-format
   pre-commit run --hook-stage manual ruff-fix --all-files

``ruff-fix`` is a pair of manual-stage hooks (``stages: [manual]``): they
never run on ``git commit`` or in CI, only with ``--hook-stage manual``.
pre-commit reports them as ``Failed`` when they have changed files —
review the changes with ``git diff`` and stage them.

Pre-commit Hooks
^^^^^^^^^^^^^^^^

``.pre-commit-config.yaml`` defines the hooks that run before every
``git commit`` and in the CI lint job: Ruff check and format check,
``nbstripout`` (strips notebook outputs) and the roadmap sync.  Install
pre-commit once as a standalone tool — it manages the hook environments
itself, no project virtual environment needed — and register the git
hook in your clone:

.. code-block:: bash

   uv tool install pre-commit     # or: pipx install pre-commit
   pre-commit install

Run all hooks on demand with ``pre-commit run --all-files``.  Hooks that
modify files (``nbstripout``, roadmap sync) stop the commit: stage the
changed files and commit again.

Dependabot (``.github/dependabot.yml``) opens a monthly pull request that
bumps the pinned hook versions (Ruff, nbstripout), and another one for the
GitHub Actions.  ``pre-commit autoupdate`` bumps the hook versions by hand.

Dependabot does not track the jsPDF library that the Interactive Generator
uses for its PDF export: ``docs/_static/js/jspdf.umd.min.js`` is
``dist/jspdf.umd.min.js`` from the npm package ``jspdf``, copied unchanged,
so update it by hand — check the downloaded package against the
``integrity`` hash that npm publishes for it, replace the file, and set the
version and the Subresource Integrity hash of the CDN fallback
(``JSPDF_CDN`` and ``JSPDF_CDN_SRI`` in ``docs/_static/js/exporter.js``) to
match.

CI rejects pushes and pull requests that fail any hook (see below).

Continuous Integration
----------------------

Two GitHub Actions workflows run automatically:

**CI** (``ci.yml``) — triggered on every push and pull request to ``main``:

- **Lint job** — runs all pre-commit hooks (``pre-commit run --all-files``)
  on Python 3.12.
- **Test job** — runs ``pytest -v --nbmake --require-node --cov``
  (unit tests, parity tests and the example notebook, with coverage)
  across a matrix of Python 3.10, 3.11, 3.12, 3.13 and 3.14, with the
  newest Matplotlib for each.  The parity tests use the Node.js that
  ships with the runner image.  The coverage table appears in the log
  and on the run's summary page.
- **Test-oldest job** — runs the same tests (without coverage) on
  Python 3.10 with the oldest supported Matplotlib, 3.5.

**Deploy Documentation** (``docs.yml``) — triggered on push to ``main``
(or manually via ``workflow_dispatch``):

- Builds the Sphinx HTML documentation.
- Deploys it to GitHub Pages.

Building the Documentation Locally
-----------------------------------

.. code-block:: bash

   sphinx-build -b html docs docs/_build/html

Open ``docs/_build/html/index.html`` in a browser to preview.

Alternatively, serve the built docs over a local HTTP server so that
relative links, JavaScript modules and the Interactive Generator behave
as they would in production:

.. code-block:: bash

   python -m http.server --directory docs/_build/html

Then open http://localhost:8000 in a browser. Use ``Ctrl+C`` to stop
the server.

Building the Preprint PDF
-------------------------

The technical description uploaded to the OSF preprint server is built
with Quarto from the sources under ``paper/``.

One-time setup
^^^^^^^^^^^^^^

1. Install Quarto ≥ 1.4 and a LaTeX toolchain.  On macOS, Homebrew
   installs both system-wide, for all projects and Python environments,
   and the Latin Modern fonts for the current user:

   .. code-block:: bash

      brew install --cask quarto basictex
      brew install --cask font-latin-modern font-latin-modern-math

   BasicTeX is small; add the packages that Quarto and the template need:

   .. code-block:: bash

      sudo /Library/TeX/texbin/tlmgr update --self
      sudo /Library/TeX/texbin/tlmgr install latexmk tcolorbox environ \
        trimspaces framed xurl bookmark footnotehyper fvextra eso-pic \
        orcidlink lm lm-math pgf caption float upquote setspace lineno \
        adjustbox collectbox pdfcol tikzfill titlesec enumitem \
        unicode-math fontawesome5 koma-script booktabs multirow parskip \
        fancyhdr

   Open a new terminal afterwards, so that both are on PATH.  On other
   systems, or to install LaTeX for the current user only,
   ``quarto install tinytex`` works as well.

2. From the ``paper/`` directory, install the arXiv format, fetch the
   Nature CSL, and apply the local patch (fixes an upstream bug that
   italicises only the ``K`` of "Keywords"):

   .. code-block:: bash

      quarto add mikemahoney218/quarto-arxiv --no-prompt
      curl -L -o nature.csl https://www.zotero.org/styles/nature
      bash patch-extension.sh

Rendering
^^^^^^^^^

From the ``paper/`` directory:

.. code-block:: bash

   quarto render paper.md --to arxiv-pdf

Produces ``paper.pdf``. The relevant YAML keys in ``paper.md`` are
``format: arxiv-pdf``, ``bibliography: paper.bib``, and
``csl: nature.csl``. ``_extensions/``, ``nature.csl``, and the rendered
``paper.tex``/``paper.pdf`` are gitignored — the setup steps above
recreate them.

Publishing to PyPI
------------------

1. **Bump the version** in ``pyproject.toml``:

   .. code-block:: toml

      version = "0.2.0"

2. **Build source and wheel distributions:**

   .. code-block:: bash

      python -m build

3. **Check the package** (optional but recommended):

   .. code-block:: bash

      twine check dist/*

4. **Upload to Test PyPI** first:

   .. code-block:: bash

      twine upload --repository testpypi dist/*

5. **Upload to PyPI:**

   .. code-block:: bash

      twine upload dist/*

   You will need a PyPI API token configured in your ``~/.pypirc`` or
   passed via ``--username __token__ --password <token>``.

Git Tags
--------

Every release must have a corresponding annotated git tag matching the
version in ``pyproject.toml``.  Tag names use the ``v`` prefix
(e.g. ``v0.2.0``).

1. **Create an annotated tag:**

   .. code-block:: bash

      git tag -a v0.2.0 -m "Release 0.2.0"

   Use the same message format consistently.  For a longer annotation,
   summarise the highlights from the changelog.

2. **Push the tag to GitHub:**

   .. code-block:: bash

      git push origin v0.2.0

   Or push all local tags at once:

   .. code-block:: bash

      git push origin --tags

GitHub Releases
---------------

After pushing a tag, create a GitHub Release so that the version is
visible on the repository's *Releases* page and users receive
notifications.

1. **Via the GitHub CLI** (``gh``):

   .. code-block:: bash

      gh release create v0.2.0 \
        --title "v0.2.0" \
        --notes-file CHANGELOG.md

   The ``--notes-file`` flag uploads the full changelog as the release
   body.  To include only the notes for the current version, extract the
   relevant section first or pass ``--notes "…"`` directly.

2. **Via the GitHub web UI:**

   Go to *Releases → Draft a new release*, choose the tag you just
   pushed, paste the changelog entry for this version into the
   description, and click *Publish release*.

.. tip::

   Keep the ``CHANGELOG.md`` file up to date **before** tagging.  The
   release workflow is: update changelog → bump version in
   ``pyproject.toml`` → commit → tag → push → publish to PyPI →
   create GitHub release → record the version DOI.

Version DOI (Zenodo)
--------------------

Publishing the GitHub release makes Zenodo archive the version and mint
its version DOI; the concept DOI ``10.5281/zenodo.20052730`` stays the
same.  Look up the new DOI:

.. code-block:: bash

   curl -s "https://zenodo.org/api/records?q=conceptrecid:20052730&all_versions=true&sort=mostrecent&size=3"

Then record it in a follow-up commit (``docs(citation): …``):

- ``CITATION.cff``: the "Zenodo Software Version DOI" identifier.
- ``README.md`` and ``docs/index.rst``, section "Citing pycohortflow":
  a new row in the table of version DOIs (see :ref:`version-dois`), and
  the version and DOI of reference 24 in the example.

The preprint DOI ``10.31222/osf.io/ncya2_v1`` names the first version of
the OSF preprint.  OSF registers a DOI per preprint version only (a new
version gets ``_v2``); there is no DOI without the suffix, so do not
shorten it.

Changelog
---------

The project maintains a ``CHANGELOG.md`` in the repository root,
following the `Keep a Changelog <https://keepachangelog.com/>`_ format.
Each release section uses these categories:

- **Added** — new features.
- **Changed** — changes to existing functionality.
- **Deprecated** — features that will be removed in a future release.
- **Removed** — features that have been removed.
- **Fixed** — bug fixes.
- **Security** — vulnerability fixes.

An ``[Unreleased]`` section at the top collects changes that have not
yet been tagged.  When cutting a release, rename ``[Unreleased]`` to the
new version and date, add a fresh empty ``[Unreleased]`` heading, and
update the comparison links at the bottom of the file.

Test Suite Reference
--------------------

This section documents every test class, what it verifies, and why the
test exists.

``test_cfd.py`` — Plotting Tests
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

**TestBasicPlotting** — Core happy-path tests that ensure the main
plotting function produces valid output.

- ``test_returns_figure_and_axes`` — Verifies that
  ``plot_cfd()`` returns a ``(Figure, Axes)`` tuple.
  This is the most fundamental contract of the function.
- ``test_single_node`` — Ensures the function works with a minimal
  single-step cohort (no exclusions).  Edge case: the arrow and
  exclusion-box logic must gracefully handle having nothing to draw.
- ``test_figure_title`` — Confirms the ``figure_title`` parameter is
  propagated to the Matplotlib axes title.

**TestExternalAxes** — Drawing into a caller-provided axes.

- ``test_uses_provided_axes`` — Passes an existing axes via ``ax``
  and checks the returned axes is the same object.  Ensures no new
  figure is created.
- ``test_returns_parent_figure`` — Creates a two-subplot figure, passes
  one subplot, and verifies the returned figure is the original parent.
- ``test_title_on_provided_axes`` — Confirms ``figure_title`` is applied
  as the axes title when an external axes is used.
- ``test_no_ax_creates_new_figure`` — Omitting ``ax`` must still
  create a fresh figure (backwards compatibility).

**TestStyles** — Built-in style selection.

- ``test_white_style`` — Confirms ``style="white"`` loads and renders
  without error.
- ``test_colorful_style`` — Confirms ``style="colorful"`` loads and
  renders without error.
- ``test_unknown_style_raises`` — Verifies that passing an unrecognised
  style name raises a ``ValueError`` with a helpful message, rather than
  silently falling back.

**TestTransparent** — Transparent figure background.

- ``test_transparent_flag`` — Checks that ``transparent=True`` sets
  both the figure and axes background alpha to ``0.0``.  This is
  essential for users who embed diagrams in presentations or posters.
- ``test_opaque_by_default`` — Asserts that the default behaviour leaves
  the background opaque (alpha ``1.0`` or ``None``), so the chart is
  visible on a white canvas.

**TestSaving** — File export.

- ``test_save_png`` — Writes a single PNG file to ``tmp_path`` and
  verifies the file exists on disk.
- ``test_save_multiple_formats`` — Passes ``save_format=["png", "svg"]``
  and checks both files are created.  This covers the list-of-formats
  code path.

**TestValidation** — Input validation guards.

- ``test_empty_data_raises`` — Passing an empty list must raise a
  ``ValueError``.  Without this guard the function would produce an
  empty figure with no user feedback.
- ``test_increasing_n_raises`` — Cohort counts must be non-increasing
  across steps.  A later step with *more* participants than the previous
  one is a data error and should be caught early.

**TestVerbose** — The ``verbose`` flag.

- ``test_verbose_prints_each_saved_file`` — ``verbose=True`` prints one
  ``Saved: <path>`` line per written format.
- ``test_silent_by_default`` — Nothing is printed without ``verbose``.

**TestNodeColourOverrides** — Per-node colours.

- ``test_overrides_change_facecolor`` — Per-node ``color`` and
  ``exclusion_color`` (hex, CSS and Matplotlib names) change the
  rendered facecolour of exactly those boxes.
- ``test_named_colour_rejected_when_disallowed`` — With
  ``allow_named_colors = false`` a per-node colour name raises
  ``ValueError``.

**TestNoJunctionDots** — No dot where the exclusion arrow branches off.

- ``test_old_style_key_is_ignored`` — A custom TOML file that still sets
  the removed ``[lines] junction_radius`` loads and draws no dot.

**TestExclusionModeOverride** — ``[exclusion] mode`` from a custom TOML
file.

- ``test_text_mode_on_white_style`` — ``mode = "text"`` replaces the
  exclusion boxes of the ``white`` style by left-aligned italic text.
- ``test_box_mode_on_minimal_style`` — ``mode = "box"`` brings the
  exclusion boxes back in the ``minimal`` style.

``test_js_parity.py`` — Python/JavaScript Parity
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Backs the claim that a diagram designed in Python or in the Interactive
Generator can be reproduced in the other (see
`Python/JavaScript parity tests`_).

- **TestStyleLayer** — The generator's TOML parser reads the built-in
  styles and the TOML written by ``export()`` like ``tomllib``;
  ``loadStyleConfig`` and ``load_style_config`` resolve the same values,
  with and without overrides.
- **TestStructure** — For every built-in style and five cohorts (the
  example cohort, a single step, a step without exclusions, long
  wrapped texts, per-node overrides): the same number of boxes, the same
  text blocks line by line, the same counts, fonts and fill colours.
- **TestLayout** — Boxes, arrows, the drawing area and the anchors of
  headings and exclusion texts sit at the same positions in layout
  units.
- **TestExportRoundTrip** — ``export()`` output rendered by the
  generator matches ``plot_cfd``, including baked palettes.
- Single settings — the title font, named font sizes, ``pad_factor``,
  gradients, colour names, hyphens in wrapped texts and an empty
  ``exclusion_description`` have the same effect in both runtimes.
- Strict expected failures document the differences that remain: the
  body-text offset, the rendered proportions (non-uniform scale of the
  Matplotlib figure), and ``xkcd:`` names and grey levels typed into the
  generator.

``test_bundle.py`` — Load Bundle
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Covers the ``.bundle.json`` file from ``export()`` to the generator's
*Load Bundle* button.  Except for the writer, the tests need Node.js.

- **TestWriter** — The bundle holds exactly the contents of the
  ``.cohort.json`` + ``.style.toml`` pair plus the name of the built-in
  style.
- **TestReader** — ``readBundle`` in ``docs/_static/js/bundle.js`` gives
  the same input values as pasting the pair, passes ``data`` on unread,
  and explains why it rejects a file.
- **TestRoundTrip** — A figure loaded from its bundle matches the figure
  drawn by ``plot_cfd``.

``test_svg_regression.py`` — Rendering Regression
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Backs the README's claim that box and arrow positions stay the same
across Matplotlib releases (see `SVG regression baselines`_).

- ``test_style_renders_like_baseline`` — Each built-in style renders the
  example cohort like ``tests/baselines/svg_<style>.json``.
- ``test_rendering_is_deterministic`` — Two renderings in one process
  give the identical SVG text.
- The remaining tests check the normalisation and the comparison
  themselves (closing vertex, ``font:`` shorthand of older Matplotlib,
  baseline format, a moved box is reported).

``test_styles_sync.py`` — Style Copies
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

- ``test_style_copies_identical`` — ``src/pycohortflow/styles/*.toml``
  and ``docs/_static/styles/*.toml`` are byte-identical.
- ``test_same_style_files_in_both_places`` /
  ``test_every_builtin_style_has_a_file`` /
  ``test_generator_maps_the_same_style_names`` — Both folders hold the
  same files, and the style names map to the same files in Python
  (``_BUILTIN_STYLES``) and in the generator (``BUILTIN_STYLES`` in
  ``config.js``).

``test_cfd_util.py`` — Utility Tests
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

**TestWrapLines** — Text wrapping helper used to fit text inside boxes.

- ``test_empty_string`` — An empty input should produce an empty list,
  not crash.
- ``test_short_string`` — A string shorter than the wrap width should
  return as a single-element list (no wrapping).
- ``test_wraps_correctly`` — A longer string is broken into multiple
  lines, each respecting the width limit.

**TestColourHelpers** — Low-level colour conversion functions.

- ``test_hex_to_rgb`` — Verifies conversion from hex strings to
  ``(R, G, B)`` tuples for primary colours.
- ``test_hex_to_rgb_strips_alpha`` — Ensures an 8-digit hex string
  (with alpha channel) is handled correctly by stripping the alpha.
- ``test_rgb_to_hex`` — Inverse conversion: RGB tuple to lowercase hex
  string.
- ``test_roundtrip`` — A hex → RGB → hex roundtrip must return the
  original value, proving both conversions are consistent.
- ``test_interpolate_endpoints`` — ``_interpolate_color`` at ``t=0.0``
  and ``t=1.0`` must return the start and end colours exactly.
- ``test_interpolate_midpoint`` — At ``t=0.5`` between black and white,
  the result must be ``#808080`` (50 % grey), verifying linear
  interpolation.
- ``test_named_color`` — ``named_color("red")`` must resolve to
  ``#ff0000`` via Matplotlib's colour registry.
- ``test_named_colors_list`` — ``get_matplotlib_named_colors()`` returns
  a non-empty list containing standard colour names like ``"red"``.

**TestGradientPalette** — Gradient generation for box backgrounds.

- ``test_single_colour`` — Requesting a palette of length 1 returns just
  the start colour.
- ``test_correct_length`` — The returned list has exactly the requested
  number of entries.
- ``test_endpoints`` — The first and last elements of the palette must
  match the requested start and end colours.

**TestResolveColor** — Colour resolution with fallback and validation.

- ``test_none_uses_default`` — Passing ``None`` falls back to the
  provided default colour.
- ``test_explicit_value`` — A named colour like ``"red"`` is resolved to
  its hex equivalent.
- ``test_named_color_disallowed`` — When ``allow_named_colors=False``,
  passing a colour name raises ``ValueError``.  This tests the
  configuration guard that prevents accidental use of named colours when
  the style forbids them.
- ``test_invalid_color`` — A completely invalid colour string raises
  ``ValueError`` to surface typos early.

**TestRecursiveUpdate** — Deep dictionary merge used for TOML config
layering.

- ``test_flat_merge`` — Top-level keys are merged correctly (override +
  addition).
- ``test_nested_merge`` — Nested dicts are merged recursively; existing
  sibling keys are preserved when only one sub-key is overridden.

**TestLoadStyleConfig** — TOML-based style configuration loader.

- ``test_white_style`` — Loading ``"white"`` sets all box colours to
  ``#ffffff``.
- ``test_colorful_style`` — Loading ``"colorful"`` yields non-white
  colours.
- ``test_unknown_style_raises`` — An unrecognised style name raises
  ``ValueError``.
- ``test_all_sections_present`` — The loaded config dict contains every
  expected section (``figure``, ``layout``, ``box_geometry``, ``text``,
  ``lines``, ``colors``).  This guards against accidental deletion of
  required keys in the TOML files.
