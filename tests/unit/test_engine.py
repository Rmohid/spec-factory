"""Unit tests for spec_factory.core.engine."""

import os

import pytest

from spec_factory.core.engine import (
    CheckResult,
    build_json_result,
    count_content_chars,
    find_subsection,
    format_report,
    has_table_rows,
    validate_artifact,
)


# ===================================================================
# CheckResult
# ===================================================================


class TestCheckResult:
    """Tests for CheckResult construction."""

    def test_basic_construction(self):
        r = CheckResult("S1", True, "All good", line=10)
        assert r.check_id == "S1"
        assert r.passed is True
        assert r.message == "All good"
        assert r.line == 10

    def test_default_line_is_zero(self):
        r = CheckResult("S2", False, "Problem")
        assert r.line == 0

    def test_failing_check(self):
        r = CheckResult("R4", False, "Missing field")
        assert r.passed is False
        assert r.check_id == "R4"


# ===================================================================
# find_subsection
# ===================================================================


class TestFindSubsection:
    """Tests for find_subsection()."""

    def test_h3_heading_found(self):
        section = "### Approach\nApproach details.\n### Alternatives\nAlt details."
        result = find_subsection(section, "Approach")
        assert "Approach details." in result
        assert "Alt details." not in result

    def test_h3_heading_not_found(self):
        section = "### Approach\nSome details."
        result = find_subsection(section, "Missing")
        assert result == ""

    def test_h3_at_end_of_section(self):
        section = "### First\nFirst content.\n### Last\nLast content."
        result = find_subsection(section, "Last")
        assert "Last content." in result

    def test_case_insensitive(self):
        section = "### approach\nLowercase content."
        result = find_subsection(section, "Approach")
        assert "Lowercase content." in result

    def test_empty_section(self):
        result = find_subsection("", "Anything")
        assert result == ""

    def test_h3_with_no_content(self):
        section = "### Empty\n### Next"
        result = find_subsection(section, "Empty")
        assert result.strip() == ""


# ===================================================================
# has_table_rows
# ===================================================================


class TestHasTableRows:
    """Tests for has_table_rows()."""

    def test_table_with_data_rows(self):
        table = "| A | B |\n|---|---|\n| 1 | 2 |"
        assert has_table_rows(table) is True

    def test_table_with_multiple_data_rows(self):
        table = "| A | B |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |"
        assert has_table_rows(table) is True

    def test_table_header_only(self):
        table = "| A | B |\n|---|---|"
        assert has_table_rows(table) is False

    def test_no_table(self):
        text = "Just some regular text.\nNo pipes here."
        assert has_table_rows(text) is False

    def test_single_pipe_line(self):
        text = "| lone row |"
        assert has_table_rows(text) is False

    def test_empty_text(self):
        assert has_table_rows("") is False


# ===================================================================
# count_content_chars
# ===================================================================


class TestCountContentChars:
    """Tests for count_content_chars()."""

    def test_normal_text(self):
        text = "Hello world"
        # count_content_chars strips leading/trailing whitespace per line,
        # removes pipes, then counts len -- internal spaces are preserved
        assert count_content_chars(text) == len("Hello world")

    def test_excludes_headings(self):
        text = "# Heading\nActual content"
        assert count_content_chars(text) == len("Actual content")

    def test_excludes_html_comments(self):
        text = "<!-- hidden -->\nVisible text"
        assert count_content_chars(text) == len("Visible text")

    def test_excludes_table_separator_rows(self):
        text = "| A | B |\n|---|---|\n| data | here |"
        # header row: " A  B " -> 2 chars (A and B), separator skipped, data row: " data  here " -> 8 chars
        result = count_content_chars(text)
        # Pipe chars are stripped from remaining lines
        assert result > 0
        # separator row contributes 0
        sep_only = "|---|---|"
        assert count_content_chars(sep_only) == 0

    def test_excludes_front_matter_delimiter(self):
        text = "---\nContent here"
        assert count_content_chars(text) == len("Content here")

    def test_empty_text(self):
        assert count_content_chars("") == 0

    def test_only_scaffold(self):
        text = "# Heading\n<!-- comment -->\n---\n|---|---|"
        assert count_content_chars(text) == 0

    def test_pipes_stripped_from_table_data(self):
        text = "| cell1 | cell2 |"
        # pipes removed, remaining "cell1  cell2" stripped -> "cell1  cell2"
        result = count_content_chars(text)
        assert result == len("cell1  cell2")


# ===================================================================
# validate_artifact
# ===================================================================


class TestValidateArtifact:
    """Tests for validate_artifact()."""

    def test_with_passing_gate(self, write_file, tmp_path):
        content = "---\ntitle: Test\n---\n## Body\nContent here."
        path = write_file("spec.md", content)

        def pass_gate(fields, body, full_content):
            return [CheckResult("G1", True, "OK")]

        results = validate_artifact(path, [("Gate1", pass_gate)])
        assert "Gate1" in results
        assert all(c.passed for c in results["Gate1"])

    def test_with_failing_gate(self, write_file, tmp_path):
        content = "---\ntitle: Test\n---\nBody"
        path = write_file("spec.md", content)

        def fail_gate(fields, body, full_content):
            return [CheckResult("G1", False, "Bad")]

        results = validate_artifact(path, [("Gate1", fail_gate)])
        assert not results["Gate1"][0].passed

    def test_multiple_gates(self, write_file, tmp_path):
        content = "---\ntitle: Test\n---\nBody"
        path = write_file("spec.md", content)

        def gate_a(fields, body, content):
            return [CheckResult("A", True, "OK")]

        def gate_b(fields, body, content):
            return [CheckResult("B", False, "Fail")]

        results = validate_artifact(path, [("GateA", gate_a), ("GateB", gate_b)])
        assert "GateA" in results
        assert "GateB" in results
        assert results["GateA"][0].passed
        assert not results["GateB"][0].passed

    def test_gitkeep_returns_empty_dict(self, write_file, tmp_path):
        path = write_file(".gitkeep", "")
        results = validate_artifact(path, [("Gate1", lambda f, b, c: [])])
        assert results == {}

    def test_file_not_found_returns_error(self):
        results = validate_artifact("/nonexistent/file.md", [("Gate1", lambda f, b, c: [])])
        assert "File Error" in results
        assert not results["File Error"][0].passed

    def test_invalid_front_matter_returns_error(self, write_file, tmp_path):
        # No front matter at all
        path = write_file("no_fm.md", "Just body text, no front matter.")
        results = validate_artifact(path, [("Gate1", lambda f, b, c: [])])
        assert "Front Matter" in results
        assert not results["Front Matter"][0].passed

    def test_unclosed_front_matter(self, write_file, tmp_path):
        path = write_file("bad.md", "---\ntitle: No close\nStill going")
        results = validate_artifact(path, [("Gate1", lambda f, b, c: [])])
        assert "Front Matter" in results

    def test_gate_receives_correct_args(self, write_file, tmp_path):
        content = "---\ntitle: Hello\nstatus: draft\n---\n## Body\nParagraph text."
        path = write_file("spec.md", content)
        captured = {}

        def capture_gate(fields, body, full_content):
            captured["fields"] = fields
            captured["body"] = body
            captured["content"] = full_content
            return [CheckResult("C", True, "OK")]

        validate_artifact(path, [("Capture", capture_gate)])
        assert captured["fields"]["title"] == "Hello"
        assert "Paragraph text." in captured["body"]
        assert captured["content"] == content


# ===================================================================
# format_report
# ===================================================================


class TestFormatReport:
    """Tests for format_report()."""

    def test_all_passing(self):
        results = {
            "Metadata": [CheckResult("M1", True, "OK")],
            "Content": [CheckResult("C1", True, "Good")],
        }
        report, passed = format_report("spec.md", results)
        assert passed is True
        assert "PASS" in report
        assert "FAIL" not in report

    def test_some_failing(self):
        results = {
            "Metadata": [CheckResult("M1", True, "OK")],
            "Content": [CheckResult("C1", False, "Missing section", line=42)],
        }
        report, passed = format_report("spec.md", results)
        assert passed is False
        assert "FAIL" in report
        assert "C1" in report
        assert "line 42" in report

    def test_multiple_failures(self):
        results = {
            "Gate": [
                CheckResult("A", False, "Problem 1"),
                CheckResult("B", False, "Problem 2", line=10),
            ],
        }
        report, passed = format_report("test.md", results)
        assert passed is False
        assert "Problem 1" in report
        assert "Problem 2" in report

    def test_filepath_in_report(self):
        results = {"G": [CheckResult("X", True, "OK")]}
        report, _ = format_report("/path/to/my-spec.md", results)
        assert "/path/to/my-spec.md" in report

    def test_no_line_number_when_zero(self):
        results = {"G": [CheckResult("X", False, "Err", line=0)]}
        report, _ = format_report("f.md", results)
        assert "line 0" not in report

    def test_empty_results(self):
        report, passed = format_report("f.md", {})
        assert passed is True


# ===================================================================
# build_json_result
# ===================================================================


class TestBuildJsonResult:
    """Tests for build_json_result()."""

    def test_all_passing(self):
        results = {
            "Meta": [CheckResult("M1", True, "OK")],
            "Body": [CheckResult("B1", True, "Good")],
        }
        j = build_json_result("spec.md", results)
        assert j["file"] == "spec.md"
        assert j["status"] == "PASS"
        assert j["gates_passed"] == 2
        assert j["gates_total"] == 2
        assert j["checks_passed"] == 2
        assert j["checks_total"] == 2
        assert j["errors"] == []

    def test_some_failing(self):
        results = {
            "Meta": [CheckResult("M1", True, "OK")],
            "Body": [CheckResult("B1", False, "Bad section", line=5)],
        }
        j = build_json_result("spec.md", results)
        assert j["status"] == "FAIL"
        assert j["gates_passed"] == 1
        assert j["gates_total"] == 2
        assert j["checks_passed"] == 1
        assert j["checks_total"] == 2
        assert len(j["errors"]) == 1
        assert "[B1]" in j["errors"][0]
        assert "line 5" in j["errors"][0]

    def test_all_failing(self):
        results = {
            "G": [
                CheckResult("A", False, "Err1"),
                CheckResult("B", False, "Err2"),
            ],
        }
        j = build_json_result("f.md", results)
        assert j["status"] == "FAIL"
        assert j["gates_passed"] == 0
        assert j["checks_passed"] == 0
        assert len(j["errors"]) == 2

    def test_gates_structure(self):
        results = {
            "Meta": [CheckResult("M1", True, "OK"), CheckResult("M2", False, "Bad")],
        }
        j = build_json_result("f.md", results)
        assert len(j["gates"]) == 1
        gate = j["gates"][0]
        assert gate["name"] == "Meta"
        assert gate["status"] == "FAIL"  # one check failed
        assert len(gate["checks"]) == 2
        # Passing check has empty message, failing has non-empty
        passing = [c for c in gate["checks"] if c["status"] == "PASS"]
        failing = [c for c in gate["checks"] if c["status"] == "FAIL"]
        assert passing[0]["message"] == ""
        assert failing[0]["message"] == "Bad"

    def test_empty_results(self):
        j = build_json_result("f.md", {})
        assert j["status"] == "PASS"
        assert j["gates_total"] == 0
        assert j["checks_total"] == 0

    def test_error_without_line_number_suffix(self):
        results = {"G": [CheckResult("X", False, "Missing section", line=0)]}
        j = build_json_result("f.md", results)
        # No "(line N)" suffix when line is 0
        assert "(line" not in j["errors"][0]
