"""Repository-only ignore rules and source distribution completeness."""

import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_tool(name):
    path = ROOT / "tools" / f"{name}.py"
    assert path.is_file(), f"missing source-distribution tool: {name}"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "path,ignored",
    [
        ("sessions.json", True),
        ("examples/sessions.json", True),
        (".venv-hooks/pyvenv.cfg", True),
        (".venv-hooks/Scripts/activate", True),
        (".venv-ci-tools/pyvenv.cfg", True),
        (".venv-ci-tools/Scripts/python.exe", True),
        (".venv-ci-tools/Scripts/uv.exe", True),
        (".venv-ci-tools/Lib/site-packages/uv/__init__.py", True),
        (".venv-ci-tools/bin/uv", True),
        (".venv-ci-tools.md", False),
        ("tools/ci_tools.py", False),
        (".pypirc", True),
        (".netrc", True),
        ("_netrc", True),
        ("private/credentials.json", True),
        ("evidence/trace.py", True),
        ("reports/run.sqlite", True),
        ("uv.lock", True),
        ("auth.json", True),
        (".codex/auth.json", True),
        ("isolated/.codex/auth.json", True),
        ("isolated/private_codex_home/auth.json", True),
        (".claude/.credentials.json", True),
        ("isolated/.credentials.json", True),
        (".claude.json", True),
        (".claude/settings.local.json", True),
        ("isolated/.claude/settings.local.json", True),
        (".codex/sessions/session.jsonl", True),
        ("isolated/.codex/history.jsonl", True),
        (".claude/projects/project/session.jsonl", True),
        ("isolated/.soulacp/cache.json", True),
        ("examples/nested/sessions.json", True),
        (".aws/credentials", True),
        ("private/diagnostic.dpapi", True),
        ("private/request.har", True),
        ("private/client.pfx", True),
        (".env", True),
        ("examples/.env.local", True),
        (".env.example", False),
        ("examples/.env.template", False),
        ("examples/.env.sample", False),
        ("tests/fixtures/auth.json", False),
        ("tests/fixtures/sessions.json", False),
        ("tests/fixtures/public.pem", False),
        (".claude/settings.json", False),
        ("requirements-hooks.txt", False),
    ],
)
def test_ignore_rules_are_portable_and_do_not_hide_public_inputs(tmp_path, path, ignored):
    git = shutil.which("git")
    assert git is not None, "Git is required for repository development checks"
    (tmp_path / ".gitignore").write_bytes((ROOT / ".gitignore").read_bytes())
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    subprocess.run([git, "init", "--quiet"], cwd=tmp_path, env=env, check=True, capture_output=True)
    result = subprocess.run(
        [git, "check-ignore", "--no-index", "--stdin", "-z"],
        input=path.encode() + b"\0",
        cwd=tmp_path,
        env=env,
        capture_output=True,
        check=False,
    )
    assert result.returncode in {0, 1}
    assert (result.returncode == 0) is ignored


def test_manifest_includes_all_new_hook_inputs():
    lines = (ROOT / "MANIFEST.in").read_text(encoding="utf-8").splitlines()
    assert "include requirements-hooks.txt" in lines
    assert "include tools/sdist-inputs.txt" in lines
    assert "recursive-include tools *.py" in lines
    assert "include .github/dependabot.yml" in lines
    assert "include .github/workflows/ci.yml" in lines
    assert not any(line.startswith("recursive-include .github") for line in lines)
    assert "include uv.lock" not in lines


@pytest.mark.parametrize(
    ("change", "error"),
    [
        (None, None),
        ("missing", "missing required inputs"),
        ("extra", "unexpected source-distribution file"),
        ("directory", "unexpected source-distribution directory"),
        ("root", "unsafe source-distribution root"),
        ("modified", "content mismatch"),
        ("index", "unexpected source-distribution index"),
    ],
)
def test_sdist_checks_the_entire_reviewed_list(tmp_path, change, error):
    checker = load_tool("check_sdist")
    path = tmp_path / "soulacp-0.0.0.tar.gz"
    inputs = checker.reviewed_inputs(ROOT)
    expected_index = sorted(set(inputs) | checker.EGG_INFO_FILES)
    with tarfile.open(path, "w:gz") as archive:
        for name in sorted(set(inputs) | checker.GENERATED_FILES):
            if change == "missing" and name == "README_CN.md":
                continue
            data = inputs[name].read_bytes() if name in inputs else b""
            if change == "modified" and name == "README_CN.md":
                data = bytes([data[0] ^ 1]) + data[1:]
            if name == checker.SOURCES_INDEX:
                entries = expected_index[:-1] if change == "index" else expected_index
                data = ("\n".join(entries) + "\n").encode("utf-8")
            archive_root = "different-project" if change == "root" else "soulacp-0.0.0"
            entry = tarfile.TarInfo(archive_root + "/" + name)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
        if change == "extra":
            archive.addfile(tarfile.TarInfo("soulacp-0.0.0/tests/local_only_sample.py"), io.BytesIO())
        if change == "directory":
            entry = tarfile.TarInfo("soulacp-0.0.0/local-only")
            entry.type = tarfile.DIRTYPE
            archive.addfile(entry)
    if error:
        with pytest.raises(ValueError, match=error):
            checker.validate_sdist(path)
    else:
        checker.validate_sdist(path)


@pytest.mark.parametrize(
    "member_name",
    [
        "../synthetic.txt",
        "C:/synthetic/file.py",
        "synthetic\\file.py",
        "soulacp-0.0.0/examples/evidence/local.py",
        "soulacp-0.0.0/examples/.netrc",
        "soulacp-0.0.0/tests/private.sqlite",
        "soulacp-0.0.0/uv.lock",
    ],
)
def test_sdist_check_rejects_unsafe_or_private_inputs(tmp_path, member_name):
    checker = load_tool("check_sdist")
    path = tmp_path / "soulacp-0.0.0.tar.gz"
    with tarfile.open(path, "w:gz") as archive:
        entry = tarfile.TarInfo(member_name)
        archive.addfile(entry, io.BytesIO())
    with pytest.raises(ValueError, match=r"unsafe|private or lockfile"):
        checker.validate_sdist(path)


def test_hook_launcher_does_not_fall_back_to_path(tmp_path, monkeypatch):
    runner = load_tool("run_hooks")
    calls = []
    monkeypatch.setattr(runner.subprocess, "run", lambda *args, **kwargs: calls.append(args))
    assert runner.main(["--python", str(tmp_path / "missing")]) == 2
    assert calls == []


def test_hook_launcher_binds_one_explicit_interpreter_and_preserves_status(tmp_path, monkeypatch):
    runner = load_tool("run_hooks")
    python = tmp_path / "hook tools" / "python"
    python.parent.mkdir()
    python.touch()
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 7)

    monkeypatch.setattr(runner.subprocess, "run", run)
    assert runner.main(["--python", str(python)]) == 7
    assert len(calls) == 1
    assert calls[0][0][0] == str(python.resolve())
    assert calls[0][0][1] == "-c"
    assert calls[0][1].get("shell", False) is False


def test_hook_launcher_refuses_python310_without_running_hooks(tmp_path):
    runner = load_tool("run_hooks")
    probe = "import sys; sys.version_info = (3, 10, 0); " + runner.HOOK_ENTRY
    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, check=False)
    assert result.returncode == 2
    assert "Python >=3.11" in result.stderr


def test_make_hooks_uses_explicit_python_wrapper():
    content = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "HOOKS_PYTHON ?=" in content
    assert 'tools/run_hooks.py --python "$(HOOKS_PYTHON)"' in content
    hook_recipe = content.split("\nhooks:\n", 1)[1].split("\n\n", 1)[0]
    assert "\tpre-commit " not in hook_recipe
