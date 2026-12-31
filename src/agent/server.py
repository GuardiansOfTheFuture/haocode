"""HaoCode local HTTP API. Each request resolves its own project, never a shared cwd."""

import asyncio
from contextlib import asynccontextmanager, suppress
from contextvars import ContextVar
from pathlib import Path
from typing import Literal
from urllib.parse import unquote

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import file_ops, workspace
from .core import codex_runtime
from .core.config import AppConfig
from .core.llm import list_available_models
from .core.orchestrator import Task
from .db.sqlite_repo import Store
from .git_api import make_git_router
from .runs import Runs
from .terminal import serve_terminal

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "dist"
project = ContextVar("project")


class FilePath(BaseModel):
    path: str = Field(min_length=1)


class Write(FilePath):
    content: str
    original: str | None = None


class Rename(BaseModel):
    old_path: str
    new_path: str


class Metadata(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    pinned: bool | None = None
    archived: bool | None = None


class Key(BaseModel):
    provider: Literal["openai", "mimo", "anthropic"]
    key: str = Field(min_length=1, max_length=4096)


class Answer(BaseModel):
    id: str
    allow: bool


class Schedule(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    minutes: int = Field(ge=5, le=525600)
    spec: Task


def same_origin(connection):
    origin = connection.headers.get("origin")
    host = connection.headers.get("host", "")
    return (
        not origin or origin in ("http://" + host, "https://" + host)
    ) and connection.headers.get("sec-fetch-site") != "cross-site"


def create_app(config=None):
    config = config or AppConfig()
    default = str(Path(config.project_root).expanduser().resolve())
    opened = {default}

    @asynccontextmanager
    async def lifespan(app):
        nonlocal db, runs
        db = Store(config.sqlite_path)
        db.open(default)
        runs = Runs(db, config)
        app.state.runs = runs
        scheduler = asyncio.create_task(runs.scheduler())
        try:
            yield
        finally:
            scheduler.cancel()
            await asyncio.gather(
                scheduler, *[runs.cancel(k) for k in list(runs.active)], return_exceptions=True
            )
            db.db.close()

    db: Store
    runs: Runs
    app = FastAPI(
        title="HaoCode", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
    )
    app.include_router(make_git_router(project.get))

    @app.middleware("http")
    async def scope(request: Request, call_next):
        if not same_origin(request):
            return JSONResponse({"error": "仅允许同源本地访问"}, 403)
        root = unquote(request.headers.get("X-HaoCode-Root", "")) or default
        if root not in opened:
            return JSONResponse({"error": "项目未打开，请重新打开项目"}, 409)
        token = project.set(root)
        try:
            response = await call_next(request)
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["X-Content-Type-Options"] = "nosniff"
            if request.url.path.startswith("/api/"):
                response.headers["Cache-Control"] = "no-store"
            return response
        finally:
            project.reset(token)

    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]", "testserver"]
    )

    @app.exception_handler(ValueError)
    @app.exception_handler(OSError)
    async def error(request, exc):
        return JSONResponse({"error": str(exc)}, 400)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"error": exc.errors()[0]["msg"]}, 422)

    @app.get("/api/config")
    async def settings():
        models = list_available_models()
        ready = {k: bool(getattr(config, k + "_api_key", None)) for k in models}
        ready.update(codex=codex_runtime.available(), ollama=True)
        provider = config.default_provider
        if provider not in models:
            provider = "mimo"
        if not ready[provider] and ready["codex"]:
            provider = "codex"
        model = config.default_model if provider == config.default_provider else models[provider][0]
        if provider == "codex" and model == "mimo-v2.5-pro":
            model = ""
        return dict(
            provider=provider,
            model=model,
            models=models,
            ready=ready,
            project_root=project.get(),
            projects=db.projects(),
            theme=config.theme,
        )

    @app.post("/api/key")
    async def set_key(req: Key):
        if not req.key.strip():
            raise ValueError("请输入 API Key")
        setattr(config, req.provider + "_api_key", req.key.strip())
        return {"success": True}

    @app.post("/api/project/open")
    async def open_project(req: FilePath):
        path = Path(req.path).expanduser().resolve()
        if not path.is_dir():
            raise ValueError("请提供存在的项目文件夹路径")
        root = str(path)
        db.open(root)
        opened.add(root)
        return dict(success=True, project_root=root, project_name=path.name)

    @app.get("/api/skills")
    def list_skills():
        return workspace.skills(project.get())

    @app.get("/api/files")
    def files(path: str = "."):
        return {"entries": workspace.listing(project.get(), path)}

    @app.get("/api/search")
    def search(q: str, names: bool = False):
        return {"matches": workspace.search(project.get(), q, names_only=names)}

    @app.get("/api/file")
    def read(path: str):
        return {"path": path, "content": workspace.text_file(project.get(), path)}

    @app.post("/api/file")
    async def write(req: Write):
        root = project.get()
        dest = file_ops.resolve_within_root(root, req.path)
        current = workspace.text_file(root, req.path) if dest.exists() else None
        if current != req.original:
            raise ValueError("文件已被其他操作修改，或同名文件已存在。请先比较磁盘内容。")
        file_ops.write_file(root, req.path, req.content)
        return {"success": True, "path": req.path}

    @app.post("/api/directory")
    async def mkdir(req: FilePath):
        file_ops.resolve_within_root(project.get(), req.path).mkdir(parents=True, exist_ok=False)
        return {"success": True}

    @app.post("/api/rename")
    async def rename(req: Rename):
        file_ops.rename_path(project.get(), req.old_path, req.new_path)
        return {"success": True}

    @app.delete("/api/file")
    async def remove(path: str):
        file_ops.delete_path(project.get(), path)
        return {"success": True}

    @app.get("/api/threads")
    async def threads(q: str = ""):
        return db.threads(project.get(), q)

    @app.get("/api/threads/{key}")
    async def thread(key: str):
        return {
            **db.check(project.get(), key),
            "turns": runs.snapshot(key),
            "queue": runs.queue(key),
        }

    @app.patch("/api/threads/{key}")
    async def update(key: str, req: Metadata):
        db.check(project.get(), key)
        if key in runs.active and req.archived:
            raise ValueError("请先停止任务")
        db.update(key, **req.model_dump())
        return {"success": True}

    @app.delete("/api/threads/{key}")
    async def delete(key: str):
        db.check(project.get(), key)
        if key in runs.active:
            raise ValueError("请先停止任务")
        db.delete(key)
        return {"success": True}

    @app.post("/api/threads/{key}/fork")
    async def fork(key: str, through: str = ""):
        db.check(project.get(), key)
        if key in runs.active:
            raise ValueError("请等待任务结束后再分叉")
        return {"id": db.fork(project.get(), key, through)}

    @app.post("/api/run")
    async def run(req: Task, thread: str = ""):
        return {"id": runs.start(project.get(), req, thread)}

    @app.post("/api/threads/{key}/queue")
    async def enqueue(key: str, req: Task):
        return runs.enqueue(project.get(), key, req)

    @app.delete("/api/threads/{key}/queue/{item_id}")
    async def dequeue(key: str, item_id: str):
        db.check(project.get(), key)
        return runs.dequeue(key, item_id)

    @app.post("/api/threads/{key}/cancel")
    async def cancel(key: str):
        db.check(project.get(), key)
        await runs.cancel(key)
        return {"success": True}

    @app.post("/api/threads/{key}/approve")
    async def approve(key: str, req: Answer):
        db.check(project.get(), key)
        runs.answer(key, req.id, req.allow)
        return {"success": True}

    @app.get("/api/schedules")
    async def schedules():
        return db.schedules(project.get())

    @app.post("/api/schedules")
    async def add_schedule(req: Schedule):
        if req.spec.mode == "agent" or req.spec.attachments or req.spec.skill:
            raise ValueError("定时任务仅支持只读模式，不支持附件或技能")
        return {"id": db.add_schedule(project.get(), req.name, req.spec.model_dump(), req.minutes)}

    @app.post("/api/schedules/{key}")
    async def schedule_action(key: str, action: Literal["pause", "resume", "run"]):
        item = next((s for s in db.schedules(project.get()) if s["id"] == key), None)
        if not item:
            raise ValueError("未找到定时任务")
        if action == "run":
            return {"id": runs.launch(item)}
        db.enable_schedule(project.get(), key, action == "resume")
        return {"success": True}

    @app.delete("/api/schedules/{key}")
    async def delete_schedule(key: str):
        db.delete_schedule(project.get(), key)
        return {"success": True}

    @app.websocket("/ws/chat")
    async def chat(websocket: WebSocket, root: str, thread: str):
        if not same_origin(websocket) or root not in opened:
            return await websocket.close(1008)
        try:
            db.check(root, thread)
        except ValueError:
            return await websocket.close(1008)
        await websocket.accept()
        event = asyncio.Event()
        event.set()
        previous = None
        last_queue = []
        signals = runs.watchers.setdefault(thread, set())
        signals.add(event)
        disconnect = asyncio.create_task(websocket.receive())
        try:
            while not disconnect.done():
                try:
                    await asyncio.wait_for(event.wait(), 5)
                except TimeoutError:
                    await websocket.send_json({"type": "heartbeat"})
                    continue
                event.clear()
                active = thread in runs.active
                if active:
                    turn = runs.active[thread][1]
                else:
                    turns = db.turns(thread)
                    if not turns:
                        break
                    turn = turns[-1]
                if previous and previous != turn["id"]:
                    await websocket.send_json({"type": "history", "turns": runs.snapshot(thread)})
                previous = turn["id"]
                queue = runs.queue(thread)
                if queue != last_queue:
                    await websocket.send_json({"type": "queue", "queue": queue})
                    last_queue = queue
                await websocket.send_json({"type": "turn", "turn": turn})
                if not active:
                    break
                await asyncio.sleep(0.055)
        except (WebSocketDisconnect, OSError):
            pass
        finally:
            disconnect.cancel()
            signals.discard(event)
            if not signals:
                runs.watchers.pop(thread, None)
            with suppress(RuntimeError, WebSocketDisconnect, OSError):
                await websocket.close()

    @app.websocket("/ws/terminal")
    async def terminal(websocket: WebSocket, root: str):
        if not same_origin(websocket) or root not in opened:
            return await websocket.close(1008)
        await websocket.accept()
        await serve_terminal(websocket, root)

    if (FRONTEND / "index.html").exists():
        app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
    else:

        @app.get("/")
        def welcome():
            return {"setup": "请先在 frontend 运行 npm ci 和 npm run build，随后重启 HaoCode。"}

    return app


app = create_app()
