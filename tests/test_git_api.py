"""Exercise local Git endpoints against disposable repositories, with no remote."""

import os
import shutil
from pathlib import Path
from subprocess import check_output
from urllib.parse import quote

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from agent.git_api import make_git_router

pytestmark = pytest.mark.skipif(not shutil.which("git"), reason="Git is required")


def run_git(root: Path, *args: str) -> str:
    return check_output(["git", *args], cwd=root).decode("utf-8").strip()


def client(root: Path) -> TestClient:
    app = FastAPI()
    app.include_router(make_git_router(lambda: str(root)))
    return TestClient(app, base_url="http://testserver/api/git/")


@pytest.fixture()
def repo(tmp_path):
    root = tmp_path / "测试 repository"
    root.mkdir()
    run_git(root, "init", "--initial-branch=main")
    run_git(root, "config", "user.email", "test@example.org")
    run_git(root, "config", "user.name", "Test")
    run_git(root, "config", "commit.gpgSign", "false")
    run_git(root, "config", "core.autocrlf", "false")
    return root, client(root)


def stage(api, path: str, staged=True):
    response = api.post("stage", json={"path": path, "staged": staged})
    assert response.is_success, response.text


def commit(api, message="First commit"):
    version = api.get("status").json()["staged_version"]
    response = api.post("commit", json={"message": message, "staged_version": version})
    assert response.is_success, response.text


def test_review_stage_and_commit_only_staged(repo):
    root, api = repo
    name = "-文件 [1].txt"
    (root / name).write_bytes(b"initial\n\n")
    (root / "other.txt").write_bytes(b"private\n")
    status = api.get("status").json()
    assert status["branch"] == "main"
    assert status["additions"] == 3
    assert "+initial\n+" in api.get("diff", params={"path": name}).json()["diff"]
    stage(api, name)
    stage(api, name, False)
    assert (root / name).exists()
    assert not run_git(root, "ls-files")
    stage(api, name)
    commit(api)
    assert (root / "other.txt").exists()
    assert "other.txt" not in run_git(root, "ls-tree", "--name-only", "HEAD")
    (root / name).write_bytes(b"second\n")
    stage(api, name)
    (root / name).write_bytes(b"third\n")
    staged = api.get("diff", params={"path": name, "staged": True}).json()
    local = api.get("diff", params={"path": name}).json()
    assert "-initial" in staged["diff"] and "+second" in staged["diff"]
    assert "-second" in local["diff"] and "+third" in local["diff"]
    commit(api, "-m is part of a message")
    assert run_git(root, "show", f"HEAD:{name}") == "second"
    stage(api, name)
    stage(api, name, False)
    assert (root / name).read_bytes() == b"third\n"
    assert not run_git(root, "diff", "--cached")


def test_refuse_stale_index_and_wrong_project(repo):
    root, api = repo
    (root / "a").write_bytes(b"one")
    stage(api, "a")
    version = api.get("status").json()["staged_version"]
    (root / "a").write_bytes(b"two")
    stage(api, "a")
    res = api.post("commit", json={"message": "test", "staged_version": version})
    assert res.status_code == 409
    stale = {"X-HaoCode-Root": quote(str(root.parent))}
    assert api.post("stage", json={"path": "a", "staged": False}, headers=stale).status_code == 409
    assert api.get("status", headers={"X-HaoCode-Root": quote(str(root))}).is_success
    assert run_git(root, "show", ":a") == "two"


def test_worktree(repo):
    root, api = repo
    (root / "a").write_bytes(b"initial")
    stage(api, "a")
    commit(api)
    assert api.post("branch", json={"name": "dev/test", "create": True}).is_success
    assert run_git(root, "branch", "--show-current") == "dev/test"
    assert api.post("branch", json={"name": "main"}).is_success
    (root / "a").write_bytes(b"dirty")
    assert api.post("branch", json={"name": "dev/test"}).status_code == 409
    created = api.post("worktree", json={"name": "review"})
    assert created.is_success, created.text
    tree = Path(created.json()["path"])
    assert tree.parent == root.parent and tree != root
    assert (tree / "a").read_bytes() == b"initial"
    assert (root / "a").read_bytes() == b"dirty"
    assert client(tree).get("status").json()["branch"] == "review"
    data = api.get("branches").json()
    assert set(data["branches"]) == {"dev/test", "main", "review"}
    assert {t["branch"] for t in data["worktrees"]} == {"main", "review"}


def test_reject_non_repo_and_unsafe_paths(repo):
    root, api = repo
    nested = root / "nested"
    nested.mkdir()
    (nested / "test").write_bytes(b"ok")
    assert not client(nested).get("status").json()["is_repo"]
    assert client(nested).post("stage", json={"path": "test", "staged": True}).is_error
    for path in (".", "../outside", "nested", ".git/config", str(root / ".git" / "config")):
        assert api.get("diff", params={"path": path}).is_error
        assert api.post("stage", json={"path": path, "staged": True}).is_error
    for name in ("--force", "a..b", "@{-1}"):
        assert api.post("branch", json={"name": name, "create": True}).is_error
    assert not run_git(root, "ls-files")


def test_skip_ignored_and_limit_large_previews(repo):
    root, api = repo
    (root / ".gitignore").write_bytes(b"secret\n")
    (root / "secret").write_bytes(b"secret")
    (root / "blob").write_bytes(b"abc\0def")
    (root / "long").write_bytes(b"text\n" * 5000)
    assert not api.get("diff", params={"path": "secret"}).json()["diff"]
    assert api.get("diff", params={"path": "blob"}).json()["binary"]
    patch = api.get("diff", params={"path": "long"}).json()
    assert patch["truncated"]
    assert len(patch["diff"].splitlines()) == 3000


def test_symlink_is_never_read_as_untracked_content(repo):
    root, api = repo
    outside = root.parent / "outside"
    outside.mkdir()
    (outside / "private").write_bytes(b"private")
    path = "link"
    try:
        (root / "link").symlink_to(outside / "private")
    except OSError:
        if os.name != "nt":
            pytest.skip("Symlinks unavailable")
        import _winapi

        try:
            _winapi.CreateJunction(str(outside), str(root / "link"))
        except OSError:
            pytest.skip("Symlinks and Windows junctions unavailable")
        path = "link/private"
    assert api.get("diff", params={"path": path}).is_error
    assert api.post("stage", json={"path": path, "staged": True}).is_error
