"""Shared fixtures for spec-factory unit tests.

Provides direct imports of core modules and common fixture helpers
for writing deterministic, isolated tests.
"""

import os
import subprocess

import pytest

# Module imports for tests
from spec_factory.core import lib as lib_mod
from spec_factory.core import engine as engine_mod
from spec_factory.core import check_helpers as helpers_mod
from spec_factory.core.audit import audit as audit_mod


# ---------------------------------------------------------------------------
# Project paths
# ---------------------------------------------------------------------------

FIXTURES_DIR = os.path.join(os.path.dirname(__file__), "fixtures")


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def write_file(tmp_path):
    """Helper to write content to a file under tmp_path."""
    def _write(relative_path, content):
        path = tmp_path / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return str(path)
    return _write


@pytest.fixture
def tmp_repo(tmp_path):
    """Create a minimal git repo for tests that need one."""
    subprocess.run(["git", "init", str(tmp_path)], capture_output=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "user.email", "test@test.com"],
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "user.name", "Test"],
        capture_output=True,
    )
    # Create initial commit so HEAD exists
    marker = tmp_path / ".gitkeep"
    marker.write_text("")
    subprocess.run(
        ["git", "-C", str(tmp_path), "add", "."],
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(tmp_path), "commit", "-m", "init"],
        capture_output=True,
    )
    return tmp_path
