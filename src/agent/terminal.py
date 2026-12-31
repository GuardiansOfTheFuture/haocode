"""Interactive, project-scoped PTY for an already authenticated local WebSocket."""

import asyncio
import codecs
import logging
import os
from contextlib import suppress

from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)


def _spawn(root: str):
    env = {key: value for key, value in os.environ.items() if not key.startswith("AGENT_")}
    env["TERM"] = "xterm-256color"
    custom = os.getenv("AGENT_SHELL")
    if os.name == "nt":
        from winpty import PtyProcess

        argv = [custom] if custom else [os.environ["COMSPEC"], "/D"]
        return PtyProcess.spawn(argv, cwd=root, env=env)

    from ptyprocess import PtyProcessUnicode

    shell = custom or env.get("SHELL") or "/bin/sh"
    process = PtyProcessUnicode.spawn([shell], cwd=root, env=env)
    # A multibyte character may span two reads. Keep the shell alive on malformed output.
    process.decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    return process


async def _input(socket: WebSocket, process):
    while True:
        event = await socket.receive_json()
        if not isinstance(event, dict):
            continue
        if event.get("type") == "resize":
            rows, cols = event.get("rows"), event.get("cols")
            if type(rows) is int and type(cols) is int and 1 <= rows <= 500 and 1 <= cols <= 1000:
                await asyncio.to_thread(process.setwinsize, rows, cols)
        elif event.get("type") == "input":
            data = event.get("data")
            if isinstance(data, str) and data:
                await asyncio.to_thread(process.write, data)


async def _wait_readable(fd: int):
    # Unix PtyProcess wraps a buffered descriptor. A blocking read in another thread
    # would hold its lock forever on disconnect while close() waits for that lock.
    loop = asyncio.get_running_loop()
    ready = asyncio.Event()
    loop.add_reader(fd, ready.set)
    try:
        await ready.wait()
    finally:
        loop.remove_reader(fd)


async def _output(socket: WebSocket, process):
    while True:
        if os.name == "nt":
            text = await asyncio.to_thread(process.read, 16384)
        else:
            await _wait_readable(process.fileno())
            text = process.read(16384)
        if text:
            await socket.send_text(text)


async def serve_terminal(websocket: WebSocket, root: str):
    """Run both directions concurrently. Either EOF or disconnect ends the shell."""
    try:
        process = await asyncio.to_thread(_spawn, root)
    except Exception as error:
        await websocket.send_text(f"无法启动终端：{error}\r\n")
        await websocket.close(code=1011)
        return

    streams = [asyncio.create_task(fn(websocket, process)) for fn in (_input, _output)]
    try:
        done, _ = await asyncio.wait(streams, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    except (EOFError, WebSocketDisconnect):
        pass
    except (OSError, ValueError) as error:
        logger.info("Terminal disconnected: %s", error)
    finally:
        for task in streams:
            task.cancel()
        await asyncio.gather(*streams, return_exceptions=True)
        try:
            await asyncio.to_thread(process.close, force=True)
        except OSError:
            logger.exception("Could not close terminal")
        with suppress(RuntimeError, WebSocketDisconnect, OSError):
            await websocket.close()
