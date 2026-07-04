"""Launch AI coding assistant with native window using pywebview."""

import sys
import os
import threading
import time

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(PROJECT_ROOT)
sys.path.insert(0, os.path.join(PROJECT_ROOT, "src"))


def start_server():
    """Start FastAPI server in a background thread."""
    import uvicorn
    uvicorn.run("agent.server:app", host="127.0.0.1", port=8000, log_level="warning")


def main():
    # Start backend server
    server_thread = threading.Thread(target=start_server, daemon=True)
    server_thread.start()

    # Wait for server to be ready
    time.sleep(2)

    # Open native window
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