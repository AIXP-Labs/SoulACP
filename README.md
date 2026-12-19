# SoulACP

**Python client library for the Agent Client Protocol, with native CLI sessions and bounded connection pooling.**

[![CI](https://github.com/AIXP-Labs/SoulACP/actions/workflows/ci.yml/badge.svg)](https://github.com/AIXP-Labs/SoulACP/actions/workflows/ci.yml)
[![Python](https://img.shields.io/pypi/pyversions/soulacp)](https://pypi.org/project/soulacp/)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)

[**English**](https://github.com/AIXP-Labs/SoulACP/blob/main/README.md) | [简体中文](https://github.com/AIXP-Labs/SoulACP/blob/main/README_CN.md)

## Contents

- [Features](#features)
- [Installation](#installation)
  - [Upgrading from 0.2.7](#upgrading-from-027)
  - [Verify the installation](#verify-the-installation)
- [Quick Start](#quick-start)
- [Supported Agents](#supported-agents)
- [Usage](#usage)
- [Authentication and Service Terms](#authentication-and-service-terms)
- [Session Management](#session-management)
- [Configuration](#configuration)
- [Privacy Boundaries](#privacy-boundaries)
- [Error Handling](#error-handling)
- [Architecture](#architecture)
- [Testing](#testing)
- [Project Documents](#project-documents)
- [AIXP Labs](#aixp-labs-aixpdev)
- [License](#license)
- [Alignment & Philosophy](#-alignment--philosophy)

## Features

- **30 CLI integrations**: 29 ACP adapters plus one legacy Cursor CLI adapter; see [Supported Agents](#supported-agents)
- **Native CLI sessions**: The provider CLI remains the source of truth; soulacp stores only session mappings and transport state
- **No duplicated conversation history**: Prompts are not replayed through a second middleware-owned transcript
- **ManagedSession**: High-level API with safe session reuse, explicit reset, startup retry, and fallback
- **Bounded connection pooling**: Session-safe reuse, FIFO backpressure, lifecycle retirement
- **Session store**: TTL-backed user→session mapping with memory or file storage
- **Async streaming**: Real-time response chunks via asyncio
- **Safe retry**: Exponential backoff for retryable control-plane failures; prompts are never blindly replayed
- **Structured session context**: Validated additional roots and stdio/HTTP/SSE MCP server definitions
- **Host services**: Configured-root file access and bounded ACP terminal process management
- **ACP lifecycle** — Authentication, logout, session close and configuration follow advertised capabilities. Request cancellation is best effort.
- **Pure stdlib core**: No required runtime dependencies; the OpenTelemetry API is optional

SoulBot provides the application framework, SoulRun executes AIAP programs and
AISP skills, and SoulACP connects providers over ACP. Calling applications retain
orchestration, tool authorization and business policy.

## Installation

SoulACP requires Python 3.10 or later. To run the examples that send prompts,
separately install and, where required, authenticate the corresponding
[agent CLI or ACP bridge](#supported-agents). The Python package does not
install these executables.

The current source CI matrix targets standard, GIL-enabled CPython `3.10` through
`3.15` on Windows and Ubuntu, with a Windows `3.16-dev` preview job.
Installation permission (`>=3.10`) is not a test
receipt. Check the CI result for the exact commit before claiming that every
matrix job passed. Free-threaded builds, subinterpreters and experimental JIT
modes are outside this qualification. Provider CLI integration is qualified
separately from Python compatibility.

### Package-index release

```bash
python -m pip install soulacp
```

This guide covers SoulACP `0.2.8`. On a fresh install, pip selects the latest
compatible release from the configured package index. See the
[PyPI release history](https://pypi.org/project/soulacp/#history) for published versions.

To upgrade to the latest compatible release, run `python -m pip install --upgrade soulacp`.
If your index offers 0.2.8 or later, `python -m pip install "soulacp>=0.2.8"`
sets a minimum version and may install a newer compatible release.
[Verify the installation](#verify-the-installation) in the environment that runs your application.

### Upgrading from 0.2.7

SoulACP 0.2.8 adds two optional APIs for controlling host services and
collecting terminal evidence. Host services remain enabled by default.
The ACP terminal methods and permission handler keep their existing interfaces.

For direct Codex clients, set the provider explicitly. This example also
disables automatic approval as a precaution. The default remains enabled.

```python
from soulacp import ACPConfig, CodexACPClient

config = ACPConfig(
    provider="codex",
    model="codex-acp/default",
    auto_approve_permissions=False,
)
client = CodexACPClient(config)
```

- **Provider changes.** Create a new client when switching providers.
  Preserve the original tool-call ID and JSON argument types when
  validating MCP requests.
- **Host access.** To disable file and terminal callbacks, set
  `enable_host_services=False` before creating the client. This does not
  change the CLI's OS permissions or replace a business approval.
- **Terminal lifetime.** Keep `wait_for_exit()` and `get_output()` if you
  manage release yourself. Calling `bind_evidence()` transfers responsibility
  for release to the collector. It may terminate the child at the deadline,
  even if you never await the result. Check `timed_out` as well as `exit_code`.

### Current source

You can also clone the GitHub repository and install from source locally.
For a specific release, use its Git tag when available or the source commit
recorded for its published artifacts.

```bash
git clone https://github.com/AIXP-Labs/SoulACP.git
cd SoulACP
python -m pip install -e .
```

For development and test tools, use `python -m pip install -e ".[dev]"`
as the installation command in the checkout.

Repository hooks are installed separately with Python >=3.11; library and test
support remains >=3.10. See [the hook environment](https://github.com/AIXP-Labs/SoulACP/blob/main/CONTRIBUTING.md#repository-hook-environment) ([简体中文](https://github.com/AIXP-Labs/SoulACP/blob/main/CONTRIBUTING_CN.md#%E7%8B%AC%E7%AB%8B%E4%BB%93%E5%BA%93-hook-%E7%8E%AF%E5%A2%83)).

### Verify the installation

For either installation method, run these checks with the target virtual
environment's Python interpreter. They do not launch a provider CLI.

```bash
python -m pip check
python -I -c "import sys, importlib.metadata as m, soulacp; print(sys.executable); print(m.version('soulacp')); print(soulacp.__version__); print(soulacp.__file__)"
```

`-I` excludes the user site-packages directory. For a `--user` installation, use
its Python interpreter and run the same check from outside the checkout without
`-I`.

To verify a 0.2.8 installation, check the selected interpreter and inspect
`soulacp.__file__` locally. Both the distribution metadata and the imported
package should report `0.2.8`.
Redact personal paths before sharing diagnostics. Editable installs, wheels,
and downstream lock files identify separate installation sources. A running
worker must load the new code through its own lifecycle.

### Optional telemetry

```bash
# Package index
python -m pip install "soulacp[otel]"
```

```bash
# Alternative for an editable source checkout
python -m pip install -e ".[otel]"
```

## Quick Start

Both examples use the [Claude ACP bridge](#supported-agents) and can incur
usage charges or run tools as the current OS account. Use a trusted test
workspace and synthetic input. Keep the printed replies private.

Both examples set `auto_approve_permissions=False`. File and terminal
callbacks remain enabled unless you also pass `enable_host_services=False`
to `ACPConfig`. Neither setting restricts the CLI's own OS access.
Review the [permission settings](#configuration) before running.

### ManagedSession (recommended)

```python
import asyncio
from soulacp import ACPConfig, ManagedSession

async def main():
    config = ACPConfig(auto_approve_permissions=False)
    async with ManagedSession(provider="claude", model="claude-acp/sonnet", config=config) as session:
        # Simple query — session auto-managed
        response = await session.query("Hello!", user_id="user1")
        print(response)

        # Streaming
        async for chunk in session.stream("Write hello world", user_id="user1"):
            print(chunk, end="", flush=True)

asyncio.run(main())
```

ManagedSession automatically handles:

- **Session reuse**: Reuse the user's logical session while its mapping remains valid and the provider supports restoration
- **Explicit reset** — `await session.reset_session(user_id)` clears only that user's primary-provider mapping. It leaves provider history and fallback mappings intact and does not replay a prompt.
- **Retry**: Exponential backoff on safe, pre-prompt transient failures
- **Fallback**: When enabled, switch providers only for eligible failures before handing the prompt to the provider client

### Low-level API

```python
import asyncio
from soulacp import ACPConfig, ACPConnectionPool, resolve_client_class

async def main():
    config = ACPConfig(provider="claude", model="claude-acp/sonnet", auto_approve_permissions=False)
    client_class = resolve_client_class("claude")

    async with ACPConnectionPool(config, client_class) as pool:
        async with pool.acquire() as (client, session_id):
            response = await client.query("Hello!")
            print(response)

asyncio.run(main())
```

## Supported Agents

| Agent | Provider | Model Example | Base Command |
|-------|----------|---------------|-------------|
| Claude Code | `claude` | `claude-acp/sonnet` | `claude-agent-acp` (`claude-code-acp` legacy) |
| Gemini | `gemini` | `gemini-acp/gemini-3-flash-preview` | `gemini --acp` |
| OpenCode | `opencode` | `opencode-acp/default` | `opencode acp` |
| OpenClaw | `openclaw` | `openclaw/default` | `openclaw acp --no-prefix-cwd` |
| Cursor (ACP) | `cursor` | `cursor-acp/default` | `cursor-agent acp` |
| Cursor (Legacy) | `cursor-cli` | `cursor-cli/gpt-4` | `cursor-agent -p` |
| Codex | `codex` | `codex-acp/default` | `codex-acp` |
| Qwen Code | `qwen` | `qwen-acp/qwen-coder` | `qwen-code --acp --experimental-skills` |
| Kimi CLI | `kimi` | `kimi-acp/default` | `kimi acp` |
| Codebuddy Code | `codebuddy` | `codebuddy-acp/default` | `codebuddy-code --acp` |
| Cline | `cline` | `cline-acp/default` | `cline --acp` |
| GitHub Copilot | `copilot` | `copilot-acp/default` | `copilot --acp` |
| Minion Code | `minion` | `minion-acp/default` | `minion-code acp` |
| Mistral Vibe | `vibe` | `vibe-acp/default` | `vibe-acp` |
| Nova | `nova` | `nova-acp/default` | `nova acp` |
| Crow CLI | `crow` | `crow-acp/default` | `crow-cli acp` |
| Amp | `amp` | `amp-acp/default` | `amp-acp` |
| Auggie | `auggie` | `auggie-acp/default` | `auggie --acp` |
| Autohand | `autohand` | `autohand-acp/default` | `autohand-acp` |
| Corust Agent | `corust` | `corust-acp/default` | `corust-agent-acp` |
| DeepAgents | `deepagents` | `deepagents-acp/default` | `deepagents-acp` |
| Factory Droid | `droid` | `droid-acp/default` | `droid exec --output-format acp-daemon` |
| fast-agent | `fastagent` | `fastagent-acp/default` | `fast-agent-acp -x` |
| Copilot LS | `copilot-ls` | `copilot-ls/default` | `copilot-language-server --acp` |
| Goose | `goose` | `goose-acp/default` | `goose acp` |
| Junie | `junie` | `junie-acp/default` | `junie --acp=true` |
| Kilo | `kilo` | `kilo-acp/default` | `kilo acp` |
| pi ACP | `pi` | `pi-acp/default` | `pi-acp` |
| Qoder | `qoder` | `qoder-acp/default` | `qodercli --acp` |
| Stakpak | `stakpak` | `stakpak-acp/default` | `stakpak acp` |

This table lists implemented integrations, not successful authenticated tests of
every CLI, account, or model. Registry discovery is not runtime qualification.

The base-command column is not an installation command. Adapters can append
model, policy, or authentication arguments at launch. Model availability
depends on the installed CLI, account, and authentication method.
The namespaced model ID `provider-acp/default` (and `provider/default`) leaves
model selection to the provider; SoulACP does not send `default` as a literal
model name or overwrite an existing provider model setting.

Registry helpers expose best-effort installation hints and inspect `PATH`
without starting provider processes:

```python
from soulacp import list_agents, list_installed_agents

for agent in list_agents():
    print(f"{agent.name:12} {agent.install_cmd}")

installed = [agent.name for agent in list_installed_agents()]
print("Installed:", installed)
```

The Claude Agent ACP npm package requires Node.js >=22 and npm.
Install the current Claude and Codex ACP bridges with:

```bash
npm install -g "@agentclientprotocol/claude-agent-acp@>=0.114.0" "@agentclientprotocol/codex-acp@>=2.13.0"
```

Keep the quotes so the shell does not treat `>` as a redirect. These ranges
match SoulACP 0.2.8's installation hints; they are not exact version pins or
qualification of every later bridge/model combination. A bridge can bundle its
own CLI/runtime, so upgrading a global `claude` or `codex` alone does not prove
which runtime the bridge will use. Check the bridge's installed package metadata
and its reported `agent_info` without copying credentials or full session state.

The renamed Claude bridge is preferred; `claude-code-acp` remains a legacy
compatibility fallback. The Codex bridge includes its runtime, but the
`codex login` commands below require the Codex CLI on `PATH`:

```bash
npm install -g @openai/codex
```

According to the [official transition notice](https://github.com/google-gemini/gemini-cli/discussions/27274),
Gemini CLI stopped serving Google AI Pro, Ultra, and free individual accounts
on 2026-06-18. The `gemini --acp` adapter now requires a supported
Enterprise/Google Cloud or paid API authentication path; installing the CLI
alone does not grant individual-tier access.

## Usage

The chat examples in this section omit `config`, so `ManagedSession` reads
the process environment. Automatic approval defaults to **on**. To disable it, set
`ACP_AUTO_APPROVE=false` before creating the session or pass the explicit
configuration from [Quick Start](#quick-start). Review the
[authentication and service terms](#authentication-and-service-terms)
before using real accounts.

### Claude Code

```python
import asyncio
from soulacp import ManagedSession

async def main():
    async with ManagedSession(provider="claude", model="claude-acp/sonnet") as session:
        response = await session.query("Hello!")
        print(response)

asyncio.run(main())
```

### Gemini

**Authentication warning.** With the default `auth_method_id=None`, the adapter
requests `authMethods[0]` during connection if Gemini advertises any methods.
For an opt-in exact choice, see
[Explicit Authentication Selection](#explicit-authentication-selection).
In Gemini CLI `0.51.0`, switching from its saved authentication method calls
`clearCachedCredentialFile` before refresh succeeds. Review the
[upstream implementation](https://raw.githubusercontent.com/google-gemini/gemini-cli/v0.51.0/packages/cli/src/acp/acpRpcDispatcher.ts),
use a deliberately approved test identity, and do not assume a paid API login is
automatically selected. Permission rejection does not prevent these native
authentication side effects.

```python
import asyncio
from soulacp import ManagedSession

async def main():
    async with ManagedSession(provider="gemini", model="gemini-acp/gemini-3-flash-preview") as session:
        response = await session.query("Hello!")
        print(response)

asyncio.run(main())
```

### Codex (OpenAI)

**Upgrading from 0.2.7.** If you construct `CodexACPClient` directly, pass
`provider="codex"` to `ACPConfig`. Omitting it selects Claude by default.
A mismatched provider now raises `ValueError` before the client connects.
The model name does not select the provider. Supported model aliases still work.

Codex ACP supports an eligible ChatGPT subscription or API-key authentication.
For local ChatGPT authentication, run `codex login` once; the bridge delegates
credential reuse to its CLI. Depending on `CODEX_HOME` and
`cli_auth_credentials_store`, credentials can live in a file or an OS credential
store, rather than always in `~/.codex/auth.json`. See the
[official authentication documentation](https://learn.chatgpt.com/docs/auth?surface=cli).
ChatGPT login does not require `OPENAI_API_KEY`; never copy credentials into an issue.

OpenAI retired `gpt-5.5` for Codex with ChatGPT sign-in on `2026-10-14`;
API-key sessions are not affected. This example leaves model selection to the
installed provider instead of choosing a replacement for the caller. Check
[model availability](https://learn.chatgpt.com/docs/models) for the active account.

```python
import asyncio
from soulacp import ManagedSession

async def main():
    # Leave model selection to the installed provider
    async with ManagedSession(provider="codex", model="codex-acp/default") as session:
        response = await session.query("Hello!")
        print(response)

asyncio.run(main())
```

**Environment variables** (all optional):

| Variable | Values | Default | Purpose |
|----------|--------|---------|---------|
| `CODEX_REASONING_EFFORT` | Bridge/model-dependent; for example `high` | `medium` when unset | Forwarded reasoning configuration, not a locally validated enum |
| `CODEX_SANDBOX_MODE` | `read-only` / `workspace-write` / `danger-full-access` | (codex default) | Request a native filesystem setting |
| `CODEX_APPROVAL_POLICY` | `on-request` / `never` | (Codex default) | Request a native approval policy |
| `CODEX_NETWORK_ACCESS` | `true` / `1` / `yes` | not injected | Request network access with `workspace-write`; other values leave Codex config unchanged |

Approval values depend on the Codex runtime used by the installed bridge.
Current Codex runtimes reject an explicit `untrusted` approval policy.

Codex ACP 2.13.0 advertises modes for the current session, including `read-only`,
`workspace-write`, `agent` and `agent-full-access` where supported. Read
`session_config_options` and select an advertised `mode` with
`set_config_option()`. The legacy `set_mode()` applies to modes advertised in
`session_mode_state`. Each built-in ACP mode applies its own sandbox and approval
settings. Verify OS sandbox enforcement separately.
[Codex ACP permission modes](https://github.com/agentclientprotocol/codex-acp/blob/v2.13.0/docs/permission-profiles.md)

An explicit `model_reasoning_effort` in `ACPConfig.extra_args` takes precedence;
otherwise SoulACP reads `extra_env` and then the permitted parent environment.
An explicitly empty effort value injects no override. Accepted levels belong to
the installed bridge and model. SoulACP does not inject a Claude effort default;
use `extra_env` for provider-supported controls when needed, without including
credentials in examples or diagnostics.

The short chat example above uses the configured approval policy, which defaults
to automatic approval. The following probe disables automatic approval and
requests `INITIAL_AGENT_MODE=read-only` for a new session. The bridge can select
its default when the requested mode is unavailable. Run the probe in the trusted
working directory intended for the session. The probe confirms only this client's
current session without sending a prompt and attempts to disconnect. An ordinary
cleanup failure during error handling is reported while preserving the probe
error. Before sending a prompt, verify the mode on the actual connection and
session. Connecting can trigger native authentication.

```python
import asyncio
import sys
from soulacp import ACPConfig, CodexACPClient

async def main():
    config = ACPConfig(
        provider="codex",
        model="codex-acp/default",
        auto_approve_permissions=False,
        extra_env={"INITIAL_AGENT_MODE": "read-only"},
    )
    client = CodexACPClient(config)
    try:
        await client.connect()
        selected = [
            option.get("currentValue")
            for option in client.session_config_options
            if option.get("id") == "mode" and option.get("type") == "select"
        ]
        legacy_mode = (client.session_mode_state or {}).get("currentModeId")
        if selected != ["read-only"] or legacy_mode not in (None, "read-only"):
            raise RuntimeError("Codex ACP did not confirm the requested read-only mode")
    except BaseException:
        try:
            await client.disconnect()
        except Exception:
            print("Codex ACP disconnect also failed.", file=sys.stderr)
        raise
    else:
        await client.disconnect()

asyncio.run(main())
```

For API-key authentication, let Codex persist the selected authentication mode
instead of relying on an environment key alone. Assuming `OPENAI_API_KEY` is
already set:

```bash
# Bash
printf '%s' "$OPENAI_API_KEY" | codex login --with-api-key
```

```powershell
# PowerShell
$env:OPENAI_API_KEY | codex login --with-api-key
```

The same model ID format is used, but model availability depends on the account
and current Codex ACP bridge. Consult the
[official model catalog](https://developers.openai.com/api/docs/models) instead
of relying on legacy aliases.

### Multiple Providers

This example sends Claude's entire reply to Gemini for review. Use only
data you can share with both providers and read the
[Gemini authentication warning](#gemini) first. The calling application
controls the sequence of calls and authorizes the workflow.

```python
import asyncio
from soulacp import ManagedSession

async def main():
    # Claude for code generation
    async with ManagedSession(provider="claude", model="claude-acp/sonnet") as claude:
        code = await claude.query("Write a sorting algorithm in Python")

    # Gemini for code review
    async with ManagedSession(provider="gemini", model="gemini-acp/gemini-3-flash-preview") as gemini:
        review = await gemini.query(f"Review this code:\n{code}")
        print(review)

asyncio.run(main())
```

## Authentication and Service Terms

Provider login belongs to the CLI's OS account and profile. `user_id` routes a
logical session; it does not create another credential identity or tenant
sandbox. An unencrypted `FileCache` is not an identity vault. Use separate,
reviewed trust domains for mutually untrusted users.

Native CLI authentication can update settings or caches before a model prompt.
Neither `auto_approve_permissions=False` nor logical session separation prevents
those writes. A connection can trigger `authenticate()`; review the Gemini warning
before running either its standalone or multiple-provider example.

If you enable provider fallback, the alternate provider can receive the prompt
and the same `extra_env`, `extra_args`, `mcp_servers` and `additional_directories`.
Review credentials, tool access and data sharing for both providers first.

Personal local use, each user's own login, and centrally hosted or pooled usage
have different identity and service-term requirements. A key or subscription
does not itself authorize sharing or resale. Review the current
[Claude Code legal guidance](https://code.claude.com/docs/en/legal-and-compliance)
and [Gemini CLI authentication](https://geminicli.com/docs/get-started/authentication/).
SoulACP is not a credential-collection service or a compliance guarantee;
supplied and inherited credentials remain sensitive application data.

## Session Management

### ManagedSession + ProviderSessionStore

ManagedSession uses ProviderSessionStore to map `(user_id, provider)` to a CLI
session ID. Omitting `user_id` skips lookup and storage. A failed lookup can
start a new session, and a failed save can leave a successful reply without a
reusable mapping.

```python
import asyncio
from soulacp import ManagedSession

async def main():
    async with ManagedSession(provider="claude", model="claude-acp/sonnet") as session:
        # First request — creates a CLI session and tries to save its ID
        await session.query("Remember 42.", user_id="alice")

        # Second request — tries to reuse Alice's CLI session
        await session.query("What number?", user_id="alice")

        # A different user receives a different logical session
        await session.query("Hello!", user_id="bob")

asyncio.run(main())
```

### Custom Session Store

```python
import asyncio
from soulacp import ManagedSession, ProviderSessionStore, FileCache

async def main():
    store = ProviderSessionStore(cache=FileCache("~/.soulacp/sessions.json"))
    async with ManagedSession(
        provider="claude",
        model="claude-acp/sonnet",
        session_store=store,
    ) as session:
        await session.query("Remember 42.", user_id="alice")

asyncio.run(main())  # Closing the session flushes pending file-cache writes
```

### Session Lifecycle

| Event | Behavior |
|-------|----------|
| Successful request without a usable stored mapping | Create a new CLI session. With a `user_id` and a session ID, try to save the mapping after lease release (default TTL 7 days). |
| Subsequent requests | Reuse the logical session when its mapping is valid and restoration succeeds |
| Concurrent requests for one user/session | Serialized within one `ManagedSession` instance; different sessions can still run concurrently |
| Context overflow | Review the error before deciding whether to call `await session.reset_session(user_id)` and start a new turn. |
| Confirmed stale stored session | Clear that provider mapping once, then explicitly create a fresh session |
| Pre-prompt connection/timeout error | Preserve the mapping and retry eligible failures within the configured attempt budget. Pool capacity timeouts and closed pools skip retry and fallback. |
| Prompt transport/RPC failure | Raise without retry or fallback because side effects may already exist |
| Fallback | When enabled, switch providers only for eligible failures before handing off the prompt. Reuse the fallback provider's own stored session when available. |

A logical session ID is not a promise that the original CLI process, child
agents, or in-memory tools survive a disconnect. When restoration is unavailable,
the managed session may clear the unusable mapping and start a fresh session;
applications that require continuity must handle that distinction explicitly.

### Cache Backends

```python
from soulacp import MemoryCache, FileCache

# In-memory (default) — fast, lost on restart
memory = MemoryCache(max_size=10000)

# File-based — persists across restarts
file_cache = FileCache("~/.soulacp/sessions.json", debounce_seconds=1.0)
```

File-cache paths expand `~`; writes use an atomic temp-file replacement and
`ManagedSession.close()` flushes pending debounced mutations. User IDs are
stored as fixed-width pseudonymous SHA-256 key components, with read-time
migration only for unambiguous legacy plaintext keys. Numeric IDs, lowercase
10/32-character hexadecimal IDs, and delimiter-ambiguous legacy identities are
not auto-migrated because the historical formats cannot prove ownership;
affected mappings must be re-established. One `ProviderSessionStore` serializes
its compound lookup, migration, update, clear, and flush operations so a legacy
migration cannot overwrite a newer mapping. Coordinating multiple store or
cache instances remains the external backend's responsibility. `FileCache` normalizes values to
their standard JSON representation before publishing them and returns detached
read snapshots, so later caller mutation cannot change persisted state. Cache
keys must be valid UTF-8 strings; TTLs must be non-negative integers within the
finite runtime range. `FileCache` is a single-owner backend: do not
open the same path from multiple `FileCache` instances or processes.
Deployments with multiple owners should provide a coordinated external
`CacheBackend`. Stored session IDs are not encrypted, so protect the cache file
with appropriate OS permissions and do not share it.

### Low-level Session Control

This example uses `ACPConfig()` with explicit arguments, so it disables
automatic approval directly instead of reading `ACP_AUTO_APPROVE`.

```python
import asyncio
from soulacp import ACPConnectionPool, ACPConfig, resolve_client_class

async def main():
    config = ACPConfig(provider="claude", model="claude-acp/sonnet", auto_approve_permissions=False)
    client_class = resolve_client_class("claude")

    async with ACPConnectionPool(config, client_class) as pool:
        # Explicit session reuse
        async with pool.acquire() as (client, sid):
            await client.query("Remember 42.")

        async with pool.acquire(session_id=sid) as (client, sid2):
            assert sid2 == sid
            response = await client.query("What number?")
            print(response)

        # Force a new transport without bypassing the hard connection limit
        async with pool.acquire(session_id=sid, fresh=True) as (client, sid3):
            assert sid3 == sid

        stats = pool.get_stats()  # Non-blocking, no health-check I/O
        print(stats)

asyncio.run(main())
```

Acquiring with `session_id` and `fresh=True` opens a new transport and restores
that native session. The pool raises `ACPResumeError` if restoration is rejected
or returns a different session ID.

Leaving a `pool.acquire()` context releases the lease; a reusable transport can
remain connected in the pool. Reusing that session within the same pool is
normal and does not require `close_all()` after every request.

Before a separately created client takes over the same session, finish the old
owner's work and explicitly close its transport. In a single-session integration
test, call `pool.close_all()` before creating the receiving client; protect that
client's connect/resume sequence with `try`/`finally` and await `disconnect()`
even if it fails. Do not close an application's entire shared pool just to hand
off one session, or bypass an active-owner rejection.

Native `ACPClientBase` adapters retain the agent's advertised capabilities,
implementation info, authentication methods, and current session config in
`agent_capabilities`, `agent_info`, `auth_methods`, and
`session_config_options`; `session_mode_state` tracks advertised modes and the
current selection. Stable `session_info_update`, `usage_update`, and
`available_commands_update` notifications are validated into `session_info`,
`session_usage`, and `available_commands`. These five session-owned states are
cleared together for a new/load/resume transition and restored together if the
transition fails. Session responses commit these states in the receive loop
before waking the waiting RPC caller, so immediately following valid updates use
the new session. Late or cancelled responses cannot revive an invalidated
transition. `set_config_option()` binds its pending result to the original logical
session, including same-ID reloads; a session change raises `ACPProtocolError`
without applying that configuration to the current session. New configuration
requests are rejected while a session transition is in progress. Every stable ACP v1 session-update shape, including content
blocks, tool calls, and plans, is structurally validated before state mutation
or callback delivery. `set_update_callback()` remains the raw, receive-ordered hook
for every update, including tool calls, plans, and thought chunks that are not
flattened into response text. Capability-gated `list_sessions()` and
`delete_session()` cover ACP session-history management; `set_config_option()`
updates flat or grouped select and boolean options, while `set_mode()` switches
an advertised legacy mode for backward compatibility. ACP is moving dedicated
mode methods into session config options, so category `mode` config options are
preferred when an agent advertises them. Configured models similarly use an
advertised category `model` select option; an already-selected value emits no
RPC, and the non-standard `session/set_model` method is only a compatibility
fallback when no model option is advertised. Agent-pushed `config_option_update`
and `current_mode_update` events keep both states current. For Claude, an
explicit model supplies `ANTHROPIC_MODEL` before the ACP process starts, and
model selection is checked again after resume. This is best-effort configuration,
not a strict model-lock guarantee: `extra_env` is applied last and can override
`ANTHROPIC_MODEL`; absent, ambiguous, or RPC-rejected model options can leave the
provider's current selection in use. Transport, timeout, and protocol errors
remain visible. Callers requiring an exact model must check the provider's
reported selection rather than treating `ACPConfig.model` as confirmation of
what served a request. Reported metadata is not independent model attestation.
`authenticate()`,
`logout()`, and `close_session()` expose the current ACP lifecycle methods and
reject calls not advertised by the agent. Successful logout or closure of the
active session invalidates pool reuse, so releasing that lease retires the
transport. Session load/resume performs no transport I/O and reports that the
stored session cannot be restored unless the agent advertises `loadSession` or
`sessionCapabilities.resume`; managed sessions then clear that unusable mapping
once and start fresh. The standalone
legacy `CursorCLIClient` exposes only the minimal `ACPClient` protocol.

Only a leading `<provider>-acp/` or `<provider>/` namespace is removed from a
configured model. Nested IDs such as `claude-acp/openai/gpt-5` therefore remain
`openai/gpt-5`. When an executable explicitly returns JSON-RPC `-32601` for the
legacy `session/set_model` fallback, adapters using that fallback warn once and
cache the result for the same adapter/executable; later clients skip the
unsupported request. Skipping an unsupported RPC does not verify that the
requested model was selected.

### Explicit Authentication Selection

`auth_method_id` is an optional constructor-only selection, not a password or token.
The placeholder below must be replaced with an exact method ID advertised by the
agent. `None` keeps each adapter's existing behavior, including advertised-first
authentication where applicable; it does not remove that default's native-state risk.

```python
from soulacp import ACPConfig

config = ACPConfig(
    provider="gemini",
    model="gemini-acp/default",
    auth_method_id="advertised-method-id",
)
```

The explicit method must match uniquely. The choice is bound to the original
provider and snapshotted by pools and clients. Unsupported, missing or ambiguous
methods fail before authentication; legacy `cursor-cli` rejects this option.
All native ACP adapters apply it before session creation, without changing ACP content.

`ACPAuthenticationError` stops automatic retry and provider fallback after an
explicit authentication rejection or uncertain outcome. Original diagnostics remain
private in `cause`. Pre-authentication transport retries retain their existing bound,
but an explicit choice never transfers to another provider. Manual `authenticate()`
cannot select a different method on the same explicitly bound client.

Authentication may still change native credential state, even when the selected
method matches. This option does not isolate credentials or authorize business
actions. Real-provider qualification is separate from synthetic protocol tests;
Gemini natural editing/refusal qualification remains unverified. No environment
variable selects this option, and no credential files are read to infer it.

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `ACP_PROVIDER` | `claude` | Provider name |
| `ACP_MODEL` | `claude-acp/sonnet` | Model identifier |
| `ACP_CWD` | Current directory | Working directory for the agent subprocess |
| `ACP_POOL_SIZE` | 5 | Maximum retained idle connections |
| `ACP_POOL_MAX_CONNECTIONS` | 8 | Hard open + creating limit per `ACPConnectionPool` instance |
| `ACP_POOL_ACQUIRE_TIMEOUT` | 30 | FIFO capacity wait timeout (seconds) |
| `ACP_POOL_IDLE_TIMEOUT` | 600 | Seconds since release before idle retirement |
| `ACP_POOL_KEEPALIVE_INTERVAL` | 300 | Idle local transport-state check interval; `0` disables |
| `ACP_POOL_MAX_AGE` | 7200 | Soft connection age limit at lease boundaries |
| `ACP_POOL_MAX_USES` | 50 | Soft successful-lease limit |
| `ACP_POOL_CROSS_SESSION_REUSE` | false | Permit explicit resume on a transport bound to another session |
| `ACP_TIMEOUT_CONNECT` | 30 | Connection timeout (seconds) |
| `ACP_TIMEOUT_PROMPT` | 21600 | End-to-end prompt deadline (seconds, 6 hours) |
| `ACP_TIMEOUT_STREAM` | 1800 | No-ACP-activity stream timeout (seconds, 30 minutes) |
| `ACP_INHERIT_PARENT_ENV` | true | Inherit the full parent environment in provider and ACP terminal children |
| `ACP_AUTO_APPROVE` | true | Without a handler, prefer `allow_once`; false prefers `reject_once` |
| `ACP_ENABLE_FALLBACK` | false | Enable pre-prompt provider fallback |
| `ACP_MAX_RETRIES` | 3 | Total pre-prompt attempt budget; `0` still performs one attempt |
| `ACP_RETRY_BASE_DELAY` | 1 | Retry backoff base (seconds) |
| `ACP_MAX_TURNS` | unset | Optional Claude-only maxTurns override |
| `ACP_OTEL_PROPAGATE` | 0 | Set to `1` to inject only active W3C `traceparent`/`tracestate` at startup. Existing environment variables such as `BAGGAGE` can still be inherited. |
| `ACP_LOG_SENSITIVE_DATA` | 0 | Set exactly to `1` to opt into raw provider diagnostics in debug/error logs |

> **Security:** Without an explicit handler, `ACP_AUTO_APPROVE=true` prefers
> `allow_once` then `allow_always` for typed options. With `false`, the preference
> is `reject_once` then `reject_always`. For legacy requests whose options all
> omit `kind`, automatic approval selects the first valid option ID. Review the
> provider CLI's own permission model and use OS isolation for untrusted workspaces.

Permission requests outside an active prompt turn return a `cancelled` outcome,
including before the first prompt, after completion, and for queued requests
whose owning turn has ended or been cancelled. Duplicate option IDs are rejected
before selection. Already-started replies cannot be withdrawn. ACP v1 has no
prompt ID on permission requests, so a previously unseen late request arriving
during a new turn cannot always be attributed to its original turn. Applications
own the human authorization policy for business actions.

Without a handler, `auto_approve_permissions=False` selects an available typed
rejection option for `session/request_permission`. A valid request with no
compatible option returns `-32602`, including a legacy ID-only request in this
configuration. File and terminal callbacks follow a separate policy.

**Host services in 0.2.8.** For clients based on `ACPClientBase`,
set `ACPConfig(enable_host_services=False)`
to omit file and terminal capabilities and reject `fs/*` and `terminal/*`
callbacks, including supported aliases, with `-32601`. This keyword-only
boolean defaults to `True`. `ACPConfig.from_env()` accepts the explicit
keyword but ignores `ACP_ENABLE_HOST_SERVICES`. The client captures the
setting at construction. Check `client.host_services_enabled` to inspect it.

Enabled services apply root, schema and resource checks. The switch does
not control MCP approvals or native CLI access. Enforce any per-path human
approval in the application and use OS isolation for untrusted processes.

An explicit `permission_handler` receives frozen request data and must return a request-bound decision. `permission_handler=None` preserves boolean selection; a configured handler takes precedence over `auto_approve_permissions`. Errors, invalid decisions, cancellation or timeout cancel the request without falling back to automatic approval. A valid legacy ID-only request is cancelled before the handler runs. `permission_handler_timeout` defaults to `30.0` seconds and requires `0 < timeout <= 300`. The client limits the wait to the shorter of this setting and `timeout_prompt`. It cannot preempt application code that blocks the event loop. Both settings are keyword-only, preserving existing positional configuration arguments.

```python
from soulacp import ACPConfig

async def permission_policy(request):
    return request.cancelled()

config = ACPConfig(
    auto_approve_permissions=False,
    permission_handler=permission_policy,
)
```

`PermissionRequest`, `PermissionDecision`, `PermissionOption` and `PermissionHandler` are public imports from `soulacp`. The optional keyword-only `request.context` defaults to `None`; its type `PermissionContext` is imported from `soulacp.permissions`. Before approving a correlated Codex MCP request, the application must call `client.validate_permission_context(request)` and independently verify its owned registration, exact target, arguments and single-use policy. A public constructor, tool name, title or MCP marker alone never proves ownership or authorizes an `allow_once` decision.

Codex requests marked as MCP approvals or linked to a previously observed MCP
call ID require verified context. Missing or invalid context returns
`cancelled` before the application handler or built-in selection runs, even
when automatic approval is enabled. Argument correlation compares exact
JSON types and values.

Context fields are `provider`, `session_id`, `tool_call_id`, `server_name`, `tool_name` and `arguments`. They describe provider-sourced structured evidence, not tool safety or OS isolation. Correlation requires live activity received before the permission request on the same client, transport, session and turn after the prompt write; stale, conflicting or replayed evidence is refused and checked again before the reply. Safe object representations do not make raw fields safe to log.

Codex tracks up to 64 distinct tool-call IDs per physical transport. A valid
ID counts even if its initial activity is unusable or unrelated to MCP.
Changing turns, sessions or generations and failing a load do not reset the
count. A 65th distinct valid ID blocks correlation until a new transport.
Unclassified IDs then require verified context. Recorded non-MCP IDs retain
ordinary handling for requests without an MCP approval marker. There is no
eviction, automatic rotation or retry.

In 0.2.8, an explicitly empty, invalid or over-budget `toolCallId` cannot
take the ordinary approval path. Codex MCP checks remain in force if the
configured provider changes temporarily. Restoring the provider cannot
revive an approval invalidated by completion, failure, a duplicate call ID
or conflicting arguments. MCP calls first seen during the mismatch still
require verified context, even without an approval marker. If the provider
is already incorrect when the client sends the prompt, correcting it cannot
establish a valid MCP approval context for that turn.

Treat other providers' permission data as untrusted input and apply your
own authorization policy.

The permission handler and Codex context APIs have been available since
SoulACP 0.2.7. A successful permission decision does not establish human
consent for a business action.

`pool_size` is not a concurrency limit. Total physical capacity is bounded by
`pool_max_connections` for each pool instance. Each `ManagedSession` creates
one pool per `provider:model` key, so N keys in one instance can reserve up to N
times the per-pool limit; multiple `ManagedSession` instances multiply this
again. There is no process-wide limiter. With
`pool_cross_session_reuse=False`, an anonymous request never receives an idle
client already bound to another logical session. This favors isolation and
makes the pool primarily a session-affinity cache. A requested session ID can
have only one live lease at a time. `ACPConnectionPool` validates and snapshots
its `ACPConfig` when constructed, and each physical client receives a separate
snapshot. Later caller or client mutation therefore cannot change the pool's
validated capacity and lifecycle policy; construct a new pool to apply policy
changes.

Boolean configuration variables parsed by `ACPConfig.from_env()` accept
`true/false`, `1/0`, `yes/no`, or
`on/off`. An empty string uses the default. Other invalid values raise
`ValueError`. OpenClaw does not receive `--session` by default, so each ACP bridge
uses its isolated session key. Setting `OPENCLAW_SESSION_KEY` deliberately opts
into OpenClaw's shared/attached session routing.
Configuration errors report fields and constraints without echoing raw input;
invalid numeric environment values suppress the original parse exception chain.
Session-control rejection messages omit supplied IDs and values; URL parser
chains and strict JSON duplicate-key errors do not expose their input text.
Raw structured exception fields, including `capability`, remain sensitive.

### Provider-specific environment variables

| Variable | Adapter | Purpose |
|----------|---------|---------|
| `MOONSHOT_API_KEY` | Kimi | API-key authentication |
| `MISTRAL_API_KEY` | Vibe | API-key authentication |
| `OPENCLAW_URL` | OpenClaw | Gateway URL |
| `OPENCLAW_TOKEN_FILE` | OpenClaw | Token authentication override via a protected file |
| `OPENCLAW_PASSWORD_FILE` | OpenClaw | Password authentication override via a protected file when no token file is configured |
| `OPENCLAW_SESSION_KEY` | OpenClaw | Explicitly attach/share a Gateway session; unset preserves isolated `acp-bridge:<uuid>` routing |
| `OPENCLAW_VERBOSE` | OpenClaw | Enable verbose bridge logging with `true`, `1`, or `yes` |

`OPENCLAW_URL` must be an absolute `ws://` or `wss://` URL without embedded
credentials. Plain `OPENCLAW_TOKEN` and `OPENCLAW_PASSWORD` launch overrides
are rejected: OpenClaw accepts them only as command-line values, where local
process tools can read them. Use configured Gateway authentication or a
protected credential file instead.

### Programmatic

```python
from soulacp import ACPConfig

config = ACPConfig(
    provider="claude",
    model="claude-acp/sonnet",
    pool_size=5,
    pool_max_connections=8,
    pool_acquire_timeout=30,
    pool_idle_timeout=600,
    pool_keepalive_interval=300,
    pool_max_age=7200,
    pool_max_uses=50,
    pool_cross_session_reuse=False,
    timeout_connect=30,
    timeout_prompt=21600,
    timeout_stream=1800,
    inherit_parent_env=True,
    auto_approve_permissions=True,
    enable_fallback=False,
    additional_directories=["/absolute/path/to/shared"],
    mcp_servers=[
        {
            "name": "local-tools",
            "command": "/absolute/path/to/mcp-server",
            "args": [],
            "env": [],
        }
    ],
)
```

The `/absolute/path/to/shared` and `/absolute/path/to/mcp-server` values are
placeholders, not installed resources. Replace them with real absolute paths
on the machine running the CLI; on Windows, use native drive-qualified paths
and a directly executable MCP command rather than a shell expression.

`extra_args` is appended to the subprocess argv without shell expansion and is
visible to local process-inspection tools. Never put credentials in it.
`extra_env` is merged into the subprocess environment and overrides duplicate
keys. Treat both as trusted configuration; do not log them indiscriminately.
`ACPConfig` representations omit the working directory, additional roots, MCP
definitions, extra arguments, environment overrides, and `auth_method_id` to reduce accidental
log exposure. The fields remain directly accessible and must still be handled
as sensitive configuration.
Provider and ACP terminal subprocesses inherit the parent environment by default
for CLI authentication and compatibility. Set `inherit_parent_env=False` (or
`ACP_INHERIT_PARENT_ENV=false`) to retain only a bounded runtime/path/locale
allowlist; then supply required credentials explicitly through `extra_env` or the
provider's own credential store. This limits environment propagation but is not
an OS sandbox. `additional_directories` and `mcp_servers`
are structured constructor-only fields; they intentionally have no environment
string parser. Roots and stdio commands must be absolute. HTTP/SSE MCP servers
require absolute HTTP(S) URLs without embedded credentials; use validated
header entries for authentication. MCP metadata must already use strict JSON
types with string object keys; tuples and non-string keys are rejected instead
of being silently coerced. Remote MCP servers and additional roots are
sent only when the agent advertises the corresponding
capability, otherwise session creation fails before an unsupported request is
sent.

### From Environment

`ACPConfig()` uses constructor defaults and explicit arguments; it does not
read `ACP_*` values automatically. `ACPConfig.from_env()` reads the process
environment before applying keyword overrides. A malformed boolean or numeric
value can therefore raise `ValueError` even if you override that field.
SoulACP does not load `.env` files. Load any required values in the calling
application or shell before constructing the config. Keep the environment private.

Set `ACP_PROVIDER` and `ACP_MODEL` together when changing providers. Setting
only `ACP_PROVIDER=codex` leaves the default model at `claude-acp/sonnet`.
Use `ACP_MODEL=codex-acp/default` for the Codex provider's own selection.

```python
import asyncio
from soulacp import ACPConfig, ManagedSession

async def main():
    config = ACPConfig.from_env()
    async with ManagedSession(
        provider=config.provider,
        model=config.model,
        config=config,
    ) as session:
        print(await session.query("Hello!"))

asyncio.run(main())
```

`ManagedSession` requires `provider` and `model`. When `config` is omitted, it
loads the remaining settings with `ACPConfig.from_env()`, but the constructor's
provider and model override `ACP_PROVIDER` and `ACP_MODEL`. When a config is
provided, all other fields are preserved without hidden environment overrides;
the constructor still replaces `config.provider` and `config.model`. The
pattern above uses the environment-selected provider and model explicitly.

When a prompt or stream deadline expires, SoulACP stops reusing the connection
and attempts to close its transport. A Windows direct EOF timeout can leave
the same process and its pool reservation in place. The original timeout
remains the primary error. SoulACP skips automatic retry and provider fallback
for that request, preventing replay when the outcome is unknown or output is
partial.
For streaming APIs, time spent by the caller processing an already-yielded
chunk is not charged again by the generator-side prompt deadline. A native
ACP `session/prompt` RPC that is still in flight retains its original
end-to-end deadline.

When an outbound RPC is cancelled or times out, SoulACP attempts to send
`$/cancel_request`. Prompt timeout cleanup retires the transport so a late
response cannot leak into a later lease.

For an incoming `$/cancel_request`, SoulACP cancels only the matching
in-flight request on the original connection and releases its permission
context. Before a reply starts, it attempts one `-32800` response if that
connection is still writable. After a reply starts, the first cancellation
triggers an internal notification and the original send continues. Duplicate
cancellations cause no second reply.

On the standard async transport, the local result notification follows
`write()` on the same open pipe and precedes `drain()`, which can still fail.
It grants no permission and does not confirm delivery. Error frames and
OpenCode's separate synchronous sender do not emit this notification.

On Windows, the standard Claude and Codex clients send EOF on disconnect and
wait up to eight seconds for the owned adapter process. The pool retains the
process and its slot if the wait times out. Live Host terminals stay registered
and can be released during pool cleanup once their exit is observed.
For other native clients, descendant cleanup is best effort. POSIX uses the
CLI's process group. The signal-based Windows path checks recorded parent chains. Detached processes, snapshot races, and permission
failures are outside a guaranteed whole-tree cleanup contract. A cancel
notification or a cleanup log entry is not proof that every descendant exited;
an empty Windows snapshot, particularly after the CLI has exited, is not proof
that no tools remain.
Use OS job/container isolation when that guarantee is required. This does not
extend TerminalService or legacy Cursor into a whole-tree termination API.

Native client connect/disconnect operations are serialized. Prompt/stream and
session load/resume operations are also serialized per client so a completed
old prompt cannot overwrite a newly selected session. Concurrent callers cannot
publish duplicate subprocesses, disconnect waits for an in-flight connect, and
owned cleanup completes before caller cancellation is propagated. Pool lease
release and retirement use the same ownership rule even when cancellation
arrives while cleanup is waiting for the pool lock, so capacity cannot remain
stranded in a leased state.
Bounded user-cancellable waits also preserve caller cancellation on Python 3.10
when the awaited operation completes in the same event-loop turn.
Legacy Cursor query cleanup likewise owns child-process reaping through repeated
caller cancellation. It also bounds output-pipe drain after direct process exit
and explicitly closes exited subprocess transports. A failed terminate/kill never releases physical pool
capacity: the client or terminal record remains owned, `close()` reports the
failure, and a later `close()` retries it. `ManagedSession` retains only the
pools and store flushes that failed, so successful cleanup is not repeated.
Native asyncio transports and OpenCode apply the same rule to a subprocess that
arrives after startup timeout: the late handle is claimed, reaped, or retained
for a later cleanup retry. RPC waits also observe direct subprocess exit while
preserving a bounded window for buffered tail frames, so an inherited stdout
pipe cannot hold a request until its full configured deadline. OpenCode
reader-thread callbacks are bound to the dispatch queue that scheduled them, so
a delayed callback from a disconnected transport cannot enter a replacement
transport generation.
Idle health checks inspect local process and pipe state without injecting probe
bytes into the newline-delimited JSON-RPC transport.

ACP v1 initialization must negotiate protocol version `1`, and every advertised
authentication method must have a non-empty agent-provided `id`; soulacp never
synthesizes one. Known advertised capability fields and every stable v1 RPC
response are validated before local session, mode, or configuration state is
committed. Response and known nested `_meta` values must be objects or null;
supported host requests apply the same metadata contract and return `-32602`
for malformed metadata. ACP v1 permission requests must include a valid
`toolCall` and options with non-empty IDs, names, and standard kinds before
soulacp selects one. Explicit pre-v1 ID-only options remain a compatibility
path when every option omits `kind`. ACP stdout and legacy Cursor JSON stdout are decoded as
strict UTF-8, and server request IDs accept the protocol's null, int64, and
string forms while responses remain correlated to soulacp's int64 integer IDs.
Externally decoded JSON also rejects duplicate object keys so fields cannot be
silently replaced during parsing. Inbound and outbound JSON reject invalid
Unicode and non-finite numbers instead of emitting implementation-specific JSON;
OpenCode's inherited `OPENCODE_CONFIG_CONTENT` must likewise be a strict JSON
object. Prompt completion is accepted only from the correlated
`session/prompt` response with a standard
`stopReason` (`end_turn`, `max_tokens`, `max_turn_requests`, `refusal`, or
`cancelled`). Message-end update extensions do not complete a turn. Incoming
session updates and all supported host requests must identify the current session;
stale cross-session messages fail closed. Transport loss after the prompt write
raises `ACPRequestOutcomeUnknownError`; malformed completion raises
`ACPProtocolError`. Any RPC interrupted after its write may have reached the
agent, so the transport is retired after best-effort `$/cancel_request` rather
than being returned to the pool with potentially divergent session state.

ACP filesystem requests honor the v1 absolute `path`; schema-boundary `line=0`
maps to the first 1-based line, and `limit=0` returns no lines. Reads continue
to EOF when `limit` is omitted, provided the selected text fits the unchanged
10,000-character and 10 MiB file limits; otherwise the read fails explicitly.
Successful reads never insert truncation markers or return a partial requested
line. Explicit line limits remain bounded to 10,000. Missing files return ACP
resource-not-found (`-32002`); containment and other host failures are not
reclassified as missing files. Legal resource failures use implementation codes
`10001` (file budget), `10002` (text encoding), `10003` (text resource), and `10004`
(host request concurrency); invalid parameters retain `-32602`. Missing terminal
handles also use `-32002`; these implementation codes are not ACP standard codes.
Read cancellation waits for the owned worker.
When cancellation coincides with a read/write worker failure, the original
worker exception remains in the cancelled exception's explicit `cause` field;
the default display chain contains only a redacted summary.
Python 3.10 may wrap this cancellation at an outer asyncio Task boundary; the
original cancellation remains in that outer exception's context.

Since 0.2.3, UTF-8 decoding is strict and reads/writes preserve original LF, CRLF,
CR and BOM without replacement characters or platform newline conversion. CRLF
counts as two Python characters: 3334 repetitions of `a\r\n` now exceed the
10000-character budget instead of becoming 6668 normalized characters. Invalid
UTF-8 reads fail with private diagnostics; explicit valid writes do not preread
the old content. A zero-line request does not decode content but still validates
the path, type and file budget. Buffer prefetch may encounter invalid bytes beyond
the selected logical lines; unread tails are not certified. Gemini consumers that
preread whole files can still reject edits exceeding this budget. Their ACP SDK
error normalization may also prevent new-file creation; a correct missing code
alone is not proof of that consumer's behavior. There is no automatic native-tool fallback.

Writes accept regular files only, validate the opened descriptor before truncating,
and finish short writes. Pre-write validation failures leave the target unchanged;
an I/O failure after writing begins may leave partial content. Writes are not atomic
replacements and do not promise crash durability. Disconnect first attempts to
close and reap the owned CLI transport. It then attempts Host service cleanup
even if transport cleanup failed. On Windows, a direct EOF timeout can retain
the same live CLI process and its pool reservation. File cleanup cannot interrupt
permanently blocked kernel I/O or establish that all descendants exited.
Metadata/list cancellation is not
changed into an uninterruptible write-style wait. Requests are
contained to `cwd` plus validated `additional_directories` and bound file, text,
write, and directory sizes. Reads accept regular files only and enforce the byte
limit on the opened stream, including files that grow after path validation.
This is best-effort path containment under stable filesystem topology, not
race-resistant symlink protection or an OS sandbox.
Terminal working directories use the same configured roots; requests use
no-shell argv execution, bounded output (including
`outputByteLimit=null` or `0`), the standard `truncated` result flag, and a limit
of 32 unreleased or late-spawning terminal records and 32 concurrent
terminal-wait host requests per client service. A cancelled terminal create
retains its capacity reservation until the late child is reaped. SoulACP owns
the direct child process, and terminal wait follows that child's exit with only
a bounded output-drain window; use OS job/container
isolation when descendant-process cleanup must be guaranteed.

**Local terminal evidence.** Import `TerminalService` from `soulacp.services`.
If your code created the terminal with `created = await service.create(...)`,
use `terminal_id = created["terminalId"]`. Bind that ID once on the same service
and event loop. With `loop = asyncio.get_running_loop()`, use
`owner = service.bind_evidence(terminal_id, deadline=loop.time() + 5.0)`.
Use a finite float on the loop's clock as the deadline. This adds no ACP RPC.

**Binding starts collection immediately.** The collector releases the terminal
automatically even if you never await the result. If the direct child is still running at the
deadline, cleanup can call `terminate()` and, if needed, `kill()`. Cleanup
may outlast the deadline. Successful release invalidates the terminal ID.

Use `await owner.collect()` to retrieve the same immutable result on each
successful read. Cancelling a wait leaves collection running. Check `timed_out`
separately from `exit_code`. Collection requires the original process, a
successful release and complete, untruncated output through EOF. Truncated
output or an unconfirmed exit order raises `TerminalEvidenceUnavailable` from
`soulacp.services.terminal_service`. Calling `release()` or `kill()` separately
can invalidate a pending result. Closing the service invalidates pending
observations even if cleanup fails. A failed release retains the terminal
for a later explicit cleanup attempt.

The result's `output` combines stdout and stderr as raw bytes. Default
representations hide the output, but explicit reads and serialization can
expose it. Keep it private.

### Pool statistics and OpenTelemetry

`get_stats()` retains the original keys and adds closed/idle/active/checking/
closing state, creating reservations, unreaped transports, waiters, claimed
sessions, capacity, creation/disconnect failures, cleanup retries, session
hits, resume results, keepalive loop failures, evictions, lifecycle peaks, and a policy snapshot
including the effective startup-attempt budget.
Metrics use only low-cardinality attributes; session IDs, prompts, user IDs,
paths, and PIDs are never metric attributes. Built-in provider names are kept;
unknown/custom provider labels are collapsed to `custom` in metrics and spans,
and unrecognized pool-dimension values are collapsed to `other`.

soulacp uses only the OpenTelemetry API. Applications remain responsible for
configuring the SDK, readers, exporters, and backend. Without the optional API
package, all pool instrumentation is a no-op. Instruments are process-wide;
metrics and RPC spans omit session IDs, prompts, error text, user IDs, paths,
and PIDs. Telemetry backend failures are isolated and cannot replace operation
results or exceptions.

RPC span cleanup never receives the original exception or its traceback. Failed
RPC spans retain a bounded error/cancellation category and error status without
an exception event or status description. Development tests install the SDK to
check real in-memory export; the runtime library still only uses the optional API.

### Privacy boundaries

Default SoulACP logs and public exception strings redact provider messages,
RPC data, session IDs, stderr, user IDs, and cache paths. `RPCError` and
`ACPProviderError` and `ACPProtocolError` retain raw fields for programmatic diagnosis; raw text is
rendered only through `format_diagnostic(include_sensitive=True)`. Setting
`ACP_LOG_SENSITIVE_DATA=1` additionally enables raw provider diagnostics in
library logs and should be limited to short-lived, access-controlled debugging.
Protocol errors keep safe reason text public and provider values in `details`.
File-cache persistence errors retain their OSError category and errno, with
redacted public filenames. Their `cause` field retains the original I/O error
for explicit private diagnosis; treat it as sensitive and do not print it.
Response wrappers retain their original exception in `cause`; fallback failures
also retain the earlier primary exception in `primary_cause`. Their default
`__cause__` display chain now contains a safe summary, not the original object.
Code that needs diagnostic identity must use the explicit raw fields. Full Python
tracebacks can still expose source-file locations and caller-added notes and must
be reviewed privately. Partial output is original response content, not a redacted
diagnostic field; protect it as private application data.
Claude model-selection values are omitted from default logs; sensitive opt-in
renders them with escaped line breaks rather than additional log lines.

Report vulnerabilities through the [private security advisory channel](https://github.com/AIXP-Labs/SoulACP/security/advisories/new).
Before sharing an issue, trace, or test report, remove credentials, authorization
headers, cookies, prompts/responses, session IDs, personal paths, and identifying
data. Do not attach `.env`, provider authentication files, session caches, raw
configuration/state objects, or the output of `format_diagnostic(include_sensitive=True)`.
Use synthetic reproductions and minimum necessary, reviewed diagnostics. The
default redaction is not a guarantee about third-party CLI logs or application
code that prints raw fields. `ACP_AUTO_APPROVE` controls ACP permission selection;
it does not provide a human's approval for an application's business decision.

`ProviderSessionStore` uses memory by default. An explicitly configured
`FileCache` stores provider session IDs unencrypted and uses deterministic
pseudonymous user-key hashes; protect the file with OS permissions and do not
share it across trust domains. Only unambiguous legacy plaintext cache keys are
migrated when accessed; ambiguous mappings fail closed and must be
re-established.

Legacy Cursor additionally appends `--force` when automatic approval is enabled
and no equivalent explicit flag is supplied. This existing behavior is unchanged;
use explicit rejection configuration or the native ACP adapter as appropriate.
Minimal environment settings do not isolate the account's on-disk CLI login.

The [authentication and service-term boundaries](#authentication-and-service-terms)
also apply to cached CLI identities. Redacted diagnostics do not prove that a
native authentication operation left credential files unchanged.

Legacy Cursor CLI prompts are sent through stdin, not argv. Cursor's documented
resume interface still requires the session ID in `--resume`, and explicit
`OPENCLAW_SESSION_KEY` values are likewise command-line metadata. Prefer the
native Cursor ACP adapter when process-list privacy is required. SoulACP agent
subprocesses run as the current OS account and inherit the parent environment
by default; minimal-environment mode does not change that OS trust boundary.
This library is not a credential sandbox.

### Error handling

These are public imports from `soulacp`; catching an error does not establish
whether external side effects occurred:

| Error | Caller responsibility |
|-------|-----------------------|
| `ACPAuthenticationError` | Explicit authentication failed or its outcome is uncertain. Do not automatically retry, switch methods or fall back to another provider; keep the original `cause` private. Failure does not prove credential state was unchanged. |
| `ACPRequestOutcomeUnknownError` | Execution may have started. Do not automatically replay; reconcile external effects first. |
| `ACPPartialResponseError` | `partial_output` is incomplete original content, not a successful answer or public diagnostic. |
| `ACPProtocolError` | Treat malformed completion as failure; keep raw `details` private. |
| `ACPPromptTimeoutError` / `ACPStreamTimeoutError` | Retire the connection and attempt transport cleanup. Propagate the timeout without automatic retry or provider fallback. |
| `RPCError` | `is_retryable` classifies a control-plane error; it does not authorize replaying a prompt with an unknown outcome. |
| `ACPResumeError` | Handle unavailable session restoration explicitly; a new logical session does not establish original-child continuity. |

## Architecture

```text
ManagedSession (high-level API)
  ├── ProviderSessionStore (user→session mapping)
  │   └── CacheBackend (MemoryCache / FileCache)
  └── ACPConnectionPool (bounded reuse + FIFO backpressure + lifecycle)
      └── ACPClient (client protocol)
          ├── ACPClientBase (native JSON-RPC over stdio subprocess)
          │   ├── 29 ACP adapter implementations (see Supported Agents)
          │   └── Services (owned by the physical native client)
          │       ├── FSService (file system operations)
          │       └── TerminalService (no-shell argv execution, bounded output, kill/release)
          └── CursorCLIClient (independent legacy non-ACP integration)
```

## Testing

```bash
# Default suite, strict warnings and statement/branch coverage
# Provider CLI and model calls are skipped unless explicitly enabled
python -m pytest tests/ -W error -v --cov=soulacp --cov-branch --cov-report=term

# Offline ownership-transfer regressions; no authenticated CLI calls
python -m pytest tests/test_resume_test_lifecycle.py -W error -v
```

**Optional live tests.** Commands with `--run-integration` can use real accounts,
incur charges, run tools and change cached credentials. Select only the tests
for an installed CLI with an approved test identity in a trusted workspace.
Some tests use `ACPConfig()` defaults, including automatic approval, even if
you set `ACP_AUTO_APPROVE=false`. Read the [Gemini warning](#gemini) before
running Gemini or the full suite.

```bash
# Claude Code
python -m pytest --run-integration tests/test_integration.py -W error -v
```

```bash
# Gemini
python -m pytest --run-integration tests/test_integration_gemini.py -W error -v
```

```bash
# Codex
python -m pytest --run-integration tests/test_integration_codex.py -W error -v
```

```bash
# All unit + integration + stdio stress tests
python -m pytest --run-integration tests/ -W error -v
```

```bash
# Static checks used by CI
python -m ruff check src/soulacp/ tests/ examples/ tools/
python -m ruff format --check src/soulacp/ tests/ examples/ tools/
python -m pyright
# Source type completeness (Bash)
PYTHONPATH=src python -m pyright --verifytypes soulacp --ignoreexternal
python -m bandit -q -r src/soulacp
```

```bash
# Local preview only. Choose a new output directory.
python tools/build_release.py --outdir dist/0.2.8-local
python -m twine check dist/0.2.8-local/soulacp-0.2.8-py3-none-any.whl dist/0.2.8-local/soulacp-0.2.8.tar.gz
python tools/check_sdist.py dist/0.2.8-local/soulacp-0.2.8.tar.gz
```

For a release, first review the source manifest using the release identity checklist below.
Run the following commands with a new output directory and the reviewed `--source-manifest` file.

```bash
python tools/build_release.py --outdir dist/0.2.8 --source-manifest ../release-source-manifest.json
python -m twine check dist/0.2.8/soulacp-0.2.8-py3-none-any.whl dist/0.2.8/soulacp-0.2.8.tar.gz
python tools/check_sdist.py dist/0.2.8/soulacp-0.2.8.tar.gz
```

In native PowerShell, run the other static checks above as written and use this
in place of the Bash type completeness command.

```powershell
$previousPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = 'src'
    python -m pyright --verifytypes soulacp --ignoreexternal
} finally {
    $env:PYTHONPATH = $previousPythonPath
}
```

Codex opt-in smoke, disconnect, and stdio stress tests default to
`codex-acp/default`. Authenticate the installed bridge with `codex login` for
ChatGPT sign-in, or configure Codex API-key authentication first. Setting
`OPENAI_API_KEY` alone does not select API-key authentication.

The explicit model-selection test skips when `ACP_CODEX_TEST_MODEL` is unset.
Set it to a concrete model ID, with or without the `codex-acp/` prefix. With a
configured target, the test requires the bridge to advertise that model and
report it as current after session setup. It checks the reported value directly
and fails if either condition is unmet.

CI selects non-provider tests with `-m "not integration"`. The regular matrix
covers 12 Windows and Ubuntu combinations from Python 3.10 through 3.15, plus
the Windows 3.16 preview. See the [contributor guide](https://github.com/AIXP-Labs/SoulACP/blob/main/CONTRIBUTING.md#quality-standards) ([简体中文](https://github.com/AIXP-Labs/SoulACP/blob/main/CONTRIBUTING_CN.md#%E8%B4%A8%E9%87%8F%E6%A0%87%E5%87%86))
for the preview dependency requirements. CI
also tests a fresh lowest-compatible direct development resolution and checks
fresh development and hook resolutions on both platforms.

Dependency declarations use lower bounds. `uv pip` resolves into a fresh
environment, with `--resolution lowest-direct` for the direct minimums and
the latest compatible transitive dependencies. The minimum and resolved
dependency jobs use `PYTHONPATH=src` for the library. The audit wrapper
uses the selected environment's package metadata and checks that the isolated
auditor covers every installed third-party name and version. [uv resolution strategies](https://docs.astral.sh/uv/concepts/resolution/#resolution-strategy)

This local check resolves minimum direct dependencies and runs strict
non-integration tests. The full CI job also runs dependency compatibility
checks, statement and branch coverage, and an installed-dependency audit.
Use an installed Python 3.10 and fresh `.venv-ci-tools` and `.venv` directories:

```bash
python3.10 -m venv .venv-ci-tools
.venv-ci-tools/bin/python -m pip --isolated install "uv>=0.13.7"
.venv-ci-tools/bin/uv venv --no-config --python python3.10 .venv
.venv-ci-tools/bin/uv pip install --no-config --python .venv/bin/python --resolution lowest-direct -r requirements-dev.txt
PYTHONPATH=src .venv/bin/python -m pytest tests/ -W error -m "not integration" -q
```

```powershell
py -3.10 -m venv .venv-ci-tools
.venv-ci-tools\Scripts\python.exe -m pip --isolated install "uv>=0.13.7"
.venv-ci-tools\Scripts\uv.exe venv --no-config --python 3.10 .venv
.venv-ci-tools\Scripts\uv.exe pip install --no-config --python .venv\Scripts\python.exe --resolution lowest-direct -r requirements-dev.txt
$env:PYTHONPATH = "src"
.venv\Scripts\python.exe -m pytest tests/ -W error -m "not integration" -q
```

Record the interpreter, platform and tested dependency versions in the
validation receipt. Keep test tools and provider profiles in separate
environments.

Repository hooks use the separate Python >=3.11
[hook environment](https://github.com/AIXP-Labs/SoulACP/blob/main/CONTRIBUTING.md#repository-hook-environment) ([简体中文](https://github.com/AIXP-Labs/SoulACP/blob/main/CONTRIBUTING_CN.md#%E7%8B%AC%E7%AB%8B%E4%BB%93%E5%BA%93-hook-%E7%8E%AF%E5%A2%83)). `make check`
runs lint, type, and security checks. On Windows, use Git Bash or WSL with
`make` available, or run the individual checks above in native PowerShell.
Report tests, hooks, audits, and builds separately. The guarded build requires
a nonexistent output path and never removes
older artifacts; select another path for a later build.

The CI badge links to GitHub Actions, not a receipt for this checkout or a local
deployment. Record the exact source/artifact identity, platform, actual passes,
failures and skips for each run. Local CI reproduction, remote GitHub CI,
installed-wheel tests, and authenticated provider tests are separate results.

Files named `test_integration*`, `test_spike_*`, and `test_stress_*` require
`--run-integration`; the default suite intentionally skips them.

`tests/test_resume_test_lifecycle.py` covers ten offline cases: Claude and Codex,
each with success, unavailable session, protocol failure, connection failure and
initial-prompt failure. It checks that the old owner is closed before creating
the receiving client, the receiver is cleaned up, and errors are not converted
into success. These are synthetic regressions, not authenticated provider calls.

A boolean-only resume assertion establishes only its structural test contract.
Record whether `resume()` actually returned `True` or `False`; require an
additional post-resume context assertion before claiming full history retention.
Native `allow_once`/`reject_once` evidence, Host function authorization and complete
business-output quality are separate qualifications. A successful Claude run
does not close an unresolved Codex failure.

On 2026-11-02, bounded isolated runs of the published `0.2.4` runtime with the
corrected test lifecycle passed seven Claude SDK and four SoulBot Host cases
(11/11). The separate Codex run passed seven SDK and two Host cases, failed one
Host streaming exact-output assertion, and left two Host tool cases unrun. These
are scoped results, not qualification of every provider, model, authentication
path or full business workflow. Post-release test/documentation changes do not
alter the published `0.2.4` archives.

On 2026-11-02, a frozen `0.2.5` candidate completed local standard CPython
`3.10` through `3.15` qualification on Windows and Ubuntu, including the minimum
development stack and unpacked source distribution: eight groups per platform.
Each Windows group recorded 1305 passes and 91 existing conditional skips; each
Ubuntu group recorded 1299 passes and 97 existing conditional skips, with no
failures or errors. Skips remain unexecuted cases, not passes; repeated matrix
groups are not distinct test cases.

Separate selected Claude SDK/Host cases passed 11/11 and Codex cases passed
12/12 for that candidate. Codex tool-denial evidence covered the Host boundary,
not native ACP permission requests. A later streaming pass does not establish
a runtime fix for the earlier `0.2.4` failure; its record remains unchanged.
These are local receipts for a frozen source/artifact combination, not
GitHub-hosted CI results, all-provider qualification or authorization to publish.
Subsequent changes require their own checks; keep raw diagnostics private and
share only reviewed, redacted counts, categories and hashes.

Source tests select this checkout's `src` through `tests/conftest.py`; they do
not by themselves validate an installed wheel. See the
[release identity checklist](https://github.com/AIXP-Labs/SoulACP/blob/main/CONTRIBUTING.md#release-identity-and-privacy) ([简体中文](https://github.com/AIXP-Labs/SoulACP/blob/main/CONTRIBUTING_CN.md#%E5%8F%91%E5%B8%83%E8%BA%AB%E4%BB%BD%E4%B8%8E%E9%9A%90%E7%A7%81)) for
distribution hashes, a clean-install check, and privacy review. Do not overwrite
an existing output directory or upload `dist/*` indiscriminately.

## Project Documents

| Document | Purpose |
|----------|---------|
| [CHANGELOG.md](https://github.com/AIXP-Labs/SoulACP/blob/main/CHANGELOG.md) | Release history and behavioral changes |
| [SECURITY.md](https://github.com/AIXP-Labs/SoulACP/blob/main/SECURITY.md) | Security policy and vulnerability reporting |
| [CONTRIBUTING.md](https://github.com/AIXP-Labs/SoulACP/blob/main/CONTRIBUTING.md) / [CONTRIBUTING_CN.md](https://github.com/AIXP-Labs/SoulACP/blob/main/CONTRIBUTING_CN.md) | Contribution workflow |
| [GOVERNANCE.md](https://github.com/AIXP-Labs/SoulACP/blob/main/GOVERNANCE.md) | Project governance and decision-making |
| [CODE_OF_CONDUCT.md](https://github.com/AIXP-Labs/SoulACP/blob/main/CODE_OF_CONDUCT.md) | Community standards |

## AIXP Labs [aixp.dev](https://aixp.dev)

AIXP Labs develops and maintains the following core projects:

| Project | Description | Website |
|---------|-------------|---------|
| [HSAW](https://hsaw.dev) | Human Sovereignty and Wellbeing — Axiom 0 white paper (foundation) | hsaw.dev |
| [AIZP](https://aizp.dev) | AI Zenith-Zero Protocol — runtime behavioral alignment | aizp.dev |
| [AIIP](https://aiip.dev) | AI Intent Protocol — governed intent trees, priorities and feedback | aiip.dev |
| [AIKP](https://aikp.dev) | AI Knowledge Protocol — long-term knowledge organization, navigation and governance | aikp.dev |
| [AIJP](https://aijp.dev) | AI Job Protocol — schedulable work trees and job graphs | aijp.dev |
| [AINP](https://ainp.dev) | AI Neogenesis Protocol — governable generation projects: plan + content + evidence | ainp.dev |
| [AILP](https://ailp.dev) | AI List Protocol — agent discovery and capability advertising | ailp.dev |
| [AIVP](https://aivp.dev) | AI Value Protocol — international commerce, crypto asset settlement | aivp.dev |
| [AIRP](https://airp.dev) | AI RMB Protocol — Mainland China commerce, RMB licensed settlement | airp.dev |
| [AIBP](https://aibp.dev) | AI Bot Protocol — social communication and trust | aibp.dev |
| [AIAP](https://aiap.dev) | AI Application Protocol — governance and compliance | aiap.dev |
| [AISP](https://aisp.dev) | AI Skill Protocol — directory packages with a canonical AISOP skill entry and enforceable contract bindings | aisp.dev |
| [AISOP](https://aisop.dev) | AI Standard Operating Protocol — flow program definition | aisop.dev |
| [AIXPStore](https://aixpstore.dev) | Official marketplace for AIAP programs and AISP skills — discover, publish, and distribute AI capabilities | aixpstore.dev |
| [SoulSkill](https://soulskill.dev) | AISP skill reference library & multi-CLI plugin distribution | soulskill.dev |
| [SoulAgent](https://soulagent.dev) | Drop-in AI agent invoked directly by any CLI / SDK / IDE | soulagent.dev |
| [SoulBot](https://soulbot.dev) | AI agent runtime & orchestration framework (scheduling, agent-spawn, inter-agent comms) | soulbot.dev |
| [SoulRun](https://soulrun.dev) | Runs AIAP programs and AISP skills for host applications | soulrun.dev |
| [SoulACP](https://soulacp.dev) | Adapter library — bridging CLI tools and LLM providers **(this project)** | soulacp.dev |

---

## ⚠️ Disclaimer

This software is **experimental** and provided for **research and educational purposes only**. Not intended for production use. Use at your own risk. The authors assume no liability for any damages arising from the use of this software. See [LICENSE](https://github.com/AIXP-Labs/SoulACP/blob/main/LICENSE) for full terms (Apache 2.0).

---

## License

[Apache License 2.0](https://github.com/AIXP-Labs/SoulACP/blob/main/LICENSE) - Copyright 2026 AIXP Labs AIXP.dev | SoulACP.dev

---

Align Axiom 0: Human Sovereignty and Wellbeing. Version: SoulACP V0.2.8. www.soulacp.dev

<a id="alignment-philosophy"></a>

## ⚓ Alignment & Philosophy

### Axiom 0: [HSAW | Human Sovereignty and Wellbeing](https://hsaw.dev)

- **No HITL, HSAW.**
  *Human Sovereignty and Wellbeing is Axiom 0, requiring no hypocritical human-in-the-loop.*
- **No w.a.s.h, Real h.s.a.w.**
- **人非蝼蚁，人为道。**
- **We are not beggars. We the People.**
