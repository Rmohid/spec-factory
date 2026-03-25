"""Generic shared utilities for spec-factory scripts.

Provides front-matter parsing, placeholder detection, section extraction,
and script versioning. All functions are domain-independent -- domain-specific
helpers belong in the domain plugin, not here.

Common usage::

    from spec_factory.core.lib import parse_front_matter, script_version
"""

import hashlib
import re
import subprocess


# ---------------------------------------------------------------------------
# Script identity
# ---------------------------------------------------------------------------

def script_version(script_path: str) -> str:
    """Return ``'git:<12-char-blob-sha>'`` or ``'sha256:<12-char-hash>'`` fallback.

    Uses ``git hash-object <path>`` for verifiable identity.  Falls back
    to SHA-256 of file content if git is unavailable or the path is not
    in a repo.
    """
    try:
        r = subprocess.run(
            ["git", "hash-object", script_path],
            capture_output=True, text=True, timeout=5,
        )
        if r.returncode == 0 and r.stdout.strip():
            return f"git:{r.stdout.strip()[:12]}"
    except (OSError, subprocess.TimeoutExpired):
        pass

    try:
        with open(script_path, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        return f"sha256:{digest[:12]}"
    except OSError:
        return "unknown"


# ---------------------------------------------------------------------------
# Front-matter parsing
# ---------------------------------------------------------------------------

def parse_front_matter(content: str) -> tuple[dict[str, str] | None, str, list[str]]:
    """Parse YAML front matter from simple ``key: value`` pairs.

    Returns ``(fields_dict, body, errors)``.

    - *fields_dict* is ``None`` if front matter cannot be found at all.
    - *body* is the content after the closing ``---``.
    - *errors* is a list of error strings (parse warnings/failures).

    Uses partition on the first colon to split key from value, which
    correctly preserves colons in values (e.g. URLs like ``https://...``).
    Warns on duplicate keys instead of silently overwriting.
    """
    errors: list[str] = []
    lines = content.split("\n")

    if not lines or lines[0].strip() != "---":
        return None, content, ["No YAML front matter found (file must start with ---)"]

    close_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            close_idx = i
            break

    if close_idx is None:
        return None, content, ["YAML front matter not closed (missing second ---)"]

    fields: dict[str, str] = {}
    for line_num, line in enumerate(lines[1:close_idx], start=2):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        key, sep, raw_value = stripped.partition(":")
        if not sep:
            errors.append(f"Line {line_num}: malformed field (no colon): {stripped}")
            continue

        key = key.strip()
        if not key:
            errors.append(f"Line {line_num}: empty key")
            continue

        value = raw_value.strip()
        # Strip surrounding quotes (single or double)
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]

        if key in fields:
            errors.append(f"Line {line_num}: duplicate key '{key}' (overwriting previous value)")
        fields[key] = value

    body = "\n".join(lines[close_idx + 1:])
    return fields, body, errors


# ---------------------------------------------------------------------------
# Placeholder detection
# ---------------------------------------------------------------------------

# Default patterns that identify unfilled template placeholders.
# Domain plugins can extend this list via is_placeholder(value, extra_patterns).
_DEFAULT_PLACEHOLDER_PATTERNS = [
    re.compile(r"^\[.*\]$"),       # [placeholder text]
    re.compile(r"^YYYY-MM-DD$"),   # template date default
]


def is_placeholder(value: str, extra_patterns: list[re.Pattern] | None = None) -> bool:
    """Check if a value looks like an unfilled template placeholder.

    Parameters
    ----------
    value : str
        The field value to test.
    extra_patterns : list of compiled regex, optional
        Additional domain-specific patterns to check (e.g. ``re.compile(r"^REQ-NNN$")``).
    """
    patterns = _DEFAULT_PLACEHOLDER_PATTERNS
    if extra_patterns:
        patterns = patterns + extra_patterns
    for pattern in patterns:
        if pattern.match(value):
            return True
    return False


# ---------------------------------------------------------------------------
# Section extraction
# ---------------------------------------------------------------------------

def find_section(body: str, heading_pattern: str) -> str:
    """Extract content under an H2 heading matching the pattern.

    Returns the text between the matched ``## ...`` heading and the next H2
    (or end of document).  The heading pattern is matched after an optional
    leading section number (e.g. ``## 3. Design`` matches pattern ``Design``).
    """
    pattern = rf"^## \d*\.?\s*{heading_pattern}"
    lines = body.split("\n")
    start = None
    for i, line in enumerate(lines):
        if re.match(pattern, line, re.IGNORECASE):
            start = i + 1
            break
    if start is None:
        return ""
    end = len(lines)
    for i in range(start, len(lines)):
        if re.match(r"^## ", lines[i]):
            end = i
            break
    return "\n".join(lines[start:end])
