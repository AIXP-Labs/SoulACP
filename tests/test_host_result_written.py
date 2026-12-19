"""Wire sequencing without a provider, subprocess or live session."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from soulacp import ACPConfig, CodexACPClient


@pytest.mark.parametrize("failure", ["disconnected", "no_pipe", "write", "drain", None])
async def test_host_result_written_observes_only_completed_writes(failure):
    seen = []

    class Client(CodexACPClient):
        def _on_host_result_written(self, mid):
            seen.append(("written", mid))

    class Pipe:
        def write(self, data):
            if failure == "write":
                raise BrokenPipeError
            assert json.loads(data) == {"jsonrpc": "2.0", "id": 42, "result": {"value": True}}
            seen.append(("write", 42))

        async def drain(self):
            seen.append(("drain", 42))
            if failure == "drain":
                raise BrokenPipeError

    client = Client(ACPConfig(provider="codex", inherit_parent_env=False))
    client._connected = failure != "disconnected"
    client.process = SimpleNamespace(returncode=None, stdin=None if failure == "no_pipe" else Pipe())
    reply = client._send_host_result(42, {"value": True})
    if failure in ("write", "drain"):
        with pytest.raises(BrokenPipeError):
            await reply
    else:
        await reply
    assert seen == (
        [] if failure in ("disconnected", "no_pipe", "write") else [("write", 42), ("written", 42), ("drain", 42)]
    )


class ReplyPipe:
    def __init__(self):
        self.frames = []
        self.events = []
        self.draining = asyncio.Event()
        self.finish = asyncio.Event()
        self.closing = False

    def is_closing(self):
        return self.closing

    def write(self, data):
        self.frames.append(json.loads(data))

    async def drain(self):
        self.draining.set()
        await self.finish.wait()


class ReplyClient(CodexACPClient):
    def __init__(self, handler=None):
        super().__init__(ACPConfig(provider="codex", inherit_parent_env=False, permission_handler=handler))
        self._connected = True
        self.process = SimpleNamespace(returncode=None, stdin=ReplyPipe())
        self.session_id = "synthetic"
        self._begin_permission_turn()

    def _on_host_result_written(self, mid):
        self.process.stdin.events.append(("written", mid))

    def _on_reply_cancel_requested(self, mid):
        self.process.stdin.events.append(("cancel", mid))

    async def request(self, mid):
        params = {
            "sessionId": self.session_id,
            "toolCall": {"toolCallId": "example"},
            "options": [{"optionId": "once", "name": "Once", "kind": "allow_once"}],
        }
        await self._dispatch({"jsonrpc": "2.0", "id": mid, "method": "session/request_permission", "params": params})
        return self._request_tasks_by_id[mid]

    async def withdraw(self, mid):
        await self._dispatch({"jsonrpc": "2.0", "method": "$/cancel_request", "params": {"requestId": mid}})


@pytest.mark.parametrize("stage", ["queued", "policy", "teardown", "drain", "normal"])
async def test_host_cancel_has_one_reply_at_every_stage(stage, monkeypatch):
    entered = asyncio.Event()
    mid = "reply-id"

    async def handler(request):
        entered.set()
        if stage == "policy":
            await asyncio.Event().wait()
        return request.allow_once("once")

    client = ReplyClient(handler)
    pipe = client.process.stdin
    if stage == "teardown":
        # Queue the notification just after the policy completes, before
        # the policy waiter is reaped. No sleep or line-number assumptions.
        wait = asyncio.wait

        async def cancel_after_decision(tasks, **kwargs):
            result = await wait(tasks, **kwargs)
            if len(tasks) == 2 and asyncio.current_task() is client._request_tasks_by_id.get(mid):
                callbacks.append(asyncio.create_task(client.withdraw(mid)))
            return result

        callbacks = []
        monkeypatch.setattr(asyncio, "wait", cancel_after_decision)
    task = await client.request(mid)
    if stage == "policy":
        await asyncio.wait_for(entered.wait(), 2)
    if stage in ("queued", "policy"):
        await client.withdraw(mid)
        await client.withdraw(mid)
    await asyncio.wait_for(pipe.draining.wait(), 2)
    if stage == "teardown":
        assert len(callbacks) == 1
        await callbacks[0]
    if stage != "normal":
        await client.withdraw(mid)
        await client.withdraw(mid)
    pipe.finish.set()
    await asyncio.gather(task, return_exceptions=True)
    assert entered.is_set() == (stage != "queued")
    assert len(pipe.frames) == 1 and pipe.frames[0]["id"] == mid
    if stage in ("drain", "normal"):
        assert pipe.frames[0]["result"]["outcome"] == {"outcome": "selected", "optionId": "once"}
        assert pipe.events == [("written", mid)] + ([("cancel", mid)] if stage == "drain" else [])
        assert not task.cancelled() and task.exception() is None
    else:
        assert pipe.frames[0]["error"]["code"] == -32800
        assert task.cancelled() and not pipe.events
    assert not client._host_requests and not client._request_tasks_by_id and not client._permission_request_states


@pytest.mark.parametrize("mid", [None, 0, "id"])
async def test_reused_request_id_ignores_stale_completion(mid):
    client = ReplyClient()
    pipe = client.process.stdin
    pipe.finish.set()
    old = await client.request(mid)
    await client.withdraw(mid)
    await asyncio.gather(old, return_exceptions=True)
    assert pipe.frames[0]["error"]["code"] == -32800
    pipe.draining.clear()
    pipe.finish.clear()
    new = await client.request(mid)
    await asyncio.wait_for(pipe.draining.wait(), 2)
    client._request_done(mid, old)
    await client.withdraw(mid)
    pipe.finish.set()
    await new
    assert len(pipe.frames) == 2
    assert pipe.events == [("written", mid), ("cancel", mid)]
    assert not client._request_tasks_by_id and not client._host_requests


async def test_queued_cancel_does_not_reply_on_replacement_transport():
    client = ReplyClient()
    previous = client.process
    task = await client.request(1)
    await client.withdraw(1)
    client.process = SimpleNamespace(returncode=None, stdin=ReplyPipe())
    await asyncio.wait_for(task, 2)
    assert not previous.stdin.frames and not client.process.stdin.frames
    assert not client._host_requests


@pytest.mark.parametrize("stage", ["closed", "during_write", "replaced"])
async def test_unusable_writer_never_announces_a_result(stage):
    client = ReplyClient()
    pipe = client.process.stdin

    def write(data):
        pipe.frames.append(json.loads(data))
        if stage == "replaced":
            client.process = SimpleNamespace(returncode=None, stdin=ReplyPipe())
        else:
            pipe.closing = True

    pipe.write = write
    pipe.closing = stage == "closed"
    with pytest.raises(ConnectionError):
        await client._send_host_result(42, {"value": True})
    assert len(pipe.frames) == int(stage != "closed")
    assert not pipe.events and not client.process.stdin.events and not pipe.draining.is_set()


async def test_failed_cancellation_write_retires_the_same_connection(monkeypatch):
    client = ReplyClient()
    cleanup = []
    monkeypatch.setattr(client, "_schedule_process_cleanup", lambda: cleanup.append(client.process))
    client.process.stdin.closing = True
    task = await client.request(1)
    await client.withdraw(1)
    with pytest.raises(ConnectionError):
        await task
    assert cleanup == [client.process]
    assert not client.process.stdin.frames and not client.process.stdin.events
    assert not client._host_requests
