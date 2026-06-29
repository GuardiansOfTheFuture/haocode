"""Launch AI Coding Agent with native window (pywebview)."""
# 使用 pywebview 启动 AI 编程助手的原生窗口

import sys  # 导入系统模块，用于访问系统特定参数和函数
import os  # 导入操作系统模块，用于文件路径操作和环境变量
import threading  # 导入线程模块，用于多线程编程
import time  # 导入时间模块，用于延时操作

# 获取当前脚本所在目录的绝对路径作为项目根目录
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
# 将当前工作目录切换到项目根目录
os.chdir(PROJECT_ROOT)
# 将 src 目录添加到 Python 模块搜索路径中
sys.path.insert(0, os.path.join(PROJECT_ROOT, "src"))


def start_server():
    """Start FastAPI server in background thread."""
    # 在后台线程中启动 FastAPI 服务器
    import uvicorn  # 导入 ASGI 服务器 uvicorn
    # 启动 FastAPI 应用，绑定到本地 8000 端口，日志级别设为 warning
    uvicorn.run("agent.server:app", host="127.0.0.1", port=8000, log_level="warning")


def main():
    """主函数，程序入口点"""
    # 创建后台线程启动服务器，daemon=True 表示主线程退出时该线程也会退出
    server_thread = threading.Thread(target=start_server, daemon=True)
    # 启动服务器线程
    server_thread.start()

    # 等待 2 秒，确保服务器有足够时间启动完成
    time.sleep(2)

    # 导入 pywebview 模块，用于创建原生桌面窗口
    import webview
    # 创建一个原生桌面窗口，加载本地 FastAPI 服务器的网页
    webview.create_window(
        "AI Coding Agent",  # 窗口标题
        "http://127.0.0.1:8000",  # 加载的网页地址（本地服务器）
        width=1400,  # 窗口宽度（像素）
        height=900,  # 窗口高度（像素）
        min_size=(1000, 700),  # 窗口最小尺寸限制
    )
    # 启动 pywebview 事件循环（会阻塞直到窗口关闭）
    webview.start()


# 当脚本直接运行时（而非被导入时）执行主函数
if __name__ == "__main__":
    main()
