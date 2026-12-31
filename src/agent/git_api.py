"""Local Git review, staging, commits and worktrees for the active project."""

from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
from codecs import getincrementaldecoder
from collections.abc import Callable
from pathlib import Path
from threading import Lock
from urllib.parse import unquote
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from .workspace import sensitive

_DIFF_OPTIONS = ("--no-color", "--no-renames", "--no-ext-diff", "--no-textconv")
_PREVIEW_LIMIT = 512 * 1024


class StageRequest(BaseModel):
    path: str
    staged: bool


class CommitRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8192)
    staged_version: str


class BranchRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    create: bool = False


def _git(root: Path, *args: str, preview: bool = False) -> str:
    """Run Git with literal pathspecs and no inherited repository overrides."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", LC_ALL="C")
    cmd = [
        "git",
        "-c",
        "core.fsmonitor=false",
        "-c",
        "core.longpaths=true",
        "--literal-pathspecs",
        *args,
    ]
    try:
        # A generated patch can be much larger than its input file.
        with tempfile.TemporaryFile() as out:
            result = subprocess.run(
                cmd,
                cwd=root,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.PIPE,
                timeout=30,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if result.returncode:
                detail = result.stderr.decode("utf-8", "replace").strip()[:2048]
                raise HTTPException(409, detail or "Git 操作失败，请检查仓库状态")
            out.seek(0)
            limit = _PREVIEW_LIMIT if preview else 8 * 1024 * 1024
            raw = out.read(limit + 1)
            if not preview and len(raw) > limit:
                raise HTTPException(413, "变更太多，请先在终端中整理工作区")
            return raw.decode("utf-8", "replace")
    except FileNotFoundError as exc:
        raise HTTPException(503, "找不到 Git 或当前项目目录") from exc
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(504, "Git 操作超时，请刷新后检查仓库状态") from exc
    except OSError as exc:
        raise HTTPException(409, str(exc)) from exc


def _repository(root: Path) -> bool:
    # Never stage or commit changes belonging to a parent repository.
    marker = root / ".git"
    if not marker.exists() or marker.is_symlink():
        return False
    top = _git(root, "rev-parse", "--show-toplevel").rstrip("\r\n")
    return Path(top).resolve() == root


def _file(root: Path, path: str) -> Path:
    if (
        not path
        or "\0" in path
        or "\\" in path
        or Path(path).anchor
        or any(s.lower() in {"", ".", "..", ".git"} for s in path.split("/"))
    ):
        raise HTTPException(400, "请指定项目内的文件")
    target = root / path
    try:
        if target.resolve() != target:
            raise HTTPException(400, "不支持符号链接路径")
        if target.exists() and not target.is_file():
            raise HTTPException(400, "仅支持普通文件")
    except (OSError, RuntimeError) as exc:
        raise HTTPException(400, "路径不可访问") from exc
    return target


def _untracked(root: Path, path: str) -> tuple[str, bool, bool]:
    target = _file(root, path)
    try:
        with target.open("rb") as file:
            raw = file.read(_PREVIEW_LIMIT + 1)
    except OSError as exc:
        raise HTTPException(409, "未跟踪文件已发生变化，请刷新") from exc
    truncated = len(raw) > _PREVIEW_LIMIT
    try:
        text = getincrementaldecoder("utf-8")().decode(raw[:_PREVIEW_LIMIT], final=not truncated)
    except UnicodeDecodeError:
        return "", True, truncated
    return text, b"\0" in raw, truncated


def _changes(root: Path) -> dict:
    status = _git(
        root,
        "status",
        "--branch",
        "--porcelain=v2",
        "-z",
        "--no-renames",
        "--untracked-files=all",
    )
    branch = head = ""
    files = []
    version = hashlib.sha256()
    for row in status.split("\0"):
        if row.startswith("# branch.head "):
            branch = row.removeprefix("# branch.head ")
            version.update(row.encode())
        elif row.startswith("# branch.oid "):
            head = row.removeprefix("# branch.oid ")
            version.update(row.encode())
        elif row.startswith(("1 ", "u ", "? ")):
            conflict = row.startswith("u ")
            if row.startswith("? "):
                path, staged, unstaged = row[2:], "", "?"
            else:
                fields = row.split(" ", 10 if conflict else 8)
                path = fields[-1]
                staged, unstaged = (s.strip(".") for s in fields[1])
                if staged:
                    # Includes index blob, mode, path and both conflict sides.
                    version.update((row + "\0").encode())
            files.append(
                dict(
                    path=path,
                    staged=staged,
                    unstaged=unstaged,
                    conflict=conflict,
                    sensitive=sensitive(path),
                )
            )
    return dict(
        branch=branch,
        head="" if head == "(initial)" else head,
        files=files,
        staged_version=version.hexdigest(),
    )


def git_status(root: str | Path) -> dict:
    root = Path(root).resolve()
    if not _repository(root):
        return dict(
            is_repo=False,
            branch="",
            head="",
            files=[],
            additions=0,
            deletions=0,
            reason="请打开含有 .git 的仓库根目录",
        )
    state = _changes(root)
    added = deleted = 0
    partial = False
    for side in ("staged", "unstaged"):
        if not any(f[side] and f[side] != "?" for f in state["files"]):
            continue
        extra = ["--cached"] if side == "staged" else []
        stats = _git(root, "diff", *_DIFF_OPTIONS, "--numstat", "-z", *extra, "--")
        for row in stats.split("\0"):
            if row:
                plus, minus, _ = row.split("\t", 2)
                if plus.isdigit() and minus.isdigit():
                    added += int(plus)
                    deleted += int(minus)
    # Limit background reads even for a freshly initialized repository.
    untracked = [f["path"] for f in state["files"] if f["unstaged"] == "?" and not f["sensitive"]]
    for path in untracked[:64]:
        try:
            text, binary, truncated = _untracked(root, path)
        except HTTPException:
            partial = True
            continue
        if not binary:
            added += text.count("\n") + int(bool(text) and not text.endswith("\n"))
        partial |= truncated
    return dict(
        is_repo=True,
        **state,
        additions=added,
        deletions=deleted,
        partial=partial or len(untracked) > 64,
    )


def git_diff(root: str | Path, path: str, staged: bool = False) -> dict:
    root = Path(root).resolve()
    if not _repository(root):
        raise HTTPException(400, "请打开仓库根目录")
    _file(root, path)
    extra = ["--cached"] if staged else []
    patch = _git(root, "diff", *_DIFF_OPTIONS, *extra, "--", path, preview=True)
    truncated = len(patch.encode()) > _PREVIEW_LIMIT
    binary = "\nBinary files " in patch
    if not patch and not staged:
        # Only read untracked files reported by Git. Ignored files stay private.
        untracked = _git(root, "ls-files", "-z", "--others", "--exclude-standard", "--", path)
        if path in untracked.split("\0"):
            text, binary, truncated = _untracked(root, path)
            if not binary and text:
                count = text.count("\n") + int(not text.endswith("\n"))
                lines = text.removesuffix("\n").split("\n", 3001)[:3001]
                patch = f"--- /dev/null\n+++ b/{path}\n@@ -0,0 +1,{count} @@\n"
                patch += "\n".join("+" + line for line in lines)
    # Keep the line-by-line viewer responsive for generated/minified files.
    lines = patch[:_PREVIEW_LIMIT].split("\n", 3000)
    return dict(
        diff="\n".join(lines[:3000]),
        binary=binary,
        truncated=truncated or len(lines) > 3000 or len(patch) > _PREVIEW_LIMIT,
    )


def _branches(root: Path) -> list[str]:
    return _git(root, "for-each-ref", "--format=%(refname:strip=2)", "refs/heads").splitlines()


def _worktrees(root: Path) -> list[dict]:
    trees = []
    for entry in _git(root, "worktree", "list", "--porcelain", "-z").split("\0\0"):
        fields = dict(item.split(" ", 1) for item in entry.split("\0") if " " in item)
        if "worktree" not in fields:
            continue
        path = Path(fields["worktree"])
        trees.append(
            dict(
                path=str(path),
                current=path == root,
                exists=path.is_dir(),
                branch=fields.get("branch", "").removeprefix("refs/heads/"),
                head=fields.get("HEAD", "")[:8],
            )
        )
    return trees


def _branch_name(root: Path, name: str) -> str:
    if name.startswith("-") or name in {"HEAD", "@"} or "\0" in name:
        raise HTTPException(400, "无效的分支名称")
    _git(root, "check-ref-format", "refs/heads/" + name)
    return name


def make_git_router(get_root: Callable[[], str]) -> APIRouter:
    router = APIRouter(prefix="/api/git", tags=["git"])
    writes = Lock()

    def project(header: str | None, *, required: bool = True) -> Path:
        root = Path(get_root()).resolve()
        if header and Path(unquote(header)) != root:
            raise HTTPException(409, "项目已切换，请刷新")
        if required and not _repository(root):
            raise HTTPException(400, "请打开仓库根目录")
        return root

    root_header = Header(None, alias="X-HaoCode-Root")

    @router.get("/status")
    def status(header: str | None = root_header):
        return git_status(project(header, required=False))

    @router.get("/diff")
    def diff(path: str, staged: bool = False, header: str | None = root_header):
        return git_diff(project(header, required=False), path, staged)

    @router.post("/stage")
    def stage(req: StageRequest, header: str | None = root_header):
        with writes:
            root = project(header)
            _file(root, req.path)
            state = _changes(root)
            side = "unstaged" if req.staged else "staged"
            change = next((f for f in state["files"] if f["path"] == req.path and f[side]), None)
            if not change:
                raise HTTPException(409, "变更已更新，请刷新")
            if change["conflict"]:
                raise HTTPException(409, "请先在终端中解决冲突")
            if req.staged:
                _git(root, "add", "--", req.path)
            elif state["head"]:
                _git(root, "restore", "--staged", "--", req.path)
            else:
                _git(root, "rm", "--cached", "--", req.path)
            return {"success": True}

    @router.post("/commit")
    def commit(req: CommitRequest, header: str | None = root_header):
        with writes:
            root = project(header)
            state = _changes(root)
            if not req.message.strip() or "\0" in req.message:
                raise HTTPException(400, "请输入有效的提交说明")
            if not any(f["staged"] for f in state["files"]):
                raise HTTPException(409, "请先暂存要提交的文件")
            if state["staged_version"] != req.staged_version:
                raise HTTPException(409, "分支或暂存区已变化，请刷新后重新审阅")
            if any(f["conflict"] for f in state["files"]):
                raise HTTPException(409, "存在未解决的冲突")
            _git(root, "commit", "-m", req.message.strip())
            return {"head": _git(root, "rev-parse", "--short", "HEAD").strip()}

    @router.get("/branches")
    def branches(header: str | None = root_header):
        root = project(header)
        return {"branches": _branches(root), "worktrees": _worktrees(root)}

    @router.post("/branch")
    def switch(req: BranchRequest, header: str | None = root_header):
        with writes:
            root = project(header)
            name = _branch_name(root, req.name)
            if not req.create:
                if name not in _branches(root):
                    raise HTTPException(404, "找不到该本地分支")
                if _changes(root)["files"]:
                    raise HTTPException(409, "请先提交当前改动，或创建独立工作树")
            extra = ["--create"] if req.create else []
            _git(root, "switch", "--no-guess", "--no-overwrite-ignore", *extra, name)
            return {"branch": name}

    @router.post("/worktree")
    def worktree(req: BranchRequest, header: str | None = root_header):
        with writes:
            root = project(header)
            name = _branch_name(root, req.name)
            # No free-form destination path, reuse, force or cleanup of existing directories.
            target = root.parent / f"haocode-{uuid4().hex[:8]}"
            if target.exists() or target.is_symlink():
                raise HTTPException(409, "工作树目录已存在，请重试")
            _git(root, "worktree", "add", "-b", name, "--", str(target), "HEAD")
            return {"path": str(target), "branch": name}

    return router
