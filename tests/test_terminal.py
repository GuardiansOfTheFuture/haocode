import asyncio
import os
import threading

import pytest
from fastapi import WebSocketDisconnect

from agent import terminal


class FakeSocket:
    def __init__(self, *events):
        self.events = iter(events)
        self.output = ""
        self.closed = False

    async def receive_json(self):
        event = next(self.events, None)
        if event is None:
            raise WebSocketDisconnect
        return event

    async def send_text(self, text):
        self.output += text

    async def close(self, **_):
        self.closed = True


def test_terminal_disconnect_reaps_shell(monkeypatch, tmp_path):
    class Shell:
        def __init__(self):
            self.closed = threading.Event()
            self.writes = []
            self.sizes = []

        def fileno(self):
            return -1

        def read(self, _):
            self.closed.wait(2)
            raise EOFError

        def write(self, data):
            self.writes.append(data)

        def setwinsize(self, rows, cols):
            self.sizes.append((rows, cols))

        def close(self, force):
            assert force
            self.closed.set()

    shell = Shell()
    monkeypatch.setattr(terminal, "_spawn", lambda _: shell)
    monkeypatch.setattr(terminal, "_wait_readable", lambda _: asyncio.Event().wait())
    socket = FakeSocket(
        {"type": "resize", "cols": 120, "rows": 36},
        {"type": "resize", "cols": 0, "rows": 36},
        {"type": "resize", "cols": "120", "rows": 36},
        {"type": "input", "data": "echo hello\r"},
        {"type": "input", "data": "\x03"},
    )
    asyncio.run(terminal.serve_terminal(socket, str(tmp_path)))
    assert socket.closed and shell.closed.is_set()
    assert shell.writes == ["echo hello\r", "\x03"]
    assert shell.sizes == [(36, 120)]


def test_terminal_spawn_failure(monkeypatch, tmp_path):
    monkeypatch.setenv("AGENT_SHELL", str(tmp_path / "not-a-shell"))
    socket = FakeSocket()
    asyncio.run(terminal.serve_terminal(socket, str(tmp_path)))
    assert socket.closed and "无法启动终端" in socket.output


@pytest.mark.skipif(os.name not in {"nt", "posix"}, reason="requires a terminal")
def test_terminal_real_shell_exit(tmp_path, monkeypatch):
    if os.name == "posix":
        monkeypatch.setenv("SHELL", "/bin/sh")
    (tmp_path / "marker.txt").write_text("HAOCODE_PTY_OK\n")
    command = "type" if os.name == "nt" else "cat"

    class InteractiveSocket(FakeSocket):
        async def receive_json(self):
            event = next(self.events, None)
            if event is None:
                await asyncio.Event().wait()
            return event

    socket = InteractiveSocket({"type": "input", "data": f"{command} marker.txt\rexit\r"})
    asyncio.run(asyncio.wait_for(terminal.serve_terminal(socket, str(tmp_path)), timeout=8))
    assert socket.closed
    assert "HAOCODE_PTY_OK" in socket.output
