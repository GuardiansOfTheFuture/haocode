"""Drive the local API and database through a real app lifespan, with no model calls."""

import sqlite3
import time
from urllib.parse import quote, urlencode

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from agent.core import orchestrator
from agent.core.config import AppConfig
from agent.db.sqlite_repo import Store
from agent.server import create_app

ASK = {"provider": "codex", "mode": "ask", "message": "解释项目"}
EDIT = {**ASK, "mode": "agent", "message": "运行测试"}


@pytest.fixture
def config(monkeypatch, tmp_path):
    async def execute(config, root, task, history, emit, approve):
        if task.message == "fail":
            raise RuntimeError(f"登录失败 {config.mimo_api_key}")
        await emit({"type": "token", "content": f"history={len(history)} "})
        await emit({"type": "plan", "steps": [{"text": "分析项目", "status": "completed"}]})
        await emit({"type": "usage", "input": 120, "output": 32})
        args = {"command": "python -m pytest"}
        await emit({"type": "tool_start", "name": "execute_command", "args": args})
        allowed = await approve("execute_command", args)
        result = "approved" if allowed else "denied"
        await emit(
            {"type": "tool_end", "name": "execute_command", "result": result, "duration": 0.2}
        )
        await emit({"type": "token", "content": f"{result} in {root}"})

    monkeypatch.setattr(orchestrator, "execute", execute)
    return AppConfig(
        _env_file=None, project_root=str(tmp_path), sqlite_path=str(tmp_path / "app.db")
    )


@pytest.fixture
def client(config):
    with TestClient(create_app(config)) as client:
        yield client


def start(client, task=ASK, thread=""):
    response = client.post("/api/run", json=task, params={"thread": thread})
    assert response.status_code == 200, response.text
    return response.json()["id"]


def latest(client, thread, status="done"):
    deadline = time.monotonic() + 5
    while True:
        turn = client.get(f"/api/threads/{thread}").json()["turns"][-1]
        if turn["status"] == status:
            return turn
        if turn["status"] != "running" or time.monotonic() > deadline:
            pytest.fail(f"Expected {status}, got {turn}")
        time.sleep(0.01)


def socket_url(root, thread):
    return "/ws/chat?" + urlencode({"root": root, "thread": thread})


@pytest.mark.parametrize("allow", [True, False])
def test_stream_approval(client, config, allow):
    key = start(client, EDIT)
    api = f"/api/threads/{key}"
    url = socket_url(config.project_root, key)
    waiting = latest(client, key, "waiting")
    approval = waiting["approval"]
    assert approval["args"]["command"] == "python -m pytest"
    assert waiting["content"] == "history=0 "
    assert client.post(api + "/approve", json={"id": "stale", "allow": True}).status_code == 400
    with client.websocket_connect(url) as socket:
        assert socket.receive_json() == {"type": "turn", "turn": waiting}
        answer = {"id": approval["id"], "allow": allow}
        assert client.post(api + "/approve", json=answer).status_code == 200
        assert client.post(api + "/approve", json=answer).status_code == 400
        for _ in range(3):
            event = socket.receive_json()
            if event["type"] == "turn" and event["turn"]["status"] == "done":
                break
        assert event == {"type": "turn", "turn": latest(client, key)}
    completed = event["turn"]
    assert completed["approval"] is None
    assert completed["tools"][0]["result"] == ("approved" if allow else "denied")
    assert completed["usage"]["input"] == 120
    assert completed["steps"][0]["text"] == "分析项目"
    # A resumed tab gets the final snapshot even after the worker has finished.
    with client.websocket_connect(url) as socket:
        assert socket.receive_json() == event


def test_cancel_and_parallel_threads(client):
    key = start(client, EDIT)
    api = f"/api/threads/{key}"
    approval = latest(client, key, "waiting")["approval"]
    assert client.post("/api/run", params={"thread": key}, json=ASK).status_code == 400
    assert client.post(api + "/fork").status_code == 400
    assert client.patch(api, json={"archived": True}).status_code == 400
    assert client.delete(api).status_code == 400
    assert latest(client, start(client))["tools"][0]["result"] == "denied"
    assert client.post(api + "/cancel").status_code == 200
    assert latest(client, key, "stopped")["approval"] is None
    assert (
        client.post(api + "/approve", json={"id": approval["id"], "allow": True}).status_code == 400
    )
    assert latest(client, start(client, ASK, key))["content"].startswith("history=1 ")


def test_history_fork_archive_and_search(client):
    task = {
        **ASK,
        "attachments": [{"path": "notes.txt", "content": "temporary", "selectedCode": "temporary"}],
    }
    key = start(client, task)
    api = f"/api/threads/{key}"
    first = latest(client, key)
    assert "temporary" not in str(first)
    assert first["attachments"][0]["path"] == "notes.txt"
    assert latest(client, start(client, {**ASK, "message": "第二条消息"}, key))[
        "content"
    ].startswith("history=1 ")
    assert client.post(api + "/fork?through=missing").status_code == 400
    branch = client.post(api + "/fork", params={"through": first["id"]}).json()["id"]
    assert branch != key
    cloned = client.get(f"/api/threads/{branch}").json()["turns"]
    assert len(cloned) == 1 and cloned[0]["id"] != first["id"]
    assert cloned[0]["content"] == first["content"]
    assert (
        client.patch(api, json={"title": "New title", "pinned": True, "archived": True}).status_code
        == 200
    )
    listing = client.get("/api/threads").json()
    assert listing[0]["id"] == key and listing[0]["pinned"] and listing[0]["archived"]
    for query in ("NEW TITLE", "第二条消息", "HISTORY=1"):
        results = client.get("/api/threads", params={"q": query}).json()
        assert [r["id"] for r in results] == [key]
    assert client.post("/api/run", params={"thread": key}, json=ASK).status_code == 400
    assert client.patch(api, json={"archived": False}).status_code == 200
    assert len(client.get(api).json()["turns"]) == 2
    assert client.delete(api).status_code == 200
    assert client.get(api).status_code == 400
    assert latest(client, branch)["content"] == first["content"]


def test_project_isolation_and_origin(client, config, tmp_path):
    key = start(client)
    latest(client, key)
    other = tmp_path / "另一项目 + new"
    other.mkdir()
    headers = {"X-HaoCode-Root": quote(str(other))}
    assert client.get("/api/threads", headers=headers).status_code == 409
    assert client.post("/api/project/open", json={"path": str(other)}).status_code == 200
    assert client.get("/api/threads", headers=headers).json() == []
    assert client.get(f"/api/threads/{key}", headers=headers).status_code == 400
    assert client.post(f"/api/threads/{key}/fork", headers=headers).status_code == 400
    assert (
        client.post("/api/run", params={"thread": key}, json=ASK, headers=headers).status_code
        == 400
    )
    assert client.get("/api/config").json()["project_root"] == config.project_root
    assert client.get("/api/config", headers=headers).json()["project_root"] == str(other)
    forged = {"origin": "https://example.org"}
    assert client.post("/api/run", json=ASK, headers=forged).status_code == 403
    for root, request_headers in [(other, {}), (config.project_root, forged)]:
        with pytest.raises(WebSocketDisconnect) as caught:
            with client.websocket_connect(socket_url(root, key), headers=request_headers):
                pytest.fail("unexpected WebSocket access")
        assert caught.value.code == 1008


def test_keys_are_not_returned(client):
    key = "fake-test-value"
    assert client.post("/api/key", json={"provider": "mimo", "key": key}).status_code == 200
    assert key not in client.get("/api/config").text
    failed = latest(client, start(client, {**ASK, "message": "fail"}), "error")
    assert key not in str(failed) and "***" in failed["error"]


def test_schedules_require_read_only_no_attachments_or_skills(client):
    schedule = {"name": "每日审查", "minutes": 60, "spec": {**ASK, "mode": "review"}}
    for task in [EDIT, {**ASK, "attachments": [{"path": "a"}]}, {**ASK, "skill": "x"}]:
        assert client.post("/api/schedules", json={**schedule, "spec": task}).status_code == 400
    assert client.post("/api/schedules", json={**schedule, "minutes": 1}).status_code == 422
    key = client.post("/api/schedules", json=schedule).json()["id"]
    api = f"/api/schedules/{key}"
    for action, enabled in [("pause", False), ("resume", True)]:
        assert client.post(api, params={"action": action}).status_code == 200
        assert bool(client.get("/api/schedules").json()[0]["enabled"]) is enabled
    thread = client.post(api, params={"action": "run"}).json()["id"]
    turn = latest(client, thread)
    assert turn["mode"] == "review" and turn["tools"][0]["result"] == "denied"
    assert client.get("/api/schedules").json()[0]["last_thread"] == thread
    assert client.delete(api).status_code == 200
    assert client.get("/api/schedules").json() == []


def test_restart_recovers_stale_approvals_and_runs_due_schedules(config):
    db = Store(config.sqlite_path)
    db.open(config.project_root)
    thread = db.new(config.project_root, "待审批")
    db.save(thread, {"id": "t", "status": "waiting", "approval": {"id": "stale"}})
    db.add_schedule(config.project_root, "定期检查", ASK, 60)
    db.db.execute("UPDATE schedules SET due=0")
    db.db.close()
    with TestClient(create_app(config)) as client:
        assert latest(client, thread, "stopped")["approval"] is None
        schedule = client.get("/api/schedules").json()[0]
        assert schedule["due"] > time.time()
        scheduled = schedule["last_thread"]
        assert latest(client, scheduled)["tools"][0]["result"] == "denied"
        assert client.delete(f"/api/threads/{thread}").status_code == 200
    with sqlite3.connect(config.sqlite_path) as conn:
        assert not conn.execute("SELECT id FROM turns WHERE thread=?", (thread,)).fetchall()
    conn.close()
    with TestClient(create_app(config)) as client:
        assert latest(client, scheduled)["status"] == "done"
        assert len(client.get("/api/threads").json()) == 1


def test_queue_followups_cancel_and_advance(client):
    key = start(client, EDIT)
    api = f"/api/threads/{key}"
    waiting = latest(client, key, "waiting")
    queued = client.post(api + "/queue", json=ASK).json()
    assert len(queued) == 1 and queued[0]["message"] == ASK["message"]
    assert client.get(api).json()["queue"] == queued
    item = client.post(api + "/queue", json=EDIT).json()[-1]
    assert client.delete(api + "/queue/" + item["id"]).json() == queued
    assert client.post(
        api + "/approve", json={"id": waiting["approval"]["id"], "allow": True}
    ).is_success
    assert latest(client, key)["content"].startswith("history=1")
    assert client.get(api).json()["queue"] == []
    assert client.post(api + "/queue", json=ASK).is_error
    start(client, EDIT, key)
    latest(client, key, "waiting")
    client.post(api + "/queue", json=ASK)
    client.post(api + "/cancel")
    assert client.get(api).json()["queue"] == []
    assert len(client.get(api).json()["turns"]) == 3
