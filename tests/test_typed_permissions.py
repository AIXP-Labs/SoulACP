"""Typed policies and live Codex correlation through SDK RPC/dispatch, without a CLI."""

import asyncio
import copy
import dataclasses
import inspect
from contextlib import suppress
from types import SimpleNamespace

import pytest

import soulacp
from soulacp import ACPConfig, PermissionDecision, PermissionRequest, RPCError
from soulacp.adapters.claude_client import ClaudeACPClient
from soulacp.adapters.codex_client import CodexACPClient
from soulacp.permissions import PermissionContext, _permission_request, _permission_result

OLD_CONFIG_POSITIONAL = (
    "provider",
    "model",
    "pool_size",
    "pool_max_connections",
    "pool_acquire_timeout",
    "pool_idle_timeout",
    "pool_keepalive_interval",
    "timeout_connect",
    "timeout_prompt",
    "timeout_stream",
    "pool_max_age",
    "pool_max_uses",
    "pool_cross_session_reuse",
    "cwd",
    "inherit_parent_env",
    "additional_directories",
    "mcp_servers",
    "auto_approve_permissions",
    "enable_fallback",
    "max_retries",
    "retry_base_delay",
    "max_turns",
    "extra_args",
    "extra_env",
    "auth_method_id",
    "_auth_provider",
)


def test_new_policy_configuration_preserves_old_positional_abi():
    signature = inspect.signature(ACPConfig)
    positional = tuple(name for name, p in signature.parameters.items() if p.kind is p.POSITIONAL_OR_KEYWORD)
    assert positional == OLD_CONFIG_POSITIONAL
    assert signature.parameters["permission_handler"].kind is inspect.Parameter.KEYWORD_ONLY
    assert signature.parameters["permission_handler_timeout"].kind is inspect.Parameter.KEYWORD_ONLY
    default = ACPConfig()
    restored = ACPConfig(*(getattr(default, name) for name in positional))
    assert restored == default


def test_permission_request_compatibility_and_decision_ownership():
    request = PermissionRequest("synthetic", {}, (), {})
    assert request.context is None
    assert PermissionRequest.__match_args__ == ("session_id", "tool_call", "options", "metadata")
    with pytest.raises(TypeError):
        PermissionRequest("synthetic", {}, (), {}, None)
    assert soulacp.PermissionRequest is PermissionRequest
    params = {
        "sessionId": "synthetic",
        "toolCall": {"toolCallId": "tool"},
        "options": [{"optionId": "once", "name": "Once", "kind": "allow_once"}],
        "context": {"provider": "codex"},
    }
    frozen = _permission_request(params)
    assert frozen.context is None
    assert _permission_result(frozen, frozen.allow_once("once"))["outcome"]["outcome"] == "selected"
    assert _permission_result(frozen, PermissionDecision("allow_once", "once"))["outcome"]["outcome"] == "cancelled"


@pytest.mark.parametrize("timeout", [True, False, 0, -1, 301, float("nan"), float("inf"), "1"])
def test_policy_timeout_is_finite_bounded_number(timeout):
    with pytest.raises(ValueError):
        ACPConfig(permission_handler_timeout=timeout)


def test_handler_requires_async_callable():
    with pytest.raises(ValueError):
        ACPConfig(permission_handler=lambda request: request.cancelled())

    async def handler(request):
        return request.cancelled()

    assert ACPConfig(permission_handler=handler).permission_handler is handler


class MemoryStdin:
    def __init__(self, world):
        self.world = world

    def is_closing(self):
        return False

    def write(self, data):
        import json

        packet = json.loads(data)
        if packet.get("method") == "session/prompt":
            self.world.actor_task = asyncio.create_task(self.world.actor(packet["id"]))
        elif packet.get("method") == "session/load":
            self.world.actor_task = asyncio.create_task(self.world.reject_load(packet["id"]))
        elif "method" not in packet and "id" in packet:
            self.world.responses[packet["id"]] = packet
            self.world.events.setdefault(packet["id"], asyncio.Event()).set()

    async def drain(self):
        # The real SDK holds its write lock here; native responses run later.
        return None


class MemoryWorld:
    def __init__(self, *, provider="codex", handler=None, timeout=1):
        self.requests, self.responses, self.events = [], {}, {}
        self.number, self.actor_task, self.error = 0, None, None
        self.provider, self.handler = provider, handler
        config = ACPConfig(
            provider=provider,
            inherit_parent_env=False,
            auto_approve_permissions=True,
            permission_handler=self.policy,
            permission_handler_timeout=timeout,
            max_retries=0,
            enable_fallback=False,
            timeout_prompt=5,
        )
        self.client = (CodexACPClient if provider == "codex" else ClaudeACPClient)(config)
        self.client.session_id = "synthetic-session"
        self.client.agent_capabilities = {"loadSession": True}
        self.client._connected = True
        self.client.process = self.new_transport()

    def new_transport(self):
        return SimpleNamespace(returncode=None, stdin=MemoryStdin(self))

    async def policy(self, request):
        self.requests.append(request)
        if self.handler:
            return await self.handler(request)
        if self.provider == "codex":
            assert self.client.validate_permission_context(request) is True
        return request.allow_once("once")

    async def reject_load(self, mid):
        await self.client._dispatch(
            {"jsonrpc": "2.0", "id": mid, "error": {"code": -32000, "message": "Synthetic rejected load"}}
        )

    async def actor(self, mid):
        try:
            await self.script(self)
        except BaseException as error:
            self.error = error
        finally:
            await self.client._dispatch({"jsonrpc": "2.0", "id": mid, "result": {"stopReason": "end_turn"}})

    async def run(self, script):
        self.script, self.error = script, None
        await self.client.query("Synthetic permission test")
        if self.actor_task:
            await self.actor_task
        if self.error:
            raise self.error

    async def activity(self, name, *, marker=True, status="in_progress", update=False, arguments=None, unchanged=True):
        item = {
            "sessionUpdate": "tool_call_update" if update else "tool_call",
            "toolCallId": name,
            "title": "mcp.synthetic.tool",
            "kind": "execute",
            "status": status,
            "rawInput": {"server": "synthetic", "tool": "tool", "arguments": copy.deepcopy(arguments or {"value": 1})},
        }
        if marker is not None:
            item["_meta"] = {"is_mcp_tool_call": marker}
        message = {
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {"sessionId": self.client.session_id, "update": item},
        }
        before = copy.deepcopy(message)
        await self.client._dispatch(message)
        if unchanged:
            assert message == before

    async def ask(self, name, *, late=None, approval_marker=True, arguments=None):
        self.number += 1
        mid = f"synthetic-permission-{self.number}"
        params = {
            "sessionId": self.client.session_id,
            "toolCall": {"toolCallId": name, "kind": "execute", "status": "pending"},
            "options": [
                {"optionId": "once", "name": "Once", "kind": "allow_once"},
                {"optionId": "reject", "name": "Reject", "kind": "reject_once"},
            ],
        }
        if self.provider == "codex" and approval_marker is not None:
            params["_meta"] = {"is_mcp_tool_approval": approval_marker}
        if arguments is not None:
            params["toolCall"]["rawInput"] = {"server": "synthetic", "tool": "tool", "arguments": arguments}
        before = copy.deepcopy(params)
        await self.client._dispatch(
            {"jsonrpc": "2.0", "id": mid, "method": "session/request_permission", "params": params}
        )
        if late:
            await late()
        await asyncio.wait_for(self.events.setdefault(mid, asyncio.Event()).wait(), 2)
        assert params == before
        return self.responses[mid]


def selected(reply):
    return reply.get("result", {}).get("outcome") == {"outcome": "selected", "optionId": "once"}


async def test_live_context_is_owned_immutable_and_not_constructible():
    world, foreign = MemoryWorld(), MemoryWorld()

    async def inspect_live(request):
        context = request.context
        assert world.client.validate_permission_context(request) is True
        assert type(context) is PermissionContext
        assert context.arguments["nested"]["items"] == (1, 2)
        with pytest.raises(TypeError):
            context.arguments["nested"]["items"] = ()
        assert foreign.client.validate_permission_context(request) is False
        assert world.client.validate_permission_context(dataclasses.replace(request)) is False
        forged = PermissionContext("codex", request.session_id, "owned", "synthetic", "tool", {})
        assert world.client.validate_permission_context(dataclasses.replace(request, context=forged)) is False
        assert repr(context) == "PermissionContext()" and repr(request) == "PermissionRequest()"
        return request.allow_once("once")

    world.handler = inspect_live

    async def script(current):
        await current.activity("owned", arguments={"nested": {"items": [1, 2]}})
        assert selected(await current.ask("owned"))

    await world.run(script)
    assert world.client.validate_permission_context(world.requests[0]) is False


async def test_external_callback_cannot_change_frozen_origin():
    world = MemoryWorld()

    def change_input(update):
        if update.get("rawInput"):
            update["rawInput"]["arguments"]["nested"]["items"][0] = 99

    world.client.set_update_callback(change_input)

    async def script(current):
        await current.activity("callback", arguments={"nested": {"items": [1, 2]}}, unchanged=False)
        assert selected(await current.ask("callback"))
        assert current.requests[-1].context.arguments["nested"]["items"] == (1, 2)

    await world.run(script)


@pytest.mark.parametrize("marker", [None, False, 1])
async def test_missing_or_nonboolean_mcp_marker_cannot_produce_context(marker):
    world = MemoryWorld()

    async def script(current):
        await current.activity("untrusted", marker=marker)
        assert not selected(await current.ask("untrusted"))

    await world.run(script)
    assert world.requests == []


@pytest.mark.parametrize("phase", ["activity-update", "approval"])
@pytest.mark.parametrize(
    ("observed", "received", "matches"),
    [
        pytest.param([True], [1], False, id="boolean-integer"),
        pytest.param([1], [1.0], False, id="integer-float"),
        pytest.param([-0.0], [0.0], False, id="signed-float-zero"),
        pytest.param([1, 2], [2, 1], False, id="array-order"),
        pytest.param({"alpha": [1], "beta": False}, {"beta": False, "alpha": [1]}, True, id="object-keys"),
    ],
)
async def test_codex_mcp_arguments_match_by_json_type_and_value(phase, observed, received, matches):
    world = MemoryWorld()

    async def script(current):
        await current.activity("typed", arguments={"nested": observed})
        if phase == "activity-update":
            await current.activity("typed", update=True, arguments={"nested": received})
            reply = await current.ask("typed")
        else:
            reply = await current.ask("typed", arguments={"nested": received})
        if matches:
            assert selected(reply)
        else:
            assert reply["result"]["outcome"] == {"outcome": "cancelled"}

    await world.run(script)
    assert len(world.requests) == int(matches)


@pytest.mark.parametrize("approval_marker", [None, False, 1], ids=["missing", "false", "nonboolean"])
@pytest.mark.parametrize("use_policy", [False, True], ids=["legacy", "typed"])
async def test_known_mcp_requires_context_and_ordinary_permission_stays_compatible(approval_marker, use_policy):
    async def allow_ordinary(request):
        assert request.context is None
        return request.allow_once("once")

    world = MemoryWorld(handler=allow_ordinary)
    if not use_policy:
        world.client.config.permission_handler = None

    async def script(current):
        await current.activity("known")
        reply = await current.ask("known", approval_marker=approval_marker)
        assert reply["result"]["outcome"] == {"outcome": "cancelled"}
        await current.activity("ordinary", marker=False)
        assert selected(await current.ask("ordinary", approval_marker=None))

    await world.run(script)
    assert len(world.requests) == int(use_policy)


async def test_mcp_classification_survives_turn_end_on_same_transport_only():
    world = MemoryWorld()
    world.client.config.permission_handler = None

    async def observe(current):
        await current.activity("observed")
        await current.activity("observed", update=True, status="completed")

    async def ask_again(current):
        reply = await current.ask("observed", approval_marker=None)
        assert reply["result"]["outcome"] == {"outcome": "cancelled"}

    async def ask_on_new_transport(current):
        await current.activity("observed", marker=False)
        assert selected(await current.ask("observed", approval_marker=None))

    await world.run(observe)
    await world.run(ask_again)
    world.client.process = world.new_transport()
    await world.run(ask_on_new_transport)


async def test_policy_cannot_approve_after_matching_mcp_activity_is_observed():
    entered, release = asyncio.Event(), asyncio.Event()

    async def delayed(request):
        assert request.context is None
        entered.set()
        await release.wait()
        return request.allow_once("once")

    world = MemoryWorld(handler=delayed)

    async def script(current):
        pending = asyncio.create_task(current.ask("awaiting-policy", approval_marker=None))
        try:
            await asyncio.wait_for(entered.wait(), 2)
            await current.activity("awaiting-policy")
        finally:
            release.set()
        assert (await pending)["result"]["outcome"] == {"outcome": "cancelled"}

    await world.run(script)


@pytest.mark.parametrize("mode", ["late", "duplicate", "conflict", "completed", "replay"])
async def test_receive_order_and_terminal_or_replayed_activity_fail_closed(mode):
    world = MemoryWorld()

    async def script(current):
        if mode == "late":
            assert not selected(await current.ask("tool", late=lambda: current.activity("tool")))
            return
        await current.activity("tool")
        if mode == "duplicate":
            await current.activity("tool")
        elif mode == "conflict":
            await current.activity("tool", update=True, arguments={"value": 2})
        elif mode == "completed":
            await current.activity("tool", update=True, status="completed")
        else:
            assert selected(await current.ask("tool"))
            await current.activity("tool")
        assert not selected(await current.ask("tool"))

    await world.run(script)


@pytest.mark.parametrize("change", ["terminal", "session", "generation", "replacement-process"])
async def test_policy_await_cannot_emit_allow_after_context_invalidates(change):
    entered, release = asyncio.Event(), asyncio.Event()
    live_requests = []

    async def delayed(request):
        assert world.client.validate_permission_context(request) is True
        live_requests.append(request)
        entered.set()
        await release.wait()
        return request.allow_once("once")

    world = MemoryWorld(handler=delayed)

    async def script(current):
        await current.activity("pending")
        waiting = asyncio.create_task(current.ask("pending"))
        await entered.wait()
        original_session, original_process = current.client.session_id, current.client.process
        if change == "terminal":
            await current.activity("pending", update=True, status="completed")
        elif change == "session":
            current.client.session_id = "different-synthetic-session"
        elif change == "generation":
            current.client._clear_session_state()
        else:
            current.client.process = current.new_transport()
        assert current.client.validate_permission_context(live_requests[0]) is False
        release.set()
        if change == "replacement-process":
            await asyncio.gather(*list(current.client._request_tasks))
            assert not current.responses  # never reply to the previous pipe
            waiting.cancel()
            with suppress(asyncio.CancelledError):
                await waiting
        else:
            assert not selected(await waiting)
        current.client.session_id, current.client.process = original_session, original_process

    await world.run(script)


async def test_transient_process_none_does_not_replace_transport_or_reset_seen_history():
    world = MemoryWorld()

    async def handler(request):
        original = world.client.process
        assert world.client.validate_permission_context(request) is True
        world.client.process = None
        assert world.client.validate_permission_context(request) is False
        world.client.process = original
        assert world.client.validate_permission_context(request) is True
        return request.allow_once("once")

    world.handler = handler

    async def script(current):
        await current.activity("same-transport")
        assert selected(await current.ask("same-transport"))
        await current.activity("same-transport")
        assert not selected(await current.ask("same-transport"))

    await world.run(script)


async def test_transport_history_is_bounded_and_session_changes_do_not_reset_it():
    world = MemoryWorld()

    async def policy(request):
        if request.context is None:
            assert request.tool_call["toolCallId"] == "ordinary"
        else:
            assert world.client.validate_permission_context(request)
        return request.allow_once("once")

    world.handler = policy

    async def fill(current):
        await current.activity("ordinary", marker=False)
        for number in range(63):
            name = f"bounded-{number}"
            await current.activity(name)
            assert selected(await current.ask(name))

    await world.run(fill)

    async def overflow(current):
        await current.activity("overflow")
        assert not selected(await current.ask("overflow"))
        request_count = len(current.requests)
        assert (await current.ask("overflow", approval_marker=None))["result"]["outcome"] == {"outcome": "cancelled"}
        assert len(current.requests) == request_count
        assert selected(await current.ask("ordinary", approval_marker=None))

    await world.run(overflow)
    with pytest.raises(RPCError):
        await world.client.resume(world.client.session_id)
    await world.run(overflow)
    for name in ("synthetic-B", "synthetic-session"):
        world.client.session_id = name
        await world.run(overflow)
    original = world.client.process
    world.client.process = None
    world.client.process = original
    await world.run(overflow)
    world.client.process = world.new_transport()

    async def new_transport(current):
        await current.activity("overflow")
        assert selected(await current.ask("overflow"))

    await world.run(new_transport)


@pytest.mark.parametrize("outcome", ["raises", "cancelled", "timeout", "foreign-decision", "unbound-decision"])
async def test_configured_handler_failure_never_falls_back_to_boolean_auto_approval(outcome):
    other = _permission_request(
        {
            "sessionId": "other",
            "toolCall": {"toolCallId": "other"},
            "options": [{"optionId": "once", "name": "Once", "kind": "allow_once"}],
        }
    )

    async def handler(request):
        if outcome == "raises":
            raise ValueError("synthetic private detail")
        if outcome == "cancelled":
            raise asyncio.CancelledError
        if outcome == "timeout":
            await asyncio.Event().wait()
        if outcome == "foreign-decision":
            return other.allow_once("once")
        return PermissionDecision("allow_once", "once")

    world = MemoryWorld(provider="claude", handler=handler, timeout=0.01 if outcome == "timeout" else 1)

    async def script(current):
        assert not selected(await current.ask("generic"))

    await world.run(script)


async def test_generic_provider_typed_handler_and_four_argument_request_remain_supported():
    world = MemoryWorld(provider="claude")

    async def script(current):
        assert selected(await current.ask("generic"))
        assert current.requests[-1].context is None

    await world.run(script)


@pytest.mark.parametrize("provider", [None, "claude", "codex-acp", "other-provider"])
def test_codex_adapter_requires_its_own_provider(provider):
    kwargs = {} if provider is None else {"provider": provider}
    with pytest.raises(ValueError, match=r"^CodexACPClient requires provider='codex'$"):
        CodexACPClient(ACPConfig(model="codex-acp/default", **kwargs))


@pytest.mark.parametrize("model", ["default", "codex-acp/default", "codex/example"])
def test_codex_provider_keeps_model_aliases(model):
    assert CodexACPClient(ACPConfig(provider="codex", model=model)).config.model == model


@pytest.mark.parametrize("name", ["", "界" * 90000], ids=["empty", "utf8-budget"])
@pytest.mark.parametrize("use_policy", [False, True])
async def test_unregistrable_codex_id_cannot_become_ordinary(name, use_policy):
    world = MemoryWorld()
    if not use_policy:
        world.client.config.permission_handler = None

    async def script(current):
        await current.activity(name)
        assert name not in current.client._permission_origin_seen
        for marker in (None, True):
            reply = await current.ask(name, approval_marker=marker)
            assert reply["result"]["outcome"] == {"outcome": "cancelled"}
        assert not current.requests
        await current.activity("still-valid")
        assert selected(await current.ask("still-valid"))

    await world.run(script)


async def test_provider_change_does_not_disable_codex_context_gate():
    world = MemoryWorld()
    world.client.config.permission_handler = None

    async def script(current):
        await current.activity("pending")
        current.client.config.provider = "claude"
        try:
            for name in ("pending", "new"):
                reply = await current.ask(name, approval_marker=None)
                assert reply["result"]["outcome"] == {"outcome": "cancelled"}
        finally:
            current.client.config.provider = "codex"

    await world.run(script)


@pytest.mark.parametrize("event", ["completed", "failed", "duplicate", "changed_type", "other_id"])
async def test_provider_roundtrip_pending_approval(event):
    entered, release = asyncio.Event(), asyncio.Event()

    async def delayed(request):
        entered.set()
        await release.wait()
        return request.allow_once("once")

    world = MemoryWorld(handler=delayed)

    async def script(current):
        client = current.client
        await current.activity("pending")
        await current.activity("other")

        async def during_approval():
            await asyncio.wait_for(entered.wait(), 1)
            request = current.requests[0]
            try:
                assert client.validate_permission_context(request)
                client.config.provider = "claude"
                assert not client.validate_permission_context(request)
                if event == "duplicate":
                    await current.activity("pending")
                elif event == "changed_type":
                    await current.activity("pending", update=True, arguments={"value": True})
                elif event == "other_id":
                    await current.activity("other", update=True, status="completed")
                else:
                    await current.activity("pending", update=True, status=event)
            finally:
                client.config.provider = "codex"
                release.set()

        reply = await current.ask("pending", late=during_approval)
        if event == "other_id":
            assert selected(reply)
        else:
            assert reply["result"]["outcome"] == {"outcome": "cancelled"}
        assert len(current.requests) == 1

    await world.run(script)


async def test_provider_roundtrip_unclaimed_completion():
    world = MemoryWorld()
    world.client.config.permission_handler = None

    async def script(current):
        await current.activity("done")
        await current.activity("live")
        current.client.config.provider = "claude"
        try:
            await current.activity("done", update=True, status="completed")
        finally:
            current.client.config.provider = "codex"
        assert (await current.ask("done"))["result"]["outcome"] == {"outcome": "cancelled"}
        assert selected(await current.ask("live"))

    await world.run(script)


@pytest.mark.parametrize("mismatch_at_prompt", [False, True])
async def test_provider_roundtrip_new_activity_cannot_gain_approval(mismatch_at_prompt):
    world = MemoryWorld()
    world.client.config.permission_handler = None
    if mismatch_at_prompt:
        world.client.config.provider = "claude"

    async def script(current):
        current.client.config.provider = "claude"
        try:
            await current.activity("marked")
            await current.activity("unmarked")
        finally:
            current.client.config.provider = "codex"
        for name, marker in (("unmarked", None), ("marked", True)):
            reply = await current.ask(name, approval_marker=marker)
            assert reply["result"]["outcome"] == {"outcome": "cancelled"}
        await current.activity("fresh")
        reply = await current.ask("fresh")
        if mismatch_at_prompt:
            assert reply["result"]["outcome"] == {"outcome": "cancelled"}
        else:
            assert selected(reply)
        assert selected(await current.ask("ordinary", approval_marker=None))

    await world.run(script)


async def test_cancel_revokes_only_the_matching_live_claim_before_drain():
    world = MemoryWorld()
    gate = asyncio.Event()
    both = asyncio.Event()
    releases = []

    async def handler(request):
        assert world.client.validate_permission_context(request)
        if len(world.requests) == 2:
            both.set()
        await gate.wait()
        return request.allow_once("once")

    async def script(current):
        client = current.client
        for name in ("one", "two"):
            await current.activity(name)
            releases.append(asyncio.create_task(current.ask(name)))
        await asyncio.wait_for(both.wait(), 2)
        first, second = current.requests
        assert first.tool_call["toolCallId"] == "one"
        await client._dispatch(
            {"jsonrpc": "2.0", "method": "$/cancel_request", "params": {"requestId": "synthetic-permission-1"}}
        )
        assert not client.validate_permission_context(first)
        assert client.validate_permission_context(second)
        gate.set()
        denied, allowed = await asyncio.gather(*releases)
        assert denied["error"]["code"] == -32800
        assert selected(allowed)
        assert not selected(await current.ask("one"))

    world.handler = handler
    await world.run(script)
