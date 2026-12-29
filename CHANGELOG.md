# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `export()` and `plot_and_export()` also write `<name>.bundle.json`: data,
  style, figure title and transparency in one file. The result has two new
  keys, `bundle_json` and `bundle_path`; the `.cohort.json` +
  `.style.toml` pair and the other keys are unchanged.
- Interactive Generator: a "Load Bundle" button opens such a file, fills in
  all inputs and draws the diagram. The file is read in the browser and is
  not uploaded. A file that is not a bundle is rejected with a message and
  leaves the inputs as they were.

### Changed

- Paper: the two links to the preprint itself point to
  `https://osf.io/ncya2`, the page of the latest version, instead of the
  DOI of version 1; a sentence that ended in a bare citation number names
  the authors.
- Paper: the PDF sets the text in two columns; title, abstract and Figure 1
  span the page. The text now refers to Figure 1, and the links under
  "Availability" are shorter.
- `docs/development.rst`: the PDF build guide installs Quarto and LaTeX
  system-wide with Homebrew on macOS and lists the LaTeX packages needed.

## [0.3.0] - 2026-12-29

New: exclusion reasons with their own counts, checked against the
computed exclusion. Existing calls and style files keep working. Python
figures can change in small ways: text no longer wraps at hyphens, the
junction dot is gone, and decimal exclusions are shown without
floating-point noise. The Interactive Generator now follows `plot_cfd`
more closely, so its diagrams change as well.

### Added

- Structured exclusion reasons: an optional per-node `exclusion_reasons`
  list, e.g. `[{"label": "Declined", "n": 12}, ...]`, in `plot_cfd` and
  the Interactive Generator. Each reason is drawn as a bullet with its
  count below the exclusion label, which then carries the total; in the
  `white` and `colorful` styles inside the exclusion box, in the
  `minimal` style as side text. The counts must add up to the computed
  exclusion (previous N minus N): Python raises `ValueError` and the
  generator shows the same message otherwise. No unspecified remainder
  is allowed; exclusions without a known reason are listed explicitly,
  e.g. as `{"label": "Reason not recorded", "n": 3}`. Decimal counts,
  e.g. of weighted cohorts, may differ by floating-point noise. Nodes
  without the key render as before, and `exclusion_description` stays
  available as free text or as the heading of the list. `export()` and
  `plot_and_export()` carry the field into `.cohort.json`.
- README: a "Scope" note saying that the package draws single-column
  flows, with pointers to R packages for multi-arm CONSORT (`consort`,
  `flowchart`) and PRISMA 2020 (`PRISMA2020`) diagrams.
- Community guidelines: `CONTRIBUTING.md` (reporting bugs, requesting
  features, getting help, contributing code and the project conventions),
  GitHub issue forms for bug reports and feature requests, a pull
  request checklist, and a code of conduct (`CODE_OF_CONDUCT.md`,
  Contributor Covenant 3.0). README and `docs/development.rst` link to
  them.
- Security policy (`SECURITY.md`): which versions get fixes, how to
  report a vulnerability privately, and what happens next.
  `CONTRIBUTING.md`, the bug report form and `docs/development.rst`
  point to it.
- Docs: a "Publications using pycohortflow" page listing published
  studies that used the package, with a request to report further ones
  through GitHub issues. The docs start page, README and paper link to it.
- README and docs, "Citing pycohortflow": an example (a sentence for the
  methods section and both references in Vancouver style), a table of
  the Zenodo version DOIs, and notes on getting a citation counted.
  `docs/development.rst` describes how to record the version DOI after a
  release.
- Tests that back the reproducibility claims of the paper and the README:
  - `tests/test_js_parity.py`: renders the same cohorts and styles with
    `plot_cfd` and with the Interactive Generator (run headless in
    Node.js by `tests/js/generator_harness.mjs`) and compares boxes,
    texts, counts, fonts, colours and layout positions, plus the
    `export()` → generator round trip.  The differences that remain are
    documented as strict expected failures.
  - `tests/test_svg_regression.py`: each built-in style renders the
    example cohort like a normalised SVG baseline in `tests/baselines/`;
    passes with Matplotlib 3.5 to 3.11.
  - `tests/test_styles_sync.py`: the two copies of the built-in styles
    (package and generator) are identical.
  - `tests/test_cfd.py`: per-node `color` / `exclusion_color` change the
    rendered facecolour, `[exclusion] mode` can be set from a custom TOML
    file, and `verbose=True` prints each saved file.
- pytest options `--require-node` (fail instead of skip the parity tests
  without Node.js) and `--update-baselines` (rewrite the SVG baselines).
- `pytest-cov` in the `dev` extras; CI reports line and branch coverage
  (no minimum yet) in the log and on the run's summary page.
- CI job `test-oldest`: the tests on Python 3.10 with the oldest
  supported Matplotlib, 3.5.

### Changed

- Paper: the research impact statement now cites the first published
  use of the package, a European multicentre registry analysis in
  HemaSphere (Simon et al. 2026, doi:10.1002/hem3.70532), which used
  version 0.1.2 for its patient-selection flow diagram.
- Paper: shortened to fit the JOSS length limit; explains why
  pycohortflow is a separate package rather than an extension of
  `equiflow`; no longer claims that a diagram can be "reproduced exactly"
  between Python and the generator, but names what matches and what
  follows each renderer; the AI usage disclosure covers the newer models.
- Interactive Generator: the PDF export compresses the embedded image
  losslessly, so the PDF of the default example shrinks from about 14 MB
  to about 120 KB with identical pixels.
- CI runs the tests with `--require-node --cov`.
- Interactive Generator: the title is 16 pt instead of 18 pt by default,
  because it now follows `[figure] title_fontsize` (see "Fixed").
- README: the reproducibility statement now names its conditions (same
  versions and settings of pycohortflow and Matplotlib) and says that
  text can shift by a few points between Matplotlib releases.

### Removed

- The junction dot where the arrow to an exclusion box branches off, in
  `plot_cfd` (where it was too small to see) and in the Interactive
  Generator (where it was 4 px in radius), and its style key `[lines]
  junction_radius`.  Custom TOML files that still set the key keep
  working; the key has no effect.

### Fixed

- `exclusion_description: ""` showed "Excluded" in the Interactive
  Generator; it now shows only the count, as in `plot_cfd`. `None`
  (`null` in JSON) for `heading`, `description` or
  `exclusion_description` counts as missing in both runtimes (Python
  raised `AttributeError`), and the generator strips these texts like
  Python, so a blank heading becomes "Step <i>".
- `plot_cfd` accepts NumPy numbers for `N`, e.g. `np.int64` from a
  pandas count; it raised `TypeError`. NumPy bools are still rejected.
  Integers of any NumPy type are converted first, so small or unsigned
  types neither overflow nor wrap around.
- An exclusion computed from decimal `N` values is shown without
  floating-point noise in both runtimes: 10.0 to 9.7 gives
  "(n = 0.3)" instead of "(n = 0.3000000000000007)".
- `plot_cfd` and the Interactive Generator wrapped some texts at
  different places; both now use the same rules. Words are split at
  ASCII whitespace only and never at hyphens (Python used to break
  "follow-up" after the hyphen); runs of whitespace become one space; a
  non-breaking space keeps two words together (the generator used to
  break there); and an emoji counts as one character in both. A word
  longer than the line still gets a line of its own.
- Interactive Generator, `minimal` style: since 0.1.3 the gap between
  two boxes was sized by the text height, which made the diagrams more
  compact than Python's. It is now sized for the exclusion box height,
  as in `plot_cfd`, so both runtimes have the same vertical spacing.
- Interactive Generator: `[figure] title_fontsize` and
  `title_fontweight` and `[box_geometry] pad_factor` were ignored; they
  now have the same effect as in `plot_cfd`.  Arrows end at the box
  outline.
- Interactive Generator: Matplotlib's named font sizes (`"small"`,
  `"large"`, ...) work for the title and the `[text]` sizes; the text
  sizes were not drawn correctly before.
- Interactive Generator: gradient colours are rounded like in Python
  (they could differ by one unit in one channel), and the Matplotlib
  colour names `tab:blue`, `C0`, `r` etc. work; they turned white.
  `xkcd:` names and grey levels such as `"0.5"` still turn white when
  typed there, but `export()` handles them (next entry).
- `export()` and `plot_and_export()` write every colour as `#rrggbb`, so
  any Matplotlib colour (name, grey level, RGB tuple) reaches the
  generator as the colour Python drew.  An invalid colour now raises
  `ValueError`, as in `plot_cfd`, and `None` falls back to the palette.
- README and a test docstring described the count check as
  "non-decreasing N"; it rejects a step whose N exceeds the previous one.
- Paper: the `consort` reference named the wrong author and title; it
  now cites Alim Dayim, *consort: Create CONSORT Diagram* (CRAN,
  version 1.2.4), under the new key `Dayim2026`.
- The preprint DOI `10.31222/osf.io/ncya2`, given as a concept DOI in
  `CITATION.cff` (including the preferred citation that GitHub's "Cite
  this repository" button shows), `.zenodo.json`, the docs and the paper,
  is not registered and does not resolve: OSF registers DOIs per preprint
  version only. They now use `10.31222/osf.io/ncya2_v1`, as the README
  already did; `CITATION.cff` lists `https://osf.io/ncya2` as the page of
  the latest version.

### Security

- Interactive Generator: the bundled jsPDF library (PDF export) is
  updated from 4.1.0 to 4.2.1, which fixes five advisories published in
  February and March 2026 (CVE-2026-31938, CVE-2026-31898,
  CVE-2026-25940, CVE-2026-25755, CVE-2026-25535). The generator passes
  jsPDF only a PNG rendered from its own diagram and reaches none of the
  affected code paths. The CDN fallback, used only when the local copy
  cannot be loaded, now loads the same version instead of 3.0.3 and is
  checked with Subresource Integrity; after a failed load, the next
  export tries again.

## [0.2.0] - 2026-11-25

Requires Python 3.10 or newer (Python 3.9 support is dropped). The
public API is unchanged; the other changes concern CI, tooling and
documentation.

### Added

- Python 3.14 to the CI test matrix and package classifiers.
- Dependabot (`.github/dependabot.yml`): monthly grouped pull requests
  for the pre-commit hook revisions and the GitHub Actions.
- Manual pre-commit hooks `ruff-fix`
  (`pre-commit run --hook-stage manual ruff-fix --all-files`): apply
  Ruff's lint fixes and formatting with the pinned Ruff version; they
  never run on commit or in CI.

### Changed

- CI: the test matrix no longer cancels the remaining Python versions
  when one fails (`fail-fast: false`).
- CI / docs workflows: GitHub Actions bumped to their Node 24 releases
  (`actions/checkout@v7`, `actions/setup-python@v7`,
  `actions/upload-pages-artifact@v5`, `actions/deploy-pages@v5`).
- CI: the lint job runs the pre-commit hooks (`pre-commit run --all-files`)
  instead of an unpinned Ruff. Ruff is pinned to 0.17.6 in one place
  (`rev:` in `.pre-commit-config.yaml`), and CI now also checks notebook
  outputs and the README roadmap sync.
- CI: the test job also executes the example notebook
  (`pytest -v --nbmake`) on every Python version, as the preprint
  already stated.

### Removed

- **Python 3.9 support.** Python 3.9 reached end of life in October 2025
  and GitHub's `ubuntu-latest` (Ubuntu 26.04) runners no longer provide
  it. `requires-python` is now `>=3.10`; Ruff targets `py310`.
- Ruff from the `dev` extras. It runs only through pre-commit; install
  pre-commit separately (`uv tool install pre-commit`).

### Fixed

- The `sync-roadmap` pre-commit hook no longer needs a `python`
  executable on PATH; it runs in a hook-managed virtualenv.
- Ruff no longer warns on every run that the docstring rules D203/D211
  and D212/D213 are incompatible: D203 and D213 are now ignored
  explicitly, so the enforced rules are unchanged.
- Documentation: Getting Started and the README list `tomli-w` as a
  runtime dependency; the project layout in the development guide
  is up to date.

## [0.1.4] - 2026-05-05

### Added

- **`pycohortflow.export()`** — serialises a `plot_cfd` invocation into
  a paste-ready `.cohort.json` + `.style.toml` pair for the
  [Interactive Generator](https://fschwar4.github.io/pycohortflow/generator.html).
  Arguments mirror `plot_cfd`; the resolved style (including `dpi` /
  `figsize` overrides) is written as TOML, the data is wrapped in a
  JSON envelope with a `_meta` block so `figure_title` and `transparent`
  round-trip too. `main_palette` / `exclusion_palette` kwargs bake
  into per-node `"color"` / `"exclusion_color"` entries; existing
  per-node overrides win, matching `plot_cfd`.
- **`pycohortflow.plot_and_export()`** — convenience wrapper producing
  `<name>.png`, `<name>.cohort.json` and `<name>.style.toml`
  side-by-side under `out_dir` from one call. Returns
  `(fig, ax, export_result)`. Conflicting kwargs
  (`save_dir` / `img_name` / `basename`) raise `TypeError`; partial
  `out_dir` / `name` raises `ValueError` instead of half-completing.
- **Interactive Generator: envelope-form JSON support.** The data
  textarea accepts both the bare list (legacy) and the new envelope
  form. Pasting — or programmatically loading — an exported
  `.cohort.json` auto-populates the *Figure title* and *Transparent
  background* inputs from `_meta`; manual edits to those inputs are
  preserved on subsequent input events.
- **Pre-commit hooks**: `nbstripout` (notebook outputs / execution
  counts) and `ruff-pre-commit` (pinned to CI's Ruff version, runs
  `ruff check` + `ruff format --check`).
- New runtime dependency: `tomli-w >= 1.0` (TOML serialisation).
- Documentation, README, and `examples/example_cfd.ipynb` cover the
  export workflow end-to-end; test suite extended with in-memory and
  on-disk modes, palette baking, and full TOML round-trip.
- **Citation infrastructure**: `CITATION.cff` (GitHub "Cite this
  repository"), `.zenodo.json` (Zenodo release metadata), README
  badges (OSF preprint, Zenodo concept DOI) and "Citing pycohortflow"
  sections in `docs/index.rst` and `docs/generator.rst`, plus Quarto
  preprint sources under `paper/` (with `paper/LICENCE.md` declaring
  CC BY 4.0 for the paper, separate from EUPL-1.2 for the code) for
  the OSF preprint server. Build instructions in
  `docs/development.rst` ("Building the Preprint PDF"); preprint
  build artefacts are gitignored.

### Changed

- **`pycohortflow.cfd_util.apply_kwarg_overrides` is now public** —
  the single source of truth for "which `plot_cfd` kwargs map onto
  TOML config keys" (currently `dpi`, `figsize`). Both `plot_cfd` and
  `export()` route through it, so any kwarg recognised here is
  guaranteed to round-trip through the export.

### Fixed

- **Interactive Generator (JS): validation parity with Python.** The
  browser-side `parseCohortInput()` now matches `cfd.py`'s guards —
  a negative `N`, or a step with more patients than the previous, is
  rejected with a clear error banner instead of silently rendering
  the implied negative exclusion swallowed.
- **README license badge** showed stale AGPL-3 (the dynamic
  `shields.io/pypi/l/...` badge couldn't read the SPDX-style license
  metadata introduced in 0.1.3). Replaced with a static
  `EUPL-1.2` badge linked to `LICENSE`.

## [0.1.3] - 2026-04-30

### Changed (breaking)

- **Project licence: AGPL-3.0-only → EUPL-1.2** (European Union Public
  Licence v1.2; still strong-copyleft, OSI-approved). Downstream
  redistributors should review the new terms.
- **Renamed `plot_cohort_flow_diagram` → `plot_cfd`** (same signature
  and behaviour, only the name). JS counterpart renamed in lock-step
  (`plotCohortFlowDiagram` → `plotCfd`):

  ```python
  # before
  from pycohortflow import plot_cohort_flow_diagram

  # after
  from pycohortflow import plot_cfd
  ```

- **`save_figure` no longer emits a `UserWarning` per file written.**
  New opt-in `verbose: bool = False` parameter on `save_figure` and
  `plot_cfd` prints `Saved: <path>` to stdout instead. Default is
  silent.

### Added

- **New built-in `"minimal"` style** — white boxes, normal-weight
  headings, italic side text instead of an exclusion box. Pair with
  per-node `"color"` and `"heading_fontweight": "bold"` overrides to
  highlight start and end nodes.
- **New TOML keys** enabling the minimal style and per-style theming:
  `[text] heading_fontweight` (`"bold"` default; `"normal"` for
  minimal) and `[exclusion] mode` (`"box"` default; `"text"` for
  minimal).
- **New per-node dict key `"heading_fontweight"`** for selectively
  overriding individual box headings (e.g. re-bolding the first and
  last nodes when the style default is `"normal"`).
- **Interactive Generator: live auto-update** — the preview now
  re-renders on input changes (text inputs debounced ~300 ms;
  selects/checkboxes fire immediately). The "Generate" button is
  retained for explicit refreshes.
- **Interactive Generator: minimal-style support** — registered in
  `loadStyleConfigSync`, exposed as a "Minimal" option in the style
  dropdown, and rendered via a text-mode exclusion branch in
  `cohortflow.js`.
- **Roadmap page** (`docs/roadmap.rst`) as the single source of
  truth for project planning. The README section is auto-generated by
  `scripts/sync_roadmap.py` (Unicode `✅`/`⬜` → MD `[x]`/`[ ]`); a
  pre-commit hook plus `tests/test_roadmap_sync.py` keep the two in
  sync.
- `examples/example_cfd.ipynb` extended to demonstrate all three
  styles, saving into a `tempfile.mkdtemp()` directory that is removed
  at the end of the run.
- Developer documentation: `python -m http.server` instruction after
  `sphinx-build`; new "Quickstart" section heading on the landing
  page; `customise.rst` and `getting_started.rst` updated for the
  minimal style and the new TOML keys.
- **End-to-end notebook test via `nbmake`** for
  `examples/example_cfd.ipynb`. New dev deps: `nbmake>=1.5`,
  `ipykernel>=6.0`. `--nbmake` is opt-in (not in `addopts`), so plain
  `pytest` works in any environment without the notebook stack.
- Assertion-based tests covering the minimal style, the
  `heading_fontweight` resolution path, and the new `[exclusion]` /
  `[text]` config keys in `TestLoadStyleConfig`.

### Changed

- **Default `colorful` style: red exclusion gradient direction**
  flipped from bright→dark to dark→bright (`exclusion_start =
  "#f8cccc"`, `exclusion_end = "#fee8e8"`). Mirrored in Python and
  JS.
- **Landing page**: the "Interactive Generator" card is promoted
  above the Quickstart code block (full-width, centred); the
  "Documentation" and "Python API" cards now sit below.

### Removed

- **19 redundant unit tests** subsumed by the notebook coverage or
  testing matplotlib internals (smoke style-renders, weak palette
  overrides, matplotlib-wrapper colour helpers, redundant edge
  cases). Total test count: 66 unit → 47 unit + 1 sync + 1 notebook
  = **49**; ~0.6 s without `--nbmake`, ~3 s with.

### Fixed

- **Minimal style: exclusion text position** — italic side text now
  anchored next to the vertical arrow (`center_x + clearance`), not
  past the right edge of the main box. Mirrored in `cfd.py` and
  `cohortflow.js`.
- **Minimal style: figure width and title alignment** — the canvas no
  longer reserves space for a non-existent exclusion box; the title
  is re-anchored above the main column via `ax.title.set_x(...)`.
  Mirrored in JS (`rightX` shrinks; SVG title `x` set to
  `tx(centerX)` in text mode).
- **Interactive Generator (JS): vertical spacing in minimal style** —
  the gap between boxes was sized for an absent exclusion box. Now
  computed from the actual rendered text height when
  `exclusion.mode === "text"`.

## [0.1.2] - 2026-02-24

### Added

- Interactive browser-based diagram generator embedded in the Sphinx
  documentation — no Python installation required.
- SVG, PNG and PDF export from the web generator (jsPDF for PDF).
- `title_pad` now controls both the Python (Matplotlib points) and
  JavaScript (converted via `/ 72` to layout units) title spacing.
- Generator page linked from landing page, Getting Started, Customise
  and Documentation hub.
- Package description updated to mention the web-based generator.

### Changed

- License field in `pyproject.toml` corrected to AGPL-3.0-only SPDX
  identifier.
- Landing page card grid now includes an "Interactive Generator" card.
- Toctree reorganised: "API Reference" renamed to "Python API"; new
  "Tools" section for the generator.

### Fixed

- CI badge and documentation badge URLs in README.
- Typo fixes in documentation.

## [0.1.1] - 2026-02-13

### Added

- Wide logo SVG used in documentation navbar and README.

### Changed

- README updated with logo and style preview images.
- Logo arrow styling improved.

### Fixed

- PyPI display issues (long description rendering).

## [0.1.0] - 2026-02-13

### Added

- Initial release.
- `plot_cohort_flow_diagram()` function for generating vertical cohort
  flow charts from a Python list.
- Two built-in TOML styles: `white` and `colorful`.
- Custom TOML configuration support with three-layer merging
  (built-in → custom file → keyword arguments).
- Transparent background option.
- Multi-format export (PNG, SVG, PDF, EPS, etc.) via Matplotlib.
- Drawing into an existing Matplotlib axes.
- Input validation (empty data, non-decreasing N).
- Full Sphinx documentation with pydata-sphinx-theme.
- CI pipeline (lint + test matrix across Python 3.9–3.13).
- Documentation auto-deploy to GitHub Pages.

[Unreleased]: https://github.com/fschwar4/pycohortflow/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/fschwar4/pycohortflow/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/fschwar4/pycohortflow/compare/v0.1.4...v0.2.0
[0.1.4]: https://github.com/fschwar4/pycohortflow/compare/v0.1.3...v0.1.4
[0.1.3]: https://github.com/fschwar4/pycohortflow/compare/v0.1.2...v0.1.3
[0.1.2]: https://github.com/fschwar4/pycohortflow/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/fschwar4/pycohortflow/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/fschwar4/pycohortflow/releases/tag/v0.1.0
