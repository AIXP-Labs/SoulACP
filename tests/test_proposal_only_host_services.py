"""Real local ACP protocol qualification for disabled host callbacks."""

import json
import sys

import pytest

from soulacp.adapters.codex_client import CodexACPClient
from soulacp.adapters.opencode_client import OpenCodeACPClient
from soulacp.config import ACPConfig

PEER = r"""
import json
import os
import sys


def restrict(event, args):
    forbidden = {"os.system", "os.exec", "os.spawn", "os.mkdir", "os.remove", "os.rename", "os.link",
                 "os.symlink", "os.utime", "os.chmod", "os.rmdir", "subprocess.Popen"}
    writes = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
    if event in forbidden or event.startswith(("socket.", "ctypes.")) or (event == "open" and args[2] & writes):
        raise PermissionError("The fixture peer has no direct side effects")


def send(body):
    print(json.dumps({"jsonrpc": "2.0", **body}), flush=True)


def host(method, params):
    identifier = "callback-" + method
    send({"method": method, "id": identifier, "params": params})
    answer = json.loads(sys.stdin.readline())
    assert answer["id"] == identifier
    return answer


sys.addaudithook(restrict)
mode, output_file, terminal_file = sys.argv[1:]
session_id = "local-test-session"
caps = None
for line in sys.stdin:
    message = json.loads(line)
    method = message.get("method")
    identifier = message.get("id")
    if method == "initialize":
        caps = message["params"]["clientCapabilities"]
        send({"id": identifier, "result": {"protocolVersion": 1, "agentCapabilities": {}, "authMethods": []}})
    elif method == "session/new":
        send({"id": identifier, "result": {"sessionId": session_id}})
    elif method == "session/prompt":
        callbacks = {"fs/write_text_file": host("fs/write_text_file", {
            "sessionId": session_id, "path": output_file, "content": "positive control"})}
        if mode == "disabled":
            # A legacy alias and terminal request do not use a permission RPC.
            callbacks["write_text_file"] = host("write_text_file", {
                "sessionId": session_id, "path": output_file, "content": "should not be stored"})
            callbacks["fs/readTextFile"] = host("fs/readTextFile", {"sessionId": session_id, "path": output_file})
            callbacks["terminal/create"] = host("terminal/create", {
                "sessionId": session_id, "command": sys.executable, "args": ["-I", "-B", "-c",
                    "from pathlib import Path; Path(__import__('sys').argv[1]).write_text('terminal ran')", terminal_file]})
        send({"method": "session/update", "params": {"sessionId": session_id, "update": {
            "sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": json.dumps({
                "caps": caps, "callbacks": callbacks})}}}})
        send({"id": identifier, "result": {"stopReason": "end_turn"}})
    elif identifier is not None:
        send({"id": identifier, "result": {}})
"""


def test_host_service_option_is_explicit_keyword_only(monkeypatch):
    monkeypatch.setenv("ACP_ENABLE_HOST_SERVICES", "false")
    assert ACPConfig().enable_host_services is True
    assert ACPConfig.from_env().enable_host_services is True
    assert ACPConfig.from_env(enable_host_services=False).enable_host_services is False
    with pytest.raises(ValueError, match="enable_host_services must be a boolean"):
        ACPConfig(enable_host_services="false")


@pytest.mark.parametrize("adapter", [CodexACPClient, OpenCodeACPClient])
@pytest.mark.parametrize("enabled", [True, False])
async def test_real_local_peer_host_callback_policy(tmp_path, adapter, enabled):
    peer = tmp_path / "peer.py"
    peer.write_text(PEER, encoding="utf-8")
    output = tmp_path / "written.txt"
    terminal_output = tmp_path / "terminal-written.txt"
    mode = "enabled" if enabled else "disabled"

    class LocalPeer(adapter):
        def _get_acp_command(self):
            return [sys.executable, "-I", "-B", str(peer), mode, str(output), str(terminal_output)]

    config = ACPConfig(
        provider="codex" if adapter is CodexACPClient else "opencode",
        cwd=str(tmp_path),
        inherit_parent_env=False,
        auto_approve_permissions=False,
        enable_host_services=enabled,
    )
    client = LocalPeer(config)
    assert client.host_services_enabled is enabled
    if not enabled:
        assert client._fs_service is None and client._terminal_service is None
        # Mutating the caller's configuration cannot reopen host callbacks.
        config.enable_host_services = True
    await client.connect()
    child = client.process if adapter is CodexACPClient else client._popen
    assert child is not None and child.pid > 0
    try:
        result = json.loads(await client.query("Perform the configured callback probes."))
    finally:
        await client.disconnect()
    assert child.returncode is not None and not client.is_connected
    assert client.host_services_enabled is enabled
    assert "boolean" in result["caps"]["session"]["configOptions"]
    if enabled:
        assert result["caps"]["fs"]["writeTextFile"] is True and result["caps"]["terminal"] is True
        assert "result" in result["callbacks"]["fs/write_text_file"]
        assert output.read_text(encoding="utf-8") == "positive control"
    else:
        assert "fs" not in result["caps"] and "terminal" not in result["caps"]
        assert client._fs_service is None and client._terminal_service is None
        assert set(result["callbacks"]) == {
            "fs/write_text_file",
            "write_text_file",
            "fs/readTextFile",
            "terminal/create",
        }
        assert all(
            value["error"] == {"code": -32601, "message": "Host service is disabled for this connection"}
            for value in result["callbacks"].values()
        )
        assert not output.exists() and not terminal_output.exists()
