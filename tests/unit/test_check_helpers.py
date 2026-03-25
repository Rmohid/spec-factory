"""Unit tests for spec_factory.core.check_helpers."""

import os
import re

import pytest

from spec_factory.core.check_helpers import (
    check_cross_references,
    check_enum_field,
    check_id_format,
    check_no_placeholders,
    check_no_subjective_language,
    check_no_todo_markers,
    check_required_fields,
    check_section_exists,
    check_table_has_rows,
)


# ===================================================================
# check_required_fields
# ===================================================================


class TestCheckRequiredFields:
    """Tests for check_required_fields()."""

    def test_all_present(self):
        fields = {"title": "My Spec", "status": "draft", "date": "2025-01-01"}
        results = check_required_fields(fields, ["title", "status", "date"])
        assert all(r.passed for r in results)
        assert len(results) == 3

    def test_some_missing(self):
        fields = {"title": "My Spec"}
        results = check_required_fields(fields, ["title", "status"])
        passed = [r for r in results if r.passed]
        failed = [r for r in results if not r.passed]
        assert len(passed) == 1
        assert len(failed) == 1
        assert "status" in failed[0].message

    def test_all_missing(self):
        results = check_required_fields({}, ["title", "status"])
        assert all(not r.passed for r in results)

    def test_empty_field_fails(self):
        fields = {"title": "", "status": "draft"}
        results = check_required_fields(fields, ["title", "status"])
        title_result = [r for r in results if "title" in r.check_id][0]
        assert not title_result.passed
        assert "empty" in title_result.message.lower()

    def test_allow_empty(self):
        fields = {"title": "", "status": "draft"}
        results = check_required_fields(
            fields, ["title", "status"], allow_empty={"title"}
        )
        assert all(r.passed for r in results)

    def test_placeholder_value_fails(self):
        fields = {"title": "[Enter title]", "status": "draft"}
        results = check_required_fields(fields, ["title", "status"])
        title_result = [r for r in results if "title" in r.check_id][0]
        assert not title_result.passed
        assert "placeholder" in title_result.message.lower()

    def test_date_placeholder_fails(self):
        fields = {"date": "YYYY-MM-DD"}
        results = check_required_fields(fields, ["date"])
        assert not results[0].passed

    def test_check_ids_contain_field_name(self):
        fields = {"title": "Hello"}
        results = check_required_fields(fields, ["title"])
        assert "title" in results[0].check_id

    def test_empty_required_list(self):
        results = check_required_fields({"title": "X"}, [])
        assert results == []


# ===================================================================
# check_enum_field
# ===================================================================


class TestCheckEnumField:
    """Tests for check_enum_field()."""

    def test_valid_value(self):
        fields = {"status": "draft"}
        result = check_enum_field(fields, "status", {"draft", "final", "rejected"})
        assert result.passed is True

    def test_invalid_value(self):
        fields = {"status": "unknown"}
        result = check_enum_field(fields, "status", {"draft", "final"})
        assert result.passed is False
        assert "unknown" in result.message

    def test_missing_field(self):
        result = check_enum_field({}, "status", {"draft", "final"})
        assert result.passed is False
        assert "empty" in result.message.lower()

    def test_empty_field_value(self):
        result = check_enum_field({"status": ""}, "status", {"draft", "final"})
        assert result.passed is False

    def test_case_sensitive(self):
        fields = {"status": "Draft"}
        result = check_enum_field(fields, "status", {"draft", "final"})
        assert result.passed is False

    def test_check_id_format(self):
        result = check_enum_field({"x": "a"}, "x", {"a"})
        assert result.check_id == "ENUM-x"


# ===================================================================
# check_id_format
# ===================================================================


class TestCheckIdFormat:
    """Tests for check_id_format()."""

    def test_matching_pattern(self):
        result = check_id_format("SPEC-001", r"^SPEC-\d{3,}$")
        assert result.passed is True

    def test_non_matching_pattern(self):
        result = check_id_format("BAD", r"^SPEC-\d{3,}$")
        assert result.passed is False

    def test_custom_label(self):
        result = check_id_format("REQ-42", r"^REQ-\d+$", label="Requirement ID")
        assert result.passed is True
        assert "Requirement ID" in result.message

    def test_complex_pattern(self):
        result = check_id_format("ADR-2025-001", r"^ADR-\d{4}-\d{3}$")
        assert result.passed is True

    def test_empty_value(self):
        result = check_id_format("", r"^SPEC-\d+$")
        assert result.passed is False

    def test_check_id_is_id_fmt(self):
        result = check_id_format("X", r"X")
        assert result.check_id == "ID-FMT"


# ===================================================================
# check_section_exists
# ===================================================================


class TestCheckSectionExists:
    """Tests for check_section_exists()."""

    def test_section_with_enough_content(self):
        body = "## Design\n" + ("x" * 60) + "\n## Next"
        result = check_section_exists(body, "Design", min_chars=50)
        assert result.passed is True

    def test_section_too_brief(self):
        body = "## Design\nShort.\n## Next"
        result = check_section_exists(body, "Design", min_chars=50)
        assert result.passed is False
        assert "only" in result.message.lower()

    def test_section_missing(self):
        body = "## Other\nContent here."
        result = check_section_exists(body, "Design")
        assert result.passed is False
        assert "missing" in result.message.lower()

    def test_default_min_chars(self):
        body = "## Design\n" + ("a" * 51) + "\n## Next"
        result = check_section_exists(body, "Design")
        assert result.passed is True

    def test_section_with_whitespace_only(self):
        body = "## Design\n   \n   \n## Next"
        result = check_section_exists(body, "Design")
        assert result.passed is False

    def test_numbered_section(self):
        body = "## 1. Design\n" + ("x" * 60)
        result = check_section_exists(body, "Design", min_chars=50)
        assert result.passed is True

    def test_check_id_truncated(self):
        result = check_section_exists("## VeryLongHeadingName\nx" * 60, "VeryLongHeadingName")
        # check_id uses heading_pattern[:12]
        assert result.check_id.startswith("SEC-")


# ===================================================================
# check_no_placeholders
# ===================================================================


class TestCheckNoPlaceholders:
    """Tests for check_no_placeholders()."""

    def test_clean_fields(self):
        fields = {"title": "Real Title", "status": "draft"}
        results = check_no_placeholders(fields)
        assert len(results) == 1
        assert results[0].passed is True

    def test_bracket_placeholder(self):
        fields = {"title": "[Enter title here]"}
        results = check_no_placeholders(fields)
        assert any(not r.passed for r in results)

    def test_date_placeholder(self):
        fields = {"date": "YYYY-MM-DD"}
        results = check_no_placeholders(fields)
        assert any(not r.passed for r in results)

    def test_mixed_clean_and_placeholder(self):
        fields = {"title": "Good Title", "date": "YYYY-MM-DD"}
        results = check_no_placeholders(fields)
        failed = [r for r in results if not r.passed]
        assert len(failed) == 1
        assert "date" in failed[0].message

    def test_extra_patterns(self):
        custom = [re.compile(r"^TBD$")]
        fields = {"owner": "TBD"}
        results = check_no_placeholders(fields, placeholder_patterns=custom)
        assert any(not r.passed for r in results)

    def test_all_placeholders(self):
        fields = {"a": "[val1]", "b": "[val2]"}
        results = check_no_placeholders(fields)
        failed = [r for r in results if not r.passed]
        assert len(failed) == 2


# ===================================================================
# check_table_has_rows
# ===================================================================


class TestCheckTableHasRows:
    """Tests for check_table_has_rows()."""

    def test_table_with_rows(self):
        text = "| Col | Col |\n|---|---|\n| data | data |"
        result = check_table_has_rows(text)
        assert result.passed is True

    def test_empty_table(self):
        text = "| Col | Col |\n|---|---|"
        result = check_table_has_rows(text)
        assert result.passed is False

    def test_no_table(self):
        result = check_table_has_rows("Just plain text.")
        assert result.passed is False

    def test_custom_label(self):
        result = check_table_has_rows("no table", label="Requirements table")
        assert "Requirements table" in result.message

    def test_html_comment_around_table(self):
        text = "<!-- hidden | table | here\n|---|---|\n| a | b | -->\n"
        result = check_table_has_rows(text)
        # Comments are stripped, so the table inside should not count
        assert result.passed is False

    def test_real_table_with_comment_above(self):
        text = "<!-- A comment -->\n| H1 | H2 |\n|---|---|\n| d1 | d2 |"
        result = check_table_has_rows(text)
        assert result.passed is True


# ===================================================================
# check_no_subjective_language
# ===================================================================


class TestCheckNoSubjectiveLanguage:
    """Tests for check_no_subjective_language()."""

    def test_clean_text(self):
        text = "The system shall process requests within 200ms."
        results = check_no_subjective_language(text)
        assert all(r.passed for r in results)

    def test_text_with_vague_word(self):
        text = "The system should be fast and easy to use."
        results = check_no_subjective_language(text)
        assert any(not r.passed for r in results)
        msg = results[0].message.lower()
        assert "fast" in msg or "easy" in msg

    def test_word_near_number_is_ignored(self):
        text = "Response time should be fast, under 100ms."
        results = check_no_subjective_language(text)
        # "fast" is near "100", so it should be allowed
        assert all(r.passed for r in results)

    def test_multiple_subjective_words(self):
        text = "The system should be simple and provide adequate good performance."
        results = check_no_subjective_language(text)
        failed = [r for r in results if not r.passed]
        assert len(failed) >= 1

    def test_custom_word_list(self):
        text = "The widget is awesome and stellar."
        results = check_no_subjective_language(text, word_list=["awesome", "stellar"])
        assert any(not r.passed for r in results)

    def test_custom_empty_word_list(self):
        text = "This is fast and easy."
        results = check_no_subjective_language(text, word_list=[])
        assert all(r.passed for r in results)

    def test_case_insensitive(self):
        text = "The interface is Obviously broken."
        results = check_no_subjective_language(text)
        assert any(not r.passed for r in results)

    def test_multi_word_phrase(self):
        text = "Of course the system will handle this."
        results = check_no_subjective_language(text)
        assert any(not r.passed for r in results)

    def test_html_comment_content_ignored(self):
        text = "<!-- This is obviously a comment -->\nClean text here."
        results = check_no_subjective_language(text)
        assert all(r.passed for r in results)


# ===================================================================
# check_no_todo_markers
# ===================================================================


class TestCheckNoTodoMarkers:
    """Tests for check_no_todo_markers()."""

    def test_clean_text(self):
        text = "Everything is complete and documented."
        results = check_no_todo_markers(text)
        assert all(r.passed for r in results)

    def test_todo_marker(self):
        text = "This section needs work. TODO: fill in details."
        results = check_no_todo_markers(text)
        assert any(not r.passed for r in results)
        assert "TODO" in results[0].message

    def test_tbd_marker(self):
        text = "Performance target: TBD"
        results = check_no_todo_markers(text)
        assert any(not r.passed for r in results)

    def test_fixme_marker(self):
        text = "FIXME: This calculation is wrong."
        results = check_no_todo_markers(text)
        assert any(not r.passed for r in results)

    def test_xxx_marker(self):
        text = "XXX - needs review"
        results = check_no_todo_markers(text)
        assert any(not r.passed for r in results)

    def test_hack_marker(self):
        text = "This is a HACK to work around the limitation."
        results = check_no_todo_markers(text)
        assert any(not r.passed for r in results)

    def test_multiple_markers(self):
        text = "TODO: first thing\nFIXME: second thing\nTBD on third."
        results = check_no_todo_markers(text)
        failed = [r for r in results if not r.passed]
        assert len(failed) >= 1
        assert "3" in failed[0].message  # 3 markers

    def test_marker_inside_html_comment_ignored(self):
        text = "<!-- TODO: this is hidden -->\nClean body."
        results = check_no_todo_markers(text)
        assert all(r.passed for r in results)

    def test_case_insensitive(self):
        text = "todo: lowercase marker"
        results = check_no_todo_markers(text)
        assert any(not r.passed for r in results)

    def test_marker_as_word_boundary(self):
        text = "The TOBDO project is complete."  # not TODO
        results = check_no_todo_markers(text)
        assert all(r.passed for r in results)


# ===================================================================
# check_cross_references
# ===================================================================


class TestCheckCrossReferences:
    """Tests for check_cross_references()."""

    def test_existing_files(self, tmp_path):
        # Create referenced files
        (tmp_path / "REQ-001-feature.md").write_text("content")
        (tmp_path / "REQ-002-other.md").write_text("content")

        body = "This references REQ-001 and REQ-002."
        results = check_cross_references(body, r"REQ-\d{3}", str(tmp_path))
        assert all(r.passed for r in results)

    def test_missing_files(self, tmp_path):
        body = "This references REQ-001 and REQ-002."
        # No files exist in tmp_path
        results = check_cross_references(body, r"REQ-\d{3}", str(tmp_path))
        failed = [r for r in results if not r.passed]
        assert len(failed) == 1
        assert "REQ-001" in failed[0].message
        assert "REQ-002" in failed[0].message

    def test_some_missing(self, tmp_path):
        (tmp_path / "REQ-001-exists.md").write_text("content")
        body = "References REQ-001 and REQ-002."
        results = check_cross_references(body, r"REQ-\d{3}", str(tmp_path))
        failed = [r for r in results if not r.passed]
        assert len(failed) == 1
        assert "REQ-002" in failed[0].message
        assert "REQ-001" not in failed[0].message

    def test_no_references(self, tmp_path):
        body = "No references in this text."
        results = check_cross_references(body, r"REQ-\d{3}", str(tmp_path))
        assert all(r.passed for r in results)
        assert "No cross-references" in results[0].message

    def test_exact_filename_match(self, tmp_path):
        (tmp_path / "REQ-001.md").write_text("content")
        body = "See REQ-001."
        results = check_cross_references(body, r"REQ-\d{3}", str(tmp_path))
        assert all(r.passed for r in results)

    def test_duplicate_references_counted_once(self, tmp_path):
        (tmp_path / "REQ-001-feat.md").write_text("content")
        body = "REQ-001 is used here, and REQ-001 again here."
        results = check_cross_references(body, r"REQ-\d{3}", str(tmp_path))
        assert all(r.passed for r in results)
        assert "1 cross-referenced" in results[0].message
