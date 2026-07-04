"""FastAPI backend server with ReAct Agent Engine."""

import json
import asyncio
import logging
import subprocess
import platform
from pathlib import Path
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .core.config import AppConfig
from .core.llm import create_llm
from .core.agent_engine import AgentCallback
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

logger.info("Creating ToolRegistry...")
tool_registry = ToolRegistry(config.project_root)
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
    full_path = Path(config.project_root) / path
    if not full_path.exists():
        return {"error": "Path not found"}

    entries = []
    for item in sorted(full_path.iterdir()):
        if item.name.startswith("."):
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
    full_path = Path(config.project_root) / path
    if not full_path.exists() or not full_path.is_file():
        return {"error": "File not found"}
    try:
        content = full_path.read_text(encoding="utf-8", errors="replace")
        return {"path": path, "content": content}
    except Exception as e:
        return {"error": str(e)}


@app.post("/api/file")
async def write_file(req: FileWriteRequest):
    full_path = Path(config.project_root) / req.path
    try:
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(req.content, encoding="utf-8")
        return {"success": True, "path": req.path}
    except Exception as e:
        return {"error": str(e)}


@app.post("/api/rename")
async def rename_file(req: RenameRequest):
    old = Path(config.project_root) / req.old_path
    new = Path(config.project_root) / req.new_path
    try:
        old.rename(new)
        return {"success": True}
    except Exception as e:
        return {"error": str(e)}


@app.delete("/api/file")
async def delete_file(path: str):
    full_path = Path(config.project_root) / path
    try:
        if full_path.is_dir():
            import shutil
            shutil.rmtree(full_path)
        else:
            full_path.unlink()
        return {"success": True}
    except Exception as e:
        return {"error": str(e)}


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


# === WebSocket Chat ===

@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    """WebSocket Chat - ReAct Agent 流式交互"""
    await websocket.accept()
    logger.info("[WS] Chat client connected")

    try:
        while True:
            data = await websocket.receive_text()
            req = json.loads(data)
            message = req.get("message", "")
            context_file = req.get("contextFile", "")
            context_content = req.get("contextContent", "")
            context_start_line = req.get("contextStartLine", 0)
            context_end_line = req.get("contextEndLine", 0)
            context_selected_code = req.get("contextSelectedCode", "")

            if not message:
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

            callback = WebSocketCallback()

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
