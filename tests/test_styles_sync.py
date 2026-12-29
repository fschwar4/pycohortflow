"""The built-in styles exist twice and must stay byte-identical.

``src/pycohortflow/styles/*.toml`` ships with the Python package;
``docs/_static/styles/*.toml`` is fetched by the Interactive Generator.
If the copies drift, the same ``style=`` name renders differently in
Python and in the browser.
"""

import re
from pathlib import Path

import pytest

from pycohortflow.cfd_util import _BUILTIN_STYLES

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_STYLES = ROOT / "src" / "pycohortflow" / "styles"
GENERATOR_STYLES = ROOT / "docs" / "_static" / "styles"
GENERATOR_CONFIG_JS = ROOT / "docs" / "_static" / "js" / "config.js"


def test_same_style_files_in_both_places():
    """Verify both folders hold the same set of TOML files."""
    package = sorted(p.name for p in PACKAGE_STYLES.glob("*.toml"))
    generator = sorted(p.name for p in GENERATOR_STYLES.glob("*.toml"))
    assert package == generator


def test_every_builtin_style_has_a_file():
    """Verify each name in ``_BUILTIN_STYLES`` points to an existing file."""
    package = {p.name for p in PACKAGE_STYLES.glob("*.toml")}
    assert set(_BUILTIN_STYLES.values()) <= package


def test_generator_maps_the_same_style_names():
    """Verify ``BUILTIN_STYLES`` in config.js maps each name to the same file.

    Read from the source text, so this check needs no JavaScript runtime.
    """
    source = GENERATOR_CONFIG_JS.read_text(encoding="utf-8")
    block = re.search(r"const BUILTIN_STYLES = \{(.*?)\};", source, re.DOTALL)
    assert block, "BUILTIN_STYLES not found in docs/_static/js/config.js"
    generator = dict(re.findall(r'(\w+):\s*"styles/([^"]+)"', block.group(1)))
    assert generator == _BUILTIN_STYLES


@pytest.mark.parametrize("filename", sorted(_BUILTIN_STYLES.values()))
def test_style_copies_identical(filename):
    """Verify the package and generator copies of a style are byte-identical."""
    package = (PACKAGE_STYLES / filename).read_bytes()
    generator = (GENERATOR_STYLES / filename).read_bytes()
    assert package == generator, (
        f"{filename} differs between src/pycohortflow/styles/ and "
        "docs/_static/styles/; change both copies together."
    )
