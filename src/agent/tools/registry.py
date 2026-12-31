"""Project tools. The orchestrator restricts the tool set and approves mutations."""

import asyncio
import os
import signal
import subprocess

from langchain_core.tools import tool

from ..file_ops import write_file as save
from ..workspace import listing, search, sensitive, text_file

WRITES = {"write_file", "replace_in_file"}


def preview(root, name, args):
    path = args["path"]
    if sensitive(path):
        raise ValueError("不能通过助手直接写入凭证或本地数据库")
    from ..file_ops import resolve_within_root

    file = resolve_within_root(root, path)
    before = text_file(root, path) if file.exists() else None
    if name == "write_file":
        return before, args["content"]
    old, count = args["old_text"], args.get("count", 0)
    if not old or not before or old not in before or count < 0:
        raise ValueError("找不到待替换文本，建议重新读取文件")
    return before, before.replace(old, args["new_text"], count or -1)


async def command_output(root, command, timeout):
    process = await asyncio.create_subprocess_shell(
        command,
        cwd=root,
        stdin=asyncio.subprocess.DEVNULL,
        env={k: v for k, v in os.environ.items() if not k.startswith("AGENT_")},
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        start_new_session=os.name != "nt",
    )

    async def read():
        output = bytearray()
        while chunk := await process.stdout.read(16384):
            output.extend(chunk[: max(0, 24000 - len(output))])
        await process.wait()
        return f"exit {process.returncode}\n" + output.decode("utf-8", errors="replace")

    try:
        return await asyncio.wait_for(read(), timeout=max(1, min(120, timeout)))
    except TimeoutError:
        return "Error: 命令执行超时"
    finally:
        if process.returncode is None:
            try:
                if os.name == "nt":
                    await asyncio.to_thread(
                        subprocess.run,
                        ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                        capture_output=True,
                    )
                else:
                    os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            await process.wait()


class ToolRegistry:
    def __init__(self, project_root: str):
        @tool
        def read_file(path: str, start_line: int | None = None, end_line: int | None = None) -> str:
            """Read a project text file, optionally within a 1-based line range."""
            if sensitive(path):
                return "Error: credential or database file"
            try:
                data = text_file(project_root, path)
                if start_line or end_line:
                    data = "\n".join(data.splitlines()[(start_line or 1) - 1 : end_line])
                return data[:50000]
            except (OSError, ValueError) as exc:
                return f"Error: {exc}"

        @tool
        def list_directory(path: str = ".") -> str:
            """List files and directories in a project-relative folder."""
            return "\n".join(
                item["name"] + ("/" if item["is_dir"] else "")
                for item in listing(project_root, path)
            )[:16000]

        @tool
        def search_files(pattern: str, path: str = ".", file_pattern: str = "*") -> str:
            """Find literal text in project files, optionally using a filename glob."""
            matches = search(project_root, pattern, path, file_pattern)
            return (
                "\n".join(f"{r['path']}:{r['line']}: {r['text']}" for r in matches)
                or "No matches found"
            )

        @tool
        def write_file(path: str, content: str) -> str:
            """Create or overwrite a project-relative UTF-8 file, subject to approval."""
            _, after = preview(project_root, "write_file", dict(path=path, content=content))
            save(project_root, path, after)
            return f"Successfully wrote {len(content)} characters to {path}"

        @tool
        def replace_in_file(path: str, old_text: str, new_text: str, count: int = 0) -> str:
            """Replace exact text in a file. A count of zero replaces all matches."""
            before, after = preview(
                project_root,
                "replace_in_file",
                dict(path=path, old_text=old_text, new_text=new_text, count=count),
            )
            save(project_root, path, after)
            n = before.count(old_text)
            return f"Replaced {min(count or n, n)} occurrence(s) in {path}"

        @tool
        async def execute_command(command: str, timeout: int = 30) -> str:
            """Run a shell command in the project directory after explicit user approval."""
            return await command_output(project_root, command, timeout)

        self.tools = {
            t.name: t
            for t in (
                read_file,
                list_directory,
                search_files,
                write_file,
                replace_in_file,
                execute_command,
            )
        }

    def get_tools(self):
        return list(self.tools.values())
