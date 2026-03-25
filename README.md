# Spec Factory

[![CI](https://github.com/rmohid/spec-factory/actions/workflows/ci.yml/badge.svg)](https://github.com/rmohid/spec-factory/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)

## The Problem

Spec reviews are subjective and unenforceable. Two reviewers look at the same document and give different feedback. Quality checks exist as local pre-commit hooks that any developer can skip with `--no-verify`. There is no centralized gate, no audit trail, and no way to prove after the fact that a document was reviewed before it merged.

The result: quality depends on who happens to review the document and whether they remember all the criteria. This does not scale.

## What This Is

`spec-factory` is a Python CLI template for deterministic specification validation. It validates Markdown documents with YAML front matter against a fixed set of rules and produces identical output on every machine, every time, for the same input.

Zero runtime dependencies. Python 3.11+ standard library only.

This is a **template repository**. You fork it, define your domain's artifact types and quality gates, and run it locally and in CI. The example domain (an ADR pipeline) ships as a working reference implementation that you replace with your own.

The core engine, CLI, audit trail, and CI pipeline were extracted from a production tool that validates emergency system specifications. The domain-specific logic was removed and replaced with a generic plugin architecture.

## Quick Start

### Prerequisites

- Python 3.11 or later
- Git

### Installation

```bash
git clone <your-fork-url>
cd spec-factory

# Install in development mode (includes test dependencies)
pip install -e ".[dev]"

# Verify installation
spec-factory --help
```

### Your First Validation

```bash
# Validate an example ADR
spec-factory validate docs/example-artifacts/decisions/ADR-001.md

# Validate an example proposal
spec-factory validate docs/example-artifacts/proposals/PROP-001.md

# Validate all artifacts in the factory
spec-factory validate --all

# Check factory status
spec-factory status

# JSON output for scripting
spec-factory status --json
```

### Running Tests

```bash
# Run the full test suite
pytest

# Run with coverage
pytest --cov
```

---

## How It Works

### Artifact Types

The tool validates Markdown files with YAML front matter. Each artifact type is defined as an `ArtifactType` dataclass specifying its directory, file pattern, required fields, enum constraints, and required sections. The CLI auto-detects the type from the file path and name.

There are three validation paths, selected automatically per artifact type:

1. **Multi-gate validation** -- for primary artifacts with ordered quality gates (e.g., the ADR type). Each gate is a Python function that receives parsed front matter and body text and returns a list of pass/fail check results.

2. **Custom validator** -- for artifact types that need logic beyond what the config can express. A function receives the file path and returns a list of error strings.

3. **Auto-generated validation** -- for simple artifact types. The engine checks required fields, enum constraints, ID format, required sections, and placeholder detection directly from the `ArtifactType` config. No custom code needed.

### Quality Gates

Gates are ordered validation stages for the primary artifact type. Each gate is a Python function with the signature `(fields, body, content) -> list[CheckResult]`. Gates run in sequence and produce a structured report showing which checks passed or failed, with check IDs and line numbers.

You can run all gates at once or target a single gate during iterative development:

```bash
# Run only Gate 2 while working on context quality
spec-factory validate adr --gate 2 decisions/ADR-001.md
```

### Audit Trail

Every validation run can produce a JSONL audit record capturing what was validated, when, by whom, which version of the validation code ran (git blob SHA), and which commit the artifact belonged to. File locking (`fcntl.flock`) prevents corruption from concurrent writes.

See [ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full data model and runtime flows.

---

## The Example Domain

The template ships with an **ADR Pipeline** domain as a working reference. It defines four artifact types and five quality gates.

### Artifact Types

| Type | Directory | Pattern | Validation |
|------|-----------|---------|------------|
| **Architecture Decision Record** | `decisions/` | `ADR-*.md` | 5 quality gates |
| **Change Proposal** | `proposals/` | `PROP-*.md` | Custom validator |
| **Review Report** | `reviews/` | `REV-*.md` | Custom validator |
| **Decision Bundle** | `bundles/` | `BUNDLE-*.md` | Custom validator |

### ADR Quality Gates

| Gate | Name | What It Validates |
|------|------|-------------------|
| **1** | Structural Integrity | Front matter fields present, status enum valid, all sections exist with content |
| **2** | Context Quality | Context section has 100+ chars of specific detail, no vague language, concrete system references |
| **3** | Decision Rigor | 2+ alternatives with trade-offs, no TODO/TBD markers, decision section is substantive |
| **4** | Consequences | Both positive and negative outcomes documented |
| **5** | Traceability | Superseded ADRs reference successors, ID format valid, date is ISO format |

Example artifacts are in `docs/example-artifacts/`.

---

## Customizing for Your Domain

The template is designed to be forked and adapted. The customization surface is small:

1. Copy `src/spec_factory/domains/example/` to your domain directory
2. Define your `ArtifactType` entries in `domain.py`
3. Write gate functions or validators
4. Change the import in `cli.py` (one line)

See [CUSTOMIZATION.md](docs/CUSTOMIZATION.md) for a step-by-step walkthrough with code examples.

---

## CLI Reference

### `spec-factory validate`

Validate one or more artifact files.

```bash
# Validate specific files (type auto-detected)
spec-factory validate decisions/ADR-001.md proposals/PROP-001.md

# Validate all artifacts in the factory
spec-factory validate --all

# Validate only files changed in the current PR (used by CI)
spec-factory validate --changed
spec-factory validate --changed --base origin/main

# Override auto-detected type
spec-factory validate --type proposal some-oddly-named-file.md

# Run a specific quality gate (primary type only)
spec-factory validate adr --gate 3 decisions/ADR-001.md

# JSON output for scripting
spec-factory validate --json decisions/ADR-001.md
```

Exit codes:
- `0` -- all checks passed
- `1` -- one or more validation failures
- `2` -- usage error (bad arguments, file not found)

### `spec-factory status`

Display artifact counts across the factory.

```bash
spec-factory status          # Human-readable output
spec-factory status --json   # Machine-readable JSON
```

### `spec-factory audit`

Query the JSONL audit trail.

```bash
spec-factory audit                          # Latest record per gate type
spec-factory audit --gate adr-quality       # Filter by gate type
spec-factory audit --result FAIL            # Show only failures
spec-factory audit --pipeline pipeline/B1   # Filter by pipeline directory
```

---

## Design Decisions

### Zero Runtime Dependencies

The entire tool runs on the Python 3.11+ standard library. No PyYAML, no Click, no third-party packages. This means zero supply-chain attack surface, no version conflicts, and works in air-gapped networks.

The trade-off is a custom YAML front matter parser that uses `str.partition(":")` to split on the first colon. It only supports flat key-value pairs (no nested objects, no lists), which is all that front matter requires. It has comprehensive edge-case tests.

### Git as the Database

Specifications are prose documents. They belong in version control. Git provides version history, branching for concurrent development, chain of custody via commit signatures, and offline access.

The audit trail is JSONL files in the repository. For the expected volume (tens to hundreds of artifacts per year), scanning JSONL is instantaneous.

### Forensic Audit Trail

Every audit record includes the git blob SHA of the validator script that produced the result. You can prove not just "artifact X passed on date Y" but "artifact X at commit A was validated by code at commit B, and the result was PASS."

### Python Gates, Not YAML

Quality gates are Python functions, not YAML rule definitions. This is deliberate. YAML-based rule engines inevitably grow a custom DSL that is harder to debug, test, and extend than straightforward Python. Gate functions are testable with pytest, debuggable with a standard debugger, and readable by anyone who knows Python.

---

## CI Pipeline

The GitHub Actions workflow (`.github/workflows/ci.yml`) runs three jobs:

| Job | What It Does | Merge Blocked If |
|-----|-------------|------------------|
| **test** | Runs pytest on Python 3.11 and 3.12 with a 70% coverage floor | Tests fail or coverage drops |
| **lint** | Compiles key source files (`py_compile`) | Syntax error in committed code |
| **validate** | Runs `spec-factory validate --changed` against the PR diff | Any artifact fails validation |

The validate job uses the same CLI that runs locally. A document that passes on your machine will pass in CI.

---

## Further Reading

- [Architecture](docs/ARCHITECTURE.md) -- system boundaries, data model, runtime flows, domain plugin system
- [Customization Guide](docs/CUSTOMIZATION.md) -- step-by-step instructions for adapting the template to your domain
