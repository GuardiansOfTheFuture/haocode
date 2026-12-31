"""文件接口的业务规则：路径边界与破坏性操作护栏。

从 server.py 抽出纯逻辑，便于单测覆盖核心业务链路
（列目录 / 读 / 写 / 重命名 / 删除），不依赖 LLM 与 FastAPI 启动。
所有违规都抛 ValueError，消息为人话提示，server 层按既有
{"error": ...} 契约返回，前端无需改动。
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path


def resolve_within_root(root: str | Path, path: str) -> Path:
    """解析相对路径并确保落在项目根目录内，拒绝绝对路径与遍历。"""
    root_path = Path(root).resolve()
    candidate = Path(path)
    if candidate.anchor or ':' in path:
        raise ValueError(f"安全错误: 绝对路径不允许访问: {path}")
    if any(part.lower().rstrip(" .") == ".git" for part in candidate.parts):
        raise ValueError("不能直接操作 Git 内部目录")
    resolved = (root_path / candidate).resolve()
    if not resolved.is_relative_to(root_path):
        raise ValueError(f"安全错误: 路径遍历不允许: {path}")
    if resolved != Path(os.path.abspath(root_path / candidate)):
        raise ValueError("请直接打开目标文件，不能通过链接访问")
    return resolved


def _ensure_not_root(root: str | Path, target: Path, action: str) -> None:
    if target == Path(root).resolve():
        raise ValueError(f"不能{action}项目根目录")


def list_directory(root: str | Path, path: str) -> Path:
    """校验列目录目标：必须存在且是目录（此前对文件 iterdir 会 500）。"""
    target = resolve_within_root(root, path)
    if not target.exists():
        raise ValueError("路径不存在")
    if not target.is_dir():
        raise ValueError("不是目录，无法列出内容")
    return target


def write_file(root: str | Path, path: str, content: str) -> Path:
    """写文件：拒绝把内容写到目录上、拒绝覆盖项目根目录。"""
    target = resolve_within_root(root, path)
    _ensure_not_root(root, target, "写入")
    if target.is_dir():
        raise ValueError("目标是目录，不能写入文件内容")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="")
    return target


def rename_path(root: str | Path, old_path: str, new_path: str) -> Path:
    """重命名：源必须存在；目标已存在时拒绝，避免静默覆盖丢数据。"""
    old = resolve_within_root(root, old_path)
    new = resolve_within_root(root, new_path)
    _ensure_not_root(root, old, "重命名")
    _ensure_not_root(root, new, "重命名为")
    if not old.exists():
        raise ValueError("要重命名的文件不存在")
    if new.exists():
        raise ValueError("目标名称已存在，请换一个名字")
    new.parent.mkdir(parents=True, exist_ok=True)
    old.rename(new)
    return new


def delete_path(root: str | Path, path: str) -> None:
    """删除：拒绝删项目根目录（此前 path='.' 会 rmtree 整个项目）。"""
    target = resolve_within_root(root, path)
    _ensure_not_root(root, target, "删除")
    if not target.exists():
        raise ValueError("要删除的文件不存在")
    if target.is_dir():
        shutil.rmtree(target)
    else:
        target.unlink()
