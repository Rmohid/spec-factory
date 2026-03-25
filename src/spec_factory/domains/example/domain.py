"""ADR Pipeline domain configuration.

Demonstrates how to configure spec-factory for Architecture Decision Records
with four artifact types: ADRs (primary, multi-gate), proposals, reviews,
and decision bundles (simple validators).
"""

from spec_factory.core.domain_types import DomainConfig, ArtifactType
from spec_factory.domains.example.gates import GATES
from spec_factory.domains.example.validators import validate_proposal, validate_review, validate_bundle

config = DomainConfig(
    name="ADR Pipeline",
    artifact_types={
        "adr": ArtifactType(
            name="adr",
            display_name="Architecture Decision Record",
            directory="decisions",
            file_pattern="ADR-*.md",
            id_field="adr_id",
            id_pattern=r"^ADR-\d{3,}$",
            required_fields=["adr_id", "title", "status", "date", "deciders"],
            enum_fields={
                "status": {"proposed", "accepted", "deprecated", "superseded"},
            },
            allow_empty={"superseded_by"},
            required_sections=["Context", "Decision", "Consequences", "Alternatives"],
            gate_type="adr-quality",
            gates=GATES,
        ),
        "proposal": ArtifactType(
            name="proposal",
            display_name="Change Proposal",
            directory="proposals",
            file_pattern="PROP-*.md",
            id_field="proposal_id",
            id_pattern=r"^PROP-\d{3,}$",
            required_fields=["proposal_id", "title", "status", "date", "author"],
            enum_fields={
                "status": {"draft", "submitted", "accepted", "rejected", "withdrawn"},
            },
            required_sections=["Problem Statement", "Proposed Change", "Impact"],
            gate_type="proposal-review",
            validator=validate_proposal,
        ),
        "review": ArtifactType(
            name="review",
            display_name="Review Report",
            directory="reviews",
            file_pattern="REV-*.md",
            id_field="review_id",
            id_pattern=r"^REV-\d{3,}$",
            required_fields=["review_id", "title", "status", "date", "reviewer", "adr_ref"],
            enum_fields={
                "status": {"open", "approved", "changes-requested", "closed"},
            },
            required_sections=["Summary", "Findings", "Recommendation"],
            gate_type="review-validation",
            validator=validate_review,
        ),
        "bundle": ArtifactType(
            name="bundle",
            display_name="Decision Bundle",
            directory="bundles",
            file_pattern="BUNDLE-*.md",
            id_field="bundle_id",
            id_pattern=r"^BUNDLE-\d{3,}$",
            required_fields=["bundle_id", "title", "date", "decision_count"],
            required_sections=["Decisions"],
            gate_type="bundle-integrity",
            validator=validate_bundle,
        ),
    },
    primary_type="adr",
)
