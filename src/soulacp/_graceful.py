"""One-shot EOF and same-transport observation for an owned direct child."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from typing import Protocol, cast


class _ProcessWithTransport(Protocol):
    # CPython exposes this field outside the public asyncio.Process stub.
    _transport: asyncio.SubprocessTransport


class OwnedProcessEOF:
    """Keep the original asyncio child and its transport through uncertainty."""

    def __init__(self, process: asyncio.subprocess.Process) -> None:
        if type(process) is not asyncio.subprocess.Process:
            raise RuntimeError("graceful EOF requires an owned asyncio subprocess")
        self.process = process
        self._transport = cast(_ProcessWithTransport, process)._transport
        self._stdin = process.stdin
        self._deadline: float | None = None
        self._eof_sent = False
        self._exit_code: int | None = None
        self._drains: list[asyncio.Task[None]] = []

    async def wait(self, timeout: float) -> None:
        """Request EOF once and observe exit on this object within its original budget."""
        self._require_same_transport()
        process = self.process
        if process.returncode is None:
            stdin = self._stdin
            if stdin is None or process.stdin is not stdin:
                raise RuntimeError("graceful EOF requires the owned stdin writer")
            loop = asyncio.get_running_loop()
            if self._deadline is None:
                self._deadline = loop.time() + timeout
                # Protocol readers have stopped. Keep both pipes flowing while
                # the child emits shutdown output, including after a timeout.
                self._drains = [
                    loop.create_task(self._drain(stream))
                    for stream in (process.stdout, process.stderr)
                    if stream is not None
                ]
                # The peer can close this pipe before asyncio reports its exit.
                if not stdin.is_closing():
                    stdin.close()
                    self._eof_sent = True
            if not self._eof_sent and not stdin.is_closing():
                raise RuntimeError("graceful EOF delivery was not confirmed")
            while True:
                self._require_same_transport()
                remaining = self._deadline - loop.time()
                if remaining <= 0:
                    raise TimeoutError("owned subprocess EOF exit timed out")
                if process.returncode is not None:
                    break
                # Waiting before exit publication can wait for inherited output
                # pipes as well, even after this child has already exited.
                await asyncio.sleep(min(0.02, remaining))

        code = process.returncode
        if type(code) is not int or await process.wait() != code:
            raise RuntimeError("owned subprocess exit could not be verified")
        self._require_same_transport()
        self._exit_code = code

    async def close_exited_transport(self) -> None:
        self._require_same_transport()
        if self._exit_code is None or self.process.returncode != self._exit_code:
            raise RuntimeError("owned subprocess exit could not be verified")
        # On Windows asyncio transport.close() can kill a live child.
        self._transport.close()
        for drain in self._drains:
            drain.cancel()
        if self._drains:
            await asyncio.gather(*self._drains, return_exceptions=True)
            self._drains.clear()

    @staticmethod
    async def _drain(stream: asyncio.StreamReader) -> None:
        with suppress(OSError):
            while await stream.read(64 * 1024):
                pass

    def _require_same_transport(self) -> None:
        if self._transport is None or cast(_ProcessWithTransport, self.process)._transport is not self._transport:
            raise RuntimeError("owned subprocess transport changed")
