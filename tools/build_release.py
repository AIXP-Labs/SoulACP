"""Build and validate distributions without cleaning or overwriting old outputs."""

import argparse
import json
import subprocess
import sys
import tempfile
from hashlib import sha256
from pathlib import Path
from runpy import run_path
from shutil import copyfile

ROOT = Path(__file__).resolve().parents[1]


def _approved_fingerprints(manifest, inputs):
    """Bind a release build to an independently reviewed source manifest."""
    try:
        rows = json.loads(manifest.read_text(encoding="utf-8"))["files"]
        fingerprints = {row["path"]: (row["bytes"], row["sha256"]) for row in rows}
    except (KeyError, TypeError, ValueError):
        raise ValueError("Invalid reviewed source manifest.") from None
    if len(rows) != len(fingerprints) or fingerprints.keys() != inputs.keys():
        raise ValueError("Reviewed source manifest and approved paths differ.")
    return fingerprints


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outdir", required=True, help="A new, nonexistent output directory")
    parser.add_argument("--source-manifest", type=Path, help="Reviewed JSON file paths, sizes and SHA-256 digests")
    args = parser.parse_args(argv)
    destination = Path(args.outdir).expanduser().absolute()
    try:
        destination.mkdir(parents=True, exist_ok=False)
    except OSError:
        print("Build output must be a new writable directory; existing paths are never overwritten.", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="soulacp-build-source-") as source_dir:
        source = Path(source_dir)
        try:
            # Load the trusted sibling by path, including with Python -I.
            reviewed_inputs = run_path(str(ROOT / "tools/check_sdist.py"))["reviewed_inputs"]
            inputs = reviewed_inputs(ROOT)
            approved = _approved_fingerprints(args.source_manifest, inputs) if args.source_manifest else None
            for name, original in inputs.items():
                target = source / name
                target.parent.mkdir(parents=True, exist_ok=True)
                copyfile(original, target, follow_symlinks=False)
            staged = reviewed_inputs(source)
            if approved is not None:
                for name, target in staged.items():
                    data = target.read_bytes()
                    size, content_hash = approved[name]
                    if type(size) is not int or (len(data), sha256(data).hexdigest()) != (size, content_hash):
                        raise ValueError("Reviewed source manifest does not match staged file: " + name)
        except (OSError, ValueError) as error:
            print(
                str(error) if isinstance(error, ValueError) else "Could not stage reviewed source files.",
                file=sys.stderr,
            )
            return 1
        result = subprocess.run([sys.executable, "-m", "build", "--outdir", str(destination)], cwd=source, check=False)
        if result.returncode:
            return result.returncode
        wheels = sorted(destination.glob("*.whl"))
        sources = sorted(destination.glob("*.tar.gz"))
        if len(wheels) != 1 or len(sources) != 1:
            print(
                "Build did not produce exactly one wheel and one source distribution; outputs retained.",
                file=sys.stderr,
            )
            return 1
        for command in [
            [sys.executable, "-m", "twine", "check", *map(str, wheels), *map(str, sources)],
            [sys.executable, str(source / "tools/check_sdist.py"), *map(str, sources)],
        ]:
            result = subprocess.run(command, cwd=source, check=False)
            if result.returncode:
                return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
