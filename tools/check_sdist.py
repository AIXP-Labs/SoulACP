"""Check source-distribution inputs without executing or extracting the archive."""

import argparse
import re
import sys
import tarfile
from hashlib import sha256
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
REVIEWED_LIST = "tools/sdist-inputs.txt"
SOURCES_INDEX = "src/soulacp.egg-info/SOURCES.txt"
EGG_INFO_FILES = {
    "src/soulacp.egg-info/PKG-INFO",
    SOURCES_INDEX,
    "src/soulacp.egg-info/dependency_links.txt",
    "src/soulacp.egg-info/requires.txt",
    "src/soulacp.egg-info/top_level.txt",
}
GENERATED_FILES = EGG_INFO_FILES | {"PKG-INFO", "setup.cfg"}


PRIVATE_DIRECTORIES = {
    ".aws",
    ".claude",
    ".codex",
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".soulacp",
    ".venv",
    ".venv-ci-tools",
    ".venv-hooks",
    "__pycache__",
    "audit-evidence",
    "evidence",
    "reports",
}
PRIVATE_FILENAMES = {
    ".claude.json",
    ".credentials.json",
    ".netrc",
    ".pypirc",
    "_netrc",
    "auth.json",
    "credentials.json",
    "id_ed25519",
    "id_rsa",
    "requirements-min.txt",
    "sessions.json",
    "uv.lock",
}
PRIVATE_SUFFIXES = {".db", ".dpapi", ".har", ".key", ".log", ".pcap", ".pcapng", ".pfx", ".p12", ".sqlite", ".sqlite3"}

DATABASE_SIDECARS = tuple(
    extension + suffix for extension in (".db", ".sqlite", ".sqlite3") for suffix in ("-wal", "-shm", "-journal")
)


def _private_input(path):
    parts = tuple(part.lower() for part in path.parts[1:])
    if not parts:
        return False
    filename = parts[-1]
    return (
        bool(PRIVATE_DIRECTORIES.intersection(parts))
        or filename in PRIVATE_FILENAMES
        or filename.endswith(DATABASE_SIDECARS)
        or re.fullmatch(r"(?:auth|sessions|\.?credentials|\.claude)\.json\.(?:bak|backup.*)", filename) is not None
        or path.suffix.lower() in PRIVATE_SUFFIXES
        or (
            (filename == ".env" or filename.startswith(".env."))
            and filename not in {".env.example", ".env.sample", ".env.template"}
        )
    )


def _canonical_path(name):
    path = PurePosixPath(name)
    if (
        not path.parts
        or path.is_absolute()
        or ".." in path.parts
        or "\\" in name
        or any(":" in part for part in path.parts)
        or path.as_posix() != name
    ):
        raise ValueError("unsafe source-distribution path")
    return path


def _is_reviewed_file(path):
    try:
        return path.resolve(strict=True) == path and path.is_file()
    except (OSError, RuntimeError):
        return False


def reviewed_inputs(root):
    """Resolve the versioned list of reviewed regular source files."""
    root = root.resolve()
    manifest = root / REVIEWED_LIST
    if not _is_reviewed_file(manifest):
        raise ValueError("missing or unsafe reviewed source list")
    inputs = {}
    for name in manifest.read_text(encoding="utf-8").splitlines():
        relative = _canonical_path(name)
        if _private_input(PurePosixPath("source") / relative):
            raise ValueError("private or lockfile input in reviewed source list")
        if name in inputs or name in GENERATED_FILES:
            raise ValueError("duplicate or generated input in reviewed source list")
        source = root.joinpath(*relative.parts)
        if not _is_reviewed_file(source):
            raise ValueError("missing or unsafe reviewed source file: " + name)
        inputs[name] = source
    if REVIEWED_LIST not in inputs:
        raise ValueError("reviewed source list must include itself")
    return inputs


def _file_digest(stream):
    digest = sha256()
    for chunk in iter(lambda: stream.read(128 * 1024), b""):
        digest.update(chunk)
    return digest.digest()


def validate_sdist(path):
    archive_name = Path(path).name
    root = archive_name.removesuffix(".tar.gz")
    if archive_name == root or not re.fullmatch(r"soulacp-[0-9]+(?:[A-Za-z0-9.+-]*[A-Za-z0-9])?", root):
        raise ValueError("unsafe source-distribution root")
    inputs = reviewed_inputs(ROOT)
    expected = set(inputs) | GENERATED_FILES
    expected_index = set(inputs) | EGG_INFO_FILES
    # Setuptools writes relative UTF-8 paths with LF or CRLF.
    max_index_size = sum(len(name.encode("utf-8")) + 2 for name in expected_index)
    directories = {parent for name in expected for parent in PurePosixPath(name).parents}
    names = set()
    seen = set()
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            name = _canonical_path(member.name)
            if not (member.isdir() or member.type in (tarfile.REGTYPE, tarfile.AREGTYPE)):
                raise ValueError("unsafe source-distribution member")
            if _private_input(name):
                raise ValueError("private or lockfile input in source distribution")
            if name.parts[0] != root:
                raise ValueError("unsafe source-distribution root")
            if name in seen:
                raise ValueError("duplicate source-distribution input")
            seen.add(name)
            relative = PurePosixPath(*name.parts[1:])
            if member.isdir():
                if relative not in directories:
                    raise ValueError("unexpected source-distribution directory")
                continue
            filename = relative.as_posix()
            if filename not in expected:
                raise ValueError("unexpected source-distribution file")
            names.add(filename)
            if filename in inputs:
                source = inputs[filename]
                if source.stat().st_size != member.size:
                    raise ValueError("source-distribution size mismatch: " + filename)
                with source.open("rb") as original, archive.extractfile(member) as packed:
                    if _file_digest(original) != _file_digest(packed):
                        raise ValueError("source-distribution content mismatch: " + filename)
            elif filename == SOURCES_INDEX:
                if member.size > max_index_size:
                    raise ValueError("unexpected source-distribution index")
                with archive.extractfile(member) as packed:
                    entries = packed.read().decode("utf-8").splitlines()
                if len(entries) != len(expected_index) or set(entries) != expected_index:
                    raise ValueError("unexpected source-distribution index")
    missing = expected - names
    if missing:
        raise ValueError("missing required inputs: " + ", ".join(sorted(missing)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", nargs="+")
    args = parser.parse_args(argv)
    for path in args.archives:
        try:
            validate_sdist(path)
        except (OSError, ValueError, tarfile.TarError) as error:
            print(
                str(error) if isinstance(error, ValueError) else "Could not read source distribution", file=sys.stderr
            )
            return 1
    print("Source distribution inputs verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
