"""Exercise the app-server stdio protocol without a Codex installation or network."""

import asyncio
import json
from unittest.mock import AsyncMock, Mock

import pytest

from agent.core import codex_runtime as runtime


class Server:
    def __init__(self):
        self.stdin = Mock(drain=AsyncMock())
        self.stdout = Mock(readline=AsyncMock(side_effect=self.receive))
        self.communicate = AsyncMock()
        self.returncode = None
        self.lines = []

    def queue(self, *messages):
        self.lines.extend(json.dumps(m).encode() + b"\n" for m in messages)

    async def receive(self):
        return self.lines.pop(0) if self.lines else b""

    @property
    def sent(self):
        return [json.loads(call.args[0]) for call in self.stdin.write.call_args_list]

    def handshake(self, sandbox="readOnly", ephemeral=True):
        thread = {
            "thread": {"id": "t", "ephemeral": ephemeral},
            "sandbox": {"type": sandbox},
            "approvalsReviewer": "user",
            "approvalPolicy": "never" if sandbox == "readOnly" else "on-request",
        }
        self.queue(
            {"id": 1, "result": {}},
            {"id": 2, "result": thread},
            {"id": 3, "result": {"turn": {"id": "turn"}}},
        )

    def event(self, method, **params):
        self.queue({"method": method, "params": {"threadId": "t", **params}})

    def request(self, method, **params):
        self.queue({"id": 1, "method": method, "params": {"threadId": "t", **params}})


@pytest.fixture
def server(monkeypatch):
    server = Server()
    monkeypatch.setattr(runtime.shutil, "which", lambda _: "codex")
    monkeypatch.setattr(runtime.asyncio, "create_subprocess_exec", AsyncMock(return_value=server))
    return server


@pytest.fixture
def options(tmp_path):
    return dict(
        root=str(tmp_path),
        prompt="中文\n多行",
        model="",
        effort="",
        mode="ask",
        emit=AsyncMock(),
        approve=AsyncMock(return_value=True),
    )


@pytest.mark.parametrize("mode", ["ask", "review", "plan"])
def test_readonly_turn(server, options, mode):
    options["mode"] = mode
    server.handshake()
    server.request("item/commandExecution/requestApproval", itemId="cmd", command="echo 1")
    server.event("turn/plan/updated", plan=[{"step": "检查", "status": "completed"}])
    server.event("item/agentMessage/delta", itemId="a", delta="结")
    server.event("item/agentMessage/delta", itemId="a", delta="果")
    server.event("item/completed", item={"id": "a", "type": "agentMessage", "text": "结果"})
    server.event("item/completed", item={"id": "b", "type": "agentMessage", "text": "下一步"})
    server.event(
        "thread/tokenUsage/updated", tokenUsage={"total": {"inputTokens": 8, "outputTokens": 7}}
    )
    server.event("turn/completed", turn={"status": "completed"})
    assert runtime.available()
    asyncio.run(runtime.run_codex(**options))
    init, ready, thread, turn, answer = server.sent
    assert init["method"] == "initialize" and ready["method"] == "initialized"
    assert thread["params"]["ephemeral"] and "model" not in thread["params"]
    assert thread["params"]["sandbox"] == "read-only"
    assert thread["params"]["approvalPolicy"] == "never"
    assert turn["params"]["sandboxPolicy"] == {"type": "readOnly", "networkAccess": False}
    assert turn["params"]["input"] == [{"type": "text", "text": options["prompt"]}]
    assert answer == {"id": 1, "result": {"decision": "decline"}}
    options["approve"].assert_not_awaited()
    assert [c.args[0] for c in options["emit"].await_args_list] == [
        {"type": "plan", "steps": [{"text": "检查", "status": "completed"}]},
        {"type": "token", "content": "结"},
        {"type": "token", "content": "果"},
        {"type": "token", "content": "\n\n下一步"},
        {"type": "usage", "input": 8, "output": 7},
    ]
    server.stdin.close.assert_called_once()
    server.communicate.assert_awaited_once()


@pytest.mark.parametrize("allowed", [False, True])
def test_workspace_approval_and_tools(server, options, allowed):
    options.update(mode="agent", model="custom", effort="high")
    options["approve"].return_value = allowed
    server.handshake("workspaceWrite")
    item = {"type": "commandExecution", "id": "cmd", "command": "git status"}
    server.event("item/started", item=item)
    server.request("item/commandExecution/requestApproval", itemId="cmd")
    server.request("item/permissions/requestApproval", permissions={"network": {"enabled": True}})
    server.event(
        "item/completed", item={**item, "exitCode": 0, "durationMs": 1234, "aggregatedOutput": "ok"}
    )
    server.event("turn/completed", turn={"status": "completed"})
    asyncio.run(runtime.run_codex(**options))
    _, _, thread, turn, answer, permission = server.sent
    assert thread["params"]["model"] == "custom"
    assert thread["params"]["sandbox"] == "workspace-write"
    assert turn["params"]["effort"] == "high"
    assert turn["params"]["sandboxPolicy"]["writableRoots"] == [options["root"]]
    options["approve"].assert_awaited_once()
    assert options["approve"].await_args.args[1]["command"] == "git status"
    assert answer["result"]["decision"] == ("accept" if allowed else "decline")
    assert permission["result"]["permissions"] == {}
    start, end = [c.args[0] for c in options["emit"].await_args_list]
    assert start["id"] == end["id"] == "cmd"
    assert start["type"] == "tool_start" and start["args"]["command"] == "git status"
    assert end["type"] == "tool_end" and end["duration"] == 1.234 and "ok" in end["result"]


def test_no_patch_approval_outside_project(server, options):
    options.update(mode="agent")
    server.handshake("workspaceWrite")
    changes = [{"path": "a", "kind": {"type": "update", "move_path": "../b"}, "diff": ""}]
    server.event("item/started", item={"type": "fileChange", "id": "patch", "changes": changes})
    server.request("item/fileChange/requestApproval", itemId="patch")
    server.event("turn/completed", turn={"status": "completed"})
    asyncio.run(runtime.run_codex(**options))
    options["approve"].assert_not_awaited()
    assert server.sent[-1]["result"]["decision"] == "decline"


@pytest.mark.parametrize("sandbox,ephemeral", [("workspaceWrite", True), ("readOnly", False)])
def test_rejects_mismatched_permissions_or_persistence(server, options, sandbox, ephemeral):
    server.handshake(sandbox, ephemeral)
    with pytest.raises(RuntimeError):
        asyncio.run(runtime.run_codex(**options))
    assert all(m.get("method") != "turn/start" for m in server.sent)


def test_server_error(server, options):
    server.handshake()
    server.event("error", willRetry=True, error={"message": "retrying"})
    server.event(
        "turn/completed", turn={"status": "failed", "error": {"message": "model unavailable"}}
    )
    with pytest.raises(RuntimeError, match="model unavailable"):
        asyncio.run(runtime.run_codex(**options))
    server.communicate.assert_awaited_once()


def test_cancel_during_approval_interrupts_and_reaps(server, options):
    options.update(mode="agent")
    options["approve"].side_effect = asyncio.CancelledError
    server.handshake("workspaceWrite")
    server.request("item/commandExecution/requestApproval", itemId="cmd", command="echo ok")
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(runtime.run_codex(**options))
    assert server.sent[-1]["method"] == "turn/interrupt"
    assert server.sent[-1]["params"] == {"threadId": "t", "turnId": "turn"}
    server.stdin.close.assert_called_once()
    server.communicate.assert_awaited_once()


def test_no_cli(options, monkeypatch):
    monkeypatch.setattr(runtime.shutil, "which", lambda _: None)
    assert not runtime.available()
    with pytest.raises(RuntimeError, match="Codex CLI"):
        asyncio.run(runtime.run_codex(**options))
