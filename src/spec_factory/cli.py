"""CLI entry point for spec-factory.

Provides deterministic, config-independent validation that produces
identical output regardless of who runs it or their environment.

The active domain is selected by a single import line below.  To switch
domains, change the ``from ... import config`` line to point at your
domain package.

Usage:
    spec-factory validate <path> [path...]
    spec-factory validate --all
    spec-factory validate --changed [--base origin/main]
    spec-factory validate <primary_type> --gate N <path>
    spec-factory status [--json]
    spec-factory audit [--gate TYPE] [--result PASS|FAIL]

Exit codes: 0 = pass, 1 = fail, 2 = usage error.
"""

import argparse
import fnmatch
import glob as globmod
import json
import os
import re
import subprocess
import sys

from spec_factory.domains.example.domain import config
from spec_factory.core.lib import parse_front_matter
from spec_factory.core import engine
from spec_factory.core import check_helpers
from spec_factory.core.audit import audit as _audit_mod


# ---------------------------------------------------------------------------
# Type detection
# ---------------------------------------------------------------------------

def detect_type(filepath: str) -> str | None:
    """Detect artifact type from file path using domain config.

    Checks each artifact type definition in order:
    1. File basename matches the type's ``file_pattern`` (fnmatch).
    2. A directory component in the path matches the type's ``directory``.

    Returns the artifact type name or ``None``.
    """
    basename = os.path.basename(filepath)
    parts = filepath.replace("\\", "/").split("/")

    for name, art_type in config.artifact_types.items():
        if fnmatch.fnmatch(basename, art_type.file_pattern):
            return name

    for name, art_type in config.artifact_types.items():
        if art_type.directory in parts:
            return name

    return None


# ---------------------------------------------------------------------------
# Validation for a single file
# ---------------------------------------------------------------------------

def _validate_one(filepath: str, artifact_type: str | None = None,
                  gate: int | None = None,
                  json_output: bool = False) -> tuple[bool, str]:
    """Validate a single file.  Returns ``(passed, output_text)``."""
    if artifact_type is None:
        artifact_type = detect_type(filepath)

    if artifact_type is None:
        msg = f"  {filepath}: cannot detect artifact type (use --type)"
        if json_output:
            return False, json.dumps({"file": filepath, "status": "FAIL",
                                      "error": "cannot detect artifact type"})
        return False, msg

    if artifact_type not in config.artifact_types:
        msg = f"  {filepath}: unknown artifact type '{artifact_type}'"
        if json_output:
            return False, json.dumps({"file": filepath, "status": "FAIL",
                                      "error": f"unknown artifact type '{artifact_type}'"})
        return False, msg

    art_type = config.artifact_types[artifact_type]

    try:
        # Path 1: multi-gate validation (primary artifact type with gates)
        if art_type.gates:
            return _validate_gated(filepath, art_type, gate, json_output)

        # Path 2: custom validator function
        if art_type.validator is not None:
            return _validate_custom(filepath, art_type, json_output)

        # Path 3: auto-generated validation from ArtifactType config
        return _validate_auto(filepath, art_type, json_output)

    except Exception as e:
        msg = f"  {filepath}: error: {e}"
        if json_output:
            return False, json.dumps({"file": filepath, "status": "ERROR",
                                      "error": str(e)})
        return False, msg


def _validate_gated(filepath: str, art_type, gate: int | None,
                    json_output: bool) -> tuple[bool, str]:
    """Validate using the multi-gate engine (primary artifact type)."""
    if gate is not None:
        if gate < 1 or gate > len(art_type.gates):
            msg = f"gate {gate} out of range (1-{len(art_type.gates)})"
            if json_output:
                return False, json.dumps({"file": filepath, "status": "FAIL",
                                          "error": msg})
            return False, f"  {filepath}: {msg}"

        try:
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()
        except OSError as e:
            msg = f"cannot read file: {e}"
            if json_output:
                return False, json.dumps({"file": filepath, "status": "FAIL",
                                          "error": msg})
            return False, f"  {filepath}: {msg}"

        fields, body, _errors = parse_front_matter(content)
        if fields is None:
            msg = "invalid front matter"
            if json_output:
                return False, json.dumps({"file": filepath, "status": "FAIL",
                                          "error": msg})
            return False, f"  {filepath}: {msg}"

        gate_name, gate_fn = art_type.gates[gate - 1]
        checks = gate_fn(fields, body, content)
        gate_results = {gate_name: checks}
    else:
        gate_results = engine.validate_artifact(filepath, art_type.gates)

    if not gate_results:
        if json_output:
            return True, json.dumps({"file": filepath, "status": "PASS"})
        return True, f"  {filepath}: skipped"

    if json_output:
        result = engine.build_json_result(filepath, gate_results)
        return result["status"] == "PASS", json.dumps(result, indent=2)

    report, passed = engine.format_report(filepath, gate_results)
    return passed, report


def _validate_custom(filepath: str, art_type,
                     json_output: bool) -> tuple[bool, str]:
    """Validate using a custom validator function that returns list[str] errors."""
    errors = art_type.validator(filepath)
    passed = len(errors) == 0

    if json_output:
        result = {"file": filepath, "status": "PASS" if passed else "FAIL",
                  "errors": errors}
        return passed, json.dumps(result, indent=2)

    if passed:
        return True, f"  {filepath}: PASS"

    lines = [f"  {filepath}: FAIL"]
    for e in errors:
        lines.append(f"    {e}")
    return False, "\n".join(lines)


def _validate_auto(filepath: str, art_type,
                   json_output: bool) -> tuple[bool, str]:
    """Auto-generate validation from ArtifactType config fields.

    Runs the following checks in order:
    - parse front matter
    - check_required_fields
    - check_enum_fields for each enum_field
    - check_id_format on the id_field
    - check_section_exists for each required_section
    - check_no_placeholders
    """
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
    except OSError as e:
        msg = f"cannot read file: {e}"
        if json_output:
            return False, json.dumps({"file": filepath, "status": "FAIL",
                                      "error": msg})
        return False, f"  {filepath}: {msg}"

    fields, body, parse_errors = parse_front_matter(content)
    errors: list[str] = []

    if fields is None:
        errors.extend(parse_errors)
    else:
        # Required fields
        errors.extend(
            check_helpers.check_required_fields(fields, art_type.required_fields)
        )

        # Enum fields
        for field_name, allowed in art_type.enum_fields.items():
            errors.extend(
                check_helpers.check_enum_fields(fields, field_name, allowed)
            )

        # ID format
        if art_type.id_field and art_type.id_pattern:
            errors.extend(
                check_helpers.check_id_format(
                    fields, art_type.id_field, art_type.id_pattern
                )
            )

        # Required sections
        for section in art_type.required_sections:
            errors.extend(
                check_helpers.check_section_exists(body, section)
            )

        # Placeholder check
        errors.extend(
            check_helpers.check_no_placeholders(fields)
        )

    passed = len(errors) == 0

    if json_output:
        result = {"file": filepath, "status": "PASS" if passed else "FAIL",
                  "errors": errors}
        return passed, json.dumps(result, indent=2)

    if passed:
        return True, f"  {filepath}: PASS"

    lines = [f"  {filepath}: FAIL"]
    for e in errors:
        lines.append(f"    {e}")
    return False, "\n".join(lines)


# ---------------------------------------------------------------------------
# Repo helpers
# ---------------------------------------------------------------------------

def _find_repo_root(start: str = ".") -> str:
    """Walk up to find directory containing .git."""
    d = os.path.abspath(start)
    while True:
        if os.path.isdir(os.path.join(d, ".git")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return os.path.abspath(start)
        d = parent


# ---------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------

def cmd_validate(args) -> int:
    """Validate one or more artifact files."""
    if args.changed:
        return _validate_changed(args)

    if args.all:
        return _validate_all(args)

    if not args.paths:
        print("error: specify paths, --all, or --changed", file=sys.stderr)
        return 2

    all_passed = True
    results = []

    for path in args.paths:
        if not os.path.isfile(path):
            print(f"  {path}: file not found", file=sys.stderr)
            all_passed = False
            continue
        passed, output = _validate_one(
            path,
            artifact_type=args.type,
            gate=args.gate,
            json_output=args.json_output,
        )
        if not passed:
            all_passed = False
        if args.json_output:
            results.append(json.loads(output))
        else:
            print(output)

    if args.json_output:
        print(json.dumps(results, indent=2))

    return 0 if all_passed else 1


def _validate_all(args) -> int:
    """Validate all artifacts in the factory.

    Builds glob patterns from config.artifact_types: for each type,
    glob(repo_root / art_type.directory / art_type.file_pattern).
    """
    repo_root = _find_repo_root()

    files_found: list[tuple[str, str]] = []
    for name, art_type in config.artifact_types.items():
        pattern = os.path.join(repo_root, art_type.directory, art_type.file_pattern)
        for filepath in sorted(globmod.glob(pattern)):
            files_found.append((filepath, name))

    if not files_found:
        print("No artifacts found to validate.")
        return 0

    all_passed = True
    results = []
    for filepath, artifact_type in files_found:
        passed, output = _validate_one(
            filepath, artifact_type=artifact_type,
            json_output=args.json_output,
        )
        if not passed:
            all_passed = False
        if args.json_output:
            results.append(json.loads(output))
        else:
            print(output)

    if args.json_output:
        print(json.dumps(results, indent=2))

    return 0 if all_passed else 1


def _validate_changed(args) -> int:
    """Validate only files changed relative to a base branch.

    Builds regex patterns from config.artifact_types: for each type,
    ``^<directory>/.*\\.md$`` is used to filter the git diff output.
    """
    base = args.base or "origin/main"

    try:
        result = subprocess.run(
            ["git", "diff", "--name-only", f"{base}...HEAD"],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode != 0:
            # Fall back to two-dot diff (no merge-base)
            result = subprocess.run(
                ["git", "diff", "--name-only", base],
                capture_output=True, text=True, timeout=10,
            )
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"error: git diff failed: {e}", file=sys.stderr)
        return 2

    changed_files = [f.strip() for f in result.stdout.splitlines() if f.strip()]

    # Build regex patterns from config
    artifact_patterns: list[tuple[str, str]] = []
    for name, art_type in config.artifact_types.items():
        pattern = rf"^{re.escape(art_type.directory)}/.*\.md$"
        artifact_patterns.append((pattern, name))

    to_validate: list[tuple[str, str]] = []
    for filepath in changed_files:
        for pattern, artifact_type in artifact_patterns:
            if re.match(pattern, filepath):
                to_validate.append((filepath, artifact_type))
                break

    if not to_validate:
        print("No changed artifacts to validate.")
        return 0

    all_passed = True
    results = []
    for filepath, artifact_type in to_validate:
        if not os.path.isfile(filepath):
            continue  # file deleted in this branch
        passed, output = _validate_one(
            filepath, artifact_type=artifact_type,
            json_output=args.json_output,
        )
        if not passed:
            all_passed = False
        if args.json_output:
            results.append(json.loads(output))
        else:
            print(output)

    if args.json_output:
        print(json.dumps(results, indent=2))

    return 0 if all_passed else 1


def cmd_status(args) -> int:
    """Show factory status dashboard.

    Counts files per artifact type using glob patterns from config.
    """
    repo_root = _find_repo_root()

    counts: dict[str, int] = {}
    for name, art_type in config.artifact_types.items():
        pattern = os.path.join(repo_root, art_type.directory, art_type.file_pattern)
        counts[name] = len(globmod.glob(pattern))

    if args.json_output:
        print(json.dumps({"repo_root": repo_root, "domain": config.name,
                          "counts": counts}, indent=2))
    else:
        print(f"Spec Factory [{config.name}]: {repo_root}")
        print()
        for name, art_type in config.artifact_types.items():
            print(f"  {art_type.display_name}: {counts[name]}")

    return 0


def cmd_audit(args) -> int:
    """Query audit trail records.

    Collects valid gate types from artifact types that have a ``gate_type``
    set in the domain config.
    """
    repo_root = _find_repo_root()
    gate_type = args.gate
    result_filter = args.result

    # Build valid gate types from config
    valid_gate_types: set[str] = set()
    for art_type in config.artifact_types.values():
        if art_type.gate_type:
            valid_gate_types.add(art_type.gate_type)

    if gate_type and gate_type not in valid_gate_types:
        print(f"error: invalid gate type '{gate_type}'", file=sys.stderr)
        print(f"  valid types: {', '.join(sorted(valid_gate_types))}",
              file=sys.stderr)
        return 2

    if gate_type:
        rec = _audit_mod.get_latest_record(
            repo_root, gate_type,
            result=result_filter,
            pipeline_dir=args.pipeline,
        )
        if rec is None:
            print("No matching audit record found.")
            return 0
        print(json.dumps(rec, indent=2))
    else:
        for gt in sorted(valid_gate_types):
            rec = _audit_mod.get_latest_record(repo_root, gt, result=result_filter)
            if rec:
                status = f"{rec['result']} ({rec['timestamp']})"
            else:
                status = "no records"
            print(f"  {gt}: {status}")

    return 0


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser.  Exposed for testing."""
    parser = argparse.ArgumentParser(
        prog="spec-factory",
        description=f"Deterministic specification validation [{config.name}].",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # -- validate --
    type_choices = list(config.artifact_types.keys())

    val = subparsers.add_parser("validate", help="Validate specification artifacts")
    val.add_argument("paths", nargs="*", metavar="PATH",
                     help="File(s) to validate")
    val.add_argument("--all", action="store_true",
                     help="Validate all artifacts in factory")
    val.add_argument("--changed", action="store_true",
                     help="Validate only changed files (CI mode)")
    val.add_argument("--base", metavar="REF",
                     help="Base branch for --changed (default: origin/main)")
    val.add_argument("--type", choices=type_choices,
                     help="Override auto-detected artifact type")
    val.add_argument("--gate", type=int, metavar="N",
                     help="Run only gate N (primary type only)")
    val.add_argument("--json", dest="json_output", action="store_true",
                     help="Output JSON")
    val.set_defaults(func=cmd_validate)

    # -- status --
    st = subparsers.add_parser("status", help="Show factory status")
    st.add_argument("--json", dest="json_output", action="store_true",
                    help="Output JSON")
    st.set_defaults(func=cmd_status)

    # -- audit --
    au = subparsers.add_parser("audit", help="Query audit trail")
    au.add_argument("--gate", metavar="TYPE",
                    help="Filter by gate type")
    au.add_argument("--result", metavar="RESULT",
                    help="Filter by result (PASS, FAIL)")
    au.add_argument("--pipeline", metavar="DIR",
                    help="Pipeline directory")
    au.set_defaults(func=cmd_audit)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
