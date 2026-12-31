"""Shared text-file operations for the editor, assistant and context picker."""

import os
from fnmatch import fnmatch
from pathlib import Path

from .file_ops import list_directory, resolve_within_root

SKIP = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    "dist",
    "build",
    "target",
    ".next",
    ".idea",
    ".ruff_cache",
    ".mypy_cache",
    ".pytest_cache",
    ".cache",
}
MAX_TEXT = 2 * 1024 * 1024


def sensitive(path):
    name = Path(path).name.lower()
    return (
        name.startswith(".env")
        and name != ".env.example"
        or name.endswith((".pem", ".key", ".p12", ".db", ".db-wal", ".db-shm"))
        or name in {".npmrc", ".pypirc", "id_rsa", "id_ed25519", ".netrc", "auth.json"}
    )


def text_file(root, path):
    file = resolve_within_root(root, path)
    if not file.is_file() or file.stat().st_size > MAX_TEXT:
        raise ValueError("请打开小于 2 MB 的文本文件")
    data = file.read_bytes()
    if b"\0" in data:
        raise ValueError("无法编辑二进制文件")
    return data.decode("utf-8")


def listing(root, path):
    folder = list_directory(root, path)
    entries = []
    for item in folder.iterdir():
        if item.name in SKIP or item.name.endswith(".egg-info") or item.is_symlink():
            continue
        rel = item.relative_to(root).as_posix()
        try:
            resolve_within_root(root, rel)
            entries.append(
                dict(name=item.name, path=rel, is_dir=item.is_dir(), size=item.stat().st_size)
            )
        except (ValueError, OSError, RuntimeError):
            continue
    return sorted(entries, key=lambda item: (not item["is_dir"], item["name"].lower()))


def search(root, query, path=".", glob="*", names_only=False):
    folder = list_directory(root, path)
    needle = query.casefold()
    matches = []
    budget = 32 * 1024 * 1024
    for directory, dirs, files in os.walk(folder):
        dirs[:] = sorted(
            d
            for d in dirs
            if d not in SKIP
            and not d.endswith(".egg-info")
            and not (Path(directory) / d).is_symlink()
            and not getattr(Path(directory) / d, "is_junction", lambda: False)()
        )
        for name in sorted(files):
            file = Path(directory) / name
            if not fnmatch(name, glob) or sensitive(name) or file.is_symlink():
                continue
            rel = file.relative_to(root).as_posix()
            try:
                if names_only:
                    if needle in rel.casefold() and file.is_file():
                        matches.append(dict(path=rel, line=0, text=""))
                else:
                    if not file.is_file() or file.stat().st_size > 512 * 1024:
                        continue
                    text = text_file(root, rel)
                    budget -= len(text)
                    for i, line in enumerate(text.splitlines(), 1):
                        if needle in line.casefold():
                            matches.append(dict(path=rel, line=i, text=line[:400]))
                            if len(matches) >= 100:
                                return matches
            except (ValueError, OSError, RuntimeError):
                continue
            if len(matches) >= 100 or budget <= 0:
                return matches
    return matches


def skills(root):
    found = []
    for folder in (".agents/skills", ".codex/skills"):
        try:
            base = list_directory(root, folder)
        except ValueError:
            continue
        for file in sorted(base.glob("*/SKILL.md")):
            path = file.relative_to(root).as_posix()
            try:
                header = text_file(root, path)[:4000].splitlines()
            except (OSError, ValueError):
                continue
            desc = next((s[12:].strip() for s in header if s.startswith("description:")), "")
            found.append(dict(name=file.parent.name, path=path, description=desc[:200]))
    return found
