"""Tests for ADR quality gates.

Each gate function is tested directly with fixture files and inline
test data. Gate functions accept (fields, body, content) and return
a list of CheckResult objects.
"""

import os
import textwrap

import pytest

from spec_factory.core.lib import parse_front_matter
from spec_factory.domains.example.gates import (
    gate_1_structural,
    gate_2_context,
    gate_3_decision,
    gate_4_consequences,
    gate_5_traceability,
)
from tests.conftest import FIXTURES_DIR


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_fixture(relative_path: str) -> tuple[dict, str, str]:
    """Load a fixture file and return (fields, body, content)."""
    filepath = os.path.join(FIXTURES_DIR, relative_path)
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    fields, body, _ = parse_front_matter(content)
    return fields, body, content


def _parse_inline(text: str) -> tuple[dict, str, str]:
    """Parse inline markdown text and return (fields, body, content)."""
    content = textwrap.dedent(text).strip()
    fields, body, _ = parse_front_matter(content)
    return fields, body, content


def _check_ids(results) -> dict:
    """Build a {check_id: passed} map from a list of CheckResult objects."""
    out = {}
    for r in results:
        if r.check_id not in out:
            out[r.check_id] = r.passed
        else:
            # If any check of that ID fails, the ID counts as failed
            out[r.check_id] = out[r.check_id] and r.passed
    return out


# ---------------------------------------------------------------------------
# Fixture data
# ---------------------------------------------------------------------------

VALID_ADR = "decisions/ADR-001-valid.md"
FAILING_STRUCTURE = "decisions/ADR-002-failing-structure.md"
FAILING_RIGOR = "decisions/ADR-003-failing-rigor.md"


# ===================================================================
# Gate 1: Structural Integrity
# ===================================================================

class TestGate1Structural:
    """Gate 1 validates front-matter fields and required sections."""

    def test_valid_adr_passes_all_checks(self):
        fields, body, content = _load_fixture(VALID_ADR)
        results = gate_1_structural(fields, body, content)
        assert all(r.passed for r in results), [
            r.message for r in results if not r.passed
        ]

    def test_missing_required_field_fails_s1(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-010
            title: Test ADR
            status: proposed
            date: 2025-01-01
            deciders:
            ---

            ## Context

            This is a long enough context section to satisfy the character
            minimum for structural checks with more than thirty characters.

            ## Decision

            We will adopt the new approach because it solves the stated
            problem with minimal overhead and no new dependencies.

            ## Consequences

            The consequence is that maintenance burden decreases and the
            system becomes simpler for new contributors to understand.

            ## Alternatives

            Alternative approaches were considered and evaluated before
            arriving at this particular decision documented here.
        """)
        results = gate_1_structural(fields, body, content)
        ids = _check_ids(results)
        assert ids["S1"] is False

    def test_empty_adr_id_fails_s1(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id:
            title: Test
            status: proposed
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            Substantial context content that is long enough to pass checks
            for structural integrity section minimum character count.

            ## Decision

            We decided to proceed with the recommended option for this test
            artifact so that the decision section has enough content.

            ## Consequences

            The consequences are net positive with some manageable trade-offs
            that the team is prepared to handle going forward in production.

            ## Alternatives

            We evaluated several alternative approaches before settling on
            this one because the trade-offs were most favorable here.
        """)
        results = gate_1_structural(fields, body, content)
        ids = _check_ids(results)
        assert ids["S1"] is False

    def test_invalid_status_fails_s2(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-010
            title: Test
            status: invalid_status
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            Substantial context content that meets the minimum character count
            requirement for the structural integrity gate validation.

            ## Decision

            We decided to implement the proposed approach after careful review
            of all the available options and their associated trade-offs.

            ## Consequences

            The consequences include improved maintainability and reduced risk
            of regressions in the affected subsystem going forward.

            ## Alternatives

            Multiple alternatives were considered including doing nothing and
            a complete rewrite of the affected component from scratch.
        """)
        results = gate_1_structural(fields, body, content)
        ids = _check_ids(results)
        assert ids["S2"] is False

    def test_missing_section_fails_s3(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-010
            title: Test
            status: proposed
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            Substantial context content that meets the minimum character count
            requirement for the structural integrity gate validation.

            ## Decision

            We decided to implement the proposed approach after careful review
            of all the available options and their associated trade-offs.

            ## Consequences

            The consequences include improved maintainability and reduced risk
            of regressions in the affected subsystem going forward.
        """)
        # Missing Alternatives section
        results = gate_1_structural(fields, body, content)
        ids = _check_ids(results)
        assert ids["S3"] is False

    def test_empty_section_fails_s4(self):
        """ADR-002 has an empty Consequences section -> S4 fails."""
        fields, body, content = _load_fixture(FAILING_STRUCTURE)
        results = gate_1_structural(fields, body, content)
        ids = _check_ids(results)
        assert ids["S4"] is False

    def test_all_fields_present_passes_s1(self):
        fields, body, content = _load_fixture(VALID_ADR)
        results = gate_1_structural(fields, body, content)
        s1_results = [r for r in results if r.check_id == "S1"]
        assert all(r.passed for r in s1_results)

    def test_valid_status_passes_s2(self):
        fields, body, content = _load_fixture(VALID_ADR)
        results = gate_1_structural(fields, body, content)
        s2 = [r for r in results if r.check_id == "S2"]
        assert all(r.passed for r in s2)


# ===================================================================
# Gate 2: Context Quality
# ===================================================================

class TestGate2Context:
    """Gate 2 checks context specificity and substance."""

    def test_valid_context_passes(self):
        fields, body, content = _load_fixture(VALID_ADR)
        results = gate_2_context(fields, body, content)
        assert all(r.passed for r in results), [
            r.message for r in results if not r.passed
        ]

    def test_brief_context_fails_c1(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-020
            title: Test
            status: proposed
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            Too short.

            ## Decision

            Some decision content here.
        """)
        results = gate_2_context(fields, body, content)
        ids = _check_ids(results)
        assert ids["C1"] is False

    def test_vague_language_fails_c2(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-021
            title: Test
            status: proposed
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            The system performance is not adequate and we need to make
            appropriate changes to ensure proper handling of requests.
            We should do whatever is reasonable to fix the latency
            problems that users have reported. The current architecture
            obviously cannot scale to meet the demands of the growing
            user base and the AuthManager requires 500ms response times.

            ## Decision

            Some decision content here.
        """)
        results = gate_2_context(fields, body, content)
        ids = _check_ids(results)
        assert ids["C2"] is False

    def test_context_without_specifics_fails_c3(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-022
            title: Test
            status: proposed
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            The system needs improvement because the current approach is
            not working well for the team. We have been discussing this
            for several weeks and the consensus is that something needs
            to change in the architecture. The problem is that the code
            is hard to maintain and debug when issues arise in production.

            ## Decision

            Some decision content here.
        """)
        results = gate_2_context(fields, body, content)
        ids = _check_ids(results)
        assert ids["C3"] is False

    def test_context_with_metrics_passes_c3(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-023
            title: Test
            status: proposed
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            The AuthManager service handles 500 requests per second and
            must maintain a response time under 200ms at the 99th
            percentile to meet the SLA requirements documented in the
            operations runbook for the production environment.

            ## Decision

            Some decision content here.
        """)
        results = gate_2_context(fields, body, content)
        ids = _check_ids(results)
        assert ids["C3"] is True


# ===================================================================
# Gate 3: Decision Rigor
# ===================================================================

class TestGate3Decision:
    """Gate 3 checks alternatives, trade-offs, and completeness."""

    def test_valid_adr_passes_all(self):
        fields, body, content = _load_fixture(VALID_ADR)
        results = gate_3_decision(fields, body, content)
        assert all(r.passed for r in results), [
            r.message for r in results if not r.passed
        ]

    def test_only_one_alternative_fails_d1(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-030
            title: Test
            status: proposed
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            Some context content here.

            ## Decision

            We decided to implement the approach as described in the proposal
            after careful review of all available options and trade-offs.

            ## Consequences

            Net positive outcomes documented here.

            ## Alternatives

            ### Option A: The Only Option

            This was the only alternative we considered and it has
            advantages and disadvantages worth documenting.
        """)
        results = gate_3_decision(fields, body, content)
        ids = _check_ids(results)
        assert ids["D1"] is False

    def test_two_alternatives_passes_d1(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-031
            title: Test
            status: proposed
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            Some context.

            ## Decision

            We decided on option B because it best balances the requirements
            against the implementation cost and long-term maintenance burden.

            ## Consequences

            Net positive outcomes documented here.

            ## Alternatives

            ### Option A: First Approach

            This approach has the advantage of simplicity but the disadvantage
            of not scaling well under load.

            ### Option B: Second Approach

            This approach scales better and has a reasonable trade-off in
            terms of implementation complexity.
        """)
        results = gate_3_decision(fields, body, content)
        ids = _check_ids(results)
        assert ids["D1"] is True

    def test_todo_markers_fail_d3(self):
        """ADR-003 contains TODO/TBD markers."""
        fields, body, content = _load_fixture(FAILING_RIGOR)
        results = gate_3_decision(fields, body, content)
        ids = _check_ids(results)
        assert ids["D3"] is False

    def test_tbd_marker_fails_d3(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-033
            title: Test
            status: proposed
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            Some context content here.

            ## Decision

            We will do something. TBD on the exact implementation details.

            ## Consequences

            Net positive outcomes.

            ## Alternatives

            ### Option A

            First approach with pros and cons documented.

            ### Option B

            Second approach with different trade-offs.
        """)
        results = gate_3_decision(fields, body, content)
        ids = _check_ids(results)
        assert ids["D3"] is False

    def test_brief_decision_fails_d4(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-034
            title: Test
            status: proposed
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            Some context.

            ## Decision

            Use option B.

            ## Consequences

            Net positive.

            ## Alternatives

            ### Option A

            First approach with its own pros and cons analysis.

            ### Option B

            Second approach with a different set of trade-offs.
        """)
        results = gate_3_decision(fields, body, content)
        ids = _check_ids(results)
        assert ids["D4"] is False

    def test_substantive_decision_passes_d4(self):
        fields, body, content = _load_fixture(VALID_ADR)
        results = gate_3_decision(fields, body, content)
        d4 = [r for r in results if r.check_id == "D4"]
        assert all(r.passed for r in d4)

    def test_no_tradeoffs_fails_d2(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-035
            title: Test
            status: proposed
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            Some context.

            ## Decision

            We decided to implement the approach described here because it
            solves the identified problem in a straightforward manner.

            ## Consequences

            Outcomes documented here.

            ## Alternatives

            ### Way A

            This path relies on a new library integration.

            ### Way B

            This path uses the existing SDK as a basis.
        """)
        results = gate_3_decision(fields, body, content)
        ids = _check_ids(results)
        assert ids["D2"] is False


# ===================================================================
# Gate 4: Consequences
# ===================================================================

class TestGate4Consequences:
    """Gate 4 checks for positive and negative consequences."""

    def test_valid_adr_passes(self):
        fields, body, content = _load_fixture(VALID_ADR)
        results = gate_4_consequences(fields, body, content)
        assert all(r.passed for r in results), [
            r.message for r in results if not r.passed
        ]

    def test_only_positive_consequences_fails_q2(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-040
            title: Test
            status: proposed
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            Some context.

            ## Decision

            Some decision.

            ## Consequences

            This change enables faster iteration and improves developer
            productivity. It simplifies the deployment process. The benefit
            is significant and the improvement will be immediately visible
            to the team members who work on the affected subsystem daily.

            ## Alternatives

            Some alternatives.
        """)
        results = gate_4_consequences(fields, body, content)
        ids = _check_ids(results)
        assert ids["Q2"] is False

    def test_only_negative_consequences_fails_q2(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-041
            title: Test
            status: proposed
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            Some context.

            ## Decision

            Some decision.

            ## Consequences

            There is significant risk that this change introduces more
            complexity and overhead into the system. The cost of the
            migration is high. The downside is that debugging becomes
            harder and the team will need substantial training time.

            ## Alternatives

            Some alternatives.
        """)
        results = gate_4_consequences(fields, body, content)
        ids = _check_ids(results)
        assert ids["Q2"] is False

    def test_both_positive_and_negative_passes_q2(self):
        fields, body, content = _load_fixture(VALID_ADR)
        results = gate_4_consequences(fields, body, content)
        q2 = [r for r in results if r.check_id == "Q2"]
        assert all(r.passed for r in q2)

    def test_too_brief_consequences_fails_q1(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-042
            title: Test
            status: proposed
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            Some context.

            ## Decision

            Some decision.

            ## Consequences

            Good and bad.

            ## Alternatives

            Some alternatives.
        """)
        results = gate_4_consequences(fields, body, content)
        ids = _check_ids(results)
        assert ids["Q1"] is False

    def test_empty_consequences_section_fails(self):
        """ADR-002 has an empty Consequences section."""
        fields, body, content = _load_fixture(FAILING_STRUCTURE)
        results = gate_4_consequences(fields, body, content)
        ids = _check_ids(results)
        assert ids["Q1"] is False


# ===================================================================
# Gate 5: Traceability
# ===================================================================

class TestGate5Traceability:
    """Gate 5 checks cross-references, ID format, and dates."""

    def test_valid_adr_passes(self):
        fields, body, content = _load_fixture(VALID_ADR)
        results = gate_5_traceability(fields, body, content)
        assert all(r.passed for r in results), [
            r.message for r in results if not r.passed
        ]

    def test_valid_adr_id_passes_tr2(self):
        fields, body, content = _load_fixture(VALID_ADR)
        results = gate_5_traceability(fields, body, content)
        tr2 = [r for r in results if r.check_id == "TR2"]
        assert all(r.passed for r in tr2)

    def test_invalid_adr_id_fails_tr2(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: INVALID-01
            title: Test
            status: proposed
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            Some context.
        """)
        results = gate_5_traceability(fields, body, content)
        ids = _check_ids(results)
        assert ids["TR2"] is False

    def test_adr_id_too_few_digits_fails_tr2(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-01
            title: Test
            status: proposed
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            Some context.
        """)
        results = gate_5_traceability(fields, body, content)
        ids = _check_ids(results)
        assert ids["TR2"] is False

    def test_superseded_without_superseded_by_fails_tr1(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-050
            title: Test
            status: superseded
            date: 2025-01-01
            deciders: Someone
            superseded_by:
            ---

            ## Context

            Some context.
        """)
        results = gate_5_traceability(fields, body, content)
        ids = _check_ids(results)
        assert ids["TR1"] is False

    def test_superseded_with_valid_ref_passes_tr1(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-051
            title: Test
            status: superseded
            date: 2025-01-01
            deciders: Someone
            superseded_by: ADR-052
            ---

            ## Context

            Some context.
        """)
        results = gate_5_traceability(fields, body, content)
        ids = _check_ids(results)
        assert ids["TR1"] is True

    def test_non_superseded_passes_tr1(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-053
            title: Test
            status: accepted
            date: 2025-01-01
            deciders: Someone
            ---

            ## Context

            Some context.
        """)
        results = gate_5_traceability(fields, body, content)
        ids = _check_ids(results)
        assert ids["TR1"] is True

    def test_valid_date_passes_tr3(self):
        fields, body, content = _load_fixture(VALID_ADR)
        results = gate_5_traceability(fields, body, content)
        tr3 = [r for r in results if r.check_id == "TR3"]
        assert all(r.passed for r in tr3)

    def test_invalid_date_fails_tr3(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-054
            title: Test
            status: proposed
            date: 01/15/2025
            deciders: Someone
            ---

            ## Context

            Some context.
        """)
        results = gate_5_traceability(fields, body, content)
        ids = _check_ids(results)
        assert ids["TR3"] is False

    def test_empty_date_fails_tr3(self):
        fields, body, content = _parse_inline("""
            ---
            adr_id: ADR-055
            title: Test
            status: proposed
            date:
            deciders: Someone
            ---

            ## Context

            Some context.
        """)
        results = gate_5_traceability(fields, body, content)
        ids = _check_ids(results)
        assert ids["TR3"] is False
