"""Offline HTTP/WebSocket integration tests with isolated workspaces and SQLite."""

import os
from urllib.parse import quote, urlencode

import pytest
from fastapi import WebSocketDisconnect
from fastapi.testclient import TestClient

from agent.core.config import AppConfig
from agent.server import create_app


@pytest.fixture()
def workspace(tmp_path):
    root = tmp_path / "工作区"
    root.mkdir()
    config = AppConfig(
        _env_file=None, project_root=str(root), sqlite_path=str(tmp_path / "state.db")
    )
    with TestClient(create_app(config)) as api:
        yield api, root.resolve()


def test_folder_and_editor_preserve_external_changes(workspace):
    api, root = workspace
    folder = {"path": "src/目录"}
    assert api.post("/api/directory", json=folder).is_success
    assert api.post("/api/directory", json=folder).is_error
    assert api.get("/api/files", params={"path": "src"}).json()["entries"][0]["is_dir"]
    path = "src/目录/main.py"
    first = {"path": path, "content": "one\r\n", "original": None}
    assert api.post("/api/file", json=first).is_success
    assert (root / path).read_bytes() == b"one\r\n"
    assert api.post("/api/file", json=first).is_error
    original = api.get("/api/file", params={"path": path}).json()["content"]
    change = {"path": path, "content": "two\n", "original": original}
    assert api.post("/api/file", json=change).is_success
    assert (root / path).read_bytes() == b"two\n"
    (root / path).write_bytes(b"external edit")
    change.update(original="two\n", content="three")
    assert api.post("/api/file", json=change).is_error
    assert (root / path).read_bytes() == b"external edit"
    assert api.post("/api/rename", json={"old_path": path, "new_path": "new.py"}).is_success
    assert (root / "new.py").read_bytes() == b"external edit"


def test_content_and_filename_search_skip_secrets_generated_and_binary_files(workspace):
    api, root = workspace
    (root / "example.py").write_bytes(b"one\nNeedle\n")
    (root / "binary").write_bytes(b"\0needle")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "lib.js").write_bytes(b"needle")
    for name in (".env.local", "auth.json", "private.pem", "data.db", ".npmrc"):
        (root / name).write_bytes(b"needle")
        assert not api.get("/api/search", params=dict(q=name, names=True)).json()["matches"]
        request = dict(
            provider="codex", message="explain", attachments=[dict(path=name, content="secret")]
        )
        assert api.post("/api/run", json=request).status_code == 422
    assert api.get("/api/search", params=dict(q="needle")).json()["matches"] == [
        {"path": "example.py", "line": 2, "text": "Needle"}
    ]
    matches = api.get("/api/search", params=dict(q="EXAMPLE", names=True)).json()["matches"]
    assert [m["path"] for m in matches] == ["example.py"]
    assert api.get("/api/file", params={"path": "binary"}).is_error


def test_file_paths_cannot_escape_or_access_git_metadata(workspace):
    api, root = workspace
    (root / ".git").mkdir()
    (root / ".git" / "config").write_bytes(b"protected")
    (root.parent / "outside").write_bytes(b"outside")
    for path in ("../outside", ".git/config", str(root.parent / "outside")):
        assert api.get("/api/file", params={"path": path}).is_error
        assert api.post("/api/file", json={"path": path, "content": "overwrite"}).is_error
        assert api.delete("/api/file", params={"path": path}).is_error
    assert api.post("/api/directory", json={"path": "../new"}).is_error
    assert api.delete("/api/file", params={"path": "."}).is_error
    assert (root / ".git" / "config").read_bytes() == b"protected"
    assert (root.parent / "outside").read_bytes() == b"outside"


def test_links_cannot_expose_another_workspace(workspace):
    api, root = workspace
    other = root.parent / "other"
    other.mkdir()
    (other / "test.py").write_bytes(b"private")
    try:
        (root / "link").symlink_to(other, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            pytest.skip("Symlinks unavailable")
        import _winapi

        try:
            _winapi.CreateJunction(str(other), str(root / "link"))
        except OSError:
            pytest.skip("Symlinks and Windows junctions unavailable")
    assert not api.get("/api/files").json()["entries"]
    assert not api.get("/api/search", params={"q": "private"}).json()["matches"]
    assert api.get("/api/file", params={"path": "link/test.py"}).is_error
    assert api.post("/api/file", json={"path": "link/test.py", "content": ""}).is_error
    assert api.delete("/api/file", params={"path": "link"}).is_error
    assert (other / "test.py").read_bytes() == b"private"


def test_opened_projects_are_scoped_per_request(workspace):
    api, root = workspace
    other = root.parent / "同名文件"
    other.mkdir()
    (root / "main").write_bytes(b"first")
    (other / "main").write_bytes(b"second")
    headers = {"X-HaoCode-Root": quote(str(other))}
    assert api.get("/api/file?path=main", headers=headers).status_code == 409
    assert api.post("/api/project/open", json={"path": str(other)}).is_success
    assert api.get("/api/file?path=main", headers=headers).json()["content"] == "second"
    assert api.get("/api/file?path=main").json()["content"] == "first"


def test_cross_origin_http_and_websocket_rejected(workspace, monkeypatch):
    api, root = workspace

    async def offline(*args, **kwargs):
        return None

    monkeypatch.setattr("agent.core.orchestrator.execute", offline)
    monkeypatch.setattr("agent.server.serve_terminal", offline)
    payload = {"message": "offline", "provider": "codex"}
    key = api.post("/api/run", json=payload).json()["id"]
    params = urlencode({"root": str(root), "thread": key})
    for headers in ({"Origin": "https://example.invalid"}, {"Sec-Fetch-Site": "cross-site"}):
        assert api.get("/api/config", headers=headers).status_code == 403
        req = api.post("/api/directory", json={"path": "bad"}, headers=headers)
        assert req.status_code == 403 and not (root / "bad").exists()
        for route in ("/ws/chat", "/ws/terminal"):
            with pytest.raises(WebSocketDisconnect) as exc:
                with api.websocket_connect(f"{route}?{params}", headers=headers):
                    pytest.fail("unexpected cross-origin WebSocket connection")
            assert exc.value.code == 1008
    assert api.get("/api/config", headers={"Host": "example.invalid"}).status_code == 400
    assert api.get("/api/config", headers={"Origin": "http://testserver"}).is_success


def test_config_hides_keys_and_retired_routes_are_gone(workspace):
    api, _ = workspace
    key = "local-test-value"
    assert api.post("/api/key", json={"provider": "openai", "key": key}).is_success
    response = api.get("/api/config")
    assert response.json()["ready"]["openai"] and key not in response.text
    assert response.headers["cache-control"] == "no-store"
    assert api.get("/api/ppt/state").status_code == 404
    assert api.post("/api/ppt/generate", json={}).status_code in (404, 405)
