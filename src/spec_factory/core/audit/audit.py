"""Unified audit logging for spec-factory quality gates.

Provides ``append_record()``, ``get_latest_record()``, ``verify_gate_proof()``,
and ``regenerate_validation_log_md()`` for all validation scripts and the
pre-commit hook.

Uses only Python 3 stdlib -- no external dependencies.
"""

import datetime
try:
    import fcntl
except ImportError:
    fcntl = None  # Windows: no file locking available
import json
import os
import re
import socket
import subprocess
import tempfile


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

GLOBAL_LOG_RELPATH = os.path.join("audit", "audit-trail.jsonl")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _repo_root_from(start: str) -> str:
    """Walk up to find the repo root (directory containing .git)."""
    d = os.path.abspath(start)
    while True:
        if os.path.isdir(os.path.join(d, ".git")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return os.path.abspath(start)
        d = parent


def _commit_sha() -> str:
    """Return the current HEAD commit SHA (first 12 chars) or 'uncommitted'."""
    try:
        r = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=5,
        )
        return r.stdout.strip()[:12] if r.returncode == 0 else "uncommitted"
    except (OSError, subprocess.TimeoutExpired):
        return "uncommitted"


def _next_seq(log_path: str, timestamp_str: str) -> int:
    """Return the next sequence number for records sharing *timestamp_str*."""
    seq = 0
    if os.path.isfile(log_path):
        try:
            with open(log_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    rid = rec.get("id", "")
                    if timestamp_str in rid:
                        seq += 1
        except OSError:
            pass
    return seq + 1


def _log_path(repo_root: str, pipeline_dir: str | None) -> str:
    """Return the audit-trail.jsonl path for the given scope."""
    if pipeline_dir:
        return os.path.join(repo_root, pipeline_dir, "audit-trail.jsonl")
    return os.path.join(repo_root, GLOBAL_LOG_RELPATH)


# ---------------------------------------------------------------------------
# Core API
# ---------------------------------------------------------------------------

def append_record(
    repo_root: str,
    gate_type: str,
    script_name: str,
    script_path: str,
    files: list[str],
    result: str,
    detail: dict | None = None,
    invoker: str | None = None,
    pipeline_dir: str | None = None,
    valid_gate_types: set[str] | None = None,
) -> dict:
    """Write one JSONL record to the appropriate audit log.

    Parameters
    ----------
    repo_root : str
        Absolute path to the repository root.
    gate_type : str
        Identifier for the quality gate (e.g. ``"spec-temper"``).
    script_name : str
        Short name of the validation script (e.g. ``"validate-spec.py"``).
    script_path : str
        Absolute path to the script, used for ``script_version()``.
    files : list[str]
        Files that were validated (relative to repo root).
    result : str
        ``"PASS"``, ``"FAIL"``, or ``"NEEDS-REVIEW"``.
    detail : dict, optional
        Arbitrary structured detail (gates passed, checks, etc.).
    invoker : str, optional
        ``"pre-commit"``, ``"cli"``, etc.  Defaults to ``AUDIT_INVOKER``
        env var or ``"cli"``.
    pipeline_dir : str, optional
        Relative path to the pipeline directory (e.g. ``"pipeline/B1"``).
        If set, the record is written to that directory's audit log;
        otherwise to the global audit log.
    valid_gate_types : set[str], optional
        If provided, *gate_type* is validated against this set and a
        ``ValueError`` is raised on mismatch.  If ``None``, gate type
        validation is skipped (useful for generic / dynamic domains).

    Returns
    -------
    dict
        The record that was written.
    """
    from spec_factory.core.lib import script_version

    if valid_gate_types is not None and gate_type not in valid_gate_types:
        raise ValueError(
            f"Invalid gate_type '{gate_type}'; expected one of {valid_gate_types}"
        )

    now = datetime.datetime.now(datetime.timezone.utc)
    ts_str = now.strftime("%Y%m%dT%H%M%S")
    ts_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    log_file = _log_path(repo_root, pipeline_dir)

    lib_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib.py")
    lib_path = os.path.normpath(lib_path)

    record = {
        "timestamp": ts_iso,
        "gate_type": gate_type,
        "script": script_name,
        "script_version": script_version(script_path),
        "lib_version": script_version(lib_path),
        "files_validated": files,
        "result": result,
        "detail": detail or {},
        "commit_sha": _commit_sha(),
        "invoker": invoker or os.environ.get("AUDIT_INVOKER", "cli"),
        "hostname": socket.gethostname(),
    }

    os.makedirs(os.path.dirname(log_file), exist_ok=True)

    # Acquire exclusive lock before reading seq and writing.  This prevents
    # two concurrent processes from computing the same sequence number.
    with open(log_file, "a", encoding="utf-8") as f:
        if fcntl is not None:
            fcntl.flock(f, fcntl.LOCK_EX)
        seq = _next_seq(log_file, ts_str)
        record["id"] = f"audit-{ts_str}-{seq:03d}"
        f.write(json.dumps(record, separators=(",", ":")) + "\n")
        # lock released when f is closed

    return record


def get_latest_record(
    repo_root: str,
    gate_type: str,
    result: str | list[str] | None = None,
    pipeline_dir: str | None = None,
    files_pattern: str | None = None,
) -> dict | None:
    """Find the most recent matching audit record.

    Parameters
    ----------
    repo_root : str
        Absolute path to the repository root.
    gate_type : str
        Filter to records of this gate type.
    result : str or list[str], optional
        Filter to records with this result (e.g. ``"PASS"``).
    pipeline_dir : str, optional
        Scope to a pipeline-specific audit log.
    files_pattern : str, optional
        Regex applied to each entry in ``files_validated``.

    Returns
    -------
    dict or None
    """
    log_file = _log_path(repo_root, pipeline_dir)
    if not os.path.isfile(log_file):
        return None

    if isinstance(result, str):
        result = [result]

    latest = None
    with open(log_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("gate_type") != gate_type:
                continue
            if result and rec.get("result") not in result:
                continue
            if files_pattern:
                matched = any(
                    re.search(files_pattern, fp)
                    for fp in rec.get("files_validated", [])
                )
                if not matched:
                    continue
            # Keep the latest by timestamp (records are append-only)
            latest = rec

    return latest


def verify_gate_proof(
    repo_root: str,
    gate_type: str,
    required_results: list[str] | None = None,
    max_age_hours: float = 168,
    pipeline_dir: str | None = None,
) -> tuple[bool, str]:
    """Check whether qualifying audit proof exists.

    Returns
    -------
    (bool, reason)
        ``True`` if proof found, ``False`` with an explanatory reason.
    """
    if required_results is None:
        required_results = ["PASS"]

    rec = get_latest_record(repo_root, gate_type, result=required_results,
                            pipeline_dir=pipeline_dir)
    if rec is None:
        return False, (
            f"No {gate_type} audit record with result in "
            f"{required_results} found"
        )

    # Check age
    try:
        rec_time = datetime.datetime.strptime(
            rec["timestamp"], "%Y-%m-%dT%H:%M:%SZ"
        ).replace(tzinfo=datetime.timezone.utc)
        age = datetime.datetime.now(datetime.timezone.utc) - rec_time
        if age.total_seconds() > max_age_hours * 3600:
            return False, (
                f"Latest {gate_type} proof is {age.total_seconds() / 3600:.1f}h old "
                f"(max {max_age_hours}h): {rec['id']}"
            )
    except (KeyError, ValueError):
        pass  # If timestamp is unparseable, allow it

    return True, f"Proof found: {rec['id']} ({rec['result']}, {rec['timestamp']})"


def regenerate_validation_log_md(
    pipeline_dir: str,
    repo_root: str,
    gate_type_filter: str = "spec-temper",
) -> None:
    """Rebuild ``validation-log.md`` from the pipeline's ``audit-trail.jsonl``.

    Reads all records of *gate_type_filter* from the pipeline JSONL and
    writes a markdown table with a **Script Version** column.

    Parameters
    ----------
    pipeline_dir : str
        Relative path to the pipeline directory (e.g. ``"pipeline/B1"``).
    repo_root : str
        Absolute path to the repository root.
    gate_type_filter : str
        Only records with this gate type are included. Defaults to
        ``"spec-temper"`` for backward compatibility.
    """
    jsonl_path = os.path.join(repo_root, pipeline_dir, "audit-trail.jsonl")
    md_path = os.path.join(repo_root, pipeline_dir, "validation-log.md")

    # Collect matching records
    records: list[dict] = []
    if os.path.isfile(jsonl_path):
        with open(jsonl_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if rec.get("gate_type") == gate_type_filter:
                    records.append(rec)

    # Read existing front matter from the markdown file (preserve it)
    front_matter = ""
    if os.path.isfile(md_path):
        with open(md_path, "r", encoding="utf-8") as f:
            content = f.read()
        lines = content.split("\n")
        if lines and lines[0].strip() == "---":
            close_idx = None
            for i in range(1, len(lines)):
                if lines[i].strip() == "---":
                    close_idx = i
                    break
            if close_idx is not None:
                front_matter = "\n".join(lines[: close_idx + 1]) + "\n"

    # Determine spec_id for heading
    spec_id = "UNKNOWN"
    if front_matter:
        m = re.search(r"spec_id:\s*[\"']?([^\"'\n]+)", front_matter)
        if m:
            spec_id = m.group(1).strip()

    # Build the markdown
    heading = f"# Validation Log: {spec_id}\n"
    comment = "<!-- Regenerated from audit-trail.jsonl by audit.py. Do not edit manually. -->\n"
    header = (
        "| # | Timestamp | Script | Script Version | Files Validated "
        "| Result | Gates Passed | Gates Failed | Commit SHA |\n"
        "|---|---|---|---|---|---|---|---|---|\n"
    )

    rows = []
    for seq, rec in enumerate(records, 1):
        detail = rec.get("detail", {})
        files_str = ", ".join(
            os.path.basename(fp) for fp in rec.get("files_validated", [])
        )
        rows.append(
            f"| {seq} "
            f"| {rec.get('timestamp', '')} "
            f"| {rec.get('script', '')} "
            f"| {rec.get('script_version', '')} "
            f"| {files_str} "
            f"| {rec.get('result', '')} "
            f"| {detail.get('gates_passed', '')} "
            f"| {detail.get('gates_failed', '')} "
            f"| {rec.get('commit_sha', '')} |"
        )

    # Atomic write: write to temp file then rename, so concurrent readers
    # never see a partially-written validation log.
    md_dir = os.path.dirname(md_path)
    os.makedirs(md_dir, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(suffix=".tmp", dir=md_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            if front_matter:
                f.write(front_matter)
            f.write("\n")
            f.write(heading)
            f.write("\n")
            f.write(comment)
            f.write("\n")
            f.write(header)
            for row in rows:
                f.write(row + "\n")
        os.replace(tmp_path, md_path)
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
