# Customization Guide

This guide walks you through adapting the spec-factory template for your own domain. By the end, you will have replaced the example ADR pipeline with your own artifact types and quality gates.

---

## Your First Custom Domain

### Step 1: Copy the Example Domain

```bash
cp -r src/spec_factory/domains/example src/spec_factory/domains/my_domain
```

Your domain package needs three files:
- `domain.py` -- defines `DomainConfig` with your artifact types
- `gates.py` -- gate functions for your primary artifact type (if using multi-gate validation)
- `validators.py` -- simple validators for secondary types (if needed)

### Step 2: Define Artifact Types

Edit `domains/my_domain/domain.py`. Each artifact type is an `ArtifactType` dataclass.

```python
from spec_factory.core.domain_types import DomainConfig, ArtifactType

config = DomainConfig(
    name="API Specs",
    artifact_types={
        "endpoint": ArtifactType(
            name="endpoint",
            display_name="API Endpoint Spec",
            directory="endpoints",
            file_pattern="EP-*.md",
            id_field="endpoint_id",
            id_pattern=r"^EP-\d{3,}$",
            required_fields=["endpoint_id", "title", "method", "path", "status"],
            enum_fields={
                "status": {"draft", "review", "approved", "deprecated"},
                "method": {"GET", "POST", "PUT", "PATCH", "DELETE"},
            },
            required_sections=["Description", "Request", "Response", "Error Codes"],
            gate_type="endpoint-quality",
            gates=GATES,  # imported from gates.py
        ),
        "changelog": ArtifactType(
            name="changelog",
            display_name="API Changelog",
            directory="changelogs",
            file_pattern="CL-*.md",
            id_field="changelog_id",
            id_pattern=r"^CL-\d{3,}$",
            required_fields=["changelog_id", "title", "date", "version"],
            required_sections=["Changes", "Migration Notes"],
            # No gates, no validator -- auto-generated validation
        ),
    },
    primary_type="endpoint",
)
```

For simple types like `changelog` above, you do not need to write any validation code. The engine auto-generates checks for required fields, enum values, ID format, required sections, and placeholder detection.

### Step 3: Write Gate Functions

Edit `domains/my_domain/gates.py`. Each gate is a function that receives parsed front matter, body text, and raw content, and returns a list of `CheckResult` objects.

```python
from spec_factory.core.engine import CheckResult
from spec_factory.core.lib import find_section
from spec_factory.core import check_helpers

def gate_1_structure(fields, body, content):
    """Gate 1: Structural checks."""
    results = []

    # Check required fields
    results.extend(check_helpers.check_required_fields(
        fields, ["endpoint_id", "title", "method", "path", "status"]
    ))

    # Check status enum
    results.append(check_helpers.check_enum_field(
        fields, "status", {"draft", "review", "approved", "deprecated"}
    ))

    # Check required sections exist with content
    for section in ["Description", "Request", "Response", "Error Codes"]:
        results.append(check_helpers.check_section_exists(body, section))

    return results

def gate_2_content(fields, body, content):
    """Gate 2: Content quality."""
    results = []

    # Check for TODO markers
    results.extend(check_helpers.check_no_todo_markers(content))

    # Check for subjective language in description
    description = find_section(body, "Description")
    results.extend(check_helpers.check_no_subjective_language(description))

    return results

GATES = [
    ("Gate 1: Structure", gate_1_structure),
    ("Gate 2: Content Quality", gate_2_content),
]
```

### Step 4: Write Validators for Simple Types

If a secondary artifact type needs logic beyond what the auto-generated validator provides, write a custom validator. The function receives a file path and returns a list of error strings (empty means pass).

```python
from spec_factory.core.lib import parse_front_matter, find_section
from spec_factory.core.engine import count_content_chars

def validate_changelog(filepath):
    """Validate an API changelog entry."""
    errors = []
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    fields, body, parse_errors = parse_front_matter(content)
    if fields is None:
        return parse_errors

    # Version must be semver
    import re
    version = fields.get("version", "")
    if not re.match(r"^v?\d+\.\d+\.\d+$", version):
        errors.append(f"Version '{version}' is not valid semver")

    # Migration Notes must have content if breaking changes
    if "breaking" in fields.get("title", "").lower():
        migration = find_section(body, "Migration Notes")
        if count_content_chars(migration) < 50:
            errors.append("Breaking change requires substantive Migration Notes")

    return errors
```

Then add `validator=validate_changelog` to the `ArtifactType` definition.

### Step 5: Create Test Fixtures

Add example artifacts under `tests/fixtures/` that exercise your types:

```
tests/fixtures/
    endpoints/
        EP-001-valid.md       # Passes all gates
        EP-002-failing.md     # Fails specific checks (for negative tests)
    changelogs/
        CL-001-valid.md
```

Write tests in `tests/unit/domains/my_domain/` that validate both passing and failing cases.

### Step 6: Update the CLI Import

Edit `src/spec_factory/cli.py`. Change one line:

```python
# Before:
from spec_factory.domains.example.domain import config

# After:
from spec_factory.domains.my_domain.domain import config
```

That is the only change needed in the CLI. Everything else -- type detection, validation routing, JSON output, audit trail -- adapts automatically from your `DomainConfig`.

### Step 7: Customize CI

Edit `.github/workflows/ci.yml` if needed. The default pipeline validates changed artifacts on every PR. You may want to:

- Add `py_compile` checks for your new domain modules in the `lint` job
- Adjust the coverage threshold in `pyproject.toml`
- Add artifact directories to `.gitignore` if using generated files

---

## Common Patterns

### Adding a Quality Gate

Add a new function to your `gates.py` and append it to the `GATES` list:

```python
def gate_3_security(fields, body, content):
    """Gate 3: Security review checklist."""
    results = []
    results.append(check_helpers.check_section_exists(
        body, "Security Considerations", min_chars=100
    ))
    results.extend(check_helpers.check_no_todo_markers(
        find_section(body, "Security Considerations")
    ))
    return results

GATES = [
    ("Gate 1: Structure", gate_1_structure),
    ("Gate 2: Content Quality", gate_2_content),
    ("Gate 3: Security", gate_3_security),
]
```

Gates are run in list order. The `--gate N` flag selects by position (1-indexed).

### Adding an Artifact Type

Add a new `ArtifactType` entry to `config.artifact_types` in `domain.py`. For types that only need field/enum/section validation, you do not need any custom code:

```python
"runbook": ArtifactType(
    name="runbook",
    display_name="Operations Runbook",
    directory="runbooks",
    file_pattern="RB-*.md",
    id_field="runbook_id",
    id_pattern=r"^RB-\d{3,}$",
    required_fields=["runbook_id", "title", "service", "last_verified"],
    required_sections=["Prerequisites", "Steps", "Rollback"],
),
```

Create the directory and the engine handles the rest.

### Adding an Enum Field

Add the field to `enum_fields` in your `ArtifactType`:

```python
enum_fields={
    "status": {"draft", "approved"},
    "priority": {"critical", "high", "medium", "low"},  # new
},
```

The auto-generated validator and `check_helpers.check_enum_field` both enforce enum constraints.

### Adding Cross-Reference Checks

Use `check_helpers.check_cross_references` in a gate function to verify that IDs mentioned in the body exist as files:

```python
def gate_traceability(fields, body, content):
    results = []
    results.extend(check_helpers.check_cross_references(
        body,
        id_pattern=r"REQ-\d{3,}",
        lookup_dir="requirements",
    ))
    return results
```

This scans the body for all matches of the pattern and verifies each referenced ID exists as a file in the lookup directory.

### Using Check Helpers

The `check_helpers` module provides reusable building blocks:

| Helper | Purpose |
|--------|---------|
| `check_required_fields(fields, names)` | All fields present and non-empty |
| `check_enum_field(fields, name, allowed)` | Field value in allowed set |
| `check_id_format(value, pattern)` | Value matches regex |
| `check_section_exists(body, heading, min_chars)` | H2 section present with content |
| `check_no_placeholders(fields)` | No `[placeholder]` or `YYYY-MM-DD` values |
| `check_no_subjective_language(text)` | No vague words ("fast", "appropriate") |
| `check_no_todo_markers(text)` | No TODO, TBD, FIXME, XXX, HACK |
| `check_cross_references(body, pattern, dir)` | Referenced IDs exist as files |
| `check_table_has_rows(text)` | Markdown table has data rows |

Each returns `CheckResult` objects. Compose them freely in your gate functions.
