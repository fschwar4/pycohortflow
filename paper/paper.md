---
title: "pycohortflow: Lightweight, customisable cohort flow diagrams in Python and JavaScript"
subtitle: "Version 0.3.0"

date: "today"
date-format: "DD.MM.YYYY"

author:
  - name: Friedrich Schwarz
    orcid: 0009-0001-1167-8365
    corresponding: true
    email: friedrich.schwarz@uni-goettingen.de
    affiliations:
      - id: aff1
        name: "University of Göttingen"
        department: "Göttingen Campus Institute for Dynamics of Biological Networks (CIDBN)"
        city: "Göttingen"
        country: "Germany"
      - id: aff2
        name: "Max Planck Institute for Dynamics and Self-Organization"
        city: "Göttingen"
        country: "Germany"

keywords:
  - Python
  - JavaScript
  - Matplotlib
  - cohort flow diagram
  - clinical research
  - epidemiology
  - reporting guidelines
  - CONSORT
  - STROBE
  - PRISMA
  - TRIPOD

abstract: |
  Flow diagrams are widely recommended to support transparent reporting of participant or record flow. However, they are frequently omitted, incompletely reported, or generated manually in ways that separate the figure from the analysis code and increase the risk of transcription errors, arithmetic inconsistencies, and outdated counts. `pycohortflow` addresses this narrow but common problem by generating cohort flow diagrams from structured input within Python analysis workflows, making figures easier to reproduce, review, and update. A companion browser-based JavaScript generator allows collaborators to inspect, adjust, or export diagrams directly in the browser, without local software setup. This makes the same structured diagram model usable in both scripted analyses and collaborative manuscript preparation, bridging reproducibility and interdisciplinary accessibility.


bibliography: paper.bib
csl: nature.csl                            
link-citations: true
citations-hover: true

format:
  arxiv-pdf:
    keep-tex: true
    linenumbers: false
    doublespacing: false
    runninghead: "pycohortflow technical description"
    include-in-header:
      text: |
        \usepackage{eso-pic}
        \usepackage{multicol}
        \setlength{\columnsep}{0.3in}
        \usepackage{graphicx}
        \AtBeginDocument{%
          \rhead{\scshape \runninghead\ -\ v0.3.0}
          \AddToShipoutPictureBG*{%
            \AtPageUpperLeft{%
              \put(75,-70){\includegraphics[width=8cm]{../docs/_static/logo_wide.png}}%
            }%
          }%
        }
    # Two columns for the text; title, abstract and keywords span the page.
    include-before-body:
      text: \raggedcolumns\begin{multicols}{2}
    include-after-body:
      text: \end{multicols}
  arxiv-html: default

execute:
  echo: false
  warning: false
---

# Summary

`pycohortflow` is a lightweight Python package for generating publication-ready cohort flow diagrams from a declarative description of cohort selection and analysis steps. These diagrams are commonly used in clinical, epidemiological, and translational research to show how an initial population or record set changes during screening, eligibility assessment, exclusion, follow-up, and final analysis.

The package provides two complementary routes to the same figure type: a Python interface intended for reproducible analysis workflows and a browser-based interactive JavaScript implementation as a no-code option. The Python package supports both explicit and programmatic (stepwise, during an analysis run) construction of the diagram. By coupling the figure to the analysis code that produced the counts, the package reduces a recurring source of manual transcription and arithmetic errors.
The JavaScript implementation lets collaborators who do not use Python enter or edit the same diagram information and export figures without installing software. Both back-ends share the same content and configuration schemas, so a diagram designed in the browser can be re-created from a Python script and vice versa. 

The current release is scoped to single-column, monotonically non-increasing cohort pipelines, which are common in single-centre observational studies, case series, and small clinical studies.

# Statement of need
Flow diagrams provide a compact visual summary for readers, peer reviewers, and editors to assess the two main threats to the internal validity of clinical and observational research: selection bias and attrition bias. Reporting guidelines for several biomedical study designs emphasise transparent reporting of participant or record flow. CONSORT 2025 includes a flow diagram for randomised controlled trials (RCTs) [@Hopewell2025; @Hopewell2025EE], PRISMA 2020 provides flow diagrams for systematic reviews
and meta-analyses [@Page2021], and STROBE recommends reporting numbers at each stage and considering a flow diagram for observational studies [@vonElm2007]. Prediction-model reporting guidance such as TRIPOD+AI also reflects the broader need to make data sources, participant selection, and analytic populations transparent [@Collins2024]. An overview of these guidelines and their flow diagrams is given by Ferreira and Patino [@Ferreira2021].

Despite this near-universal recommendation, compliance with the flow-diagram reporting remains poor in practice. An audit of randomised trial reports found that only 56% of 469 primary reports included a CONSORT flow diagram [@Hopewell2011]. Additional audits across pharmacology, infectious-disease, and early-phase oncology trials report that a substantial fraction of published RCTs either omit the flow diagram entirely or fail to report key items such as reasons for exclusion at allocation or for loss to follow-up [@Shaikh2019; @Godwin2015; @Alger2023].

In practice, such diagrams are often drawn manually in slide editors or vector-graphics software. Manual drawing is flexible but time-consuming, and it separates the figure from the analysis that produced the counts. This can introduce transcription errors, arithmetic inconsistencies, and outdated figures when cohort definitions or analysis code change. These risks are especially relevant in small single-centre or clinician-led projects, where authors may lack dedicated statistical or design support and work under time constraints.

`pycohortflow` addresses this narrow but frequent problem in two ways. In Python-based projects, the cohort flow diagram can become data-driven: the same scripts or notebooks that compute cohort counts can construct the diagram input, making the figure easier to reproduce, review, and update. While R retains a strong base in clinical-trial biostatistics, Python is widely used in data science, AI, and biomedical machine-learning workflows [@StackOverflow2025]. However, few Python tools focus on small, publication-oriented cohort attrition diagrams generated from already-computed counts.

`pycohortflow` integrates natively with the common Python ecosystem (Jupyter notebooks, Matplotlib subplot composition, standard image-format export) so that this gap can be closed inside the existing analysis script.

At the same time, the JavaScript generator provides a no-installation route for physicians, clinical collaborators, and manuscript authors who need to inspect, adjust, or export the figure without writing code.

As clinicians and researchers increasingly use large language models (LLMs) to build analysis workflows and figures, small, well-tested packages gain value as building blocks that replace bespoke plotting code for every study. The package's clear input schema, internal checks, automatic exclusion arithmetic, and externalised TOML styling are designed to provide an unambiguous API.
 
# State of the field
The space of code-driven flow-diagram tools is dominated by R packages, each making different trade-offs. `consort` [@Dayim2026] and `ggconsort` [@Gerke2021] target CONSORT RCT diagrams; `flowchart` [@Satorra2026] constructs diagrams directly from a `data.frame` using a tidyverse pipe; `PRISMA2020` [@Haddaway2022] specialises in PRISMA two-column diagrams and exposes an interactive Shiny app. 

In Python, `equiflow` is the closest existing package, but its emphasis is different: it is designed to generate equity-focused cohort selection flow diagrams and to quantify compositional shifts across exclusion steps [@Ellen2026]. This is useful for auditing selection bias in machine-learning and clinical datasets. A separate package was preferred over extending `equiflow` because the two differ at their core: `equiflow` works on patient-level data and uses Graphviz for its layout, whereas `pycohortflow` starts from already-computed counts and uses its own layout, drawn with Matplotlib in Python and as SVG in the browser.

Beyond these domain-specific tools, researchers commonly fall back to general-purpose diagram engines such as Graphviz or `DiagrammeR` [@IannoneDiagrammeR] or to slide editors such as PowerPoint, draw.io, or Inkscape, all of which require non-trivial layout work and are difficult to reproduce across revisions.

`pycohortflow` is therefore complementary to existing tools. Compared with general diagram engines, it encodes cohort-flow assumptions directly: ordered steps, monotonically non-increasing counts, automatic exclusion arithmetic, and consistent placement of exclusion annotations. Compared with manual drawing, it makes the diagram input inspectable, version-controllable, and reproducible. The package does not aim to replace tools for multi-arm CONSORT diagrams, PRISMA source tracking, or general graph layout.

# Software design
`pycohortflow` is a small two-runtime (Python, JavaScript) utility built around a single declarative input (an ordered list of cohort steps) and a strict separation between the *content layer* (which steps, with what counts and labels) and the *style layer* (TOML files that control colours, spacing, typography, and box geometry). The same input format and the same TOML schema drive both runtimes, so a diagram designed in either can be re-created in the other with the same boxes, counts, text, and colours; fonts, proportions, and text placement follow each runtime's renderer.

::: {#fig-styles layout-ncol=3 fig-env="figure*"}
![`white`](../docs/_static/clinical_flow_chart_white.png){#fig-white}

![`colorful`](../docs/_static/clinical_flow_chart_colorful.png){#fig-colorful}

![`minimal`](../docs/_static/clinical_flow_chart_minimal_white.png){#fig-minimal}

The three built-in TOML styles applied to the same example cohort. The same style files drive Python and the in-browser JavaScript generator.
:::

The Python package exposes a single high-level function, `plot_cfd()`, which takes the cohort list, computes exclusion counts at each transition, validates that participant totals are monotonically non-increasing, and renders the diagram onto a Matplotlib `Axes`. 
Because it draws onto a Matplotlib Axes object, the diagram can be embedded directly into multi-panel publication figures via `plot_cfd(data, ax=axes[i])` and saved in any Matplotlib-supported format (PNG, SVG, PDF, EPS, …). A complementary `export()` helper and the convenience wrapper `plot_and_export()` emit a paste-ready `cohort.json` and `style.toml` pair, so a figure produced inside an analysis pipeline can be adjusted or re-rendered in the browser without re-running Python.

A JavaScript port of the layout algorithm ships embedded in the Sphinx documentation as an in-browser interactive generator, allowing collaborators without a Python environment to assemble, edit, and export diagrams. Rendering uses native SVG; PNG and PDF export are implemented client-side (PDF via the jsPDF library), so no server component, no account, and no local installation are required.

Styling is externalised. Three built-in TOML styles (`white`, `colorful`, `minimal`; @fig-styles) cover common publication needs. User TOML files can override individual parameters on top of a base style, and per-node fields allow exceptional overrides for individual boxes (for example, a non-default colour for the last node).

The package is implemented in pure Python with `matplotlib` and `tomli-w` as runtime dependencies (plus `tomli` on Python < 3.11). The package is tested via a unit-test suite and an end-to-end notebook test executed via `nbmake`, which re-renders the example cohort with all built-in styles on every CI run. Automated tests also compare the Python and JavaScript renderings and check the built-in styles against stored SVG baselines. The package is distributed through PyPI under the [EUPL-1.2 licence](https://interoperable-europe.ec.europa.eu/collection/eupl/eupl-text-eupl-12). Releases are archived on Zenodo with version-specific DOIs, and a `CITATION.cff` file provides a structured citation. The accompanying preprint is published on [OSF MetaArXiv](https://osf.io/ncya2).

# Research impact statement
`pycohortflow` turns cohort flow diagrams from manually edited figures into reproducible outputs of an analysis workflow. This is relevant to research fields in which participant flow, attrition, eligibility, and analytic-sample definition are central to interpretation.
The browser-based generator additionally lowers the entry barrier for clinical collaborators without a Python toolchain or coding background.

The project is at an early stage, but it is publicly available, documented, and installable from PyPI. The software has been used to create the patient-selection flow diagram of a published European multicentre registry analysis [@Simon2026], which cites it as version 0.1.2; the author is a co-author of that study. Further manuscripts using the software are under review or in preparation; published uses are listed in the [documentation](https://fschwar4.github.io/pycohortflow/publications.html) and updated as they appear.

# Acknowledgements

The author thanks the developers and maintainers of the open-source software on which `pycohortflow` depends — in particular Matplotlib [@Hunter2007] for the Python rendering back-end, the `tomli` / `tomli-w` projects for TOML parsing and serialisation, jsPDF [@jsPDF] for client-side PDF export in the browser-based interactive generator, and the wider Python and JavaScript open-source ecosystems. The author also thanks clinical and scientific collaborators whose manuscript workflows motivated the package design.

# AI usage disclosure

Generative AI tools were used during the development of this software and the preparation of
this manuscript. All AI-assisted outputs were reviewed, edited, and validated by the human
author, who made all core design decisions.

*Software Development*: Opus 4.6, 4.7, 5.5 and 5.6 for coding, tests and code review assistance.  
*Documentation*: Opus 4.6, 4.7, 5.5 and 5.6 for initial drafts and layout formatting.  
*Paper Authoring*: Opus 4.7 and ChatGPT 5.5 for spelling, grammar and overall reading flow improvements; Opus 5.5 and Opus 5.6 for checking references and claims, drafting individual sentences and shortening the text.  
*Human Oversight*: The author made all architectural and design decisions for the software,
determined the scientific content and framing of the paper, and reviewed and validated all
AI-assisted outputs before inclusion. No AI-generated code or text was included without human
verification and editing.

# Availability
Source code: [github.com/fschwar4/pycohortflow](https://github.com/fschwar4/pycohortflow)  
Documentation: [fschwar4.github.io/pycohortflow](https://fschwar4.github.io/pycohortflow/)  
Interactive browser generator:  
[fschwar4.github.io/pycohortflow/generator.html](https://fschwar4.github.io/pycohortflow/generator.html)  
Python package (PyPI): [pypi.org/project/pycohortflow](https://pypi.org/project/pycohortflow/)  
Zenodo concept DOI: [10.5281/zenodo.20052730](https://doi.org/10.5281/zenodo.20052730)  
OSF preprint (latest version): [osf.io/ncya2](https://osf.io/ncya2)

# References

::: {#refs}
:::