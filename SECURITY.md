# Security Policy

## Supported Versions

Security fixes are applied to the latest released minor version and the
current `main` branch. Users should reproduce reports against the newest
available release before submitting them.

The current checkout targets 0.2.8; a source version or changelog date is not a
publication receipt. Identify the actual installed distribution and source or
artifact revision in a report. Reproductions should use synthetic inputs rather
than real credentials or private session data.

## Reporting a Vulnerability

Report vulnerabilities through GitHub's private security advisory channel:

**[Report a vulnerability on GitHub](https://github.com/AIXP-Labs/SoulACP/security/advisories/new)**

Do not open a public issue for an unpatched vulnerability. Include the affected
SoulACP version, operating system, provider adapter, minimal reproduction,
expected impact, and whether credentials or external side effects are involved.

## Response Targets

- **Acknowledgment**: within 48 hours
- **Initial assessment**: within 7 days
- **Resolution or mitigation plan**: within 14 days

These are response targets, not disclosure deadlines. Release timing depends
on severity, affected providers, and coordination requirements.

## In Scope

- Cross-session data exposure, session confusion, or unsafe prompt replay
- JSON-RPC/ACP validation errors that cross a trust boundary
- Connection-pool races that leak or orphan owned subprocesses
- Workspace containment bypasses in host file or terminal services
- Command, argument, environment, or path injection introduced by SoulACP
- Unsafe cache persistence, permission-selection, or secret-handling behavior
- Vulnerabilities in the published SoulACP Python distributions or CI release path

## Out of Scope

- Vulnerabilities solely in third-party agent CLIs, ACP bridges, models, or
  provider services; report those to their maintainers
- Model-generated content or tool decisions when SoulACP enforced the requested
  protocol and permission policy correctly
- Availability issues caused only by intentionally extreme local configuration
- Reports requiring disclosure of real credentials, private prompts, or data

If a third-party defect combines with SoulACP behavior to create a new boundary
bypass, the SoulACP portion remains in scope.

## Security Boundaries

SoulACP is a process-management and protocol adapter library, not an operating
system sandbox. `FSService` resolves its own file operations under configured
roots, but this is best-effort containment under stable filesystem topology,
not race-resistant protection against concurrent symlink or reparse-point
replacement. An agent or terminal subprocess runs with the permissions of the
current OS account. Standard Windows Claude and Codex adapters close stdin and
wait for the same direct process. A close timeout preserves the process and
its reservation. Outstanding Host terminals retain their ownership until
cleanup can proceed. Other native cleanup paths can attempt a POSIX process
group or a Windows descendant snapshot. Detached children, process races and
access restrictions limit those observations. Use isolation with its own
descendant tracking when whole-tree cleanup is required.

### Permission decisions and host services

`ACPConfig()` defaults to `auto_approve_permissions=True`. To read
`ACP_AUTO_APPROVE` from the process environment, use `ACPConfig.from_env()`.
Explicit keyword arguments take precedence. Neither constructor loads `.env`.

Without a handler, automatic approval prefers typed `allow_once` then
`allow_always` options. With `auto_approve_permissions=False`, it prefers
`reject_once` then `reject_always`. If every option in a valid legacy request
omits `kind`, automatic approval selects the first valid option ID. When no
compatible option is available, including legacy ID-only requests with automatic
approval off, selection returns `-32602`.

An async `permission_handler` overrides the boolean setting. Return
`request.allow_once(option_id)` or `request.reject_once(option_id)` for a
matching option on the current request, or return `request.cancelled()`.
Legacy ID-only requests are cancelled before the handler runs. Invalid
decisions, handler errors and timeouts cancel the request without falling
back to automatic approval. The wait is bounded by
the smaller of `permission_handler_timeout` (default 30 seconds) and
`timeout_prompt`. A timeout cannot preempt code that blocks the event loop.

For recognized Codex MCP calls, SoulACP requires verified context before
invoking a handler or applying automatic selection. Evidence must come from
the same client, transport, session, turn and exact tool-call ID. JSON
argument types and values must match. An explicitly invalid, empty or
over-budget `toolCallId` cannot be treated as an ordinary call. At most 64
distinct valid IDs are recorded per transport, including non-MCP starts.
Exceeding this limit blocks correlation until a new transport. Unclassified
IDs then require verified context. Recorded ordinary calls retain their
normal handling without an MCP approval marker.

Before approving a Codex MCP call in a handler, check
`client.validate_permission_context(request)` on the owning client and
independently verify the registered server, tool, arguments and one-time
authorization. The provider supplies the activity data. A valid context
alone cannot establish that the operation is safe or authorized.

When constructing `CodexACPClient` directly, set `provider="codex"` in
`ACPConfig`. The default is Claude. Mismatches raise `ValueError` before
connection. Changing the provider later cannot bypass context checks.
Restoring the provider cannot revive invalidated approvals or supply missing
context for a turn whose prompt was sent during a mismatch.

On receipt of a matching `$/cancel_request`, SoulACP releases the associated
permission context. It attempts a single `-32800` reply before a response
starts, provided the original connection is still writable. Once the reply
starts, the original send continues. Cancellation cannot undo an external
side effect. The standard async transport's local result notification
precedes `drain()`. Never use it as a receipt from the peer or as permission
to execute an operation.

ACP permission-option selection is not an end user's business authorization.
Valid permission requests outside an active prompt turn, including requests queued
under a completed or cancelled turn, return cancelled outcomes. Duplicate option
identifiers are rejected before selection. Replies already started cannot be
withdrawn; ACP v1 cannot always identify a previously unseen old permission
request first arriving during a new turn. These checks cover mediated requests,
not every native CLI operation. Applications must implement their own
human decision gates. SoulACP does not infer consent from a prompt, a model
response, or a successful permission RPC.

The permission policy applies to `session/request_permission`. File and
terminal callbacks can arrive independently. To disable these
callbacks on `ACPClientBase` clients, pass `enable_host_services=False` to
`ACPConfig`. This keyword-only flag defaults to `True`.
`ACPConfig.from_env()` accepts the keyword and ignores `ACP_ENABLE_HOST_SERVICES`.
The client captures the setting at construction. Check
`client.host_services_enabled` to inspect it. A disabled client omits these
capabilities and rejects `fs/*` and `terminal/*` callbacks and their
supported aliases with `-32601`. The switch leaves MCP approval policy and
the native process's OS permissions unchanged.

Enabled services check roots, schemas and resource limits. Applications
must provide any per-path human decision policy and OS isolation needed
to protect sensitive files. Turning off automatic approval alone does
not make the filesystem read-only.

### Local terminal evidence

Only trusted local code should call `TerminalService.bind_evidence()` for a
terminal it created on the same event loop. Bind once, passing a finite
float deadline on the running loop's clock, such as `deadline=loop.time() + 5.0`.
Binding immediately starts a collector that owns release, even if no one
awaits `collect()`. At the deadline, cleanup may call `terminate()` and then
`kill()` on the original direct child if it is still running. Cleanup may
outlast the deadline.
Successful release invalidates the ID. Do not bind a command that must
continue running after the deadline.

Keep the returned owner private. An observation requires the original
process and registration, complete untruncated output through EOF and
successful release. Check `timed_out` independently of the exit code.
Cancelling a wait leaves collection running. Calling `kill()`, `release()`
or `close()` on the service invalidates a pending observation. Failed
cleanup retains the registration for explicit cleanup. No new terminal
RPC exposes this capability.

The evidence result contains combined stdout and stderr as raw bytes. The
default display of terminal records and evidence hides `output`. Reading
that field, serializing a result or logging a `terminal/output` response can
still expose credentials or user data. Keep raw output out of shared logs
and issue reports.

### Authentication

CLI login can change settings or cached credentials even if the application
rejects permission requests and disables host services. The Gemini
adapter requests the first advertised method when no explicit selection is set; Gemini CLI 0.51.0 can call
`clearCachedCredentialFile` before a changed-method refresh succeeds. Review the
[documented warning](README.md#gemini) before connecting; do not diagnose a failed
authentication code as proof of expired credentials or harmless initialization.

An explicit `auth_method_id` pins one uniquely advertised method to its
original provider. SoulACP does not read this option from an environment
variable. Explicit authentication failures stop automatic retry
and fallback, but successful selection does not promise side-effect-free login.
No credentials are inferred or stored by this option. Private error causes and
provider metadata may still be sensitive even when their default display is safe.

### File operations and session caches

File reads fail if a character or byte limit would truncate the requested
range. Explicit line limits above 10,000 are rejected. Since 0.2.3, text
requests use strict UTF-8 and preserve LF/CRLF/CR and BOM within the unchanged
budgets. A rejected invalid encoding or expanded raw-newline range
is not permission to retry through an unmediated tool. Ordinary-file descriptors
are checked before truncation, but filesystem races are not fully eliminated.
Validation rejection leaves an existing target unchanged; I/O failure after a
write starts can leave partial content. Writes are not atomic or crash-durable.
Owned file operations finish before cancellation propagates; permanently blocked
kernel I/O has no guaranteed Python-thread cancellation deadline.

Session cache files contain unencrypted provider session identifiers. Protect
them with OS permissions and do not share them between trust domains.
`FileCache` is a single-owner backend; multiple instances or processes must not
open the same cache path concurrently. User IDs are represented by
deterministic pseudonymous hashes, not encryption or a password-hardening
function; low-entropy IDs may still be guessable.
Legacy session-key migration is limited to identities whose historical key has
one unambiguous owner. Numeric, hash-shaped, or delimiter-ambiguous legacy
mappings fail closed and must be re-established.

### Process environment and diagnostics

`extra_args` is visible in the child process command line and must never contain
credentials. `extra_env` is trusted launch configuration. Provider and ACP
terminal subprocesses inherit the parent environment by default for CLI
authentication and compatibility. `inherit_parent_env=False` (or
`ACP_INHERIT_PARENT_ENV=false`) retains only a bounded runtime/path/locale
allowlist. Supply any required provider credentials through `extra_env` or a
provider credential store. Terminal callbacks use their own `env` entries
and do not receive the provider's `extra_env` overrides automatically.
Use OS isolation when the child is outside the host's trust domain.
`ACPConfig` representations omit working-directory paths, additional roots,
MCP definitions, extra arguments, environment overrides, `auth_method_id`
and `permission_handler` to reduce accidental logging. Application code
can still access these fields.
OpenClaw Gateway overrides require an absolute `ws://` or `wss://` URL without
embedded credentials. Plain token/password launch overrides are rejected; use
configured Gateway auth or protected credential files.

Default logs and public exception strings redact provider-controlled messages,
RPC data, session IDs, stderr, user IDs, and cache paths. Raw fields remain on
structured exception objects and can be rendered explicitly with
`format_diagnostic(include_sensitive=True)`. `ACP_LOG_SENSITIVE_DATA=1` opts
library logs into sensitive provider diagnostics; never enable it in a broadly
accessible or long-retention logging environment. Metric attributes use bounded
keys and values, with unknown pool-dimension values collapsed to `other`.
Metrics and spans never use this opt-in and remain content-free.
RPC span cleanup passes no original exception to the telemetry context manager;
only a bounded failure/cancellation category and error status are retained.
File-cache persistence errors preserve the OSError category and errno but redact
public filenames. Their explicit `cause` retains the original filesystem error
and is sensitive, like other raw diagnostic objects.
If a file-service worker fails while its caller is cancelled, the cancelled
exception retains the original worker error in its explicit `cause` field;
the default display chain uses a redacted summary, even with sensitive logging
enabled. This does not change uncancelled filesystem error behavior.
Response wrappers keep original diagnostic identity in `cause`, and fallback
failures retain the earlier error in `primary_cause`. The default `__cause__`
display chain contains a redacted summary instead of those original objects.
This does not redact Python source-file locations or arbitrary caller-added
notes; keep complete tracebacks private and review them before sharing.
Partial output remains original response content; exception redaction does not
turn `partial_output` into a safe-to-share diagnostic. A raw cause is retained
for explicit private diagnosis, not implicitly forwarded to telemetry or logs.
Protocol validation errors retain provider identifiers/values separately in
`ACPProtocolError.details`; public error strings keep only safe reason text.
Claude model-selection logs omit raw values by default and escape them when
the existing sensitive-diagnostics opt-in is explicitly enabled.
Configuration validation reports fields and constraints without echoing raw
values; invalid numeric environment values suppress the original parse chain.
Session-control rejection messages omit supplied option IDs and values. URL
parse failures suppress the original parser chain, and strict JSON duplicate-key
errors omit the key. Structured exception fields such as `capability` remain
sensitive even when the public message uses a safe label.

Redaction covers the library's documented diagnostic paths, not arbitrary
application output or third-party CLI logging. Raw exception fields,
`extra_env`, MCP headers, session/config objects, authentication files, and
cache contents remain sensitive. Do not attach them to issues, commits,
distributions, or public CI artifacts. Use synthetic inputs and reviewed,
minimal reports; remove prompts, answers, identifiers, personal paths, tokens,
cookies, and authorization headers before sharing. Never place secrets in
command-line examples. An exact model or provider metadata field is not an
independent attestation of the model that served a request.

`ACP_OTEL_PROPAGATE=1` limits OpenTelemetry injection at provider startup to
an active W3C `traceparent` and `tracestate`. This filter skips baggage and
custom propagation fields. It does not remove variables already present in
the inherited environment or supplied through `extra_env`.

Legacy Cursor prompts are sent over stdin, but Cursor resume session IDs and an
explicit OpenClaw shared-session key remain command-line metadata because those
CLI interfaces expose no private transport for the values. Prefer native ACP
and isolated OpenClaw routing when process-list privacy matters.

### Repository and release privacy

Repository ignore rules cover known provider credentials, session histories,
private diagnostic captures and credential bundles, including nested profiles.
The ignore rules and source archive checks also cover authentication backups
such as `auth.json.bak`, database sidecar files such as `*.db-wal` and
`*.sqlite-shm`, and private history such as `.codex/archived_sessions/` and
`.claude/file-history/`. Git continues tracking files that were already
added, and copied or renamed secrets can evade filename rules.
Public `.env.example`, `.env.sample`, `.env.template`, and explicitly allowed
synthetic authentication/session fixtures remain visible; use placeholders only.
Shared provider configuration such as `.claude/settings.json` and
`.codex/config.toml` also remains visible and must not contain tokens, headers,
or private account paths. Keep real profiles and raw diagnostics outside the
repository, and inspect CI artifacts independently of `.gitignore`.

Review staged content before the first push. CI compares the Git-tracked
paths under `src/soulacp/` with the same subtree in `tools/sdist-inputs.txt`.
It can flag missing or unexpected paths only after upload. It cannot prevent
that upload or detect secrets in the contents of an approved file.

## Coordinated Disclosure

We coordinate fixes and release notes with affected provider maintainers when
needed. Please do not publicly disclose a vulnerability until a fix or agreed
mitigation is available.

---

Align Axiom 0: Human Sovereignty and Wellbeing. Version: SoulACP V0.2.8. www.soulacp.dev
