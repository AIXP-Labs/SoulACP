"""Isolated controls for same-terminal raw evidence."""

import asyncio
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from soulacp.adapters.base_client import ACPClientBase
from soulacp.services.terminal_service import (
    TerminalEvidenceUnavailable,
    TerminalNotFoundError,
    TerminalService,
)


@pytest.fixture
async def terminal_service(tmp_path):
    service = TerminalService(str(tmp_path), inherit_parent_env=False)
    try:
        yield service
    finally:
        await service.close()


async def create(service, limit=1024):
    workspace = Path(service.cwd)
    payload = workspace / "payload.py"
    payload.write_text("import sys\nsys.stdout.buffer.write(b'\\xff\\x00A\\r\\n')\n", encoding="ascii")
    return (await service.create(sys.executable, ["-I", "-B", "-u", payload.name], outputByteLimit=limit))["terminalId"]


@pytest.mark.asyncio
async def test_raw_bytes_and_legacy_decode(terminal_service):
    service = terminal_service
    session = await create(service)
    await service.wait_for_exit(terminalId=session)
    assert (await service.get_output(terminalId=session))["output"] == "\x00A\r\n"
    owner = service.bind_evidence(session, deadline=asyncio.get_running_loop().time() + 5)
    receipt = await owner.collect()
    assert receipt.exit_code == 0
    assert receipt.output == b"\xff\x00A\r\n"
    assert receipt.timed_out is False
    assert await owner.collect() is receipt
    with pytest.raises(FrozenInstanceError):
        receipt.output = b"changed"
    with pytest.raises(TerminalNotFoundError):
        await service.get_output(terminalId=session)


@pytest.mark.asyncio
async def test_truncated_capture_cannot_publish_and_releases(terminal_service):
    service = terminal_service
    session = await create(service, limit=1)
    owner = service.bind_evidence(session, deadline=asyncio.get_running_loop().time() + 5)
    for _ in range(2):
        with pytest.raises(TerminalEvidenceUnavailable, match="incomplete"):
            await owner.collect()
    with pytest.raises(TerminalNotFoundError):
        await service.get_output(terminalId=session)


@pytest.mark.asyncio
async def test_termination_outside_owner_cannot_publish(terminal_service):
    service = terminal_service
    session = await create(service)
    owner = service.bind_evidence(session, deadline=asyncio.get_running_loop().time() + 5)
    await service.kill(terminalId=session)
    with pytest.raises(TerminalEvidenceUnavailable, match="ownership"):
        await owner.collect()
    with pytest.raises(TerminalNotFoundError):
        await service.get_output(terminalId=session)


@pytest.mark.asyncio
async def test_close_invalidates_owner_without_cleanup_failure(terminal_service):
    service = terminal_service
    session = await create(service)
    owner = service.bind_evidence(session, deadline=asyncio.get_running_loop().time() + 5)
    await service.close()
    with pytest.raises(TerminalEvidenceUnavailable, match="ownership"):
        await owner.collect()
    with pytest.raises(TerminalNotFoundError):
        await service.get_output(terminalId=session)


@pytest.mark.asyncio
async def test_exit_after_unobserved_deadline_cannot_publish(terminal_service):
    service = terminal_service
    session = await create(service)
    await service.wait_for_exit(terminalId=session)
    deadline = asyncio.get_running_loop().time() - 0.1
    owner = service.bind_evidence(session, deadline=deadline)
    with pytest.raises(TerminalEvidenceUnavailable, match="exit order"):
        await owner.collect()
    with pytest.raises(TerminalNotFoundError):
        await service.get_output(terminalId=session)


@pytest.mark.asyncio
async def test_cross_loop_bind_and_unusable_deadline_rejected(terminal_service):
    service = terminal_service
    session = await create(service)
    for invalid_deadline in (True, float("inf"), float("nan")):
        with pytest.raises(ValueError, match="deadline"):
            service.bind_evidence(session, deadline=invalid_deadline)

    async def foreign_bind():
        with pytest.raises(TerminalEvidenceUnavailable, match="ownership"):
            service.bind_evidence(session, deadline=asyncio.get_running_loop().time() + 5)

    await asyncio.to_thread(lambda: asyncio.run(foreign_bind()))
    owner = service.bind_evidence(session, deadline=asyncio.get_running_loop().time() + 5)
    assert (await owner.collect()).exit_code == 0


def test_existing_rpc_has_no_new_evidence_method():
    assert not any(action == "bind_evidence" for _, action in ACPClientBase.METHOD_MAP.values())
