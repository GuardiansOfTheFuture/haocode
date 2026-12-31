"""Start HaoCode and its local API in the same process."""

import os
import socket
import threading
import time
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parent


class Desktop:
    def __init__(self):
        self._window = None

    def open_folder_dialog(self):
        import webview

        if not self._window:
            return None
        result = self._window.create_file_dialog(webview.FileDialog.FOLDER, allow_multiple=False)
        return result[0] if result else None


def main():
    import webview

    os.chdir(ROOT)
    if not (ROOT / "frontend/dist/index.html").is_file():
        raise SystemExit("请先执行 npm --prefix frontend ci 和 npm --prefix frontend run build")
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", 8000))
        except OSError as exc:
            raise SystemExit("本机 8000 端口已占用，请先关闭旧服务。") from exc
        server = uvicorn.Server(uvicorn.Config("agent.server:app", log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 45
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise SystemExit("HaoCode 后端未能启动，请检查启动日志。")
                time.sleep(0.08)
            api = Desktop()
            api._window = webview.create_window(
                "HaoCode",
                "http://127.0.0.1:8000",
                width=1400,
                height=900,
                min_size=(840, 580),
                text_select=True,
                js_api=api,
            )
            webview.start(
                private_mode=False, storage_path=str(Path.home() / ".haocode" / "webview")
            )
        finally:
            server.should_exit = True
            thread.join(timeout=10)


if __name__ == "__main__":
    main()
