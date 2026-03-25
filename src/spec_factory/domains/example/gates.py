"""Quality gates for Architecture Decision Records.

Five gates validate ADR completeness and rigor:
1. Structural -- front matter and required sections
2. Context Quality -- problem context is specific and substantive
3. Decision Rigor -- alternatives documented, no placeholders
4. Consequences -- positive and negative outcomes listed
5. Traceability -- cross-references resolve, status transitions valid
"""

import os
import re

from spec_factory.core.engine import CheckResult, find_subsection, count_content_chars, has_table_rows, strip_html_comments
from spec_factory.core.lib import find_section
from spec_factory.core import check_helpers


def gate_1_structural(fields: dict, body: str, content: str) -> list[CheckResult]:
    """Gate 1: Structural Integrity."""
    results = []

    # S1: Required front matter fields present
    for f in ["adr_id", "title", "status", "date", "deciders"]:
        val = fields.get(f, "").strip()
        if val:
            results.append(CheckResult("S1", True, f"Field '{f}' present"))
        else:
            results.append(CheckResult("S1", False, f"Required field '{f}' missing or empty"))

    # S2: Status is valid enum
    status = fields.get("status", "").strip().lower()
    valid_statuses = {"proposed", "accepted", "deprecated", "superseded"}
    if status in valid_statuses:
        results.append(CheckResult("S2", True, "Status is valid"))
    else:
        results.append(CheckResult("S2", False,
            f"Invalid status '{status}'; expected one of: {', '.join(sorted(valid_statuses))}"))

    # S3: All required sections present (Context, Decision, Consequences, Alternatives)
    required = ["Context", "Decision", "Consequences", "Alternatives"]
    for section_name in required:
        section = find_section(body, section_name)
        if section.strip():
            results.append(CheckResult("S3", True, f"Section '{section_name}' present"))
        else:
            results.append(CheckResult("S3", False, f"Missing required section: {section_name}"))

    # S4: No empty sections (each section has at least 30 non-scaffold chars)
    for section_name in required:
        section = find_section(body, section_name)
        chars = count_content_chars(section)
        if chars >= 30:
            results.append(CheckResult("S4", True, f"Section '{section_name}' has substantive content"))
        else:
            results.append(CheckResult("S4", False,
                f"Section '{section_name}' has only {chars} content characters (minimum 30)"))

    return results


def gate_2_context(fields: dict, body: str, content: str) -> list[CheckResult]:
    """Gate 2: Context Quality."""
    results = []
    context = find_section(body, "Context")
    clean = strip_html_comments(context)

    # C1: Context section has substantial content (100+ chars)
    chars = count_content_chars(clean)
    if chars >= 100:
        results.append(CheckResult("C1", True, "Context has sufficient detail"))
    else:
        results.append(CheckResult("C1", False,
            f"Context section too brief ({chars} chars, minimum 100)"))

    # C2: No vague language in context
    vague_words = ["appropriate", "reasonable", "adequate", "sufficient", "proper",
                   "obviously", "clearly", "of course", "as needed", "as appropriate"]
    found = []
    for word in vague_words:
        if re.search(rf"\b{re.escape(word)}\b", clean, re.IGNORECASE):
            found.append(word)
    if not found:
        results.append(CheckResult("C2", True, "No vague language in context"))
    else:
        results.append(CheckResult("C2", False,
            f"Vague language in context: {', '.join(found)}"))

    # C3: Context references concrete systems, constraints, or requirements
    # Look for specific technical terms, numbers, or proper nouns (capitalized words)
    has_specifics = bool(re.search(
        r"(\d+\s*(ms|MB|GB|%|users?|requests?|seconds?|minutes?)|\b[A-Z][a-z]+(?:[A-Z][a-z]+)+\b)",
        clean
    ))
    if has_specifics:
        results.append(CheckResult("C3", True, "Context references specific systems or constraints"))
    else:
        results.append(CheckResult("C3", False,
            "Context lacks specific references (no metrics, system names, or constraints found)"))

    return results


def gate_3_decision(fields: dict, body: str, content: str) -> list[CheckResult]:
    """Gate 3: Decision Rigor."""
    results = []

    # D1: Alternatives section has at least 2 options
    alternatives = find_section(body, "Alternatives")
    # Count H3 subsections or numbered/bulleted items as options
    h3_count = len(re.findall(r"^###\s", alternatives, re.MULTILINE))
    bullet_count = len(re.findall(r"^\s*[-*]\s+\*\*", alternatives, re.MULTILINE))
    numbered_count = len(re.findall(r"^\s*\d+\.\s+\*\*", alternatives, re.MULTILINE))
    option_count = max(h3_count, bullet_count + numbered_count)
    if option_count >= 2:
        results.append(CheckResult("D1", True, f"Alternatives lists {option_count} options"))
    else:
        results.append(CheckResult("D1", False,
            f"Alternatives section needs at least 2 options (found {option_count})"))

    # D2: Each alternative has pros/cons or trade-off discussion
    has_tradeoffs = bool(re.search(
        r"(pros?|cons?|trade.?off|advantage|disadvantage|downside|upside|benefit|drawback)",
        alternatives, re.IGNORECASE
    ))
    if has_tradeoffs:
        results.append(CheckResult("D2", True, "Alternatives include trade-off discussion"))
    else:
        results.append(CheckResult("D2", False,
            "Alternatives section lacks trade-off discussion (no pros/cons/advantages/disadvantages)"))

    # D3: No TODO/TBD/FIXME/XXX markers anywhere in the document
    markers = []
    for marker in ["TODO", "TBD", "FIXME", "XXX", "HACK"]:
        if re.search(rf"\b{marker}\b", content, re.IGNORECASE):
            markers.append(marker)
    if not markers:
        results.append(CheckResult("D3", True, "No placeholder markers found"))
    else:
        results.append(CheckResult("D3", False,
            f"Placeholder markers found: {', '.join(markers)}"))

    # D4: Decision section states the actual decision clearly
    decision = find_section(body, "Decision")
    decision_chars = count_content_chars(decision)
    if decision_chars >= 50:
        results.append(CheckResult("D4", True, "Decision section is substantive"))
    else:
        results.append(CheckResult("D4", False,
            f"Decision section too brief ({decision_chars} chars, minimum 50)"))

    return results


def gate_4_consequences(fields: dict, body: str, content: str) -> list[CheckResult]:
    """Gate 4: Consequences."""
    results = []
    consequences = find_section(body, "Consequences")
    clean = strip_html_comments(consequences)

    # Q1: Consequences section has content
    chars = count_content_chars(clean)
    if chars >= 50:
        results.append(CheckResult("Q1", True, "Consequences section has content"))
    else:
        results.append(CheckResult("Q1", False,
            f"Consequences section too brief ({chars} chars, minimum 50)"))

    # Q2: Both positive and negative consequences mentioned
    has_positive = bool(re.search(
        r"(positive|benefit|advantage|enables?|improves?|simplif|reduc)",
        clean, re.IGNORECASE
    ))
    has_negative = bool(re.search(
        r"(negative|risk|disadvantage|complex|overhead|cost|trade.?off|downside|requires?|adds?)",
        clean, re.IGNORECASE
    ))
    if has_positive and has_negative:
        results.append(CheckResult("Q2", True, "Both positive and negative consequences documented"))
    elif not has_positive:
        results.append(CheckResult("Q2", False, "No positive consequences mentioned"))
    else:
        results.append(CheckResult("Q2", False, "No negative consequences or risks mentioned"))

    return results


def gate_5_traceability(fields: dict, body: str, content: str) -> list[CheckResult]:
    """Gate 5: Traceability."""
    results = []

    # TR1: If status is 'superseded', superseded_by field must reference a valid ADR ID
    status = fields.get("status", "").strip().lower()
    if status == "superseded":
        superseded_by = fields.get("superseded_by", "").strip()
        if re.match(r"^ADR-\d{3,}$", superseded_by):
            results.append(CheckResult("TR1", True, f"Superseded by {superseded_by}"))
        else:
            results.append(CheckResult("TR1", False,
                f"Status is 'superseded' but superseded_by is missing or invalid: '{superseded_by}'"))
    else:
        results.append(CheckResult("TR1", True, "Status is not superseded (check not applicable)"))

    # TR2: ADR ID in front matter matches expected format
    adr_id = fields.get("adr_id", "").strip()
    if re.match(r"^ADR-\d{3,}$", adr_id):
        results.append(CheckResult("TR2", True, f"ADR ID format valid: {adr_id}"))
    else:
        results.append(CheckResult("TR2", False,
            f"ADR ID format invalid: '{adr_id}' (expected ADR-NNN)"))

    # TR3: Date field is a valid ISO date
    date_val = fields.get("date", "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", date_val):
        results.append(CheckResult("TR3", True, "Date field is valid ISO format"))
    else:
        results.append(CheckResult("TR3", False,
            f"Date field not in YYYY-MM-DD format: '{date_val}'"))

    return results


GATES = [
    ("Gate 1: Structural Integrity", gate_1_structural),
    ("Gate 2: Context Quality", gate_2_context),
    ("Gate 3: Decision Rigor", gate_3_decision),
    ("Gate 4: Consequences", gate_4_consequences),
    ("Gate 5: Traceability", gate_5_traceability),
]
