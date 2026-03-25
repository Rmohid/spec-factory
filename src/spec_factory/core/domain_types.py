"""Domain configuration types for spec-factory plugins.

A domain plugin (e.g. ``911-spec-factory``) defines its artifact types and
validation rules by constructing a ``DomainConfig``. The core engine uses
this config to discover files, run validators, and produce reports without
any domain-specific knowledge baked in.

Minimal usage::

    from spec_factory.core.domain_types import ArtifactType, DomainConfig

    adr = ArtifactType(
        name="adr",
        display_name="Architecture Decision Record",
        directory="decisions",
        file_pattern="ADR-*.md",
        id_field="adr_id",
        id_pattern=r"^ADR-\\d{3,}$",
        required_fields=["adr_id", "title", "status", "date"],
        enum_fields={"status": {"proposed", "accepted", "rejected"}},
        required_sections=["Context", "Decision", "Consequences"],
    )

    config = DomainConfig(
        name="my-domain",
        artifact_types={"adr": adr},
        primary_type="adr",
    )
"""

from dataclasses import dataclass, field
from typing import Callable


@dataclass
class ArtifactType:
    """Schema definition for one kind of artifact (requirement, spec, ADR, etc.).

    Attributes
    ----------
    name : str
        Short machine key (e.g. ``"adr"``).
    display_name : str
        Human-readable label (e.g. ``"Architecture Decision Record"``).
    directory : str
        Relative directory where artifacts of this type live.
    file_pattern : str
        Glob pattern for discovering files (e.g. ``"ADR-*.md"``).
    id_field : str
        Front-matter field that holds the artifact's unique ID.
    id_pattern : str
        Regex that the ID value must match.
    required_fields : list[str]
        Front-matter fields that must be present and non-empty.
    enum_fields : dict[str, set[str]]
        Fields constrained to a fixed set of allowed values.
    allow_empty : set[str]
        Fields that are required but may be left blank initially.
    required_sections : list[str]
        H2 headings that must appear in the body with substantive content.
    gate_type : str
        Audit gate identifier (e.g. ``"spec-temper"``).
    gates : list[tuple[str, Callable]]
        Ordered list of ``(gate_name, gate_fn)`` pairs for multi-gate
        validation.  Each ``gate_fn`` has the signature
        ``(fields: dict, body: str, content: str) -> list[CheckResult]``.
    validator : Callable or None
        Simple validator function with signature
        ``(filepath: str) -> list[str]`` returning error strings.
        Used for artifact types that do not need multi-gate validation.
    """

    name: str
    display_name: str
    directory: str
    file_pattern: str
    id_field: str
    id_pattern: str
    required_fields: list[str]
    enum_fields: dict[str, set[str]] = field(default_factory=dict)
    allow_empty: set[str] = field(default_factory=set)
    required_sections: list[str] = field(default_factory=list)
    gate_type: str = ""
    gates: list[tuple[str, Callable]] = field(default_factory=list)
    validator: Callable | None = None


@dataclass
class DomainConfig:
    """Top-level configuration for a spec-factory domain plugin.

    Attributes
    ----------
    name : str
        Domain identifier (e.g. ``"911-cloud"``, ``"payments"``).
    artifact_types : dict[str, ArtifactType]
        Map of artifact type name to its definition.
    primary_type : str
        The artifact type key that uses multi-gate validation (i.e. the
        artifact whose ``gates`` list is populated).
    """

    name: str
    artifact_types: dict[str, ArtifactType]
    primary_type: str
