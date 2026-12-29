.. image:: _static/logo_wide.svg
  :alt: pycohortflow logo
  :align: right
  :width: 35%

pycohortflow
=============


**Lightweight cohort flow diagrams built on Matplotlib.**

``pycohortflow`` lets you turn a plain Python list into a publication-ready
vertical flow chart in a single function call.  Colours, fonts, spacing,
and box geometry are fully customisable through TOML configuration files.

**Don't want to install anything?** Use the
:doc:`Interactive Generator <generator>` to **build diagrams directly in
your browser** and export them as SVG, PNG or PDF.

.. raw:: html

   <div class="toctree-grid">
     <div class="card card-wide card-centered">
       <h3>Interactive Generator</h3>
       <ul>
         <li><a href="generator.html">Try it in the browser</a> — build diagrams without installing Python</li>
       </ul>
     </div>
   </div>

.. raw:: html

   <p class="index-previews" align="center">
     <a href="getting_started.html#choosing-a-built-in-style">
       <img src="_static/clinical_flow_chart_colorful.png" alt="colorful style preview" width="35%" />
     </a>
     <a href="getting_started.html#choosing-a-built-in-style">
       <img src="_static/clinical_flow_chart_minimal_white.png" alt="minimal white style preview" width="35%" />
     </a>
   </p>

Quickstart
----------

.. code-block:: python

   from pycohortflow import plot_cfd

   data = [
       {"heading": "Registered", "N": 350},
       {"heading": "Screened", "N": 150,
        "exclusion_description": "Not eligible"},
       {"heading": "Analysed", "N": 120,
        "exclusion_description": "Lost to follow-up"},
   ]

   fig, ax = plot_cfd(data, figure_title="My Study")

.. raw:: html

   <div class="toctree-grid">
     <div class="card">
       <h3>Documentation</h3>
       <ul>
         <li><a href="getting_started.html">Getting Started</a> — installation, quick example, data format</li>
         <li><a href="customise.html">Customise</a> — built-in styles, TOML configuration, overrides</li>
         <li><a href="development.html">Development</a> — local setup, testing, deployment</li>
       </ul>
     </div>
     <div class="card">
       <h3>Python API</h3>
       <ul>
         <li><a href="api.html">Python API</a> — full API documentation</li>
         <li><a href="api_cfd.html">cfd — Plotting</a> — <code>plot_cfd</code></li>
         <li><a href="api_cfd_util.html">cfd_util — Utilities</a> — colours, config, helpers</li>
       </ul>
     </div>
   </div>

.. _citing-pycohortflow:

Citing pycohortflow
-------------------

If you use ``pycohortflow`` in your work, please cite **both** the
descriptive paper *and* the specific software version you used.  The
two serve different purposes:

- **Paper** — describes the methodology, design rationale, and
  intended use cases. Cite this so readers can find and understand
  what ``pycohortflow`` is:

  Schwarz, F. (2026). *pycohortflow: Lightweight, customisable cohort
  flow diagrams in Python and JavaScript.* MetaArXiv.
  https://doi.org/10.31222/osf.io/ncya2_v1

- **Software version** — pins the exact code that produced your
  figures. Cite this so readers can reproduce your analysis. The
  Zenodo link below is the **concept DOI**, which always resolves to
  the latest archived version; from there, open the *Versions* panel
  and pick the version DOI that matches the release you actually used:

  Schwarz, Friedrich. *Pycohortflow.* Zenodo, 2026.
  https://doi.org/10.5281/zenodo.20052730

Published studies that used the package are listed under
:doc:`publications`.

Example
~~~~~~~

A sentence for the methods section, with both references in Vancouver
style as used by BMC and many medical journals (adapt them to your
journal's reference style):

   The patient flow diagram (Fig. 1) was created with pycohortflow,
   version 0.3.0 [23, 24].

23. Schwarz F. pycohortflow: lightweight, customisable cohort flow
    diagrams in Python and JavaScript. MetaArXiv [Preprint]. 2026.
    https://doi.org/10.31222/osf.io/ncya2_v1.
24. Schwarz F. pycohortflow (version 0.3.0). Zenodo. 2026.
    https://doi.org/10.5281/zenodo.25747507.

.. _version-dois:

Version DOIs
~~~~~~~~~~~~

.. list-table::
   :header-rows: 1

   * - Version
     - DOI
   * - 0.3.0
     - https://doi.org/10.5281/zenodo.25747507
   * - 0.2.0
     - https://doi.org/10.5281/zenodo.24544819
   * - 0.1.4
     - https://doi.org/10.5281/zenodo.20058123
   * - 0.1.3
     - https://doi.org/10.5281/zenodo.20052731
   * - 0.1.0–0.1.2
     - none: cite the concept DOI
       https://doi.org/10.5281/zenodo.20052730 and name the version in
       the text

``pycohortflow.__version__`` shows the version you have installed.

Getting the citation counted
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

- Put both DOIs in the reference list, not only in the text, a figure
  legend or the supplement. Citation indexes such as Crossref, OpenAlex
  and Google Scholar, and the citation count on Zenodo, take citations
  from the reference list; a DOI given elsewhere is usually missed.
- If the diagram appears only in the supplement, still cite the package
  in the methods section of the main text.
- When checking the proofs, make sure the DOIs are still in the
  references.

.. toctree::
   :maxdepth: 3
   :hidden:

   Getting Started <getting_started>

.. toctree::
   :maxdepth: 3
   :caption: Documentation
   :hidden:

   documentation

.. toctree::
   :maxdepth: 1
   :caption: Tools
   :hidden:

   generator

.. toctree::
   :maxdepth: 3
   :caption: Python API
   :hidden:

   api

.. toctree::
   :maxdepth: 1
   :caption: Project
   :hidden:

   roadmap
   publications
