# Contributing to soulacp

[简体中文](CONTRIBUTING_CN.md)

Thank you for your interest in contributing to soulacp!

> ⚠️ **Contribution Status (Current Stage)**
>
> We welcome **discussion through GitHub Issues** at this stage of development.
> Report vulnerabilities privately through [SECURITY.md](SECURITY.md).
>
> **External Pull Requests are not currently accepted.** If you have a proposal — bug report, feature idea, new adapter suggestion, or improvement — please open an issue describing it. If we agree it adds value, maintainers will implement it and credit you.
>
> This policy may be revisited in the future.

> **Stage Status (v0.2.x)**
>
> SoulACP is at early development stage. The processes below describe the *target* development model. Initial decisions are made by AIXP Labs core maintainers; community discussion period scales as the contributor base grows.

## How to Contribute

### Reporting Issues

- Use [GitHub Issues](https://github.com/AIXP-Labs/SoulACP/issues) to report bugs, suggest features, or propose new adapters
- For new CLI adapter requests, use the `new-adapter` label if you can apply it
- For bugs, include reproduction steps and SoulACP version (`python -c "import soulacp; print(soulacp.__version__)"`)
- Provide clear descriptions with examples

Use synthetic prompts and data. Do not attach credentials, `.env`, authentication
files, session caches, raw provider responses, authorization headers, or private
paths. Check the imported module location locally, but redact identifying paths
before sharing. Report security-sensitive findings privately under
[SECURITY.md](SECURITY.md), not in a public issue.

### Discussion-Driven Development

1. Propose discussion via issue
2. Maintainers evaluate value, feasibility, and Axiom 0 alignment
3. After consensus, maintainers implement the change
4. Contributors are credited in commit / release notes

### Proposing a New CLI Adapter

When proposing a new adapter, include in the issue:

- **Name** + GitHub / website link
- **ACP entry command** (e.g., `acp` subcommand, `--acp` flag, or special mode)
- **Authentication** requirements (API key, OAuth, etc.)
- **Why** the adapter should be added (use case, demand)

Maintainers will assess and implement if approved.

## Guidelines

### Quality Standards

- All new code must include tests (unit + integration where feasible)
- Unit tests: `python -m pytest tests/ -W error -m "not integration" -q`
- Minimum supported development stack: use a new environment and the `lowest-direct` command in the [README](README.md#testing)
- Repository hooks: use the separate Python >=3.11 environment below; validate the full checkout without omitting hooks
- The 75% coverage threshold applies to statements and branches combined
- Code style: `python -m ruff check src/soulacp/ tests/ examples/ tools/` and `python -m ruff format --check src/soulacp/ tests/ examples/ tools/`
- Type hints required (`py.typed` package); validate with `python -m pyright`
  and `PYTHONPATH=src python -m pyright --verifytypes soulacp --ignoreexternal`
  in Bash. In PowerShell, set `$env:PYTHONPATH = 'src'` and run
  `python -m pyright --verifytypes soulacp --ignoreexternal`. The README's
  Testing section shows how to restore the prior value afterwards.
- Security scan: `python -m bandit -q -r src/soulacp`
- Distribution build and clean-install checks: use the release identity checklist below
- Preserve documented APIs and behavior in 0.2.x patches; any proposed breaking change requires the versioning and migration review in [GOVERNANCE.md](GOVERNANCE.md)
- No required runtime dependencies; the OpenTelemetry API remains optional
- The development profile includes the OpenTelemetry SDK for real in-memory
  exception-event privacy tests; it does not become a runtime dependency.

The source CI test matrix targets standard, GIL-enabled CPython 3.10 through 3.15
on Windows and Ubuntu. Keep all existing interpreter targets and `-W error`;
record default integration skips separately from real-provider results. A new
classifier or a successful install is not evidence that the matrix passed.
The Windows `3.16-dev` preview runs the same suite with `pytest-asyncio>=2.0.0a1`,
which supports the removal of asyncio event-loop policies in CPython 3.16.
Windows 3.15 and the 3.16 preview prepare PyYAML with
`PYYAML_FORCE_LIBYAML=0` for the source build when a compatible wheel is unavailable.
Ubuntu 3.16 passed a separate local run with a CFFI wheel built from upstream
source. Before adding it to the hosted matrix, verify a fresh development
install with a compatible public CFFI release.

CI selects non-provider tests with `-m "not integration"`. Report the
deselected provider cases separately. The 12 regular combinations use normal
dependency resolution, with one additional Windows preview. Separate jobs
check the minimum direct development dependencies on Ubuntu with Python 3.10
and fresh development and hook dependencies on both platforms with Python 3.12.
They audit the third-party packages installed in those environments.
Use `uv pip` and the dependency floors documented in the README.

For the configured statement/branch coverage gate, run
`python -m pytest tests/ -W error -m "not integration" --cov=soulacp --cov-branch --cov-report=term`.
`make check` covers lint, types and Bandit. On Windows, use Git Bash or WSL
with `make` available, or run the individual commands above in PowerShell.
Report tests, hooks, dependency audits and guarded builds separately.
Provider integration tests require explicit authorization, installed CLIs and
authentication; never enable them merely to remove default skips.

For installed-package type completeness, activate the intended environment and
ensure `PATH` and, for a virtual environment, `VIRTUAL_ENV` identify it. Check the
package origin reported by the verifier. A `PYTHONPATH` override or invocation
through another Python executable alone does not prove which package the Node
verifier found; source and installed-package type checks are different evidence.

### Repository Hook Environment

The runtime library and development tests still support Python 3.10. Repository
hooks use Python 3.11 or later because the security-fixed `filelock` required by
their `virtualenv` dependency no longer supports 3.10. Do not install an older
filelock or ignore audit findings to combine these environments.
The `hooks` extra deliberately installs no hook tools on 3.10; it is not a
3.10 hook environment. Use the >=3.11 interpreter for every hook command.

```bash
python3.11 -m venv .venv-hooks
.venv-hooks/bin/python -m pip install -r requirements-hooks.txt
.venv-hooks/bin/python -m pre_commit install
.venv-hooks/bin/python -m pre_commit run --all-files
```

`--all-files` selects Git-tracked files, not new untracked files. After reviewing
new inputs, run the same hooks explicitly on them as well; for example:

```bash
.venv-hooks/bin/python -m pre_commit run --files tests/test_fs_integrity_errors.py tests/test_owned_fs_shutdown.py
```

On Windows use `py -3.11 -m venv .venv-hooks` and
`.\.venv-hooks\Scripts\python.exe` in place of the Unix interpreter path.
Run the dependency audit against the installed minimum development and hook
resolutions, and run the repository hooks in the separate hook environment.
The local pip example uses normal resolution. The CI quality job uses
`--resolution lowest-direct` for the hook environment and uses that same
interpreter for the audit and hooks.

Locally, `make hooks` uses the interpreter in the isolated hook environment.
For a different location, pass `HOOKS_PYTHON="/absolute/path/to/python"`.
Without make, run `python tools/run_hooks.py --python .venv-hooks/bin/python`
in Bash on Unix or `python tools/run_hooks.py --python .\.venv-hooks\Scripts\python.exe`
in PowerShell on Windows.
The wrapper rejects Python <3.11 or a missing interpreter without falling
back to a global `pre-commit`. Git ignore rules protect the documented local environment
and session-cache locations, but are not a substitute for reviewing staged files.

### Release Identity and Privacy

For the current **0.2.8** source target:

1. Check `pyproject.toml`, `src/soulacp/meta.py`, the current documentation
   footers, and the current changelog entry.
   Do not rewrite historical versions or treat changelog dates as upload receipts.
2. Choose a new, nonexistent output directory. The guarded build refuses any
   existing path and keeps failed outputs. It builds from a temporary copy of
   the reviewed paths in `tools/sdist-inputs.txt`. The source archive must match
   those files byte for byte and contain only the expected build metadata.
   Update the list when reviewing additions or removals to the release inputs.
   Before pushing, compare the Git-tracked paths under `src/soulacp/` with
   that part of the list. CI checks the paths after upload.
   For release acceptance, pass the independently reviewed JSON manifest via
   `--source-manifest`. Its `files` array contains one entry per reviewed path
   in `tools/sdist-inputs.txt`, with `path` (repository-relative), `bytes` (file
   size as an integer), and `sha256` (hex digest) fields.
   `make build` uses the ordinary build entry without implicit cleanup. Use
   `DIST_DIR` to choose a new output location. `make clean` removes the entire
   `dist/` directory, including historical release packages, along with
   `build/`, `.pytest_cache/`, `htmlcov/`, `__pycache__/` and `src/*.egg-info/`.

   ```bash
   # Ordinary local build
   python tools/build_release.py --outdir dist/0.2.8-local
   # Alternatively: make build DIST_DIR=dist/another-new-directory

   # Formal release build with the reviewed manifest
   python tools/build_release.py --outdir dist/0.2.8 --source-manifest ../release-source-manifest.json
   ```

3. Check both archives' metadata and package `__version__`; compare package
   payloads and record each file's SHA-256 and size. Old `dist` files and generated
   `build`/`egg-info` metadata do not prove the new distributions are correct.
4. Inspect archive contents before sharing. Exclude credentials, authentication
   stores, session caches, local databases, raw logs, private audit/backup folders,
   and identifying local paths. Do not change privacy checks merely to pass a build.
5. Create separate clean environments outside the checkout for the exact
   verified wheel and source archive. Run one install command in each
   environment, using the actual absolute artifact path.

   ```bash
   python -I -m pip install --no-cache-dir --no-deps "/path/to/dist/0.2.8/soulacp-0.2.8-py3-none-any.whl"
   python -I -m pip install --no-cache-dir --no-deps "/path/to/dist/0.2.8/soulacp-0.2.8.tar.gz"
   ```

   `--no-deps` skips project dependencies. Installing from the source archive
   can still require build dependencies. Run `python -I -m pip check` in each
   environment. From outside the checkout, use its interpreter with `-I` to
   compare `importlib.metadata.version('soulacp')` and `soulacp.__version__`, and
   inspect `soulacp.__file__` locally. Source tests deliberately select `src`.
   Keep personal paths private.
6. Record actual tests, failures, skips, platform coverage, and distribution
   identity. A wheel install is not a real-provider integration test. Review
   downstream requirements and lock files independently; do not silently
   upgrade or restart a consuming application's active workers.

   Before an authorized consumer restart, identify the actual interpreter and
   shared installation scope, compare `pip check` before/after, and record any
   pre-existing dependency debt separately. Inspect pending tasks and existing
   `startup catch-up` behavior; zero active requests does not prove that startup
   will make no model calls or append no records. Do not disable policies merely
   to keep database hashes unchanged. Preserve new legitimate records; SDK
   `rollback` is not permission to overwrite live databases with old snapshots.

7. Upload only explicitly selected files after the maintainer's release decision;
   do not upload `dist/*` indiscriminately. Documentation examples do not themselves
   authorize publication. Share only reviewed, minimal release evidence, never
   credentials or raw private diagnostics.

For documentation-only artifacts, list the exact changed inputs and separately
verify archive privacy, metadata, source completeness and cold-install provenance.
Runtime results may be inherited only when their runtime bytes, dependencies,
tests, platform and parameters are unchanged; identify that component inheritance
instead of claiming a new full-matrix run. New or changed documentation assertions
need their own execution evidence. Never overwrite the previously tested artifacts.

### Bilingual Requirement

README and CONTRIBUTING are maintained in English and Chinese. Issues can be in either language.
Keep examples, API names, defaults, privacy limits and verification scope aligned,
not merely headings. The AIXP project tables follow the corresponding SoulRun
README tables, with the self-project label changed to SoulACP. Do not make local
CI results or an existing badge stand in for a GitHub Actions or provider result.

Run the offline documentation regressions with
`python -m pytest tests/test_documentation_consistency.py -W error -q`.
Review external source claims separately; a local link check does not prove a
remote page or model is available. Preserve older changelog entries as history.

Configuration examples must distinguish `ACPConfig()` from
`ACPConfig.from_env()` and never imply automatic `.env` loading. Permission
examples must separate `session/request_permission` selection from `fs/*` and
`terminal/*` service policy. A handler overrides the boolean approval setting.
To disable host callbacks, set `enable_host_services=False` at client
construction. This leaves the CLI's OS permissions unchanged.
For documentation-only edits in Python files,
compare executable ASTs with documentation strings removed and retain runtime
regressions; a green prose/link check alone does not establish unchanged behavior.

## Code of Conduct

By participating, you agree to abide by the [Code of Conduct](CODE_OF_CONDUCT.md).

## License of Contributions

By submitting (via issue or any future PR), your contribution is licensed under [Apache License 2.0](LICENSE).

Copyright 2026 AIXP Labs AIXP.dev | SoulACP.dev

---

Align Axiom 0: Human Sovereignty and Wellbeing. Version: SoulACP V0.2.8. www.soulacp.dev
