"""Simple validators for non-primary artifact types.

These validators return a list of error strings (empty = pass).
For artifact types that only need field/enum/section checks, the
CLI auto-generates validation from the ArtifactType config. These
custom validators add type-specific logic beyond what the config
can express.
"""

import os
import re

from spec_factory.core.lib import parse_front_matter, find_section
from spec_factory.core.engine import count_content_chars


def validate_proposal(filepath: str) -> list[str]:
    """Validate a change proposal."""
    errors = []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
    except OSError as e:
        return [f"Cannot read file: {e}"]

    fields, body, parse_errors = parse_front_matter(content)
    if fields is None:
        return parse_errors

    # Required fields
    for field_name in ["proposal_id", "title", "status", "date", "author"]:
        if not fields.get(field_name, "").strip():
            errors.append(f"Required field '{field_name}' missing or empty")

    # ID format
    pid = fields.get("proposal_id", "")
    if pid and not re.match(r"^PROP-\d{3,}$", pid):
        errors.append(f"Invalid proposal_id format: '{pid}' (expected PROP-NNN)")

    # Status enum
    status = fields.get("status", "").strip().lower()
    valid = {"draft", "submitted", "accepted", "rejected", "withdrawn"}
    if status and status not in valid:
        errors.append(f"Invalid status '{status}'; expected one of: {', '.join(sorted(valid))}")

    # Required sections
    for section in ["Problem Statement", "Proposed Change", "Impact"]:
        text = find_section(body, section)
        if count_content_chars(text) < 30:
            errors.append(f"Section '{section}' missing or too brief")

    return errors


def validate_review(filepath: str) -> list[str]:
    """Validate a review report."""
    errors = []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
    except OSError as e:
        return [f"Cannot read file: {e}"]

    fields, body, parse_errors = parse_front_matter(content)
    if fields is None:
        return parse_errors

    # Required fields
    for field_name in ["review_id", "title", "status", "date", "reviewer", "adr_ref"]:
        if not fields.get(field_name, "").strip():
            errors.append(f"Required field '{field_name}' missing or empty")

    # ID format
    rid = fields.get("review_id", "")
    if rid and not re.match(r"^REV-\d{3,}$", rid):
        errors.append(f"Invalid review_id format: '{rid}' (expected REV-NNN)")

    # Status enum
    status = fields.get("status", "").strip().lower()
    valid = {"open", "approved", "changes-requested", "closed"}
    if status and status not in valid:
        errors.append(f"Invalid status '{status}'; expected one of: {', '.join(sorted(valid))}")

    # ADR reference format
    adr_ref = fields.get("adr_ref", "")
    if adr_ref and not re.match(r"^ADR-\d{3,}$", adr_ref):
        errors.append(f"Invalid adr_ref format: '{adr_ref}' (expected ADR-NNN)")

    # Required sections
    for section in ["Summary", "Findings", "Recommendation"]:
        text = find_section(body, section)
        if count_content_chars(text) < 30:
            errors.append(f"Section '{section}' missing or too brief")

    return errors


def validate_bundle(filepath: str) -> list[str]:
    """Validate a decision bundle (manifest)."""
    errors = []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
    except OSError as e:
        return [f"Cannot read file: {e}"]

    fields, body, parse_errors = parse_front_matter(content)
    if fields is None:
        return parse_errors

    # Required fields
    for field_name in ["bundle_id", "title", "date", "decision_count"]:
        if not fields.get(field_name, "").strip():
            errors.append(f"Required field '{field_name}' missing or empty")

    # ID format
    bid = fields.get("bundle_id", "")
    if bid and not re.match(r"^BUNDLE-\d{3,}$", bid):
        errors.append(f"Invalid bundle_id format: '{bid}' (expected BUNDLE-NNN)")

    # decision_count should be a positive integer
    count_str = fields.get("decision_count", "")
    try:
        expected_count = int(count_str)
    except (ValueError, TypeError):
        errors.append(f"decision_count must be a positive integer, got '{count_str}'")
        return errors

    # Count ADR references in the Decisions section table
    decisions_section = find_section(body, "Decisions")
    adr_refs = re.findall(r"ADR-\d{3,}", decisions_section)
    unique_refs = set(adr_refs)

    if len(unique_refs) != expected_count:
        errors.append(
            f"decision_count is {expected_count} but found {len(unique_refs)} "
            f"unique ADR references in Decisions table"
        )

    # Check for duplicate ADR references
    if len(adr_refs) != len(unique_refs):
        errors.append("Duplicate ADR references in Decisions table")

    return errors
