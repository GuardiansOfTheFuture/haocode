"""使用本地窗口（pywebview）启动 AI 编程代理。"""

import sys
import os
import threading
import time

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(PROJECT_ROOT)
sys.path.insert(0, os.path.join(PROJECT_ROOT, "src"))


def start_server():
    """在后台线程中启动 FastAPI 服务器。"""
    import uvicorn
    uvicorn.run("agent.server:app", host="127.0.0.1", port=8000, log_level="warning")


def main():
    # 启动后端服务器
    server_thread = threading.Thread(target=start_server, daemon=True)
    server_thread.start()

    # 等待服务器就绪
    time.sleep(2)

    # 打开本地窗口
    import webview
    webview.create_window(
        "AI Coding Agent",
        "http://127.0.0.1:8000",
        width=1400,
        height=900,
        min_size=(1000, 700),
    )
    webview.start()


if __name__ == "__main__":
    main()