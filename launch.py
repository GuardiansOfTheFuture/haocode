"""Launch AI Coding Agent with native window (pywebview)."""
# Launch AI Coding Agent native window using pywebview

import sys  # Import system module for accessing system-specific parameters and functions
import os  # Import OS module for file path operations and environment variables
import threading  # Import threading module for multi-threading
import time  # Import time module for delay operations

# Get the absolute path of the directory containing this script as the project root
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
# Change the current working directory to the project root
os.chdir(PROJECT_ROOT)
# Add the src directory to the Python module search path
sys.path.insert(0, os.path.join(PROJECT_ROOT, "src"))


class WebviewAPI:
    """pywebview JavaScript API - 暴露给前端调用的方法"""

    def __init__(self):
        self._window = None

    def set_window(self, window):
        """设置窗口引用"""
        self._window = window

    def open_folder_dialog(self):
        """打开文件夹选择对话框"""
        if not self._window:
            return None
        try:
            result = self._window.create_file_dialog(
                webview.FOLDER_DIALOG,
                allow_multiple=False,
                directory=PROJECT_ROOT
            )
            if result and len(result) > 0:
                return result[0]
        except Exception as e:
            print(f"[pywebview] 文件对话框错误: {e}")
        return None

    def open_file_dialog(self):
        """打开文件选择对话框"""
        if not self._window:
            return None
        try:
            result = self._window.create_file_dialog(
                webview.OPEN_DIALOG,
                allow_multiple=False,
                directory=PROJECT_ROOT
            )
            if result and len(result) > 0:
                return result[0]
        except Exception as e:
            print(f"[pywebview] 文件对话框错误: {e}")
        return None


# 全局 API 实例
api = WebviewAPI()


def start_server():
    """Start FastAPI server in background thread."""
    # Start FastAPI server in a background thread
    import uvicorn  # Import ASGI server uvicorn
    # Start the FastAPI app, bound to localhost port 8000, with warning log level
    uvicorn.run("agent.server:app", host="127.0.0.1", port=8000, log_level="warning")


def main():
    """Main function, program entry point."""
    global webview
    import webview

    # Create a background thread to start the server, daemon=True means it will exit when the main thread exits
    server_thread = threading.Thread(target=start_server, daemon=True)
    # Start the server thread
    server_thread.start()

    # Wait 2 seconds to ensure the server has enough time to start
    time.sleep(2)

    # Create a native desktop window that loads the local FastAPI server webpage
    window = webview.create_window(
        "HaoCode AI Coding Agent",  # Window title
        "http://127.0.0.1:8000",  # URL to load (local server)
        width=1400,  # Window width (pixels)
        height=900,  # Window height (pixels)
        min_size=(1000, 700),  # Minimum window size limit
        js_api=api,  # 暴露 Python API 给 JavaScript
    )
    api.set_window(window)

    # Start the pywebview event loop (blocks until window is closed)
    webview.start()


# Execute main function when the script is run directly (not imported)
if __name__ == "__main__":
    main()