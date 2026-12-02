"""Reject incomplete or failed dependency audit results."""

import json
from pathlib import Path
from runpy import run_path

import pytest

validate = run_path(str(Path(__file__).resolve().parents[1] / "tools/audit_env.py"))["validate_response"]


@pytest.mark.parametrize(
    "entries,exit_code",
    [
        ([], 0),
        ([{"name": "pytest", "skip_reason": "unavailable"}], 0),
        ([{"name": "pytest", "version": "9.0", "vulns": []}], 0),
        ([{"name": "pytest", "version": "9.1", "vulns": []}], 1),
        ([{"name": "pytest", "version": "9.1", "vulns": []}] * 2, 0),
    ],
)
def test_audit_rejects_empty_missing_skipped_or_duplicate_results(entries, exit_code):
    with pytest.raises(ValueError):
        validate(json.dumps({"dependencies": entries}), {"pytest": "9.1"}, exit_code)


def test_audit_reports_findings_for_the_installed_version():
    package = {"name": "pytest", "version": "9.1", "vulns": [{"id": "SYNTHETIC"}]}
    assert validate(json.dumps({"dependencies": [package]}), {"pytest": "9.1"}, 1) == [
        {"name": "pytest", "version": "9.1", "findings": 1}
    ]
