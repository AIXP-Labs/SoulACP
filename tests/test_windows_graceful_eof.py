"""Windows coverage for EOF shutdown through the standard connection pool."""

from __future__ import annotations

import asyncio
import ctypes
import os
import sys
from contextlib import contextmanager
from ctypes import wintypes

import pytest

from soulacp.adapters import base_client
from soulacp.adapters.claude_client import ClaudeACPClient
from soulacp.adapters.codex_client import CodexACPClient
from soulacp.config import ACPConfig
from soulacp.errors import ACPPoolError
from soulacp.pool import ACPConnectionPool

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows process handles")

CHILD = """import os
import sys
import threading
import time
from pathlib import Path

ready, eof, release = map(Path, sys.argv[1:])
watchdog = threading.Timer(16, lambda: os._exit(96))
watchdog.daemon = True
watchdog.start()
ready_state = ready.with_suffix(".tmp")
ready_state.write_text(f"{os.getpid()} {os.getppid()}", encoding="ascii")
ready_state.replace(ready)
sys.stdin.buffer.read()
eof.touch()
# Exceed the normal protocol buffer during cooperative shutdown.
chunk = b"x" * (256 * 1024)
for output in (sys.stdout.buffer, sys.stderr.buffer):
    for _ in range(96):
        output.write(chunk)
    output.flush()
while not release.exists():
    time.sleep(0.01)
sys.exit(47)
"""


@contextmanager
def original_process_observer(process):
    import _winapi

    transport = process._transport
    popen = transport.get_extra_info("subprocess")
    original = int(popen._handle)
    owner = _winapi.GetCurrentProcess()
    # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, without inheritance.
    duplicate = _winapi.DuplicateHandle(owner, original, owner, 0x101000, False, 0)
    try:
        same_object = ctypes.WinDLL("kernelbase", use_last_error=True).CompareObjectHandles
        same_object.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        same_object.restype = wintypes.BOOL

        def check(*, exited):
            assert process._transport is transport
            assert same_object(original, duplicate)
            assert not same_object(owner, duplicate)
            expected = _winapi.WAIT_OBJECT_0 if exited else _winapi.WAIT_TIMEOUT
            assert _winapi.WaitForSingleObject(duplicate, 0) == expected
            if exited:
                assert _winapi.GetExitCodeProcess(duplicate) == process.returncode == 47
            else:
                assert process.returncode is None

        yield check
    finally:
        _winapi.CloseHandle(duplicate)


async def read_marker(path):
    async def observe():
        while True:
            try:
                return path.read_text(encoding="ascii")
            except (FileNotFoundError, PermissionError):
                # Windows can momentarily deny a read immediately after publication.
                await asyncio.sleep(0.01)

    return await asyncio.wait_for(observe(), timeout=5)


@pytest.mark.parametrize(
    ("provider", "adapter", "late", "stdin_already_closing"),
    [
        ("codex", CodexACPClient, False, False),
        ("claude", ClaudeACPClient, True, False),
        ("claude", ClaudeACPClient, False, True),
    ],
)
async def test_windows_pool_owns_same_process_across_eof(
    provider, adapter, late, stdin_already_closing, tmp_path, monkeypatch
):
    import _winapi

    child = tmp_path / "synthetic_adapter.py"
    child.write_text(CHILD, encoding="ascii")
    ready = tmp_path / "ready"
    eof = tmp_path / "eof"
    release = tmp_path / "release"
    blocked = []

    def reject_force(*args, **kwargs):
        blocked.append(True)
        raise AssertionError("graceful close attempted to terminate a process")

    monkeypatch.setattr(_winapi, "TerminateProcess", reject_force)
    monkeypatch.setattr(base_client, "_terminate_process_tree", reject_force)

    class PooledAdapter(adapter):
        def _get_acp_command(self):
            # A Windows venv redirector can introduce an extra parent.
            # Observe the direct interpreter owned by this pool.
            python = getattr(sys, "_base_executable", sys.executable)
            return [python, "-I", "-B", "-S", str(child), str(ready), str(eof), str(release)]

        async def _initialize(self):
            self.session_id = "synthetic-eof-session"

    assert PooledAdapter(ACPConfig(provider=provider))._direct_eof_timeout == 8.0
    if late:
        monkeypatch.setattr(PooledAdapter, "_WINDOWS_DIRECT_EOF_TIMEOUT", 0.2)
    config = ACPConfig(provider=provider, pool_size=1, pool_max_connections=1, inherit_parent_env=False)
    pool = ACPConnectionPool(config, PooledAdapter, startup_attempts=1)
    process = None
    try:
        async with pool.acquire() as (client, _):
            process = client.process
            assert await read_marker(ready) == f"{process.pid} {os.getpid()}"
        with original_process_observer(process) as check:
            check(exited=False)
            assert client._direct_eof.process is process
            if stdin_already_closing:
                assert process.stdin is not None
                process.stdin.close()
                assert process.stdin.is_closing()
                check(exited=False)
            if late:
                with pytest.raises(ACPPoolError, match="unreaped client transports"):
                    await pool.close_all()
                await read_marker(eof)
                check(exited=False)
                assert client.process is process
                assert client._direct_eof.process is process
                assert pool.get_stats()["total_reserved"] == 1
                assert pool.get_stats()["created_total"] == 1
                with pytest.raises(RuntimeError, match="direct subprocess cleanup is still pending"):
                    await client.connect()
            release.touch()
            if late:
                assert await asyncio.wait_for(process.wait(), 5) == 47
                check(exited=True)
                assert client.process is process
                assert pool.get_stats()["total_reserved"] == 1
            await pool.close_all()
            await read_marker(eof)
            check(exited=True)
            assert client.process is None
            assert pool.get_stats()["total_reserved"] == 0
            assert pool.get_stats()["created_total"] == 1
            assert not blocked
    finally:
        release.touch(exist_ok=True)
        if pool.get_stats()["total_reserved"]:
            if process is not None:
                await asyncio.wait_for(process.wait(), 18)
            await pool.close_all()


async def test_windows_busy_host_terminal_keeps_ownership():
    client = ClaudeACPClient(ACPConfig(provider="claude"))
    terminal = client._terminal_service
    terminal._reserved_terminal_slots = 1
    with pytest.raises(RuntimeError, match="outstanding Host terminals"):
        await client.disconnect()
    assert client._terminal_service is terminal
    assert terminal._reserved_terminal_slots == 1
    assert client._host_services_need_cleanup
    terminal._reserved_terminal_slots = 0
    await client.disconnect()
    assert terminal._closed
    assert not client._host_services_need_cleanup
