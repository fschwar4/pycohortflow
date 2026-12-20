# Contributing to pycohortflow

Bug reports, feature ideas, questions and pull requests are all welcome. Everyone taking
part is expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Reporting bugs, requesting features, getting help

All of this goes through [GitHub issues](https://github.com/fschwar4/pycohortflow/issues).
Please search the existing issues first.

- **Bugs:** use the *Bug report* form. It asks for the pycohortflow version, a
  minimal `data` list that shows the problem, and what you expected to see.
- **Features:** use the *Feature request* form. Check the
  [roadmap](https://fschwar4.github.io/pycohortflow/roadmap.html) first: your idea may
  already be planned.
- **Questions:** check the [documentation](https://fschwar4.github.io/pycohortflow/)
  first. If it does not answer your question, open a blank issue.
- **Security problems:** do not open an issue. Report them privately as described in
  the [security policy](SECURITY.md).

## Contributing code

1. Fork the repository and create a branch from `main`.
2. Set up a development environment as described in
   [docs/development.rst](docs/development.rst)
   ([online](https://fschwar4.github.io/pycohortflow/development.html)).
3. Make your change. Add or update tests when behaviour changes.
4. Run the checks that CI runs:

   ```bash
   pytest -v --nbmake
   pre-commit run --all-files
   ```

5. Open a pull request against `main`. Say what changed and why, and link the issue if
   there is one.

### Conventions

- **Commit messages** follow [Conventional Commits](https://www.conventionalcommits.org/):
  `type(scope): subject`, with the types `feat`, `fix`, `docs`, `test`, `refactor`,
  `chore`, `ci`, `build` and `perf`.
- **Changelog:** add an entry to `CHANGELOG.md` under `## [Unreleased]`, using the
  [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) categories.
- **Spelling:** documentation, docstrings and comments use British spelling (colour,
  customise).
- **Linting:** Ruff runs through pre-commit, which pins its version; do not install a
  separate Ruff. To fix and format automatically, run
  `pre-commit run --hook-stage manual ruff-fix --all-files`.
- **Built-in styles** exist twice: `src/pycohortflow/styles/*.toml` (Python package) and
  `docs/_static/styles/*.toml` (Interactive Generator). Keep them identical and change
  both together.
- **Python and JavaScript** share the input format and the TOML style schema. A change
  to how one of them reads input or styles usually needs the same change in the other.
- **Roadmap:** edit `docs/roadmap.rst` only. The roadmap in `README.md` is generated from
  it by a pre-commit hook.
- **Notebooks** are committed without outputs; the `nbstripout` hook removes them.

## Licence

pycohortflow is licensed under the [EUPL-1.2](LICENSE), and contributions to the code
and documentation are accepted under the same licence. The preprint sources in `paper/`
are licensed separately under CC BY 4.0 (see [paper/LICENCE.md](paper/LICENCE.md)).
