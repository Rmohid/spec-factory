"""Reusable check building blocks for spec-factory validators.

Each function returns a ``CheckResult`` or ``list[CheckResult]``, making
them composable inside gate functions.  Domain plugins import what they
need and wire checks into their gate definitions.

Usage::

    from spec_factory.core.check_helpers import check_required_fields, check_enum_field
    from spec_factory.core.engine import CheckResult

    def my_metadata_gate(fields, body, content):
        results = []
        results.extend(check_required_fields(fields, ["title", "status"]))
        results.append(check_enum_field(fields, "status", {"draft", "final"}))
        return results
"""

import glob
import os
import re

from spec_factory.core.engine import (
    CheckResult,
    find_line_number,
    find_subsection,
    has_table_rows,
    strip_html_comments,
)
from spec_factory.core.lib import is_placeholder, find_section


# ---------------------------------------------------------------------------
# Default word lists
# ---------------------------------------------------------------------------

_DEFAULT_SUBJECTIVE_WORDS = [
    "fast", "easy", "simple", "appropriate", "reasonable",
    "adequate", "sufficient", "proper", "good", "nice",
    "obviously", "clearly", "of course",
]

_TODO_MARKERS = ["TODO", "TBD", "FIXME", "XXX", "HACK"]


# ---------------------------------------------------------------------------
# Field checks
# ---------------------------------------------------------------------------

def check_required_fields(
    fields: dict,
    required: list[str],
    allow_empty: set[str] | None = None,
) -> list[CheckResult]:
    """Check that all required front-matter fields are present and non-empty.

    Fields listed in *allow_empty* may be present with an empty value without
    triggering a failure.  Placeholder values (see ``lib.is_placeholder``)
    also trigger a failure.
    """
    allow_empty = allow_empty or set()
    results = []
    for field_name in required:
        if field_name not in fields:
            results.append(CheckResult(
                f"REQ-{field_name}", False,
                f"Missing required field: {field_name}",
            ))
        elif not fields[field_name] and field_name not in allow_empty:
            results.append(CheckResult(
                f"REQ-{field_name}", False,
                f"Field '{field_name}' is empty",
            ))
        elif is_placeholder(fields[field_name]):
            results.append(CheckResult(
                f"REQ-{field_name}", False,
                f"Field '{field_name}' still contains template placeholder: "
                f"{fields[field_name]}",
            ))
        else:
            results.append(CheckResult(
                f"REQ-{field_name}", True,
                f"Field '{field_name}' present",
            ))
    return results


def check_enum_field(
    fields: dict,
    field_name: str,
    allowed: set[str],
) -> CheckResult:
    """Check that a field value is one of the allowed enum values."""
    value = fields.get(field_name, "")
    if not value:
        return CheckResult(
            f"ENUM-{field_name}", False,
            f"Field '{field_name}' is empty (expected one of: "
            f"{', '.join(sorted(allowed))})",
        )
    if value not in allowed:
        return CheckResult(
            f"ENUM-{field_name}", False,
            f"{field_name} '{value}' not in allowed values: "
            f"{', '.join(sorted(allowed))}",
        )
    return CheckResult(
        f"ENUM-{field_name}", True,
        f"{field_name} '{value}' is valid",
    )


def check_id_format(
    value: str,
    pattern: str,
    label: str = "ID",
) -> CheckResult:
    """Check that a value matches the expected ID format regex."""
    if re.match(pattern, value):
        return CheckResult("ID-FMT", True, f"{label} '{value}' format is valid")
    return CheckResult(
        "ID-FMT", False,
        f"{label} '{value}' does not match expected format ({pattern})",
    )


# ---------------------------------------------------------------------------
# Body / section checks
# ---------------------------------------------------------------------------

def check_section_exists(
    body: str,
    heading_pattern: str,
    min_chars: int = 50,
) -> CheckResult:
    """Check that an H2 section exists and has a minimum amount of content."""
    section = find_section(body, heading_pattern)
    if not section.strip():
        return CheckResult(
            f"SEC-{heading_pattern[:12]}", False,
            f"Missing section matching '## {heading_pattern}'",
        )
    char_count = len(re.sub(r"\s", "", section))
    if char_count < min_chars:
        return CheckResult(
            f"SEC-{heading_pattern[:12]}", False,
            f"Section '{heading_pattern}' has only {char_count} non-whitespace "
            f"characters (minimum {min_chars})",
        )
    return CheckResult(
        f"SEC-{heading_pattern[:12]}", True,
        f"Section '{heading_pattern}' present with sufficient content",
    )


def check_no_placeholders(
    fields: dict,
    placeholder_patterns: list[re.Pattern] | None = None,
) -> list[CheckResult]:
    """Check that no front-matter field values look like unfilled placeholders.

    Parameters
    ----------
    placeholder_patterns : list of compiled regex, optional
        Extra patterns beyond the defaults (``[text]``, ``YYYY-MM-DD``).
    """
    results = []
    for key, value in fields.items():
        if is_placeholder(value, extra_patterns=placeholder_patterns):
            results.append(CheckResult(
                f"PH-{key}", False,
                f"Field '{key}' contains placeholder: {value}",
            ))
    if not results:
        results.append(CheckResult("PH", True, "No placeholder values in front matter"))
    return results


def check_table_has_rows(text: str, label: str = "table") -> CheckResult:
    """Check that a markdown text block contains table data rows."""
    if has_table_rows(strip_html_comments(text)):
        return CheckResult("TBL", True, f"{label} has data rows")
    return CheckResult("TBL", False, f"{label} has no data rows")


# ---------------------------------------------------------------------------
# Language quality checks
# ---------------------------------------------------------------------------

def check_no_subjective_language(
    text: str,
    word_list: list[str] | None = None,
) -> list[CheckResult]:
    """Check for subjective or vague language.

    Each word in *word_list* is searched as a whole-word, case-insensitive
    pattern.  Words that appear near a numeric value (within 20 characters)
    are ignored, since they likely provide measurable context.
    """
    words = word_list if word_list is not None else _DEFAULT_SUBJECTIVE_WORDS
    clean = strip_html_comments(text)
    found = []
    for word in words:
        # Handle multi-word phrases
        pattern = r"\b" + re.escape(word) + r"\b"
        for m in re.finditer(pattern, clean, re.IGNORECASE):
            start = max(0, m.start() - 20)
            end = min(len(clean), m.end() + 20)
            context = clean[start:end]
            if not re.search(r"\d", context):
                found.append(m.group())

    if not found:
        return [CheckResult("SUBJ", True, "No subjective language found")]

    unique = sorted(set(w.lower() for w in found))
    return [CheckResult(
        "SUBJ", False,
        f"Subjective language found: {', '.join(unique)}",
    )]


def check_no_todo_markers(text: str) -> list[CheckResult]:
    """Check for unresolved TODO, TBD, FIXME, XXX, and HACK markers."""
    clean = strip_html_comments(text)
    markers = re.findall(
        r"\b(" + "|".join(_TODO_MARKERS) + r")\b",
        clean,
        re.IGNORECASE,
    )
    if not markers:
        return [CheckResult("MARKER", True, "No unresolved markers found")]

    unique = sorted(set(m.upper() for m in markers))
    return [CheckResult(
        "MARKER", False,
        f"Found {len(markers)} unresolved marker(s): {', '.join(unique)}",
    )]


# ---------------------------------------------------------------------------
# Cross-reference checks
# ---------------------------------------------------------------------------

def check_cross_references(
    body: str,
    id_pattern: str,
    lookup_dir: str,
) -> list[CheckResult]:
    """Check that all IDs referenced in the body exist as files on disk.

    Scans the body for all matches of *id_pattern* (e.g. ``r"REQ-\\d{3,}"``),
    then verifies that for each matched ID, a file starting with that ID
    exists in *lookup_dir*.

    Parameters
    ----------
    body : str
        The artifact body text to scan for references.
    id_pattern : str
        Regex pattern that matches referenced IDs (must not be anchored).
    lookup_dir : str
        Absolute or relative directory path to search for matching files.
    """
    refs = sorted(set(re.findall(id_pattern, body)))
    if not refs:
        return [CheckResult("XREF", True, "No cross-references to validate")]

    results = []
    missing = []
    for ref_id in refs:
        pattern = os.path.join(lookup_dir, f"{ref_id}-*.md")
        matches = glob.glob(pattern)
        if not matches:
            # Also check for exact filename match
            exact = os.path.join(lookup_dir, f"{ref_id}.md")
            if not os.path.isfile(exact):
                missing.append(ref_id)

    if missing:
        results.append(CheckResult(
            "XREF", False,
            f"Referenced IDs not found as files: {', '.join(missing)}",
        ))
    else:
        results.append(CheckResult(
            "XREF", True,
            f"All {len(refs)} cross-referenced IDs exist as files",
        ))
    return results
