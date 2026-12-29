Getting Started
===============

Installation
------------

Install from PyPI with pip:

.. code-block:: bash

   pip install pycohortflow

pip installs the runtime dependencies automatically: **Matplotlib**
(>= 3.5) for drawing and the lightweight ``tomli-w`` (>= 1.0), which
writes the TOML style files of ``pycohortflow.export()``.  On Python
versions before 3.11, ``tomli`` is pulled in as well so that TOML
configuration files can be read (3.11+ uses the standard-library
``tomllib``).

Quick Example
-------------

Create a Python script or Jupyter notebook and paste the following:

.. code-block:: python

   from pycohortflow import plot_cfd
   import matplotlib.pyplot as plt

   cohort_data = [
       {
           "heading": "Registered Patients",
           "description": "Total patients registered in database",
           "N": 350,
       },
       {
           "heading": "Screening",
           "description": "Underwent initial screening",
           "N": 150,
           "exclusion_description": "Did not meet inclusion criteria",
       },
       {
           "heading": "Eligible",
           "description": "Medically cleared for procedure",
           "N": 120,
           "exclusion_description": "Declined to participate / Lost to follow-up",
       },
       {
           "heading": "Final Analysis",
           "N": 115,
           "exclusion_description": "Data incomplete",
       },
   ]

   fig, ax = plot_cfd(
       cohort_data,
       figure_title="Clinical Cohort Flow Diagram",
   )
   plt.show()

This produces a vertical flow chart with automatic exclusion counts and
connecting arrows.  The default ``"white"`` style renders clean white boxes:

.. figure:: _static/clinical_flow_chart_white.png
   :alt: White style cohort flow diagram
   :width: 80%
   :align: center

   Output using the default ``style="white"``.

Choosing a Built-in Style
--------------------------

Three styles are bundled with the package:

.. code-block:: python

   # Clean white boxes (default)
   fig, ax = plot_cfd(cohort_data, style="white")

   # Pastel gradient backgrounds
   fig, ax = plot_cfd(cohort_data, style="colorful")

   # Minimal: white boxes, normal-weight headings, italic side text
   # in place of an exclusion box.  Use per-node ``"color"`` and
   # ``"heading_fontweight": "bold"`` overrides to highlight the
   # first and last steps.
   fig, ax = plot_cfd(cohort_data, style="minimal")

   # Transparent figure background (useful for slides or posters)
   fig, ax = plot_cfd(cohort_data, transparent=True)

The ``"colorful"`` style applies pastel gradients to all boxes:

.. figure:: _static/clinical_flow_chart_colorful.png
   :alt: Colorful style cohort flow diagram
   :width: 80%
   :align: center

   Output using ``style="colorful"``.

The ``"minimal"`` style replaces the side-card exclusion box with
italic side text and uses normal-weight headings by default.  Per-node
``"color"`` and ``"heading_fontweight"`` overrides let you either
highlight just the start and end nodes (white middle nodes) or fill
every node with a pastel gradient that mirrors the ``colorful``
style:

.. raw:: html

   <div class="side-by-side">

.. figure:: _static/clinical_flow_chart_minimal_colorful.png
   :alt: Minimal style with colorful per-node gradient
   :width: 100%

   ``style="minimal"`` with a per-node pastel gradient.

.. figure:: _static/clinical_flow_chart_minimal_white.png
   :alt: Minimal style with all-white nodes
   :width: 100%

   ``style="minimal"`` with all-white nodes.

.. raw:: html

   </div>

Drawing into an Existing Axes
------------------------------

If you want to embed a flow chart inside a subplot layout, pass an
existing Matplotlib axes via the ``ax`` parameter.  The function will
draw into that axes instead of creating a new figure:

.. code-block:: python

   import matplotlib.pyplot as plt
   from pycohortflow import plot_cfd

   fig, axes = plt.subplots(1, 2, figsize=(20, 8))

   plot_cfd(cohort_data, ax=axes[0], figure_title="White")
   plot_cfd(cohort_data, ax=axes[1], style="colorful",
                            figure_title="Colorful")

   plt.tight_layout()
   plt.show()

When ``ax`` is provided the returned tuple is ``(ax.figure, ax)``, so the
caller keeps full control over the figure.

Saving to Disk
--------------

Pass ``save_dir``, ``img_name``, and optionally ``save_format`` to write
the figure directly:

.. code-block:: python

   fig, ax = plot_cfd(
       cohort_data,
       save_dir="output",
       img_name="my_flow_chart",
       save_format=["png", "svg", "pdf"],
       figure_title="My Study",
   )

Each format is written as a separate file inside the ``output/`` directory.

Supported Export Formats
^^^^^^^^^^^^^^^^^^^^^^^^

Matplotlib supports many output formats.  The most common ones are:

.. list-table::
   :header-rows: 1
   :widths: 15 20 65

   * - Format
     - Extension
     - Notes
   * - **PNG**
     - ``.png``
     - Raster image, best for on-screen viewing and web use.
   * - **SVG**
     - ``.svg``
     - Scalable vector graphic, ideal for publications and web embedding.
   * - **PDF**
     - ``.pdf``
     - Vector format, commonly used for LaTeX / print workflows.
   * - **PS**
     - ``.ps``
     - PostScript, for legacy print pipelines.
   * - **EPS**
     - ``.eps``
     - Encapsulated PostScript, often required by journal submissions.
   * - **JPEG**
     - ``.jpg`` / ``.jpeg``
     - Lossy raster format (not recommended for diagrams).
   * - **TIFF**
     - ``.tif`` / ``.tiff``
     - High-quality raster, sometimes required by publishers.
   * - **WebP**
     - ``.webp``
     - Modern web raster format (requires Pillow).
   * - **PGF**
     - ``.pgf``
     - PGF/TikZ vector format for direct LaTeX inclusion.
   * - **Raw / RGBA**
     - ``.raw`` / ``.rgba``
     - Uncompressed pixel data.

Pass any of these as a string or list to ``save_format``:

.. code-block:: python

   save_format=["png", "svg", "pdf", "eps", "tiff"]

Data Format
-----------

Every element in the ``data`` list is a dictionary with the following keys:

.. list-table::
   :header-rows: 1
   :widths: 25 10 65

   * - Key
     - Required
     - Description
   * - ``N``
     - Yes
     - Number of remaining participants at this step.
   * - ``heading``
     - No
     - Title displayed inside the box (defaults to ``"Step <i>"``).
   * - ``description``
     - No
     - Additional body text rendered below the title.
   * - ``exclusion_description``
     - No
     - Label for the exclusion side-box (defaults to ``"Excluded"``;
       ``""`` shows only the count).  With ``exclusion_reasons`` it is
       the heading of the reason list.
   * - ``exclusion_reasons``
     - No
     - List of ``{"label": str, "n": int}`` entries, one per reason for
       the exclusion.  The counts must add up to the exclusion — see
       `Structured Exclusion Reasons`_.
   * - ``color``
     - No
     - Override colour for this node (hex string or Matplotlib colour name).
   * - ``exclusion_color``
     - No
     - Override colour for the exclusion box.

The ``N`` values must be **non-increasing** — each step should have the
same or fewer participants than the previous one.

.. _exclusion-reasons:

Structured Exclusion Reasons
----------------------------

``pycohortflow`` computes each exclusion count from the ``N`` values, but
``exclusion_description`` is free text: counts per reason typed into it,
such as ``"Declined (n = 12)"``, are not checked.  With
``exclusion_reasons`` the reasons are data.  Each entry has a ``label``
and a count ``n``; the diagram shows every reason with its count, and
the counts must add up to the computed exclusion (previous ``N`` minus
``N``):

.. code-block:: python

   cohort_data = [
       {
           "heading": "Registered Patients",
           "description": "Total patients registered in database",
           "N": 350,
       },
       {
           "heading": "Screening",
           "description": "Underwent initial screening",
           "N": 150,
           "exclusion_reasons": [
               {"label": "Did not meet inclusion criteria", "n": 172},
               {"label": "Duplicate record", "n": 25},
               {"label": "Reason not recorded", "n": 3},
           ],
       },
       {
           "heading": "Eligible",
           "description": "Medically cleared for procedure",
           "N": 120,
           "exclusion_description": "Did not proceed",
           "exclusion_reasons": [
               {"label": "Declined to participate", "n": 20},
               {"label": "Lost to follow-up", "n": 10},
           ],
       },
       {
           "heading": "Final Analysis",
           "N": 115,
           "exclusion_description": "Data incomplete",
       },
   ]

   fig, ax = plot_cfd(cohort_data, style="white")

.. raw:: html

   <div class="side-by-side">

.. figure:: _static/clinical_flow_chart_reasons_white.png
   :alt: White style with structured exclusion reasons
   :width: 100%

   ``style="white"``: the reasons inside the exclusion box.

.. figure:: _static/clinical_flow_chart_reasons_minimal.png
   :alt: Minimal style with structured exclusion reasons
   :width: 100%

   ``style="minimal"``: the reasons in the side text.

.. raw:: html

   </div>

**Layout.**  The exclusion label (``exclusion_description``, or
``"Excluded"`` when it is missing) becomes the heading of the list and
carries the total, e.g. ``Excluded (n = 200)``.  Each reason follows as a
bullet with its own count; a long label wraps under its bullet.  The
``white`` and ``colorful`` styles left-align the list inside the exclusion
box; the ``minimal`` style shows it as side text.  Nodes without
``exclusion_reasons`` keep the free-text layout, so both kinds can be
mixed in one diagram.

**Rules.**  :func:`~pycohortflow.plot_cfd` raises an error, and the
:doc:`Interactive Generator <generator>` shows the same message, when:

* the counts do not add up to the exclusion (``ValueError``).  No
  unspecified remainder is allowed: if the reason is unknown for some
  participants, list them as a reason of their own, e.g.
  ``{"label": "Reason not recorded", "n": 3}``.  The diagram then shows
  how many reasons are missing instead of hiding the gap, and the error
  message names the missing count;
* the counts add up to more than the exclusion (``ValueError``).  Each
  excluded participant counts under exactly one reason.  If the criteria
  overlap (one participant fails several), count each participant under
  one primary reason, or describe the overlap in
  ``exclusion_description`` and leave out ``exclusion_reasons``;
* the first node has reasons (``ValueError``): it has no exclusion;
* the value is not a list of dicts, a ``label`` is not a non-empty
  string, or ``n`` is not a non-negative number (``TypeError``, or
  ``ValueError`` for a blank label or a negative count).

An empty list counts as no reasons.  Decimal counts, for example of a
weighted cohort, may differ from the exclusion by floating-point noise.
NumPy integers are accepted as counts, so a tally from pandas can be used
directly:

.. code-block:: python

   counts = screening_log["exclusion_reason"].value_counts()
   node["exclusion_reasons"] = [{"label": k, "n": n} for k, n in counts.items()]

:func:`~pycohortflow.export` and :func:`~pycohortflow.plot_and_export` copy
``exclusion_reasons`` into the ``.bundle.json`` and ``.cohort.json`` files
unchanged; the Interactive Generator reads it and applies the same checks.

Next Steps
----------

* Customise the visual appearance using a TOML file — see :doc:`customise`.
* Explore the full Python API — see :doc:`api`.
* Build diagrams without installing Python — try the :doc:`Interactive Generator <generator>`.
