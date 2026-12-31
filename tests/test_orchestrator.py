"""Offline tool-calling tests. Only the compatibility test opens a loopback socket."""

import asyncio
import json
import os
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import AsyncMock

import pytest
from langchain_core.messages import AIMessageChunk, ToolMessage

from agent.core import orchestrator
from agent.core.config import AppConfig
from agent.core.llm import create_llm
from agent.core.orchestrator import Task
from agent.tools.registry import ToolRegistry


def tool_call(name, **args):
    return AIMessageChunk(content="", tool_calls=[{"name": name, "args": args, "id": "call-1"}])


class ScriptedChat:
    """Use LangChain's actual message chunks and tool schemas, replacing only the model."""

    def __init__(self):
        self.requests = []
        self.rounds = []
        self.emit = AsyncMock()
        self.approve = AsyncMock(return_value=True)

    def bind_tools(self, tools):
        self.tools = {tool.name for tool in tools}
        return self

    async def astream(self, messages):
        self.requests.append(list(messages))
        for chunk in self.rounds.pop(0):
            yield chunk

    def run(self, tmp_path, *rounds, mode="agent", limit=10):
        self.rounds = list(rounds)
        config = AppConfig(_env_file=None, max_tool_rounds=limit)
        task = Task(provider="ollama", model="local-test", mode=mode, message="处理任务")
        asyncio.run(orchestrator.execute(config, str(tmp_path), task, [], self.emit, self.approve))

    def events(self, kind):
        return [c.args[0] for c in self.emit.await_args_list if c.args[0]["type"] == kind]


@pytest.fixture
def chat(monkeypatch):
    model = ScriptedChat()
    monkeypatch.setattr(orchestrator, "create_llm", lambda config: model)
    return model


@pytest.mark.parametrize("mode", ["ask", "plan", "review"])
def test_readonly_cannot_invoke_unadvertised_write(chat, tmp_path, mode):
    chat.run(
        tmp_path,
        [tool_call("write_file", path="note.txt", content="text")],
        [AIMessageChunk(content="取消")],
        mode=mode,
    )
    assert {"read_file", "list_directory", "search_files"} <= chat.tools
    assert chat.tools.isdisjoint({"execute_command", "write_file", "replace_in_file"})
    chat.approve.assert_not_awaited()
    assert "不允许" in chat.requests[1][-1].content
    assert not (tmp_path / "note.txt").exists()


def test_split_tool_arguments_approved_write_and_streamed_usage(chat, tmp_path):
    target = tmp_path / "demo.txt"
    target.write_bytes(b"old\n")
    chunks = [
        AIMessageChunk(
            content="开始",
            tool_call_chunks=[
                {"name": "write_file", "id": "call-1", "index": 0, "args": '{"path":"demo.txt",'}
            ],
        ),
        AIMessageChunk(
            content="",
            tool_call_chunks=[{"name": None, "id": None, "index": 0, "args": '"content":"new"}'}],
            usage_metadata={"input_tokens": 5, "output_tokens": 3, "total_tokens": 8},
        ),
    ]
    final = AIMessageChunk(
        content=[{"type": "text", "text": "完成"}, {"type": "other", "text": "hidden"}],
        usage_metadata={"input_tokens": 7, "output_tokens": 2, "total_tokens": 9},
    )
    chat.run(tmp_path, chunks, [final])
    chat.approve.assert_awaited_once()
    name, approval = chat.approve.await_args.args
    assert name == "write_file" and approval["path"] == "demo.txt"
    assert "-old" in approval["diff"] and "+new" in approval["diff"]
    assert target.read_bytes() == b"new"
    result = chat.requests[1][-1]
    assert isinstance(result, ToolMessage) and result.tool_call_id == "call-1"
    assert "Successfully wrote" in result.content
    assert chat.events("tool_start")[0]["args"] == {"path": "demo.txt"}
    assert chat.events("tool_end")[0]["result"] == result.content
    assert [e["content"] for e in chat.events("token")] == ["开始", "完成"]
    assert [(e["input"], e["output"]) for e in chat.events("usage")] == [(5, 3), (12, 5)]


def test_file_changed_during_approval_is_preserved(chat, tmp_path):
    target = tmp_path / "demo.txt"
    target.write_bytes(b"old")

    async def edit_while_waiting(name, args):
        assert target.read_bytes() == b"old"
        target.write_bytes(b"old with user edits")
        return True

    chat.approve.side_effect = edit_while_waiting
    replace = tool_call("replace_in_file", path="demo.txt", old_text="old", new_text="new")
    chat.run(tmp_path, [replace], [AIMessageChunk(content="请重新读取")])
    assert target.read_bytes() == b"old with user edits"
    assert "变化" in chat.requests[1][-1].content


def test_refused_command_and_write_never_execute(chat, tmp_path, monkeypatch):
    command = AsyncMock()
    monkeypatch.setattr("agent.tools.registry.command_output", command)
    chat.approve.return_value = False
    chat.run(
        tmp_path,
        [tool_call("execute_command", command="echo hello")],
        [tool_call("write_file", path="a.txt", content="b")],
        [AIMessageChunk(content="已取消")],
    )
    assert chat.approve.await_count == 2
    command.assert_not_awaited()
    assert not (tmp_path / "a.txt").exists()
    assert all("拒绝" in e["result"] for e in chat.events("tool_end"))


def test_round_limit_and_empty_stream(chat, tmp_path):
    with pytest.raises(ValueError, match="轮数上限"):
        chat.run(tmp_path, [tool_call("list_directory")], limit=1)
    assert len(chat.requests) == 1
    chat.approve.assert_not_awaited()
    with pytest.raises(ValueError, match="没有返回"):
        chat.run(tmp_path, [])


def test_skill_history_and_selection_context(tmp_path, monkeypatch):
    path = ".agents/skills/check/SKILL.md"
    skill = tmp_path / path
    skill.parent.mkdir(parents=True)
    skill.write_text("检查边界条件", encoding="utf-8")
    task = Task(
        provider="codex",
        mode="plan",
        effort="high",
        message="分析这里",
        skill=path,
        attachments=[
            {
                "path": "main.py",
                "content": "unselected",
                "selectedCode": "selected_line()",
                "startLine": 7,
                "endLine": 8,
            }
        ],
    )
    run_codex = AsyncMock()
    monkeypatch.setattr(orchestrator.codex_runtime, "run_codex", run_codex)
    history = [{"message": "第一轮", "content": "已分析"}]
    config = AppConfig(_env_file=None)
    asyncio.run(
        orchestrator.execute(config, str(tmp_path), task, history, AsyncMock(), AsyncMock())
    )
    run_codex.assert_awaited_once()
    options = run_codex.await_args.kwargs
    assert options["mode"] == "plan" and options["effort"] == "high" and options["model"] == ""
    prompt = options["prompt"]
    for expected in [
        "检查边界条件",
        "main.py:7-8",
        "selected_line()",
        "第一轮",
        "已分析",
        "分析这里",
    ]:
        assert expected in prompt
    assert "unselected" not in prompt
    with pytest.raises(ValueError, match="项目技能"):
        orchestrator.context(str(tmp_path), task.model_copy(update={"skill": "README.md"}), [])
    with pytest.raises(ValueError, match="凭证"):
        Task(provider="codex", message="分析", attachments=[{"path": ".env.local"}])


@pytest.mark.skipif(not shutil.which("git"), reason="Git is required")
def test_review_filters_credentials_and_binary_diffs(tmp_path, monkeypatch):
    for name in list(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "source.py").write_bytes(b"first = 1\n")
    (tmp_path / ".env").write_bytes(b"API_KEY=private-value")
    subprocess.run(["git", "add", "-f", "--", "source.py", ".env"], cwd=tmp_path, check=True)
    (tmp_path / "source.py").write_bytes(b"second = 2\n")
    (tmp_path / "auth.json").write_bytes(b"private-value")
    (tmp_path / "binary.dat").write_bytes(b"binary-value\0")
    prompt = orchestrator.review_context(str(tmp_path))
    assert "first = 1" in prompt and "second = 2" in prompt
    for hidden in [".env", "auth.json", "private-value", "binary-value"]:
        assert hidden not in prompt


@pytest.mark.parametrize("provider", ["anthropic", "ollama", "mimo", "openai"])
def test_provider_can_bind_project_tools(provider, tmp_path):
    config = AppConfig(
        _env_file=None,
        default_provider=provider,
        default_model="offline",
        openai_api_key="dummy",
        anthropic_api_key="dummy",
        mimo_api_key="dummy",
    )
    bound = create_llm(config).bind_tools(ToolRegistry(str(tmp_path)).get_tools())
    assert callable(bound.astream)


def test_openai_compatible_stream_round_trip(tmp_path, monkeypatch):
    """Exercise the real OpenAI adapter, including a round trip through a project tool."""
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            requests.append((self.path, body))
            if len(requests) == 1:
                call = {
                    "index": 0,
                    "type": "function",
                    "id": "read-1",
                    "function": {
                        "name": "read_file",
                        "arguments": '{"path":"note.txt"}',
                    },
                }
                delta, reason = {"role": "assistant", "tool_calls": [call]}, "tool_calls"
            else:
                delta, reason = {"role": "assistant", "content": "已完成"}, "stop"
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for part, finish in [(delta, None), ({}, reason)]:
                event = {
                    "id": "reply",
                    "object": "chat.completion.chunk",
                    "created": 1,
                    "model": "offline",
                    "choices": [{"index": 0, "delta": part, "finish_reason": finish}],
                }
                self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")

    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "false")
    (tmp_path / "note.txt").write_bytes(b"local context")
    emit, approve = AsyncMock(), AsyncMock()
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            config = AppConfig(
                _env_file=None,
                openai_api_key="dummy",
                openai_base_url=f"http://127.0.0.1:{server.server_port}/v1",
            )
            task = Task(provider="openai", model="offline", message="读文件", mode="ask")
            asyncio.run(
                asyncio.wait_for(
                    orchestrator.execute(config, str(tmp_path), task, [], emit, approve), timeout=15
                )
            )
        finally:
            server.shutdown()
            worker.join()
    assert len(requests) == 2
    path, first = requests[0]
    assert path == "/v1/chat/completions" and first["stream"] and first["model"] == "offline"
    assert "read_file" in {t["function"]["name"] for t in first["tools"]}
    result = requests[1][1]["messages"][-1]
    assert result["role"] == "tool" and result["tool_call_id"] == "read-1"
    assert result["content"] == "local context"
    approve.assert_not_awaited()
    assert "已完成" in [c.args[0].get("content") for c in emit.await_args_list]
