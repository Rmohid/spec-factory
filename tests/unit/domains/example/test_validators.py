"""Tests for non-primary artifact validators (proposal, review, bundle).

Tests use the fixture files where possible and inline markdown for
edge cases. Validators accept a filepath and return a list of error
strings (empty list = pass).
"""

import os
import textwrap

import pytest

from spec_factory.domains.example.validators import (
    validate_proposal,
    validate_review,
    validate_bundle,
)
from tests.conftest import FIXTURES_DIR


# ---------------------------------------------------------------------------
# Fixture paths
# ---------------------------------------------------------------------------

VALID_PROPOSAL = os.path.join(FIXTURES_DIR, "proposals", "PROP-001-valid.md")
INVALID_PROPOSAL = os.path.join(FIXTURES_DIR, "proposals", "PROP-002-invalid.md")
VALID_REVIEW = os.path.join(FIXTURES_DIR, "reviews", "REV-001-valid.md")
VALID_BUNDLE = os.path.join(FIXTURES_DIR, "bundles", "BUNDLE-001-valid.md")


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _write_tmp(tmp_path, filename, text):
    """Write dedented text to a temp file and return its path."""
    content = textwrap.dedent(text).strip()
    p = tmp_path / filename
    p.write_text(content, encoding="utf-8")
    return str(p)


# ===================================================================
# validate_proposal
# ===================================================================

class TestValidateProposal:
    """Proposal validator tests."""

    def test_valid_fixture_passes(self):
        errors = validate_proposal(VALID_PROPOSAL)
        assert errors == []

    def test_invalid_fixture_fails(self):
        errors = validate_proposal(INVALID_PROPOSAL)
        assert len(errors) > 0

    def test_invalid_fixture_reports_missing_author(self):
        errors = validate_proposal(INVALID_PROPOSAL)
        author_errors = [e for e in errors if "author" in e.lower()]
        assert len(author_errors) > 0

    def test_invalid_fixture_reports_invalid_status(self):
        errors = validate_proposal(INVALID_PROPOSAL)
        status_errors = [e for e in errors if "status" in e.lower()]
        assert len(status_errors) > 0

    def test_invalid_fixture_reports_brief_sections(self):
        errors = validate_proposal(INVALID_PROPOSAL)
        section_errors = [e for e in errors if "brief" in e.lower() or "missing" in e.lower()]
        assert len(section_errors) > 0

    def test_missing_file_returns_error(self):
        errors = validate_proposal("/tmp/__nonexistent_proposal_12345__.md")
        assert len(errors) == 1
        assert "Cannot read file" in errors[0]

    def test_missing_required_field_title(self, tmp_path):
        path = _write_tmp(tmp_path, "PROP-010.md", """
            ---
            proposal_id: PROP-010
            title:
            status: draft
            date: 2025-01-01
            author: Test Author
            ---

            ## Problem Statement

            The current system has a problem that needs to be solved
            urgently because it affects production stability.

            ## Proposed Change

            We propose to implement a new approach that addresses the
            identified problem through architectural improvements.

            ## Impact

            The impact will be significant in terms of system reliability
            and development velocity for the engineering team.
        """)
        errors = validate_proposal(path)
        assert any("title" in e for e in errors)

    def test_invalid_proposal_id_format(self, tmp_path):
        path = _write_tmp(tmp_path, "BAD-010.md", """
            ---
            proposal_id: BAD-010
            title: Test Proposal
            status: draft
            date: 2025-01-01
            author: Test Author
            ---

            ## Problem Statement

            The current system has a problem that needs solving because
            it causes issues in the production environment regularly.

            ## Proposed Change

            We propose implementing an improved architecture that solves
            the identified problem through better design patterns.

            ## Impact

            This change improves reliability and performance significantly
            for all users of the affected subsystem in production.
        """)
        errors = validate_proposal(path)
        assert any("proposal_id" in e.lower() or "format" in e.lower() for e in errors)

    def test_invalid_status_enum(self, tmp_path):
        path = _write_tmp(tmp_path, "PROP-011.md", """
            ---
            proposal_id: PROP-011
            title: Test Proposal
            status: pending
            date: 2025-01-01
            author: Test Author
            ---

            ## Problem Statement

            The current system has a problem that needs solving because
            it causes issues in the production environment regularly.

            ## Proposed Change

            We propose implementing an improved architecture that solves
            the identified problem through better design patterns.

            ## Impact

            This change improves reliability and performance significantly
            for all users of the affected subsystem in production.
        """)
        errors = validate_proposal(path)
        assert any("status" in e.lower() for e in errors)

    def test_missing_problem_statement_section(self, tmp_path):
        path = _write_tmp(tmp_path, "PROP-012.md", """
            ---
            proposal_id: PROP-012
            title: Test Proposal
            status: draft
            date: 2025-01-01
            author: Test Author
            ---

            ## Proposed Change

            We propose implementing an improved architecture that solves
            the identified problem through better design patterns.

            ## Impact

            This change improves reliability and performance significantly
            for all users of the affected subsystem in production.
        """)
        errors = validate_proposal(path)
        assert any("Problem Statement" in e for e in errors)

    def test_no_front_matter_fails(self, tmp_path):
        path = _write_tmp(tmp_path, "PROP-013.md", """
            # Not a valid proposal

            This file has no front matter at all.
        """)
        errors = validate_proposal(path)
        assert len(errors) > 0

    def test_all_fields_present_passes(self):
        """The valid fixture should have zero errors for fields."""
        errors = validate_proposal(VALID_PROPOSAL)
        field_errors = [e for e in errors if "field" in e.lower()]
        assert field_errors == []


# ===================================================================
# validate_review
# ===================================================================

class TestValidateReview:
    """Review report validator tests."""

    def test_valid_fixture_passes(self):
        errors = validate_review(VALID_REVIEW)
        assert errors == []

    def test_missing_file_returns_error(self):
        errors = validate_review("/tmp/__nonexistent_review_12345__.md")
        assert len(errors) == 1
        assert "Cannot read file" in errors[0]

    def test_missing_adr_ref_fails(self, tmp_path):
        path = _write_tmp(tmp_path, "REV-010.md", """
            ---
            review_id: REV-010
            title: Review of Some Decision
            status: open
            date: 2025-01-01
            reviewer: Jane Doe
            adr_ref:
            ---

            ## Summary

            This review covers the decision documented in the referenced
            ADR and evaluates its technical soundness and completeness.

            ## Findings

            The technical approach is well motivated and the alternatives
            analysis is thorough with clear trade-off documentation.

            ## Recommendation

            Approve the decision with minor revisions to the rollback
            strategy and add performance benchmarks to the plan.
        """)
        errors = validate_review(path)
        assert any("adr_ref" in e for e in errors)

    def test_invalid_review_id_format(self, tmp_path):
        path = _write_tmp(tmp_path, "REVIEW-010.md", """
            ---
            review_id: REVIEW-010
            title: Review of Some Decision
            status: open
            date: 2025-01-01
            reviewer: Jane Doe
            adr_ref: ADR-001
            ---

            ## Summary

            This review covers the decision documented in the referenced
            ADR and evaluates its technical soundness and completeness.

            ## Findings

            The technical approach is well motivated and the alternatives
            analysis is thorough with clear trade-off documentation.

            ## Recommendation

            Approve the decision with minor revisions to the rollback
            strategy and add performance benchmarks to the plan.
        """)
        errors = validate_review(path)
        assert any("review_id" in e.lower() or "format" in e.lower() for e in errors)

    def test_invalid_status_enum(self, tmp_path):
        path = _write_tmp(tmp_path, "REV-011.md", """
            ---
            review_id: REV-011
            title: Review Test
            status: pending
            date: 2025-01-01
            reviewer: Jane Doe
            adr_ref: ADR-001
            ---

            ## Summary

            This review covers the decision documented in the referenced
            ADR and evaluates its technical soundness and completeness.

            ## Findings

            The technical approach is well motivated and the alternatives
            analysis is thorough with clear trade-off documentation.

            ## Recommendation

            Approve the decision with minor revisions to the rollback
            strategy and add performance benchmarks to the plan.
        """)
        errors = validate_review(path)
        assert any("status" in e.lower() for e in errors)

    def test_invalid_adr_ref_format(self, tmp_path):
        path = _write_tmp(tmp_path, "REV-012.md", """
            ---
            review_id: REV-012
            title: Review Test
            status: open
            date: 2025-01-01
            reviewer: Jane Doe
            adr_ref: DECISION-1
            ---

            ## Summary

            This review covers the decision documented in the referenced
            ADR and evaluates its technical soundness and completeness.

            ## Findings

            The technical approach is well motivated and the alternatives
            analysis is thorough with clear trade-off documentation.

            ## Recommendation

            Approve the decision with minor revisions to the rollback
            strategy and add performance benchmarks to the plan.
        """)
        errors = validate_review(path)
        assert any("adr_ref" in e.lower() for e in errors)

    def test_missing_summary_section(self, tmp_path):
        path = _write_tmp(tmp_path, "REV-013.md", """
            ---
            review_id: REV-013
            title: Review Test
            status: open
            date: 2025-01-01
            reviewer: Jane Doe
            adr_ref: ADR-001
            ---

            ## Findings

            The technical approach is well motivated and the alternatives
            analysis is thorough with clear trade-off documentation.

            ## Recommendation

            Approve the decision with minor revisions to the rollback
            strategy and add performance benchmarks to the plan.
        """)
        errors = validate_review(path)
        assert any("Summary" in e for e in errors)

    def test_missing_reviewer_field(self, tmp_path):
        path = _write_tmp(tmp_path, "REV-014.md", """
            ---
            review_id: REV-014
            title: Review Test
            status: open
            date: 2025-01-01
            reviewer:
            adr_ref: ADR-001
            ---

            ## Summary

            This review covers the decision documented in the referenced
            ADR and evaluates its technical soundness and completeness.

            ## Findings

            The technical approach is well motivated and the alternatives
            analysis is thorough with clear trade-off documentation.

            ## Recommendation

            Approve the decision with minor revisions to the rollback
            strategy and add performance benchmarks to the plan.
        """)
        errors = validate_review(path)
        assert any("reviewer" in e for e in errors)

    def test_no_front_matter_fails(self, tmp_path):
        path = _write_tmp(tmp_path, "REV-015.md", """
            # Not a valid review

            This has no front matter.
        """)
        errors = validate_review(path)
        assert len(errors) > 0

    def test_brief_sections_fail(self, tmp_path):
        path = _write_tmp(tmp_path, "REV-016.md", """
            ---
            review_id: REV-016
            title: Review Test
            status: open
            date: 2025-01-01
            reviewer: Jane Doe
            adr_ref: ADR-001
            ---

            ## Summary

            OK.

            ## Findings

            Fine.

            ## Recommendation

            Approve.
        """)
        errors = validate_review(path)
        section_errors = [e for e in errors if "brief" in e.lower() or "missing" in e.lower()]
        assert len(section_errors) >= 3


# ===================================================================
# validate_bundle
# ===================================================================

class TestValidateBundle:
    """Decision bundle validator tests."""

    def test_valid_fixture_passes(self):
        errors = validate_bundle(VALID_BUNDLE)
        assert errors == []

    def test_missing_file_returns_error(self):
        errors = validate_bundle("/tmp/__nonexistent_bundle_12345__.md")
        assert len(errors) == 1
        assert "Cannot read file" in errors[0]

    def test_mismatched_decision_count_fails(self, tmp_path):
        path = _write_tmp(tmp_path, "BUNDLE-010.md", """
            ---
            bundle_id: BUNDLE-010
            title: Test Bundle
            date: 2025-01-01
            decision_count: 5
            ---

            ## Decisions

            | ADR ID  | Title       | Status   | Date       |
            |---------|-------------|----------|------------|
            | ADR-001 | First ADR   | accepted | 2025-01-01 |
            | ADR-002 | Second ADR  | proposed | 2025-01-02 |
        """)
        errors = validate_bundle(path)
        assert any("decision_count" in e for e in errors)

    def test_duplicate_adr_refs_fails(self, tmp_path):
        path = _write_tmp(tmp_path, "BUNDLE-011.md", """
            ---
            bundle_id: BUNDLE-011
            title: Test Bundle
            date: 2025-01-01
            decision_count: 2
            ---

            ## Decisions

            | ADR ID  | Title       | Status   | Date       |
            |---------|-------------|----------|------------|
            | ADR-001 | First ADR   | accepted | 2025-01-01 |
            | ADR-001 | First Again | proposed | 2025-01-02 |
            | ADR-002 | Second ADR  | proposed | 2025-01-03 |
        """)
        errors = validate_bundle(path)
        assert any("Duplicate" in e or "duplicate" in e for e in errors)

    def test_non_integer_decision_count_fails(self, tmp_path):
        path = _write_tmp(tmp_path, "BUNDLE-012.md", """
            ---
            bundle_id: BUNDLE-012
            title: Test Bundle
            date: 2025-01-01
            decision_count: three
            ---

            ## Decisions

            | ADR ID  | Title       | Status   | Date       |
            |---------|-------------|----------|------------|
            | ADR-001 | First ADR   | accepted | 2025-01-01 |
        """)
        errors = validate_bundle(path)
        assert any("integer" in e.lower() for e in errors)

    def test_missing_bundle_id_fails(self, tmp_path):
        path = _write_tmp(tmp_path, "BUNDLE-013.md", """
            ---
            bundle_id:
            title: Test Bundle
            date: 2025-01-01
            decision_count: 1
            ---

            ## Decisions

            | ADR ID  | Title       | Status   | Date       |
            |---------|-------------|----------|------------|
            | ADR-001 | First ADR   | accepted | 2025-01-01 |
        """)
        errors = validate_bundle(path)
        assert any("bundle_id" in e for e in errors)

    def test_invalid_bundle_id_format(self, tmp_path):
        path = _write_tmp(tmp_path, "B-013.md", """
            ---
            bundle_id: B-013
            title: Test Bundle
            date: 2025-01-01
            decision_count: 1
            ---

            ## Decisions

            | ADR ID  | Title       | Status   | Date       |
            |---------|-------------|----------|------------|
            | ADR-001 | First ADR   | accepted | 2025-01-01 |
        """)
        errors = validate_bundle(path)
        assert any("bundle_id" in e.lower() or "format" in e.lower() for e in errors)

    def test_missing_title_fails(self, tmp_path):
        path = _write_tmp(tmp_path, "BUNDLE-014.md", """
            ---
            bundle_id: BUNDLE-014
            title:
            date: 2025-01-01
            decision_count: 1
            ---

            ## Decisions

            | ADR ID  | Title       | Status   | Date       |
            |---------|-------------|----------|------------|
            | ADR-001 | First ADR   | accepted | 2025-01-01 |
        """)
        errors = validate_bundle(path)
        assert any("title" in e for e in errors)

    def test_exact_count_match_passes(self, tmp_path):
        path = _write_tmp(tmp_path, "BUNDLE-015.md", """
            ---
            bundle_id: BUNDLE-015
            title: Three Decision Bundle
            date: 2025-01-01
            decision_count: 3
            ---

            ## Decisions

            | ADR ID  | Title       | Status   | Date       |
            |---------|-------------|----------|------------|
            | ADR-001 | First ADR   | accepted | 2025-01-01 |
            | ADR-002 | Second ADR  | proposed | 2025-01-02 |
            | ADR-003 | Third ADR   | accepted | 2025-01-03 |
        """)
        errors = validate_bundle(path)
        assert errors == []

    def test_no_front_matter_fails(self, tmp_path):
        path = _write_tmp(tmp_path, "BUNDLE-016.md", """
            # Not a bundle

            No front matter here.
        """)
        errors = validate_bundle(path)
        assert len(errors) > 0

    def test_zero_count_with_no_refs(self, tmp_path):
        path = _write_tmp(tmp_path, "BUNDLE-017.md", """
            ---
            bundle_id: BUNDLE-017
            title: Empty Bundle
            date: 2025-01-01
            decision_count: 0
            ---

            ## Decisions

            No decisions yet.
        """)
        errors = validate_bundle(path)
        assert errors == []

    def test_missing_decision_count_field(self, tmp_path):
        path = _write_tmp(tmp_path, "BUNDLE-018.md", """
            ---
            bundle_id: BUNDLE-018
            title: Test Bundle
            date: 2025-01-01
            decision_count:
            ---

            ## Decisions

            | ADR ID  | Title       | Status   | Date       |
            |---------|-------------|----------|------------|
            | ADR-001 | First ADR   | accepted | 2025-01-01 |
        """)
        errors = validate_bundle(path)
        assert len(errors) > 0
