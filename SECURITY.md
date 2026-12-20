# Security policy

## Supported versions

pycohortflow is in the 0.x series. Security fixes go into the latest release
only, so please check that the problem still occurs there.

## Reporting a vulnerability

Please do not report security problems in a public issue. Instead:

- [report it privately on GitHub](https://github.com/fschwar4/pycohortflow/security/advisories/new),
  or
- email the maintainer, Friedrich Schwarz, at
  [friedrich.schwarz@uni-goettingen.de](mailto:friedrich.schwarz@uni-goettingen.de).

Include the version (for the Interactive Generator: "generator" and the date),
what an attacker could do, and the steps or input file to reproduce it.

## What happens next

You will get a reply within 14 days. If the problem is confirmed, the fix is
released as a patch version, a GitHub security advisory is published, and you
are credited unless you prefer not to be.

## Scope

- Python package: reading cohort data and TOML style files, and writing files
  with `export`.
- Interactive Generator: runs entirely in the browser; your cohort data is not
  sent to any server. This includes the bundled jsPDF library.
- Not in scope: problems in dependencies such as Matplotlib (please report them
  upstream), and wrong numbers or layout in a diagram (please open a normal bug
  report).
