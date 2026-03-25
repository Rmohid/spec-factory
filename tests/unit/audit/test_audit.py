"""Unit tests for spec_factory.core.audit.audit."""

import datetime
import json
import os
import time

import pytest

from spec_factory.core.audit.audit import (
    append_record,
    get_latest_record,
    verify_gate_proof,
)


# ===================================================================
# Helpers
# ===================================================================


def _make_repo(tmp_path):
    """Create a minimal structure that looks like a repo root."""
    (tmp_path / ".git").mkdir(exist_ok=True)
    return str(tmp_path)


def _make_script(tmp_path, name="validate.py"):
    """Create a dummy script file for version hashing."""
    script = tmp_path / name
    script.write_text("# validator script")
    return str(script)


def _read_jsonl(tmp_path, pipeline_dir=None):
    """Read all records from the audit JSONL file."""
    if pipeline_dir:
        path = tmp_path / pipeline_dir / "audit-trail.jsonl"
    else:
        path = tmp_path / "audit" / "audit-trail.jsonl"
    records = []
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


# ===================================================================
# append_record
# ===================================================================


class TestAppendRecord:
    """Tests for append_record()."""

    def test_basic_append_writes_valid_jsonl(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        record = append_record(
            repo_root=repo,
            gate_type="spec-temper",
            script_name="validate.py",
            script_path=script,
            files=["specs/SPEC-001.md"],
            result="PASS",
        )
        records = _read_jsonl(tmp_path)
        assert len(records) == 1
        assert records[0]["result"] == "PASS"

    def test_record_has_expected_fields(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        record = append_record(
            repo_root=repo,
            gate_type="spec-temper",
            script_name="validate.py",
            script_path=script,
            files=["f1.md", "f2.md"],
            result="FAIL",
            detail={"gates_passed": 1, "gates_failed": 1},
            invoker="cli",
        )
        assert "timestamp" in record
        assert record["gate_type"] == "spec-temper"
        assert record["script"] == "validate.py"
        assert "script_version" in record
        assert "lib_version" in record
        assert record["files_validated"] == ["f1.md", "f2.md"]
        assert record["result"] == "FAIL"
        assert record["detail"]["gates_passed"] == 1
        assert "commit_sha" in record
        assert record["invoker"] == "cli"
        assert "hostname" in record
        assert "id" in record

    def test_sequential_records_get_unique_ids(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        r1 = append_record(
            repo_root=repo,
            gate_type="spec-temper",
            script_name="v.py",
            script_path=script,
            files=["a.md"],
            result="PASS",
        )
        r2 = append_record(
            repo_root=repo,
            gate_type="spec-temper",
            script_name="v.py",
            script_path=script,
            files=["b.md"],
            result="FAIL",
        )
        assert r1["id"] != r2["id"]
        records = _read_jsonl(tmp_path)
        assert len(records) == 2

    def test_audit_dir_created_automatically(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        append_record(
            repo_root=repo,
            gate_type="test-gate",
            script_name="t.py",
            script_path=script,
            files=[],
            result="PASS",
        )
        assert (tmp_path / "audit" / "audit-trail.jsonl").exists()

    def test_pipeline_dir_scoping(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        append_record(
            repo_root=repo,
            gate_type="spec-temper",
            script_name="v.py",
            script_path=script,
            files=["spec.md"],
            result="PASS",
            pipeline_dir="pipeline/B1",
        )
        assert (tmp_path / "pipeline" / "B1" / "audit-trail.jsonl").exists()
        records = _read_jsonl(tmp_path, pipeline_dir="pipeline/B1")
        assert len(records) == 1

    def test_default_invoker_is_cli(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        record = append_record(
            repo_root=repo,
            gate_type="test",
            script_name="t.py",
            script_path=script,
            files=[],
            result="PASS",
        )
        assert record["invoker"] == "cli"

    def test_custom_invoker(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        record = append_record(
            repo_root=repo,
            gate_type="test",
            script_name="t.py",
            script_path=script,
            files=[],
            result="PASS",
            invoker="pre-commit",
        )
        assert record["invoker"] == "pre-commit"

    def test_detail_defaults_to_empty_dict(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        record = append_record(
            repo_root=repo,
            gate_type="test",
            script_name="t.py",
            script_path=script,
            files=[],
            result="PASS",
        )
        assert record["detail"] == {}

    def test_valid_gate_types_enforcement(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        with pytest.raises(ValueError, match="Invalid gate_type"):
            append_record(
                repo_root=repo,
                gate_type="bad-gate",
                script_name="t.py",
                script_path=script,
                files=[],
                result="PASS",
                valid_gate_types={"spec-temper", "req-validate"},
            )

    def test_valid_gate_types_allows_match(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        record = append_record(
            repo_root=repo,
            gate_type="spec-temper",
            script_name="t.py",
            script_path=script,
            files=[],
            result="PASS",
            valid_gate_types={"spec-temper"},
        )
        assert record["gate_type"] == "spec-temper"

    def test_valid_gate_types_none_skips_check(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        record = append_record(
            repo_root=repo,
            gate_type="anything-goes",
            script_name="t.py",
            script_path=script,
            files=[],
            result="PASS",
            valid_gate_types=None,
        )
        assert record["gate_type"] == "anything-goes"

    def test_timestamp_format_is_iso(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        record = append_record(
            repo_root=repo,
            gate_type="test",
            script_name="t.py",
            script_path=script,
            files=[],
            result="PASS",
        )
        ts = record["timestamp"]
        # Should be parseable as ISO format
        dt = datetime.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ")
        assert dt.year >= 2025

    def test_id_format(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        record = append_record(
            repo_root=repo,
            gate_type="test",
            script_name="t.py",
            script_path=script,
            files=[],
            result="PASS",
        )
        assert record["id"].startswith("audit-")


# ===================================================================
# get_latest_record
# ===================================================================


class TestGetLatestRecord:
    """Tests for get_latest_record()."""

    def _seed_records(self, tmp_path):
        """Seed two records with different types and results."""
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        append_record(
            repo_root=repo, gate_type="spec-temper", script_name="v.py",
            script_path=script, files=["a.md"], result="FAIL",
        )
        append_record(
            repo_root=repo, gate_type="spec-temper", script_name="v.py",
            script_path=script, files=["b.md"], result="PASS",
        )
        append_record(
            repo_root=repo, gate_type="req-validate", script_name="r.py",
            script_path=script, files=["c.md"], result="PASS",
        )
        return repo

    def test_returns_latest_matching(self, tmp_path):
        repo = self._seed_records(tmp_path)
        rec = get_latest_record(repo, "spec-temper")
        assert rec is not None
        # The latest spec-temper record is the PASS one
        assert rec["result"] == "PASS"
        assert "b.md" in rec["files_validated"]

    def test_filters_by_gate_type(self, tmp_path):
        repo = self._seed_records(tmp_path)
        rec = get_latest_record(repo, "req-validate")
        assert rec is not None
        assert rec["gate_type"] == "req-validate"
        assert "c.md" in rec["files_validated"]

    def test_filters_by_result_string(self, tmp_path):
        repo = self._seed_records(tmp_path)
        rec = get_latest_record(repo, "spec-temper", result="FAIL")
        assert rec is not None
        assert rec["result"] == "FAIL"
        assert "a.md" in rec["files_validated"]

    def test_filters_by_result_list(self, tmp_path):
        repo = self._seed_records(tmp_path)
        rec = get_latest_record(repo, "spec-temper", result=["PASS", "NEEDS-REVIEW"])
        assert rec is not None
        assert rec["result"] == "PASS"

    def test_returns_none_when_no_match(self, tmp_path):
        repo = _make_repo(tmp_path)
        rec = get_latest_record(repo, "nonexistent-gate")
        assert rec is None

    def test_returns_none_no_log_file(self, tmp_path):
        repo = str(tmp_path)
        rec = get_latest_record(repo, "spec-temper")
        assert rec is None

    def test_pipeline_dir_scoping(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        append_record(
            repo_root=repo, gate_type="spec-temper", script_name="v.py",
            script_path=script, files=["x.md"], result="PASS",
            pipeline_dir="pipeline/B1",
        )
        # Should find it in pipeline scope
        rec = get_latest_record(repo, "spec-temper", pipeline_dir="pipeline/B1")
        assert rec is not None
        # Should NOT find it in global scope
        global_rec = get_latest_record(repo, "spec-temper")
        assert global_rec is None

    def test_files_pattern_filter(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        append_record(
            repo_root=repo, gate_type="spec-temper", script_name="v.py",
            script_path=script, files=["specs/SPEC-001.md"], result="PASS",
        )
        append_record(
            repo_root=repo, gate_type="spec-temper", script_name="v.py",
            script_path=script, files=["specs/SPEC-002.md"], result="FAIL",
        )
        rec = get_latest_record(
            repo, "spec-temper", files_pattern=r"SPEC-001",
        )
        assert rec is not None
        assert "SPEC-001.md" in rec["files_validated"][0]


# ===================================================================
# verify_gate_proof
# ===================================================================


class TestVerifyGateProof:
    """Tests for verify_gate_proof()."""

    def test_returns_true_when_recent_pass_exists(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        append_record(
            repo_root=repo, gate_type="spec-temper", script_name="v.py",
            script_path=script, files=["a.md"], result="PASS",
        )
        ok, reason = verify_gate_proof(repo, "spec-temper")
        assert ok is True
        assert "Proof found" in reason

    def test_returns_false_when_no_record(self, tmp_path):
        repo = _make_repo(tmp_path)
        ok, reason = verify_gate_proof(repo, "spec-temper")
        assert ok is False
        assert "No" in reason

    def test_returns_false_when_only_fail_exists(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        append_record(
            repo_root=repo, gate_type="spec-temper", script_name="v.py",
            script_path=script, files=["a.md"], result="FAIL",
        )
        ok, reason = verify_gate_proof(repo, "spec-temper")
        assert ok is False

    def test_returns_false_when_proof_is_stale(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        append_record(
            repo_root=repo, gate_type="spec-temper", script_name="v.py",
            script_path=script, files=["a.md"], result="PASS",
        )
        # Use a very short max_age_hours so the just-created record is "stale"
        # We need the record timestamp to be older than max_age, so use
        # an absurdly small value. The record was just written with utcnow(),
        # so 0.0 hours means it must be exactly at now (impossible).
        ok, reason = verify_gate_proof(
            repo, "spec-temper", max_age_hours=0.0,
        )
        assert ok is False
        assert "old" in reason.lower()

    def test_custom_required_results(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        append_record(
            repo_root=repo, gate_type="spec-temper", script_name="v.py",
            script_path=script, files=["a.md"], result="NEEDS-REVIEW",
        )
        ok, reason = verify_gate_proof(
            repo, "spec-temper",
            required_results=["PASS", "NEEDS-REVIEW"],
        )
        assert ok is True

    def test_pipeline_dir_scoping(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        append_record(
            repo_root=repo, gate_type="spec-temper", script_name="v.py",
            script_path=script, files=["a.md"], result="PASS",
            pipeline_dir="pipeline/B1",
        )
        # Should find proof in correct pipeline
        ok, _ = verify_gate_proof(repo, "spec-temper", pipeline_dir="pipeline/B1")
        assert ok is True
        # Should NOT find proof in global scope
        ok, _ = verify_gate_proof(repo, "spec-temper")
        assert ok is False

    def test_default_max_age_is_168_hours(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        append_record(
            repo_root=repo, gate_type="spec-temper", script_name="v.py",
            script_path=script, files=["a.md"], result="PASS",
        )
        # Default max_age_hours=168 (7 days), record is fresh
        ok, _ = verify_gate_proof(repo, "spec-temper")
        assert ok is True

    def test_reason_includes_record_id(self, tmp_path):
        repo = _make_repo(tmp_path)
        script = _make_script(tmp_path)
        append_record(
            repo_root=repo, gate_type="spec-temper", script_name="v.py",
            script_path=script, files=["a.md"], result="PASS",
        )
        ok, reason = verify_gate_proof(repo, "spec-temper")
        assert "audit-" in reason
