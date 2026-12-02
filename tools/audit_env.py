"""Strictly audit every third-party distribution in the selected test environment."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sysconfig
from importlib import metadata
from pathlib import Path


def package_name(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def inventory(paths, expected_name):
    packages = {}
    for dist in metadata.distributions(path=paths):
        original = dist.metadata.get("Name")
        version = dist.version
        if not original or not version or dist.read_text("direct_url.json") is not None:
            raise ValueError("installed dependency metadata is incomplete or contains a direct source")
        name = package_name(original)
        if name == "soulacp" or name in packages:
            raise ValueError("audit requires a dependency-only environment")
        packages[name] = version
    if expected_name not in packages:
        raise ValueError("the selected dependency profile is missing")
    return packages


def validate_response(raw, expected, exit_code):
    if not expected or exit_code not in {0, 1}:
        raise ValueError("dependency audit could not complete")
    response = json.loads(raw)
    dependencies = response["dependencies"]
    observed = {}
    findings = []
    for entry in dependencies:
        if "skip_reason" in entry:
            raise ValueError("audit skipped a dependency")
        name = package_name(entry["name"])
        if name in observed:
            raise ValueError("duplicate audited dependency")
        observed[name] = entry["version"]
        vulnerabilities = entry["vulns"]
        if not isinstance(vulnerabilities, list):
            raise ValueError("invalid audit results")
        if vulnerabilities:
            findings.append({"name": name, "version": entry["version"], "findings": len(vulnerabilities)})
    if observed != expected or bool(findings) != bool(exit_code):
        raise ValueError("audit did not account for the selected environment")
    return findings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", required=True, type=Path)
    parser.add_argument("--expect", required=True, choices=("pytest", "pre-commit"))
    args = parser.parse_args()
    paths = sorted({sysconfig.get_path("purelib"), sysconfig.get_path("platlib")})
    command = [
        "uv",
        "tool",
        "run",
        "--no-config",
        "--from",
        "pip-audit>=2.10.1",
        "pip-audit",
        "--strict",
        "--format",
        "json",
        "--output",
        "stdout",
        "--progress-spinner",
        "off",
        "--cache-dir",
        str(args.cache_dir),
    ]
    try:
        if not all(Path(path).is_dir() for path in paths):
            raise ValueError("invalid dependency environment")
        expected = inventory(paths, args.expect)
        for path in paths:
            command.extend(("--path", path))
        result = subprocess.run(command, capture_output=True, encoding="utf8", timeout=180, check=False)
        findings = validate_response(result.stdout, expected, result.returncode)
    except (KeyError, TypeError, ValueError, OSError, subprocess.TimeoutExpired):
        print("Dependency audit failed or did not cover the selected environment.")
        return 1
    print(
        json.dumps(
            {
                "status": "FAIL" if findings else "PASS",
                "audited_dependencies": len(expected),
                "vulnerable_dependencies": findings,
            }
        )
    )
    return int(bool(findings))


if __name__ == "__main__":
    raise SystemExit(main())
