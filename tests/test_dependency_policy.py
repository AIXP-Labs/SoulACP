"""Check the dependency floors, source scopes and CI audit contract."""

import re
import shlex
from pathlib import Path

import pytest
import tomli
import yaml
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet

ROOT = Path(__file__).resolve().parents[1]


def pyproject():
    with (ROOT / "pyproject.toml").open("rb") as stream:
        return tomli.load(stream)


def requirements(filename):
    return {
        req.name: req
        for line in (ROOT / filename).read_text(encoding="utf8").splitlines()
        if line and not line.startswith("#")
        for req in [Requirement(line)]
    }


def workflow():
    return yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf8"))


def commands(job):
    return [line.strip() for step in job["steps"] for line in step.get("run", "").splitlines() if line.strip()]


def test_core_has_no_runtime_dependencies_and_keeps_python310():
    metadata = pyproject()["project"]
    assert "3.10" in SpecifierSet(metadata["requires-python"])
    assert metadata.get("dependencies", []) == []
    dev = {Requirement(req).name for req in metadata["optional-dependencies"]["dev"]}
    assert {"pre-commit", "filelock", "virtualenv"}.isdisjoint(dev)
    assert {"pytest", "pytest-asyncio", "pytest-cov", "opentelemetry-api"} <= dev


def test_dependency_declarations_use_floors_without_a_project_lock():
    config = pyproject()
    all_requirements = [Requirement(spec) for spec in config["build-system"]["requires"]]
    for profile in config["project"]["optional-dependencies"].values():
        all_requirements.extend(Requirement(spec) for spec in profile)
    for name in ("requirements-dev.txt", "requirements-hooks.txt"):
        all_requirements.extend(requirements(name).values())
    assert all(
        req.url is None and str(req.specifier) and all(spec.operator == ">=" for spec in req.specifier)
        for req in all_requirements
    )
    assert not (ROOT / "uv.lock").exists()
    assert not (ROOT / "requirements-min.txt").exists()


def test_release_build_dependency_security_floors():
    build = {
        req.name: req.specifier
        for declaration in pyproject()["build-system"]["requires"]
        for req in [Requirement(declaration)]
    }
    assert build == {"setuptools": SpecifierSet(">=84.1.0"), "wheel": SpecifierSet(">=0.48.0")}


@pytest.mark.parametrize("version,allowed", [("1.45.1", False), ("1.45.2", True), ("1.46.0", True)])
def test_telemetry_security_floor_in_all_install_profiles(version, allowed):
    extras = pyproject()["project"]["optional-dependencies"]
    for extra, name in (("dev", "opentelemetry-api"), ("dev", "opentelemetry-sdk"), ("otel", "opentelemetry-api")):
        req = next(Requirement(value) for value in extras[extra] if Requirement(value).name == name)
        assert (version in req.specifier) is allowed
    dev = requirements("requirements-dev.txt")
    assert (version in dev["opentelemetry-api"].specifier) is allowed
    assert (version in dev["opentelemetry-sdk"].specifier) is allowed


def test_linux_cryptography_floor_protects_development_only():
    req = requirements("requirements-dev.txt")["cryptography"]
    assert "49.0.0" not in req.specifier and "50.0.0" in req.specifier
    assert req.marker is not None
    assert req.marker.evaluate({"sys_platform": "linux"})
    assert not req.marker.evaluate({"sys_platform": "win32"})


def test_hook_floors_apply_only_on_supported_python():
    hooks = {
        req.name: req
        for value in pyproject()["project"]["optional-dependencies"]["hooks"]
        for req in [Requirement(value)]
    }
    standalone = requirements("requirements-hooks.txt")
    assert hooks.keys() == standalone.keys() == {"pre-commit", "filelock"}
    for name, floor in (("filelock", "4.3.0"), ("pre-commit", "4.6.0")):
        req = hooks[name]
        assert str(req.specifier) == str(standalone[name].specifier) == f">={floor}"
        assert req.marker is not None
        assert not req.marker.evaluate({"python_version": "3.10"})
        assert req.marker.evaluate({"python_version": "3.11"})


def test_ci_keeps_test_matrix_read_only_and_provider_free():
    data = workflow()
    assert data["permissions"] == {"contents": "read"}
    matrix = data["jobs"]["test"]["strategy"]["matrix"]
    assert set(matrix["os"]) == {"ubuntu-latest", "windows-latest"}
    assert matrix["python-version"] == ["3.10", "3.11", "3.12", "3.13", "3.14", "3.15"]
    assert matrix["include"] == [{"os": "windows-latest", "python-version": "3.16-dev"}]
    preview_install = next(step for step in data["jobs"]["test"]["steps"] if "pytest-asyncio" in step.get("run", ""))
    assert preview_install["if"] == "matrix.python-version == '3.16-dev'"
    preview_requirement = Requirement(shlex.split(preview_install["run"])[-1])
    assert preview_requirement.name == "pytest-asyncio" and "2.0.0a1" in preview_requirement.specifier
    assert all(spec.operator == ">=" for spec in preview_requirement.specifier)
    tested = 0
    for job in data["jobs"].values():
        for step in job["steps"]:
            action = step.get("uses", "")
            if action:
                assert re.fullmatch(r"[^@]+@[0-9a-f]{40}", action)
            if action.startswith("actions/checkout@"):
                assert step["with"]["persist-credentials"] is False
        for line in commands(job):
            if "pytest " not in line:
                continue
            args = shlex.split(line)
            if args[0] == "pytest":
                options = args[1:]
            elif args[1:3] == ["-m", "pytest"]:
                options = args[3:]
            else:
                continue
            assert "--run-integration" not in options
            assert options[options.index("-m") + 1] == "not integration"
            tested += 1
    assert tested == 3


def test_ci_runs_hooks_with_the_audited_minimum_interpreter():
    quality = commands(workflow()["jobs"]["quality"])
    assert not any("[dev,hooks]" in command for command in quality)
    assert 'hook_env="$RUNNER_TEMP/soulacp-hook-floor"' in quality
    audit = next(command for command in quality if "tools/audit_env.py" in command)
    assert audit.startswith('"$hook_env/bin/python" ')
    hook = 'make hooks HOOKS_PYTHON="$RUNNER_TEMP/soulacp-hook-floor/bin/python"'
    assert quality.index(audit) < quality.index(hook)


def test_ci_resolves_fresh_environments_without_exact_tool_versions():
    data = workflow()["jobs"]
    assert "locked-dependencies" not in data
    minimum = "\n".join(commands(data["minimum-dependencies"]))
    quality = "\n".join(commands(data["quality"]))
    resolved = data["resolved-dependencies"]
    assert "--resolution lowest-direct -r requirements-dev.txt" in minimum
    assert "--resolution lowest-direct -r requirements-hooks.txt" in quality
    assert set(resolved["strategy"]["matrix"]["os"]) == {"ubuntu-latest", "windows-latest"}
    assert "-r requirements-dev.txt -r requirements-hooks.txt" in "\n".join(commands(resolved))
    source = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf8")
    for obsolete in ("uv.lock", "uv lock ", "--frozen", "requirements-min.txt", "==0.13", "==2.10"):
        assert obsolete not in source


@pytest.mark.parametrize(
    "job,cache,expected",
    [
        ("quality", "hooks", "pre-commit"),
        ("minimum-dependencies", "minimum", "pytest"),
        ("resolved-dependencies", "resolved", "pytest"),
    ],
)
def test_ci_audits_each_installed_resolution_strictly(job, cache, expected):
    audits = [shlex.split(line) for line in commands(workflow()["jobs"][job]) if "tools/audit_env.py" in line]
    assert len(audits) == 1
    assert audits[0][1:] == [
        "-I",
        "-B",
        "tools/audit_env.py",
        "--expect",
        expected,
        "--cache-dir",
        f"$RUNNER_TEMP/soulacp-pip-audit-{cache}",
    ]
