"""Optional Chrome smoke test against the production build, an isolated repo and a fake LLM."""

import asyncio
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

import uvicorn
from langchain_core.messages import AIMessageChunk, ToolMessage
from playwright.sync_api import sync_playwright

from agent.core import orchestrator
from agent.core.config import AppConfig
from agent.server import FRONTEND, create_app


class DemoModel:
    def bind_tools(self, tools):
        self.can_edit = "write_file" in {t.name for t in tools}
        return self

    async def astream(self, messages):
        if self.can_edit and not isinstance(messages[-1], ToolMessage):
            yield AIMessageChunk(
                content="",
                tool_calls=[
                    {
                        "id": "call_1",
                        "name": "write_file",
                        "args": {"path": "hello.py", "content": "print('Hello')\n"},
                    }
                ],
            )
        else:
            await asyncio.sleep(0.15)
            yield AIMessageChunk(content="**已完成检查**\n\n")
            await asyncio.sleep(0.1)
            yield AIMessageChunk(content="请检查项目内的代码。")


def check(root, url):
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        page.set_default_timeout(10000)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(url)
        text = page.get_by_text
        page.locator(".context-line").get_by_text("main").wait_for()
        page.screenshot(path="output/home.png")
        page.set_viewport_size({"width": 390, "height": 844})
        page.screenshot(path="output/mobile.png")
        page.set_viewport_size({"width": 1400, "height": 900})
        page.locator(".starters button").nth(1).click()
        page.get_by_label("任务描述").fill("为项目添加一个 Python 启动示例")
        page.get_by_label("发送任务").click()
        text("执行计划", exact=True).click()
        text("允许一次").wait_for()
        assert not (root / "hello.py").exists()
        page.reload()
        text("允许一次").wait_for()
        page.get_by_label("任务描述").fill("/ask")
        page.keyboard.press("Enter")
        page.get_by_label("任务描述").fill("再解释一下示例")
        page.keyboard.press("Enter")
        page.locator(".pending").get_by_text("排队中").wait_for()
        text("允许一次").click()
        page.locator(".prose").nth(2).wait_for()
        assert (root / "hello.py").read_text().strip() == "print('Hello')"
        page.get_by_title("Git 分支与变更").click()
        page.locator(".git-panel").get_by_text("hello.py", exact=True).first.wait_for()
        page.locator(".git-panel .patch .code").wait_for()
        page.screenshot(path="output/review.png")
        page.locator(".panel-head").get_by_text("文件").click()
        page.locator(".workspace-panel").get_by_text("hello.py", exact=True).first.click()
        page.get_by_text("附加文件", exact=True).click()
        page.locator(".attachments").get_by_text("hello.py").wait_for()
        page.get_by_title("关闭面板", exact=True).click()
        page.get_by_title("从这里分叉会话").first.click()
        page.locator(".title-text").filter(has_text="分支").wait_for()
        page.locator(".sidebar").get_by_text("搜索会话").click()
        page.get_by_placeholder("搜索标题或对话内容").fill("已完成检查")
        page.locator("dialog .list button").first.wait_for()
        page.keyboard.press("Escape")
        text("自动化", exact=True).click()
        text("新建自动化").click()
        page.locator("dialog input").first.fill("自动审查")
        page.locator("dialog textarea").fill("审查代码")
        text("创建自动化").click()
        text("暂停", exact=True).click()
        text("恢复", exact=True).wait_for()
        page.keyboard.press("Escape")
        page.locator(".sidebar").get_by_text("设置", exact=True).click()
        page.get_by_text("深色", exact=True).click()
        page.get_by_text("保存设置", exact=True).click()
        page.locator(".toolbar button[title^=终端]").click()
        page.locator(".xterm").wait_for()
        page.locator(".xterm-helper-textarea").focus()
        page.keyboard.type("echo HAOCODE_SHELL_OK")
        page.keyboard.press("Enter")
        page.locator(".xterm-rows").get_by_text("HAOCODE_SHELL_OK", exact=False).first.wait_for()
        page.screenshot(path="output/terminal.png")
        browser.close()
        assert not errors, errors


def main():
    assert (FRONTEND / "index.html").exists(), "Build the frontend first"
    Path("output").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        root = Path(tmp) / "haocode"
        root.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
        config = AppConfig(
            _env_file=None,
            project_root=str(root),
            sqlite_path=str(Path(tmp) / "db"),
            default_provider="ollama",
            default_model="qwen2",
        )
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(create_app(config), log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        with patch.object(orchestrator, "create_llm", lambda _: DemoModel()):
            thread.start()
            try:
                while not server.started and thread.is_alive():
                    time.sleep(0.02)
                check(root, "http://127.0.0.1:" + str(sock.getsockname()[1]))
                print("HaoCode browser smoke test passed")
            finally:
                server.should_exit = True
                thread.join(timeout=10)


if __name__ == "__main__":
    main()
