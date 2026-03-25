"""Validation engine for spec-factory.

Orchestrates multi-gate validation against arbitrary artifact types.
All gate logic lives in domain plugins; the engine handles file I/O,
front-matter parsing, gate dispatch, and result formatting.

Usage::

    from spec_factory.core.engine import validate_artifact, format_report

    gates = [("Metadata", my_metadata_gate), ("Content", my_content_gate)]
    results = validate_artifact("specs/SPEC-001.md", gates)
    report, passed = format_report("specs/SPEC-001.md", results)
"""

import os
import re

from spec_factory.core.lib import parse_front_matter


# ---------------------------------------------------------------------------
# Check result type
# ---------------------------------------------------------------------------

class CheckResult:
    """Result of a single validation check.

    Attributes
    ----------
    check_id : str
        Short identifier (e.g. ``"S1"``, ``"R4"``).
    passed : bool
        Whether the check passed.
    message : str
        Human-readable description of the outcome.
    line : int
        1-based line number where the issue was found (0 if not applicable).
    """

    def __init__(self, check_id: str, passed: bool, message: str, line: int = 0):
        self.check_id = check_id
        self.passed = passed
        self.message = message
        self.line = line


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------

def find_subsection(section: str, heading_pattern: str) -> str:
    """Extract content under an H3 heading matching the pattern."""
    pattern = rf"^### {heading_pattern}"
    lines = section.split("\n")
    start = None
    for i, line in enumerate(lines):
        if re.match(pattern, line, re.IGNORECASE):
            start = i + 1
            break
    if start is None:
        return ""
    end = len(lines)
    for i in range(start, len(lines)):
        if re.match(r"^###\s", lines[i]):
            end = i
            break
    return "\n".join(lines[start:end])


def has_table_rows(text: str) -> bool:
    """Check if text contains markdown table data rows.

    Requires at least 3 pipe-delimited lines: header, separator, and one
    data row.
    """
    table_lines = [line for line in text.split("\n") if line.strip().startswith("|")]
    return len(table_lines) >= 3


def count_content_chars(text: str) -> int:
    """Count non-scaffold characters in markdown text.

    Strips headings, HTML comments, front-matter delimiters, table separator
    rows, and pipe characters so that empty table skeletons do not inflate
    the count.
    """
    count = 0
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("#") or stripped.startswith("<!--") or stripped == "---":
            continue
        # Skip table separator rows (e.g. |---|---|---|)
        if re.match(r"^\s*\|[\s\-:|\+]+\|\s*$", line):
            continue
        # Strip pipe characters from remaining lines
        stripped = stripped.replace("|", "")
        stripped = stripped.strip()
        count += len(stripped)
    return count


def strip_html_comments(text: str) -> str:
    """Remove HTML comments from text."""
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)


def strip_code_blocks(text: str) -> str:
    """Remove fenced code blocks from text."""
    return re.sub(r"```.*?```", "", text, flags=re.DOTALL)


def find_line_number(content: str, pattern: str) -> int:
    """Find the first line number (1-based) where pattern appears.

    Returns 0 if no match is found.
    """
    for i, line in enumerate(content.split("\n"), 1):
        if re.search(pattern, line, re.IGNORECASE):
            return i
    return 0


# ---------------------------------------------------------------------------
# Validation orchestrator
# ---------------------------------------------------------------------------

def validate_artifact(
    filepath: str,
    gates: list[tuple[str, object]],
) -> dict:
    """Run multi-gate validation on a single artifact file.

    Parameters
    ----------
    filepath : str
        Path to the markdown artifact.
    gates : list of (gate_name, gate_fn) tuples
        Each ``gate_fn`` has signature
        ``(fields: dict, body: str, content: str) -> list[CheckResult]``.

    Returns
    -------
    dict
        Mapping of ``{gate_name: [CheckResult, ...]}``.
        Empty dict for ``.gitkeep`` files.
    """
    basename = os.path.basename(filepath)
    if basename == ".gitkeep":
        return {}

    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
    except OSError as e:
        return {"File Error": [CheckResult("ERR", False, f"Cannot read file: {e}")]}

    fields, body, parse_errors = parse_front_matter(content)
    if fields is None:
        return {"Front Matter": [
            CheckResult("FM", False, err) for err in parse_errors
        ]}

    gate_results = {}
    for gate_name, gate_fn in gates:
        gate_results[gate_name] = gate_fn(fields, body, content)

    return gate_results


# ---------------------------------------------------------------------------
# Report formatting
# ---------------------------------------------------------------------------

def format_report(filepath: str, gate_results: dict) -> tuple[str, bool]:
    """Format validation results as a human-readable report.

    Returns ``(report_text, all_passed)``.
    """
    lines = [f"  {filepath}:"]
    all_passed = True
    for gate_name, checks in gate_results.items():
        gate_passed = all(c.passed for c in checks)
        status = "PASS" if gate_passed else "FAIL"
        if not gate_passed:
            all_passed = False
        lines.append(f"    {gate_name}: {status}")
        for check in checks:
            if not check.passed:
                loc = f" (line {check.line})" if check.line else ""
                lines.append(f"      [{check.check_id}] FAIL: {check.message}{loc}")
    return "\n".join(lines), all_passed


def build_json_result(filepath: str, gate_results: dict) -> dict:
    """Build a structured JSON-ready dict for a single artifact file.

    The returned dict has the shape::

        {
            "file": "path/to/artifact.md",
            "status": "PASS" | "FAIL",
            "gates_passed": int,
            "gates_total": int,
            "checks_passed": int,
            "checks_total": int,
            "gates": [ { "name": ..., "status": ..., "checks": [...] } ],
            "errors": ["[ID] message (line N)", ...],
        }
    """
    gates_json = []
    total_checks = 0
    passed_checks = 0
    gates_passed = 0
    gates_total = 0
    errors = []

    for gate_name, checks in gate_results.items():
        gates_total += 1
        gate_passed = all(c.passed for c in checks)
        if gate_passed:
            gates_passed += 1

        checks_json = []
        for c in checks:
            total_checks += 1
            if c.passed:
                passed_checks += 1
            else:
                loc = f" (line {c.line})" if c.line else ""
                errors.append(f"[{c.check_id}] {c.message}{loc}")
            checks_json.append({
                "id": c.check_id,
                "status": "PASS" if c.passed else "FAIL",
                "message": c.message if not c.passed else "",
            })

        gates_json.append({
            "name": gate_name,
            "status": "PASS" if gate_passed else "FAIL",
            "checks": checks_json,
        })

    file_passed = gates_passed == gates_total
    return {
        "file": filepath,
        "status": "PASS" if file_passed else "FAIL",
        "gates_passed": gates_passed,
        "gates_total": gates_total,
        "checks_passed": passed_checks,
        "checks_total": total_checks,
        "gates": gates_json,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Simple validator wrapper
# ---------------------------------------------------------------------------

def run_simple_validator(
    filepath: str,
    validator_fn: object,
) -> tuple[bool, list[str]]:
    """Run a simple validator that returns a list of error strings.

    Parameters
    ----------
    filepath : str
        Path to the artifact file.
    validator_fn : callable
        Function with signature ``(filepath: str) -> list[str]``.

    Returns
    -------
    (passed, errors)
        ``passed`` is True if the error list is empty.
    """
    errors = validator_fn(filepath)
    return (len(errors) == 0, errors)
