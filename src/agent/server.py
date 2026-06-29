"""FastAPI backend server for AI Coding Agent."""

import json
import asyncio
from pathlib import Path
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .core.config import AppConfig
from .core.llm import create_llm
from .core.graph import create_agent_graph
from .core.runner import AgentRunner
from .tools import get_all_tools

# Initialize
config = AppConfig()
config.project_root = str(Path(config.project_root).resolve())

llm = create_llm(config)
tools = get_all_tools(config.project_root)
graph = create_agent_graph(llm, tools)
compiled_graph = graph.compile()
runner = AgentRunner(compiled_graph, config)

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


class FileRequest(BaseModel):
    path: str


class FileWriteRequest(BaseModel):
    path: str
    content: str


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


class RenameRequest(BaseModel):
    old_path: str
    new_path: str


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


@app.post("/api/chat")
async def chat(req: ChatRequest):
    try:
        result = runner.invoke(req.message)
        
        messages = []
        for msg in result["messages"]:
            if hasattr(msg, "tool_calls") and msg.tool_calls:
                for tc in msg.tool_calls:
                    messages.append({
                        "type": "tool_call",
                        "name": tc["name"],
                        "args": tc["args"],
                    })
            if hasattr(msg, "name") and msg.name:
                messages.append({
                    "type": "tool_result",
                    "name": msg.name,
                    "content": msg.content[:500],
                })
            if msg.content and msg.type == "ai":
                messages.append({
                    "type": "assistant",
                    "content": msg.content,
                })
        
        return {"messages": messages}
    except Exception as e:
        return {"error": str(e)}


@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    await websocket.accept()
    
    try:
        while True:
            data = await websocket.receive_text()
            req = json.loads(data)
            message = req.get("message", "")
            
            if not message:
                continue
            
            # Send thinking status
            await websocket.send_json({"type": "status", "status": "thinking"})
            
            try:
                # Run agent in thread pool
                loop = asyncio.get_event_loop()
                result = await loop.run_in_executor(None, runner.invoke, message)
                
                # Send tool calls and results
                for msg in result["messages"]:
                    if hasattr(msg, "tool_calls") and msg.tool_calls:
                        for tc in msg.tool_calls:
                            await websocket.send_json({
                                "type": "tool_call",
                                "name": tc["name"],
                                "args": tc["args"],
                            })
                    if hasattr(msg, "name") and msg.name:
                        # Send full content for file reads, truncated for others
                        content = msg.content
                        if msg.name != "read_file":
                            content = content[:500]
                        await websocket.send_json({
                            "type": "tool_result",
                            "name": msg.name,
                            "content": content,
                        })
                
                # Send final response
                last_msg = result["messages"][-1]
                if last_msg.content:
                    await websocket.send_json({
                        "type": "assistant",
                        "content": last_msg.content,
                    })
                
                await websocket.send_json({"type": "status", "status": "done"})
                
            except Exception as e:
                await websocket.send_json({
                    "type": "error",
                    "content": str(e),
                })
                await websocket.send_json({"type": "status", "status": "done"})
    
    except WebSocketDisconnect:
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
