"""FastAPI backend server with ReAct Agent Engine."""

import asyncio
import json
import logging
import platform
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .core.agent_engine import AgentCallback
from .core.config import AppConfig
from .core.llm import create_llm
from .core.orchestrator import Orchestrator
from .core.task_planner import TaskPlanner
from .tools.registry import ToolRegistry

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler("agent.log", mode="a", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)

logger.info("=" * 60)
logger.info("Starting AI Coding Agent Server")
logger.info("=" * 60)

# Initialize
config = AppConfig()
config.project_root = str(Path(config.project_root).resolve())
logger.info(f"Config loaded: provider={config.default_provider}, model={config.default_model}")
logger.info(f"Project root: {config.project_root}")

# Create components
logger.info("Creating LLM...")
llm = create_llm(config)
logger.info(f"LLM created: {type(llm).__name__}")

# 共享 PPT 状态 - Agent 工具和 REST API 共用
current_ppt = {"data": None, "file_path": None}
ppt_lock = asyncio.Lock()  # PPT 状态锁，防止并发竞争

logger.info("Creating ToolRegistry...")
tool_registry = ToolRegistry(config.project_root, shared_ppt_state=current_ppt, llm=llm)
tools = tool_registry.get_tools()
tools_dict = tool_registry.tools  # dict[name, tool]

logger.info("Creating Orchestrator...")
orchestrator = Orchestrator(llm, tools_dict, config)

logger.info("Creating TaskPlanner...")
task_planner = TaskPlanner(llm)

logger.info("All components initialized successfully")

# FastAPI app
app = FastAPI(title="AI Coding Agent")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# === Models ===

class ChatRequest(BaseModel):
    message: str


class FileWriteRequest(BaseModel):
    path: str
    content: str


class RenameRequest(BaseModel):
    old_path: str
    new_path: str


class TaskPlanRequest(BaseModel):
    message: str


class OpenProjectRequest(BaseModel):
    path: str


class PPTGenerateRequest(BaseModel):
    topic: str
    num_slides: int = 8
    style: str = "professional"
    template: str = "default"
    language: str = "zh"


class PPTUpdateRequest(BaseModel):
    slide_index: int
    title: str | None = None
    content: list[str] | None = None
    notes: str | None = None


class PPTReorderRequest(BaseModel):
    new_order: list[int]


# === Helper Functions ===

def validate_path(path: str) -> Path:
    """验证并解析路径，防止路径遍历攻击"""
    root = Path(config.project_root).resolve()
    p = Path(path)
    
    # 拒绝绝对路径
    if p.is_absolute():
        raise ValueError(f"安全错误: 绝对路径不允许访问: {path}")
    
    # 解析并规范化路径
    resolved = (root / p).resolve()
    
    # 检查是否在项目根目录内
    if not resolved.is_relative_to(root):
        raise ValueError(f"安全错误: 路径遍历不允许: {path}")
    
    return resolved


# === API Routes ===

@app.get("/api/config")
async def get_config():
    return {
        "provider": config.default_provider,
        "model": config.default_model,
        "project_root": config.project_root,
    }


@app.get("/api/files")
async def list_files(path: str = "."):
    try:
        full_path = validate_path(path)
    except ValueError as e:
        return {"error": str(e)}

    if not full_path.exists():
        return {"error": "Path not found"}

    # 隐藏文件/目录过滤集合
    HIDDEN_NAMES = {
        '__pycache__', '.git', '.venv', 'node_modules', '.idea', '.vscode',
        'egg-info', '.mimocode', '.cache', '.tmp', '.temp', 'dist', 'build',
        '.pytest_cache', '.mypy_cache', '.tox', '.eggs', '.nyc_output',
        'coverage', '.next', '.nuxt', '.output', '.sass-cache',
    }

    entries = []
    for item in sorted(full_path.iterdir()):
        # 过滤以 . 开头的隐藏文件/目录
        if item.name.startswith("."):
            continue
        # 过滤特定目录
        if item.name in HIDDEN_NAMES:
            continue
        # 过滤 egg-info 目录
        if item.name.endswith('.egg-info'):
            continue
        # 过滤常见的隐藏文件
        if item.name in ('Thumbs.db', 'Desktop.ini', '.DS_Store'):
            continue
        entries.append({
            "name": item.name,
            "path": str(item.relative_to(config.project_root)).replace("\\", "/"),
            "is_dir": item.is_dir(),
            "size": item.stat().st_size if item.is_file() else 0,
        })
    return {"entries": entries}


@app.get("/api/file")
async def read_file(path: str):
    try:
        full_path = validate_path(path)
    except ValueError as e:
        return {"error": str(e)}
    
    if not full_path.exists() or not full_path.is_file():
        return {"error": "File not found"}
    try:
        content = full_path.read_text(encoding="utf-8", errors="replace")
        return {"path": path, "content": content}
    except Exception as e:
        return {"error": str(e)}


@app.post("/api/file")
async def write_file(req: FileWriteRequest):
    try:
        full_path = validate_path(req.path)
    except ValueError as e:
        return {"error": str(e)}
    
    try:
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(req.content, encoding="utf-8")
        return {"success": True, "path": req.path}
    except Exception as e:
        return {"error": str(e)}


@app.post("/api/rename")
async def rename_file(req: RenameRequest):
    try:
        old = validate_path(req.old_path)
        new = validate_path(req.new_path)
    except ValueError as e:
        return {"error": str(e)}
    
    try:
        old.rename(new)
        return {"success": True}
    except Exception as e:
        return {"error": str(e)}


@app.delete("/api/file")
async def delete_file(path: str):
    try:
        full_path = validate_path(path)
    except ValueError as e:
        return {"error": str(e)}

    try:
        if full_path.is_dir():
            import shutil
            shutil.rmtree(full_path)
        else:
            full_path.unlink()
        return {"success": True}
    except Exception as e:
        return {"error": str(e)}


@app.post("/api/project/open")
async def open_project(req: OpenProjectRequest):
    """切换项目根目录"""
    global tool_registry, tools, tools_dict, orchestrator

    path = Path(req.path).resolve()

    # 验证路径
    if not path.exists():
        return {"error": "路径不存在"}
    if not path.is_dir():
        return {"error": "不是有效的目录"}

    # 更新配置
    old_root = config.project_root
    config.project_root = str(path)

    # 重新初始化 ToolRegistry 和 Orchestrator
    try:
        tool_registry = ToolRegistry(config.project_root)
        tools = tool_registry.get_tools()
        tools_dict = tool_registry.tools
        orchestrator = Orchestrator(llm, tools_dict, config)
        logger.info(f"[API] 项目切换: {old_root} -> {config.project_root}")
    except Exception as e:
        # 回滚
        config.project_root = old_root
        logger.error(f"[API] 项目切换失败: {e}")
        return {"error": f"切换失败: {str(e)}"}

    return {
        "success": True,
        "project_root": config.project_root,
        "project_name": path.name
    }


@app.post("/api/task/plan")
async def plan_task(req: TaskPlanRequest):
    """任务规划 API"""
    logger.info(f"[API] Task plan request: {req.message[:100]}...")
    try:
        steps = await task_planner.decompose(req.message)
        return {"steps": [s.to_dict() for s in steps]}
    except Exception as e:
        logger.error(f"[API] Task plan error: {e}")
        return {"error": str(e)}


# === PPT API ===


@app.get("/api/ppt/state")
async def get_ppt_state():
    """获取当前 PPT 状态"""
    if not current_ppt["data"]:
        return {"ppt": None}
    
    ppt_data = current_ppt["data"]
    return {
        "ppt": {
            "title": ppt_data.title,
            "subtitle": ppt_data.subtitle,
            "author": ppt_data.author,
            "template": ppt_data.template,
            "slides": [
                {
                    "title": s.title,
                    "subtitle": s.subtitle,
                    "content": s.content,
                    "layout": s.layout,
                    "notes": s.notes
                }
                for s in ppt_data.slides
            ]
        }
    }


@app.get("/api/ppt/templates")
async def get_ppt_templates():
    """获取可用的 PPT 模板"""
    from .tools.ppt_tools import PPT_TEMPLATES, get_templates
    templates = get_templates()
    return {
        "templates": [
            {"id": k, "name": v, "colors": PPT_TEMPLATES[k]}
            for k, v in templates.items()
        ]
    }


@app.post("/api/ppt/generate")
async def generate_ppt(req: PPTGenerateRequest):
    """生成 PPT 内容 (使用 LLM)"""

    from .tools.ppt_tools import generate_ppt_content_with_llm
    
    logger.info(f"[API] PPT 生成请求: topic={req.topic}")
    
    try:
        # 使用 LLM 生成 PPT 数据
        ppt_data = await generate_ppt_content_with_llm(
            topic=req.topic,
            num_slides=req.num_slides,
            style=req.style,
            language=req.language,
            llm=llm,  # 传入全局 LLM 实例
            template=req.template
        )
        
        # 转换为可序列化的格式
        ppt_json = {
            "title": ppt_data.title,
            "subtitle": ppt_data.subtitle,
            "author": ppt_data.author,
            "template": req.template,
            "slides": [
                {
                    "title": s.title,
                    "subtitle": s.subtitle,
                    "content": s.content,
                    "layout": s.layout,
                    "notes": s.notes
                }
                for s in ppt_data.slides
            ]
        }
        
        # 存储当前 PPT 数据
        current_ppt["data"] = ppt_data
        current_ppt["data"].template = req.template
        
        logger.info(f"[API] PPT 生成成功: {len(ppt_data.slides)} 张幻灯片")
        return {"success": True, "ppt": ppt_json}
    except Exception as e:
        logger.error(f"[API] PPT 生成失败: {e}", exc_info=True)
        return {"error": str(e)}


@app.post("/api/ppt/export")
async def export_ppt():
    """导出 PPT 文件"""
    import uuid

    from .tools.ppt_tools import create_ppt_file
    
    if not current_ppt["data"]:
        return {"error": "没有 PPT 数据，请先生成"}
    
    try:
        # 生成唯一文件名
        filename = f"ppt_{uuid.uuid4().hex[:8]}.pptx"
        output_dir = Path(config.project_root) / "output" / "ppt"
        output_path = output_dir / filename
        
        # 创建 PPT 文件
        file_path = create_ppt_file(
            current_ppt["data"],
            str(output_path),
            template=current_ppt["data"].template
        )
        
        current_ppt["file_path"] = file_path
        
        return {
            "success": True,
            "file_path": file_path,
            "filename": filename,
            "download_url": f"/api/ppt/download/{filename}"
        }
    except Exception as e:
        logger.error(f"[API] PPT 导出失败: {e}")
        return {"error": str(e)}


@app.get("/api/ppt/download/{filename}")
async def download_ppt(filename: str):
    """下载 PPT 文件"""
    from fastapi.responses import FileResponse

    # 防止路径遍历攻击
    if '..' in filename or '/' in filename or '\\' in filename:
        return {"error": "无效的文件名"}

    file_path = Path(config.project_root) / "output" / "ppt" / filename

    # 验证文件路径在允许的目录内
    try:
        resolved = file_path.resolve()
        expected_dir = (Path(config.project_root) / "output" / "ppt").resolve()
        if not str(resolved).startswith(str(expected_dir)):
            return {"error": "无效的文件路径"}
    except (ValueError, OSError):
        return {"error": "无效的文件路径"}

    if not file_path.exists():
        return {"error": "文件不存在"}

    return FileResponse(
        path=str(file_path),
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation"
    )


@app.post("/api/ppt/update")
async def update_ppt_slide(req: PPTUpdateRequest):
    """更新幻灯片内容"""
    from .tools.ppt_tools import update_slide_content
    
    if not current_ppt["data"]:
        return {"error": "没有 PPT 数据，请先生成"}
    
    try:
        updates = {}
        if req.title is not None:
            updates["title"] = req.title
        if req.content is not None:
            updates["content"] = req.content
        if req.notes is not None:
            updates["notes"] = req.notes
        
        ppt_data = update_slide_content(current_ppt["data"], req.slide_index, updates)
        current_ppt["data"] = ppt_data
        
        # 返回更新后的幻灯片
        slide = ppt_data.slides[req.slide_index]
        return {
            "success": True,
            "slide": {
                "title": slide.title,
                "content": slide.content,
                "layout": slide.layout,
                "notes": slide.notes
            }
        }
    except Exception as e:
        logger.error(f"[API] PPT 更新失败: {e}")
        return {"error": str(e)}


@app.post("/api/ppt/add-slide")
async def add_ppt_slide(index: int = 0):
    """添加新幻灯片"""
    from .tools.ppt_tools import SlideContent, add_slide
    
    if not current_ppt["data"]:
        return {"error": "没有 PPT 数据，请先生成"}
    
    try:
        new_slide = SlideContent(
            title="新幻灯片",
            content=["• 要点一", "• 要点二", "• 要点三"],
            layout="title_and_content"
        )
        ppt_data = add_slide(current_ppt["data"], index, new_slide)
        current_ppt["data"] = ppt_data
        
        return {
            "success": True,
            "total_slides": len(ppt_data.slides),
            "slide_index": index
        }
    except Exception as e:
        return {"error": str(e)}


@app.post("/api/ppt/remove-slide")
async def remove_ppt_slide(index: int = 0):
    """删除幻灯片"""
    from .tools.ppt_tools import remove_slide
    
    if not current_ppt["data"]:
        return {"error": "没有 PPT 数据，请先生成"}
    
    if len(current_ppt["data"].slides) <= 1:
        return {"error": "至少保留一张幻灯片"}
    
    try:
        ppt_data = remove_slide(current_ppt["data"], index)
        current_ppt["data"] = ppt_data
        
        return {
            "success": True,
            "total_slides": len(ppt_data.slides)
        }
    except Exception as e:
        return {"error": str(e)}


@app.post("/api/ppt/reorder")
async def reorder_ppt_slides(req: PPTReorderRequest):
    """重新排序幻灯片"""
    from .tools.ppt_tools import reorder_slides
    
    if not current_ppt["data"]:
        return {"error": "没有 PPT 数据，请先生成"}
    
    try:
        ppt_data = reorder_slides(current_ppt["data"], req.new_order)
        current_ppt["data"] = ppt_data
        
        return {
            "success": True,
            "slides": [
                {"title": s.title, "content": s.content}
                for s in ppt_data.slides
            ]
        }
    except Exception as e:
        return {"error": str(e)}


# === WebSocket Chat ===

@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    """WebSocket Chat - ReAct Agent 流式交互"""
    await websocket.accept()
    logger.info("[WS] Chat client connected")

    try:
        while True:
            data = await websocket.receive_text()

            # 解析 JSON，防止格式错误导致 WebSocket 断开
            try:
                req = json.loads(data)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "message": "Invalid JSON format"})
                continue

            message = req.get("message", "")
            context_file = req.get("contextFile", "")
            context_content = req.get("contextContent", "")
            context_start_line = req.get("contextStartLine", 0)
            context_end_line = req.get("contextEndLine", 0)
            context_selected_code = req.get("contextSelectedCode", "")

            if not message or not message.strip():
                continue

            logger.info(f"[WS] Received message: {message[:100]}...")
            if context_file:
                logger.info(f"[WS] Context file: {context_file} lines {context_start_line}-{context_end_line} ({len(context_content)} chars)")

            # 创建回调
            class WebSocketCallback(AgentCallback):
                async def on_token(self, token: str):
                    await websocket.send_json({"type": "token", "content": token})

                async def on_thinking(self, thought: str):
                    await websocket.send_json({"type": "thinking", "content": thought})

                async def on_tool_start(self, name: str, args: dict):
                    await websocket.send_json({"type": "tool_start", "name": name, "args": args})

                async def on_tool_end(self, name: str, result: str, duration: float):
                    await websocket.send_json({
                        "type": "tool_end",
                        "name": name,
                        "result": result[:5000] if len(result) > 5000 else result,
                        "duration": duration,
                    })

                async def on_diff(self, file: str, original: str, modified: str):
                    await websocket.send_json({
                        "type": "diff",
                        "file": file,
                        "original": original,
                        "modified": modified,
                    })

                async def on_error(self, error: str):
                    await websocket.send_json({"type": "error", "message": error})

                async def on_done(self):
                    await websocket.send_json({"type": "done"})

                async def on_ppt_preview(self, ppt_data: dict):
                    await websocket.send_json({"type": "ppt_preview", "ppt": ppt_data})

            callback = WebSocketCallback()

            # Heartbeat task — sends periodic pings during long operations
            async def heartbeat():
                while True:
                    await asyncio.sleep(3)
                    try:
                        await websocket.send_json({"type": "heartbeat"})
                    except Exception:
                        break

            heartbeat_task = asyncio.create_task(heartbeat())

            # 运行 Orchestrator
            try:
                await orchestrator.run(
                    message, callback,
                    context_file=context_file,
                    context_content=context_content,
                    context_start_line=context_start_line,
                    context_end_line=context_end_line,
                    context_selected_code=context_selected_code,
                )
            except Exception as e:
                logger.error(f"[WS] Agent error: {e}", exc_info=True)
                await websocket.send_json({"type": "error", "message": str(e)})
                await websocket.send_json({"type": "done"})
            finally:
                heartbeat_task.cancel()

    except WebSocketDisconnect:
        logger.info("[WS] Chat client disconnected")
    except Exception as e:
        logger.error(f"[WS] Chat error: {e}", exc_info=True)


# === WebSocket Terminal ===

@app.websocket("/ws/terminal")
async def terminal_ws(websocket: WebSocket):
    """WebSocket Terminal"""
    await websocket.accept()
    logger.info("[WS] Terminal client connected")

    shell = "cmd.exe" if platform.system() == "Windows" else "bash"
    process = None

    try:
        process = await asyncio.create_subprocess_shell(
            shell,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=config.project_root,
        )
        logger.info(f"[WS] Terminal process started: {shell}")

        async def read_output():
            """从进程读取输出并发送到 WebSocket"""
            while True:
                if process.stdout is None:
                    break
                try:
                    data = await asyncio.wait_for(process.stdout.read(1024), timeout=0.1)
                    if not data:
                        break
                    await websocket.send_text(data.decode("utf-8", errors="replace"))
                except asyncio.TimeoutError:
                    continue
                except Exception:
                    break

        async def read_input():
            """从 WebSocket 读取输入并发送到进程"""
            while True:
                try:
                    msg = await websocket.receive_text()
                    
                    # 尝试解析 JSON 消息（可能是 resize 事件）
                    try:
                        data = json.loads(msg)
                        if isinstance(data, dict) and data.get('type') == 'resize':
                            cols = data.get('cols', 80)
                            rows = data.get('rows', 24)
                            # 在 Windows 上通过 conpty 处理，Linux/Mac 通过 ioctl
                            if platform.system() != 'Windows' and process.stdin is not None:
                                import fcntl
                                import struct
                                import termios
                                s = struct.pack('HHHH', rows, cols, 0, 0)
                                try:
                                    fcntl.ioctl(process.stdin.fileno(), termios.TIOCSWINSZ, s)
                                except Exception as e:
                                    logger.warning(f"[WS] Terminal resize failed: {e}")
                            continue
                    except json.JSONDecodeError:
                        pass
                    
                    if process.stdin is None:
                        break
                    process.stdin.write(msg.encode("utf-8"))
                    await process.stdin.drain()
                except Exception:
                    break

        await asyncio.gather(
            read_output(),
            read_input(),
            return_exceptions=True,
        )

    except WebSocketDisconnect:
        logger.info("[WS] Terminal client disconnected")
    except Exception as e:
        logger.error(f"[WS] Terminal error: {e}")
        try:
            await websocket.send_text(f"\r\nTerminal error: {e}\r\n")
        except Exception:
            pass
    finally:
        if process:
            try:
                process.terminate()
                await process.wait()
            except Exception:
                pass


# Serve Vue frontend (production build)
FRONTEND_DIR = Path(__file__).parent.parent.parent / "frontend" / "dist"
if FRONTEND_DIR.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIR / "assets"), name="assets")

    @app.get("/{full_path:path}")
    async def serve_frontend(full_path: str):
        file_path = FRONTEND_DIR / full_path
        if file_path.exists() and file_path.is_file():
            return FileResponse(file_path)
        return FileResponse(FRONTEND_DIR / "index.html")
