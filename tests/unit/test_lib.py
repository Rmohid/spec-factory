"""Unit tests for spec_factory.core.lib."""

import os
import re

import pytest

from spec_factory.core.lib import (
    find_section,
    is_placeholder,
    parse_front_matter,
    script_version,
)


# ===================================================================
# parse_front_matter
# ===================================================================


class TestParseFrontMatter:
    """Tests for parse_front_matter()."""

    def test_valid_basic(self):
        content = "---\ntitle: My Spec\nstatus: draft\n---\nBody text here."
        fields, body, errors = parse_front_matter(content)
        assert fields == {"title": "My Spec", "status": "draft"}
        assert body == "Body text here."
        assert errors == []

    def test_valid_multiple_fields(self):
        content = "---\nid: SPEC-001\ntitle: Big Feature\nstatus: approved\ndate: 2025-06-01\n---\n"
        fields, body, errors = parse_front_matter(content)
        assert len(fields) == 4
        assert fields["id"] == "SPEC-001"
        assert fields["date"] == "2025-06-01"
        assert errors == []

    def test_colon_in_value_url(self):
        content = "---\nlink: https://example.com/path?q=1\n---\nBody"
        fields, body, errors = parse_front_matter(content)
        assert fields["link"] == "https://example.com/path?q=1"
        assert errors == []

    def test_colon_in_value_time(self):
        content = "---\ntime: 14:30:00\n---\n"
        fields, body, errors = parse_front_matter(content)
        assert fields["time"] == "14:30:00"

    def test_empty_value(self):
        content = "---\ntitle: \nstatus: draft\n---\n"
        fields, body, errors = parse_front_matter(content)
        assert fields["title"] == ""
        assert fields["status"] == "draft"
        assert errors == []

    def test_double_quoted_value(self):
        content = '---\ntitle: "My Quoted Title"\n---\n'
        fields, body, errors = parse_front_matter(content)
        assert fields["title"] == "My Quoted Title"

    def test_single_quoted_value(self):
        content = "---\ntitle: 'Single Quoted'\n---\n"
        fields, body, errors = parse_front_matter(content)
        assert fields["title"] == "Single Quoted"

    def test_partial_quotes_not_stripped(self):
        """Mismatched quotes should not be stripped."""
        content = '---\ntitle: "Not closed\n---\n'
        fields, body, errors = parse_front_matter(content)
        assert fields["title"] == '"Not closed'

    def test_comments_in_front_matter(self):
        content = "---\n# This is a comment\ntitle: Hello\n---\n"
        fields, body, errors = parse_front_matter(content)
        assert fields == {"title": "Hello"}
        assert errors == []

    def test_blank_lines_in_front_matter(self):
        content = "---\ntitle: Hello\n\nstatus: draft\n---\n"
        fields, body, errors = parse_front_matter(content)
        assert fields == {"title": "Hello", "status": "draft"}
        assert errors == []

    def test_duplicate_keys_warns(self):
        content = "---\ntitle: First\ntitle: Second\n---\n"
        fields, body, errors = parse_front_matter(content)
        # Last value wins
        assert fields["title"] == "Second"
        # Should have a warning about duplicate key
        assert any("duplicate key" in e.lower() for e in errors)

    def test_missing_opening_dashes(self):
        content = "title: Hello\n---\nBody"
        fields, body, errors = parse_front_matter(content)
        assert fields is None
        assert "must start with ---" in errors[0]

    def test_missing_closing_dashes(self):
        content = "---\ntitle: Hello\nNo closing"
        fields, body, errors = parse_front_matter(content)
        assert fields is None
        assert "missing second ---" in errors[0]

    def test_empty_file(self):
        fields, body, errors = parse_front_matter("")
        assert fields is None
        assert len(errors) > 0

    def test_no_front_matter_just_body(self):
        content = "# My Document\n\nSome paragraph text."
        fields, body, errors = parse_front_matter(content)
        assert fields is None
        assert body == content

    def test_malformed_line_no_colon(self):
        content = "---\ntitle: OK\nbrokenline\n---\n"
        fields, body, errors = parse_front_matter(content)
        assert fields is not None
        assert fields["title"] == "OK"
        assert any("malformed" in e.lower() for e in errors)

    def test_empty_key(self):
        content = "---\n: some value\n---\n"
        fields, body, errors = parse_front_matter(content)
        assert any("empty key" in e.lower() for e in errors)

    def test_body_after_front_matter(self):
        content = "---\ntitle: Hi\n---\nLine 1\nLine 2\nLine 3"
        fields, body, errors = parse_front_matter(content)
        assert body == "Line 1\nLine 2\nLine 3"

    def test_whitespace_around_key_value(self):
        content = "---\n  title  :  spaced out  \n---\n"
        fields, body, errors = parse_front_matter(content)
        assert fields["title"] == "spaced out"

    def test_only_front_matter_no_body(self):
        content = "---\ntitle: only\n---\n"
        fields, body, errors = parse_front_matter(content)
        assert fields["title"] == "only"
        assert body == ""

    def test_dashes_inside_body_not_confused(self):
        content = "---\ntitle: Hi\n---\nSome text\n---\nMore text"
        fields, body, errors = parse_front_matter(content)
        # The first --- after opening is the closing delimiter
        assert fields == {"title": "Hi"}
        assert "Some text\n---\nMore text" == body


# ===================================================================
# script_version
# ===================================================================


class TestScriptVersion:
    """Tests for script_version()."""

    def test_real_file_returns_version(self, tmp_path):
        f = tmp_path / "test_script.py"
        f.write_text("print('hello')")
        result = script_version(str(f))
        # Should return either git:<hash> or sha256:<hash>
        assert result.startswith("git:") or result.startswith("sha256:")

    def test_nonexistent_file_returns_unknown(self):
        result = script_version("/nonexistent/path/to/file.py")
        assert result == "unknown"

    def test_version_is_deterministic(self, tmp_path):
        f = tmp_path / "stable.py"
        f.write_text("x = 1")
        v1 = script_version(str(f))
        v2 = script_version(str(f))
        assert v1 == v2

    def test_different_content_different_version(self, tmp_path):
        f = tmp_path / "script.py"
        f.write_text("version 1")
        v1 = script_version(str(f))
        f.write_text("version 2")
        v2 = script_version(str(f))
        assert v1 != v2

    def test_git_prefix_format(self, tmp_repo):
        f = tmp_repo / "tracked.py"
        f.write_text("tracked content")
        result = script_version(str(f))
        # In a git repo, git hash-object should work
        assert result.startswith("git:")
        # Hash portion should be 12 chars
        assert len(result.split(":")[1]) == 12


# ===================================================================
# is_placeholder
# ===================================================================


class TestIsPlaceholder:
    """Tests for is_placeholder()."""

    def test_bracket_placeholder(self):
        assert is_placeholder("[placeholder text]") is True

    def test_bracket_any_content(self):
        assert is_placeholder("[TBD]") is True

    def test_date_placeholder(self):
        assert is_placeholder("YYYY-MM-DD") is True

    def test_normal_value(self):
        assert is_placeholder("My Specification") is False

    def test_actual_date(self):
        assert is_placeholder("2025-06-01") is False

    def test_empty_string(self):
        assert is_placeholder("") is False

    def test_brackets_not_at_start(self):
        assert is_placeholder("some [text] here") is False

    def test_extra_patterns(self):
        custom = [re.compile(r"^REQ-NNN$")]
        assert is_placeholder("REQ-NNN", extra_patterns=custom) is True
        assert is_placeholder("REQ-001", extra_patterns=custom) is False

    def test_extra_patterns_none(self):
        # None extra_patterns should not crash
        assert is_placeholder("normal", extra_patterns=None) is False

    def test_partial_bracket_not_placeholder(self):
        assert is_placeholder("[incomplete") is False


# ===================================================================
# find_section
# ===================================================================


class TestFindSection:
    """Tests for find_section()."""

    def test_section_exists(self):
        body = "## Design\nDesign content here.\nMore content.\n## Testing\nTest content."
        result = find_section(body, "Design")
        assert "Design content here." in result
        assert "More content." in result
        assert "Test content." not in result

    def test_section_not_found(self):
        body = "## Design\nSome content.\n## Testing\nTest content."
        result = find_section(body, "NonExistent")
        assert result == ""

    def test_multiple_sections_returns_only_target(self):
        body = (
            "## Overview\nOverview text.\n"
            "## Design\nDesign text.\n"
            "## Implementation\nImpl text."
        )
        result = find_section(body, "Design")
        assert "Design text." in result
        assert "Overview text." not in result
        assert "Impl text." not in result

    def test_section_with_number_prefix(self):
        body = "## 3. Design\nContent under numbered heading."
        result = find_section(body, "Design")
        assert "Content under numbered heading." in result

    def test_section_at_end_of_document(self):
        body = "## First\nFirst content.\n## Last\nLast content."
        result = find_section(body, "Last")
        assert "Last content." in result

    def test_case_insensitive_match(self):
        body = "## design\nLowercase heading content."
        result = find_section(body, "Design")
        assert "Lowercase heading content." in result

    def test_h3_not_treated_as_boundary(self):
        body = "## Design\nBefore sub.\n### Sub Heading\nAfter sub.\n## Next\n"
        result = find_section(body, "Design")
        assert "Before sub." in result
        assert "Sub Heading" in result
        assert "After sub." in result

    def test_empty_body(self):
        assert find_section("", "Design") == ""

    def test_section_no_content(self):
        body = "## Design\n## Next"
        result = find_section(body, "Design")
        assert result.strip() == ""
