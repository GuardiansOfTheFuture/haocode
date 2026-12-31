"""Tasks live independently of browser tabs. Subscribers always receive a fresh snapshot."""

import asyncio
import logging
import time
from pathlib import Path

from .core import orchestrator
from .core.orchestrator import Task
from .db.sqlite_repo import uid


class Runs:
    def __init__(self, db, config):
        self.db = db
        self.config = config
        self.active = {}
        self.waiting = {}
        self.queued = {}
        self.watchers = {}

    def notify(self, key):
        for signal in self.watchers.get(key, ()):
            signal.set()

    def snapshot(self, key):
        turns = self.db.turns(key)
        if key in self.active:
            turns[-1] = self.active[key][1]
        return turns

    def start(self, root, task, key="", title=""):
        if key:
            if self.db.check(root, key)["archived"]:
                raise ValueError("请先恢复会话")
            if key in self.active:
                raise ValueError("会话中已有运行中的任务")
        else:
            key = self.db.new(root, title or task.message.strip().splitlines()[0][:60])
        history = self.db.turns(key)
        turn = dict(
            id=uid(),
            **task.model_dump(exclude={"attachments"}),
            attachments=[
                c.model_dump(exclude={"content", "selectedCode"}) for c in task.attachments
            ],
            started=time.time(),
            status="running",
            content="",
            tools=[],
            approval=None,
            steps=[],
            error="",
        )
        self.db.save(key, turn)
        job = asyncio.create_task(self._run(root, key, task, history, turn))
        self.active[key] = (job, turn)
        self.notify(key)
        return key

    def queue(self, key):
        return [
            dict(id=item_id, message=task.message, mode=task.mode)
            for item_id, (_, task) in self.queued.get(key, {}).items()
        ]

    def enqueue(self, root, key, task):
        self.db.check(root, key)
        if key not in self.active:
            raise ValueError("任务已结束，请直接发送")
        pending = self.queued.setdefault(key, {})
        if len(pending) >= 5:
            raise ValueError("队列已满，最多等待 5 条")
        pending[uid()] = (root, task)
        self.notify(key)
        return self.queue(key)

    def dequeue(self, key, item_id):
        if not self.queued.get(key, {}).pop(item_id, None):
            raise ValueError("该任务已不在队列中")
        self.notify(key)
        return self.queue(key)

    def answer(self, key, request_id, allow):
        item = self.waiting.get(key)
        if not item or request_id != item[0] or item[1].done():
            raise ValueError("审批已失效")
        item[1].set_result(allow)

    async def cancel(self, key):
        if key in self.active:
            job, turn = self.active[key]
            job.cancel()
            await asyncio.gather(job, return_exceptions=True)
            if key in self.active and self.active[key][0] is job:
                self.finish(key, turn, "stopped")

    def finish(self, key, turn, status):
        turn.update(status=status, approval=None, ended=time.time())
        self.active.pop(key, None)
        self.waiting.pop(key, None)
        self.db.save(key, turn)
        if status == "done" and self.queued.get(key):
            pending = self.queued[key]
            root, task = pending.pop(next(iter(pending)))
            self.start(root, task, key)
        else:
            self.queued.pop(key, None)
        self.notify(key)

    async def _run(self, root, key, task, history, turn):
        saved = time.monotonic()

        async def emit(event):
            nonlocal saved
            kind = event["type"]
            if kind == "token":
                turn["content"] += event["content"]
            elif kind == "tool_start":
                turn["tools"].append(
                    dict(id=event.get("id"), name=event["name"], args=event["args"])
                )
            elif kind == "tool_end":
                for item in reversed(turn["tools"]):
                    if (
                        item.get("id") == event.get("id")
                        and item["name"] == event["name"]
                        and "result" not in item
                    ):
                        item.update(result=event["result"][:4000], duration=event["duration"])
                        break
            elif kind == "plan":
                turn["steps"] = event["steps"]
            elif kind == "usage":
                turn["usage"] = event
            if time.monotonic() - saved > 2:
                self.db.save(key, turn)
                saved = time.monotonic()
            self.notify(key)

        async def approve(name, args):
            if task.mode != "agent":
                return False
            future = asyncio.get_running_loop().create_future()
            request_id = uid()
            self.waiting[key] = (request_id, future)
            turn.update(approval=dict(id=request_id, name=name, args=args), status="waiting")
            self.db.save(key, turn)
            self.notify(key)
            try:
                decision = await asyncio.wait_for(future, 900)
            except TimeoutError:
                decision = False
            self.waiting.pop(key, None)
            turn.update(approval=None, status="running")
            self.db.save(key, turn)
            self.notify(key)
            return decision

        status = "done"
        try:
            if not Path(root).is_dir():
                raise ValueError("项目目录已不存在")
            await orchestrator.execute(self.config, root, task, history, emit, approve)
            if not turn["content"] and not turn["tools"]:
                raise ValueError("模型未返回可显示的结果")
        except asyncio.CancelledError:
            status = "stopped"
        except Exception as exc:
            status = "error"
            message = str(exc) or type(exc).__name__
            for provider in ("mimo", "openai", "anthropic"):
                if secret := getattr(self.config, provider + "_api_key"):
                    message = message.replace(secret, "***")
            turn["error"] = message[:1800]
        finally:
            self.finish(key, turn, status)

    def launch(self, schedule):
        if schedule["last_thread"] in self.active:
            raise ValueError("上一次任务仍在进行中")
        task = Task(**schedule["spec"])
        if task.mode not in ("ask", "plan", "review"):
            raise ValueError("自动化仅支持只读任务")
        key = self.start(schedule["root"], task, title=schedule["name"])
        self.db.launched(schedule["id"], key)
        return key

    async def scheduler(self):
        while True:
            for schedule in self.db.schedules():
                if schedule["last_thread"] not in self.active:
                    try:
                        self.launch(schedule)
                    except Exception:
                        logging.exception("Schedule could not start")
                        self.db.enable_schedule(schedule["root"], schedule["id"], False)
            await asyncio.sleep(15)
