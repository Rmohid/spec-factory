# Architecture

This document describes the architecture of spec-factory, a template for deterministic specification validation. The project was extracted from [911-spec-factory-cloud](https://github.com/Versaterm-Public-Safety/911-spec-factory-cloud), where it validated NG911 emergency system specifications. The domain-specific logic was removed; the core engine, CLI, audit trail, and CI pipeline remain.

---

## 1. Goals

1. **Deterministic validation.** The same input produces the same output on every machine. No randomness, no model inference, no environment-dependent behavior.
2. **CI gating.** Validation runs in GitHub Actions and blocks merges on failure. Developers cannot skip it.
3. **Forensic audit trail.** Every validation run is recorded with enough metadata to prove which code validated which artifact at which commit.
4. **Zero dependencies.** Python 3.11+ standard library only. No supply chain to audit.
5. **Domain-agnostic core.** The engine knows nothing about ADRs, specs, or requirements. All domain knowledge lives in a plugin package.

---

## 2. System Boundaries

```
+------------------------------------------------------------------+
|  spec-factory (this repo)                                        |
|                                                                  |
|  +------------------+    +------------------+    +-----------+   |
|  |   CLI (cli.py)   |--->|  Engine (core/)  |--->| Audit     |   |
|  |   - parse args   |    |  - parse YAML FM |    | (JSONL)   |   |
|  |   - detect type  |    |  - run gates     |    +-----------+   |
|  |   - route cmds   |    |  - format report |                    |
|  +--------+---------+    +--------+---------+                    |
|           |                       |                              |
|           v                       v                              |
|  +------------------+    +------------------+                    |
|  | Domain Plugin    |    | Check Helpers    |                    |
|  | (domains/...)    |    | (check_helpers)  |                    |
|  | - ArtifactTypes  |    | - field checks   |                    |
|  | - Gate functions  |    | - section checks |                    |
|  | - Validators     |    | - xref checks    |                    |
|  +------------------+    +------------------+                    |
+------------------------------------------------------------------+

Outside:
  - Git (version control, commit SHAs for audit)
  - GitHub Actions (CI runner)
  - Markdown files with YAML front matter (the artifacts being validated)
```

**Inside the boundary:** CLI, validation engine, front-matter parser, check helpers, domain plugin, audit trail.

**Outside the boundary:** Git, CI runner, artifact files, editors, any AI writing tools. The tool validates artifacts; it does not create or modify them.

---

## 3. Component Architecture

### Package Layout

```
src/spec_factory/
    cli.py                  # Entry point: arg parsing, type detection, subcommands
    core/
        lib.py              # Shared: YAML parser, placeholder detection, section extraction
        engine.py           # CheckResult type, validation orchestrator, report formatting
        check_helpers.py    # Reusable check building blocks for gate functions
        domain_types.py     # ArtifactType and DomainConfig dataclasses
        audit/
            audit.py        # JSONL append, query, gate proof verification
    domains/
        example/
            domain.py       # DomainConfig for the ADR Pipeline example
            gates.py        # 5 quality gate functions for ADRs
            validators.py   # Simple validators for proposals, reviews, bundles
```

### Dependency Direction

Dependencies flow inward. Domain plugins import from core; core never imports from domains.

```
domains/ --imports--> core/domain_types, core/engine, core/check_helpers, core/lib
cli.py   --imports--> domains/<active>/domain (the one-line import)
cli.py   --imports--> core/engine, core/lib, core/audit
```

The active domain is selected by a single import in `cli.py`:

```python
from spec_factory.domains.example.domain import config
```

Changing this line switches the entire tool to a different domain.

---

## 4. Data Model

### ArtifactType

Each artifact type is defined by an `ArtifactType` dataclass:

| Field | Purpose |
|-------|---------|
| `name` | Machine key (e.g., `"adr"`) |
| `display_name` | Human label (e.g., `"Architecture Decision Record"`) |
| `directory` | Where files live (e.g., `"decisions"`) |
| `file_pattern` | Glob for discovery (e.g., `"ADR-*.md"`) |
| `id_field` / `id_pattern` | Front-matter ID field and its regex |
| `required_fields` | Fields that must be present and non-empty |
| `enum_fields` | Fields constrained to a set of allowed values |
| `required_sections` | H2 headings that must exist with substantive content |
| `gates` | Ordered list of `(name, function)` tuples for multi-gate validation |
| `validator` | Simple validator function `(filepath) -> list[str]` |

A `DomainConfig` bundles multiple `ArtifactType` definitions and identifies the primary type (the one using multi-gate validation).

### Quality Gates

Each gate function has the signature:

```python
def gate_fn(fields: dict, body: str, content: str) -> list[CheckResult]
```

`CheckResult` carries a check ID, pass/fail boolean, human-readable message, and optional line number. Gates are run in order by the engine.

### Audit Trail Schema

Each JSONL record contains:

| Field | Example |
|-------|---------|
| `id` | `audit-20250115T143022-001` |
| `timestamp` | `2025-01-15T14:30:22Z` |
| `gate_type` | `adr-quality` |
| `script` | `cli.py` |
| `script_version` | `git:a1b2c3d4e5f6` |
| `lib_version` | `git:f6e5d4c3b2a1` |
| `files_validated` | `["decisions/ADR-001.md"]` |
| `result` | `PASS` or `FAIL` |
| `detail` | `{"gates_passed": 5, "gates_failed": 0}` |
| `commit_sha` | `a1b2c3d4e5f6` |
| `invoker` | `cli` or `pre-commit` |
| `hostname` | `build-runner-03` |

---

## 5. Runtime Flows

### Local Validation

```
1. User runs: spec-factory validate decisions/ADR-001.md
2. CLI detects artifact type from path/filename
3. CLI looks up ArtifactType in DomainConfig
4. If type has gates:  engine.validate_artifact() runs all gates
   If type has validator:  call validator(filepath)
   Otherwise:  auto-validate from ArtifactType config fields
5. Format results as human-readable report or JSON
6. Exit 0 (pass) or 1 (fail)
```

### CI Validation

```
1. GitHub Actions runs: spec-factory validate --changed --base origin/main
2. CLI runs git diff to find changed files
3. Changed files are matched against ArtifactType patterns
4. Each matched file is validated (same logic as local)
5. Exit code gates the merge
```

### Audit Trail Write

```
1. Caller invokes audit.append_record() with gate type, result, files
2. Module acquires exclusive file lock (fcntl.flock)
3. Generates timestamp, sequence number, script version (git blob SHA)
4. Appends single JSONL line to audit-trail.jsonl
5. Lock released on file close
```

---

## 6. CI Pipeline

Three jobs in `.github/workflows/ci.yml`:

| Job | Trigger | Fails On |
|-----|---------|----------|
| `test` | push + PR | pytest failure or coverage below 70% |
| `lint` | push + PR | `py_compile` syntax error |
| `validate` | PR only | any artifact fails `spec-factory validate --changed` |

The validate job uses `fetch-depth: 0` for full history so that `git diff` works against the base branch.

---

## 7. Domain Plugin System

### Creating a Domain

A domain is a Python package under `src/spec_factory/domains/` that exports a `config` object of type `DomainConfig`. The minimum structure:

```
domains/my_domain/
    __init__.py
    domain.py       # exports config = DomainConfig(...)
    gates.py        # gate functions (if using multi-gate validation)
    validators.py   # simple validators (optional)
```

### How Types Are Detected

The CLI detects artifact type by:
1. Matching the file basename against each type's `file_pattern` (fnmatch)
2. Matching a directory component against each type's `directory`

First match wins. The `--type` flag overrides auto-detection.

### Adding an Artifact Type

Define a new `ArtifactType` in your domain's `domain.py` and add it to the `artifact_types` dict. For simple types, the engine auto-generates validation from the config fields. For complex types, write a custom validator or gate functions.

---

## 8. YAML Parser

The front-matter parser (`core/lib.py:parse_front_matter`) is a custom implementation that handles flat `key: value` pairs. It uses `str.partition(":")` to split on the first colon, which correctly preserves colons in values (URLs, timestamps).

Why not PyYAML: zero-dependency constraint. The parser only needs flat key-value pairs, so a full YAML parser is unnecessary complexity.

Limitations: no nested objects, no lists, no multi-line values. If your domain needs these, extend or replace the parser.

---

## 9. Architecture Decisions

| Decision | Rationale |
|----------|-----------|
| Zero runtime dependencies | No supply chain to audit. Works in air-gapped networks. |
| Git as database | Specs are prose in version control. JSONL scanning is instant at this scale. |
| Python gate functions | Testable, debuggable, no custom DSL to learn. |
| Single import for domain switching | Minimal coupling between CLI and domain. |
| `fcntl.flock` for audit concurrency | Simplest correct solution for Unix. Windows single-user works fine. |
| Custom YAML parser | Avoids PyYAML dependency. Flat key-value is sufficient. |
| Auto-generated validators | Reduces boilerplate for simple types that only need field/enum/section checks. |

---

## 10. Scaling Assumptions

The tool is designed for repositories with tens to hundreds of artifacts validated by small-to-medium teams.

| Assumption | Limit | Reconsider When |
|------------|-------|-----------------|
| JSONL audit scanning | Instant | >20K records (add index file) |
| Sequential gate execution | <1s per artifact | >1000 artifacts (add parallel execution) |
| Flat YAML front matter | Sufficient | Domain needs nested structures (extend parser) |
| Single-domain CLI | One domain active | Multiple domains in one repo (add domain flag) |
| fcntl file locking | Unix-only concurrency | Windows CI or multi-process Windows (use lock file) |
