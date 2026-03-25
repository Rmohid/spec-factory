"""Tests for the spec-factory CLI module.

Covers type detection, argument parsing, single-file validation,
status command, and end-to-end subprocess invocation.
"""

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from spec_factory.cli import (
    detect_type,
    build_parser,
    _validate_one,
    cmd_status,
)
from tests.conftest import FIXTURES_DIR


# ---------------------------------------------------------------------------
# Fixture paths
# ---------------------------------------------------------------------------

VALID_ADR = os.path.join(FIXTURES_DIR, "decisions", "ADR-001-valid.md")
FAILING_STRUCTURE_ADR = os.path.join(FIXTURES_DIR, "decisions", "ADR-002-failing-structure.md")
FAILING_RIGOR_ADR = os.path.join(FIXTURES_DIR, "decisions", "ADR-003-failing-rigor.md")
VALID_PROPOSAL = os.path.join(FIXTURES_DIR, "proposals", "PROP-001-valid.md")
INVALID_PROPOSAL = os.path.join(FIXTURES_DIR, "proposals", "PROP-002-invalid.md")
VALID_REVIEW = os.path.join(FIXTURES_DIR, "reviews", "REV-001-valid.md")
VALID_BUNDLE = os.path.join(FIXTURES_DIR, "bundles", "BUNDLE-001-valid.md")


# ===================================================================
# detect_type
# ===================================================================

class TestDetectType:
    """Type detection from file paths."""

    def test_adr_from_directory(self):
        assert detect_type("decisions/ADR-001.md") == "adr"

    def test_adr_from_filename_pattern(self):
        assert detect_type("some/path/ADR-042.md") == "adr"

    def test_proposal_from_directory(self):
        assert detect_type("proposals/PROP-001.md") == "proposal"

    def test_proposal_from_filename_pattern(self):
        assert detect_type("other/PROP-007.md") == "proposal"

    def test_review_from_directory(self):
        assert detect_type("reviews/REV-001.md") == "review"

    def test_review_from_filename_pattern(self):
        assert detect_type("deep/nested/REV-123.md") == "review"

    def test_bundle_from_directory(self):
        assert detect_type("bundles/BUNDLE-001.md") == "bundle"

    def test_bundle_from_filename_pattern(self):
        assert detect_type("some/BUNDLE-999.md") == "bundle"

    def test_unknown_file_returns_none(self):
        assert detect_type("random/file.md") is None

    def test_non_matching_in_artifact_dir_still_matches_by_directory(self):
        # Directory-based detection matches even non-pattern filenames
        assert detect_type("decisions/notes.txt") == "adr"

    def test_empty_string_returns_none(self):
        assert detect_type("") is None

    def test_windows_path_separators(self):
        assert detect_type("decisions\\ADR-001.md") == "adr"


# ===================================================================
# build_parser
# ===================================================================

class TestBuildParser:
    """Argument parser construction."""

    def test_parser_exists(self):
        parser = build_parser()
        assert parser is not None
        assert parser.prog == "spec-factory"

    def test_validate_subcommand_present(self):
        parser = build_parser()
        args = parser.parse_args(["validate", "--all"])
        assert args.command == "validate"

    def test_status_subcommand_present(self):
        parser = build_parser()
        args = parser.parse_args(["status"])
        assert args.command == "status"

    def test_audit_subcommand_present(self):
        parser = build_parser()
        args = parser.parse_args(["audit"])
        assert args.command == "audit"

    def test_validate_all_flag(self):
        parser = build_parser()
        args = parser.parse_args(["validate", "--all"])
        assert args.all is True

    def test_validate_changed_flag(self):
        parser = build_parser()
        args = parser.parse_args(["validate", "--changed"])
        assert args.changed is True

    def test_validate_json_flag(self):
        parser = build_parser()
        args = parser.parse_args(["validate", "--json", "--all"])
        assert args.json_output is True

    def test_validate_gate_flag(self):
        parser = build_parser()
        args = parser.parse_args(["validate", "--gate", "3", "--all"])
        assert args.gate == 3

    def test_validate_type_flag(self):
        parser = build_parser()
        args = parser.parse_args(["validate", "--type", "adr", "--all"])
        assert args.type == "adr"

    def test_validate_paths_positional(self):
        parser = build_parser()
        args = parser.parse_args(["validate", "a.md", "b.md"])
        assert args.paths == ["a.md", "b.md"]

    def test_no_subcommand_raises(self):
        parser = build_parser()
        with pytest.raises(SystemExit):
            parser.parse_args([])


# ===================================================================
# _validate_one
# ===================================================================

class TestValidateOne:
    """Single-file validation through the unified entry point."""

    def test_valid_adr_passes(self):
        passed, output = _validate_one(VALID_ADR)
        assert passed is True

    def test_failing_structure_adr_fails(self):
        passed, output = _validate_one(FAILING_STRUCTURE_ADR)
        assert passed is False

    def test_failing_rigor_adr_fails(self):
        passed, output = _validate_one(FAILING_RIGOR_ADR)
        assert passed is False

    def test_valid_proposal_passes(self):
        passed, output = _validate_one(VALID_PROPOSAL)
        assert passed is True
        assert "PASS" in output

    def test_invalid_proposal_fails(self):
        passed, output = _validate_one(INVALID_PROPOSAL)
        assert passed is False

    def test_valid_review_passes(self):
        passed, output = _validate_one(VALID_REVIEW)
        assert passed is True

    def test_valid_bundle_passes(self):
        passed, output = _validate_one(VALID_BUNDLE)
        assert passed is True

    def test_unknown_type_returns_error(self):
        passed, output = _validate_one("/tmp/random_file_that_does_not_exist.md")
        assert passed is False
        assert "cannot detect artifact type" in output

    def test_explicit_unknown_type_fails(self):
        passed, output = _validate_one(VALID_ADR, artifact_type="nonexistent")
        assert passed is False
        assert "unknown artifact type" in output

    def test_json_output_valid_adr(self):
        passed, output = _validate_one(VALID_ADR, json_output=True)
        assert passed is True
        data = json.loads(output)
        assert data["status"] == "PASS"

    def test_json_output_failing_adr(self):
        passed, output = _validate_one(FAILING_STRUCTURE_ADR, json_output=True)
        assert passed is False
        data = json.loads(output)
        assert data["status"] == "FAIL"

    def test_json_output_unknown_type(self, tmp_path):
        bogus = tmp_path / "random.md"
        bogus.write_text("no front matter", encoding="utf-8")
        passed, output = _validate_one(str(bogus))
        assert passed is False

    def test_gate_specific_validation(self):
        passed, output = _validate_one(VALID_ADR, gate=1)
        assert passed is True

    def test_gate_out_of_range(self):
        passed, output = _validate_one(VALID_ADR, gate=99)
        assert passed is False
        assert "out of range" in output

    def test_nonexistent_file_error(self):
        passed, output = _validate_one(
            "/tmp/__does_not_exist_12345__.md", artifact_type="adr"
        )
        assert passed is False


# ===================================================================
# cmd_status
# ===================================================================

class TestCmdStatus:
    """Status subcommand."""

    def test_status_returns_zero(self, tmp_path, monkeypatch):
        """cmd_status returns 0 for any directory structure."""
        monkeypatch.chdir(tmp_path)
        # Create a minimal .git so _find_repo_root works
        (tmp_path / ".git").mkdir()

        parser = build_parser()
        args = parser.parse_args(["status"])
        result = args.func(args)
        assert result == 0

    def test_status_json_returns_zero(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / ".git").mkdir()

        parser = build_parser()
        args = parser.parse_args(["status", "--json"])
        result = args.func(args)
        assert result == 0


# ===================================================================
# End-to-end subprocess tests
# ===================================================================

class TestMainSubprocess:
    """Full CLI invocation via subprocess."""

    def _run(self, *args, cwd=None):
        cmd = [sys.executable, "-m", "spec_factory.cli"] + list(args)
        return subprocess.run(
            cmd, capture_output=True, text=True, timeout=30,
            cwd=cwd or os.path.dirname(FIXTURES_DIR),
        )

    def test_help_exits_zero(self):
        result = self._run("--help")
        assert result.returncode == 0
        assert "spec-factory" in result.stdout

    def test_validate_valid_adr_exits_zero(self):
        result = self._run("validate", VALID_ADR)
        assert result.returncode == 0

    def test_validate_failing_adr_exits_one(self):
        result = self._run("validate", FAILING_STRUCTURE_ADR)
        assert result.returncode == 1

    def test_validate_valid_proposal_exits_zero(self):
        result = self._run("validate", VALID_PROPOSAL)
        assert result.returncode == 0

    def test_validate_invalid_proposal_exits_one(self):
        result = self._run("validate", INVALID_PROPOSAL)
        assert result.returncode == 1

    def test_validate_json_flag_produces_json(self):
        result = self._run("validate", "--json", VALID_ADR)
        assert result.returncode == 0
        data = json.loads(result.stdout)
        assert isinstance(data, list)
        assert data[0]["status"] == "PASS"

    def test_validate_no_paths_exits_two(self):
        result = self._run("validate")
        assert result.returncode == 2

    def test_status_exits_zero(self):
        result = self._run("status", cwd=str(Path(__file__).resolve().parents[2].parent))
        assert result.returncode == 0
