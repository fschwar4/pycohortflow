"""Shared pytest options for the test suite."""

import shutil

import pytest


def pytest_addoption(parser):
    """Register the command-line options used by the test suite."""
    group = parser.getgroup("pycohortflow")
    group.addoption(
        "--require-node",
        action="store_true",
        default=False,
        help=(
            "Fail instead of skip the Python/JavaScript parity tests when "
            "Node.js is not on PATH (set in CI)."
        ),
    )
    group.addoption(
        "--update-baselines",
        action="store_true",
        default=False,
        help=(
            "Rewrite the SVG regression baselines in tests/baselines/ from the "
            "current rendering instead of comparing against them."
        ),
    )


@pytest.fixture(scope="session")
def node_executable(request):
    """Return the path of ``node``; skip (or fail with --require-node) without it."""
    node = shutil.which("node")
    if node is None:
        message = "Node.js (`node`) is not on PATH; the parity tests need it."
        if request.config.getoption("--require-node"):
            pytest.fail(message)
        pytest.skip(message)
    return node
