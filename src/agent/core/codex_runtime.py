"""One ephemeral Codex app-server thread per HaoCode turn, over private stdio."""

import asyncio
import json
import shutil
import subprocess
import time
from contextlib import suppress
from pathlib import Path

from .. import __version__

_INSTRUCTIONS = {
    "ask": "只读回答问题，不修改文件或外部状态。",
    "plan": "只读分析，给出有序的实施计划和验收步骤，不执行修改。",
    "review": "只读审查，按严重程度报告具体问题、文件行号、影响和验证建议。",
    "agent": "仅在当前工作区实施修改。保留用户已有改动，说明验证结果及未验证部分。",
}


def available() -> bool:
    """CLI discovery only. Authentication stays with the user's Codex CLI."""
    return shutil.which("codex") is not None


def _tool(item: dict) -> tuple[str, dict] | None:
    """Expose activity summaries, excluding private reasoning and raw MCP payloads."""
    match item["type"]:
        case "commandExecution":
            return "execute_command", {"command": item.get("command", "")}
        case "fileChange":
            return "apply_patch", {"files": [c["path"] for c in item["changes"]]}
        case "webSearch":
            return "web_search", {"query": item.get("query", "")}
        case "mcpToolCall" | "dynamicToolCall" | "collabAgentToolCall":
            return item["tool"], {"server": item.get("server", "Codex")}
        case "imageView":
            return "view_image", {"path": item["path"]}
    return None


class _Session:
    def __init__(self, process, root: Path, mode: str, emit, approve):
        self.process = process
        self.root = root
        self.mode = mode
        self.can_write = mode == "agent"
        self.approval_policy = "on-request" if self.can_write else "never"
        self.emit = emit
        self.approve = approve
        self.thread_id = self.turn_id = None
        self.started: dict[str, tuple[float, dict]] = {}
        self.streamed: set[str] = set()

    async def send(self, message: dict):
        self.process.stdin.write((json.dumps(message) + "\n").encode())
        await self.process.stdin.drain()

    async def receive(self) -> dict:
        line = await asyncio.wait_for(self.process.stdout.readline(), 900 if self.turn_id else 60)
        if not line:
            raise RuntimeError("Codex CLI 意外退出，请检查本机 codex 版本、登录和配置目录权限。")
        return json.loads(line)

    def _inside(self, path: str) -> bool:
        return bool(path) and (self.root / path).resolve().is_relative_to(self.root)

    async def request(self, method: str, params: dict) -> dict | None:
        # Never persist an approval, accept a policy amendment or grant a directory.
        if method == "item/permissions/requestApproval":
            return {"permissions": {}, "scope": "turn"}
        if method == "mcpServer/elicitation/request":
            return {"action": "decline"}
        if method == "item/tool/requestUserInput":
            return {"answers": {}}
        if method not in (
            "item/commandExecution/requestApproval",
            "item/fileChange/requestApproval",
        ):
            return None
        accepted = False
        if self.can_write and self.thread_id and params.get("threadId") == self.thread_id:
            _, item = self.started.get(params["itemId"], (0, {}))
            if method == "item/commandExecution/requestApproval":
                command = params.get("command") or item.get("command")
                cwd = params.get("cwd") or item.get("cwd") or str(self.root)
                if command and self._inside(cwd) and params.get("kind", "command") == "command":
                    accepted = await self.approve(
                        "execute_command",
                        {
                            "command": command,
                            "cwd": cwd,
                            "reason": params.get("reason"),
                            "scope": "仅允许本次命令，可能在 Codex 沙箱外运行",
                        },
                    )
            else:
                changes = item.get("changes", [])
                if (
                    changes
                    and not params.get("grantRoot")
                    and all(
                        self._inside(c["path"])
                        and self._inside(c["kind"].get("move_path") or c["path"])
                        for c in changes
                    )
                ):
                    diff = "\n".join(
                        f"{c['kind']['type']} {c['path']}"
                        + (f" → {c['kind']['move_path']}" if c["kind"].get("move_path") else "")
                        + f"\n{c['diff']}"
                        for c in changes
                    )
                    accepted = await self.approve(
                        "apply_patch",
                        {
                            "path": ", ".join(c["path"] for c in changes),
                            "diff": diff[:60000],
                            "truncated": len(diff) > 60000,
                        },
                    )
        return {"decision": "accept" if accepted else "decline"}

    async def text(self, item_id: str, content: str):
        if not content:
            return
        if self.streamed and item_id not in self.streamed:
            content = "\n\n" + content
        self.streamed.add(item_id)
        await self.emit({"type": "token", "content": content})

    async def notification(self, method: str, params: dict):
        if method in ("item/agentMessage/delta", "item/plan/delta"):
            await self.text(params["itemId"], params["delta"])
        elif method == "turn/plan/updated":
            steps = [{"text": s["step"], "status": s["status"]} for s in params["plan"]]
            await self.emit({"type": "plan", "steps": steps})
        elif method == "thread/tokenUsage/updated":
            usage = params["tokenUsage"]["total"]
            await self.emit(
                {"type": "usage", "input": usage["inputTokens"], "output": usage["outputTokens"]}
            )
        elif method in ("item/started", "item/completed"):
            item = params["item"]
            key = item["id"]
            if item["type"] in ("agentMessage", "plan"):
                if method == "item/completed" and key not in self.streamed:
                    await self.text(key, item["text"])
            elif activity := _tool(item):
                name, args = activity
                if method == "item/started":
                    self.started[key] = (time.monotonic(), item)
                    await self.emit({"type": "tool_start", "id": key, "name": name, "args": args})
                else:
                    start, _ = self.started.pop(key, (time.monotonic(), {}))
                    duration = time.monotonic() - start
                    if item.get("durationMs") is not None:
                        duration = item["durationMs"] / 1000
                    result = item.get("status", "completed")
                    if item.get("exitCode") is not None:
                        result += f" (exit {item['exitCode']})"
                    if item.get("aggregatedOutput"):
                        result += "\n" + item["aggregatedOutput"][:5000]
                    await self.emit(
                        {
                            "type": "tool_end",
                            "id": key,
                            "name": name,
                            "result": result,
                            "duration": duration,
                        }
                    )

    async def start_thread(self, model: str):
        await self.send({"method": "initialized", "params": {}})
        options = {
            "cwd": str(self.root),
            "ephemeral": True,
            "sandbox": "workspace-write" if self.can_write else "read-only",
            "approvalPolicy": self.approval_policy,
            "approvalsReviewer": "user",
            "developerInstructions": _INSTRUCTIONS[self.mode],
        }
        if model:
            options["model"] = model
        await self.send({"method": "thread/start", "id": 2, "params": options})

    async def start_turn(self, result: dict, prompt: str, effort: str):
        sandbox = "workspaceWrite" if self.can_write else "readOnly"
        if not result["thread"].get("ephemeral"):
            raise RuntimeError("当前 Codex CLI 未开启临时会话，请升级 CLI。")
        if (
            result["sandbox"]["type"] != sandbox
            or result.get("approvalsReviewer") != "user"
            or result.get("approvalPolicy") != self.approval_policy
        ):
            raise RuntimeError(
                "Codex 未按要求启用沙箱或人工审批。请检查本机沙箱设置，或切换到只读问答。"
            )
        self.thread_id = result["thread"]["id"]
        policy = {"type": sandbox, "networkAccess": False}
        if self.can_write:
            policy.update(
                writableRoots=[str(self.root)],
                excludeTmpdirEnvVar=True,
                excludeSlashTmp=True,
            )
        turn = {
            "threadId": self.thread_id,
            "sandboxPolicy": policy,
            "input": [{"type": "text", "text": prompt}],
        }
        if effort:
            turn["effort"] = effort
        await self.send({"method": "turn/start", "id": 3, "params": turn})

    async def run(self, prompt: str, model: str, effort: str):
        await self.send(
            {
                "method": "initialize",
                "id": 1,
                "params": {
                    "clientInfo": {"name": "haocode", "title": "HaoCode", "version": __version__},
                },
            }
        )
        while True:
            message = await self.receive()
            method = message.get("method")
            params = message.get("params") or {}
            request_id = message.get("id")
            # In JSON-RPC both endpoints may issue requests with the same id.
            if method and request_id is not None:
                result = await self.request(method, params)
                if result is None:
                    await self.send(
                        {
                            "id": request_id,
                            "error": {
                                "code": -32601,
                                "message": "Unsupported client request",
                            },
                        }
                    )
                else:
                    await self.send({"id": request_id, "result": result})
            elif method:
                if params.get("threadId", self.thread_id) != self.thread_id:
                    continue
                if method == "turn/completed":
                    turn = params["turn"]
                    self.turn_id = None
                    if turn["status"] != "completed":
                        raise RuntimeError(
                            (turn.get("error") or {}).get("message") or "Codex 任务中断"
                        )
                    return
                if method == "error" and not params.get("willRetry"):
                    raise RuntimeError(params["error"]["message"])
                await self.notification(method, params)
            elif message.get("error"):
                raise RuntimeError(message["error"]["message"])
            elif request_id == 1:
                await self.start_thread(model)
            elif request_id == 2:
                await self.start_turn(message["result"], prompt, effort)
            elif request_id == 3:
                self.turn_id = message["result"]["turn"]["id"]

    async def close(self):
        if self.turn_id and self.process.returncode is None:
            with suppress(OSError, TimeoutError):
                await asyncio.wait_for(
                    self.send(
                        {
                            "method": "turn/interrupt",
                            "id": 4,
                            "params": {"threadId": self.thread_id, "turnId": self.turn_id},
                        }
                    ),
                    1,
                )
        self.process.stdin.close()
        try:
            await asyncio.wait_for(self.process.communicate(), 1)
        except (TimeoutError, OSError):
            if self.process.returncode is None:
                with suppress(ProcessLookupError):
                    self.process.kill()
            # On Windows a CLI helper may inherit stdout past the main process's
            # exit. The public StreamReader API has no close() for that pipe.
            if transport := getattr(self.process.stdout, "_transport", None):
                transport.close()
            await self.process.wait()


async def run_codex(
    *, root: str, prompt: str, model: str, effort: str, mode: str, emit, approve
) -> None:
    executable = shutil.which("codex")
    if not executable:
        raise RuntimeError("未找到 Codex CLI，请安装 codex 并登录，或切换模型提供商。")
    if mode not in _INSTRUCTIONS or effort not in ("", "low", "medium", "high", "xhigh"):
        raise RuntimeError("不支持的 Codex 工作模式或推理强度。")
    directory = Path(root).resolve()
    try:
        process = await asyncio.create_subprocess_exec(
            executable,
            "app-server",
            cwd=directory,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            limit=16 * 1024 * 1024,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        session = _Session(process, directory, mode, emit, approve)
        try:
            await session.run(prompt, model, effort)
        finally:
            await session.close()
    except TimeoutError as exc:
        raise RuntimeError("等待 Codex CLI 响应超时，请检查连接后重试。") from exc
    except (OSError, KeyError, ValueError, TypeError) as exc:
        raise RuntimeError(f"Codex CLI 通信失败，请检查 CLI 版本和配置。{exc}") from exc
