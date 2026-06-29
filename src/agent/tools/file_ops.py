"""File operation tools - read_file, write_file."""

import os
from pathlib import Path
from langchain_core.tools import tool, BaseTool


def get_tools(project_root: str) -> list[BaseTool]:
    """Export file operation tools with injected project_root."""

    @tool
    def read_file(path: str, start_line: int | None = None, end_line: int | None = None) -> str:
        """Read the contents of a file at the given path.

        Args:
            path: File path (absolute or relative to project root)
            start_line: Start line number (1-indexed, optional)
            end_line: End line number (inclusive, optional)
        """
        full_path = _resolve_path(path, project_root)

        if not full_path.exists():
            return f"Error: File not found: {path}"

        if not full_path.is_file():
            return f"Error: Not a file: {path}"

        try:
            content = full_path.read_text(encoding="utf-8")
            lines = content.splitlines()

            if start_line is not None or end_line is not None:
                start = (start_line or 1) - 1
                end = end_line or len(lines)
                lines = lines[start:end]

            numbered = [
                f"{i + 1:4d} | {line}"
                for i, line in enumerate(lines, start=(start_line or 1) - 1)
            ]
            result = "\n".join(numbered)

            if len(result) > 10000:
                result = result[:10000] + "\n... (truncated, showing first 10000 chars)"

            return result
        except Exception as e:
            return f"Error reading file: {e}"

    @tool
    def write_file(path: str, content: str) -> str:
        """Write content to a file, creating directories as needed.

        Args:
            path: File path (absolute or relative to project root)
            content: Content to write to the file
        """
        full_path = _resolve_path(path, project_root)

        try:
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_text(content, encoding="utf-8")
            return f"Successfully wrote {len(content)} characters to {path}"
        except Exception as e:
            return f"Error writing file: {e}"

    @tool
    def list_directory(path: str = ".") -> str:
        """List files and directories at the given path.

        Args:
            path: Directory path (absolute or relative to project root)
        """
        full_path = _resolve_path(path, project_root)

        if not full_path.exists():
            return f"Error: Path not found: {path}"

        if not full_path.is_dir():
            return f"Error: Not a directory: {path}"

        try:
            entries = []
            for item in sorted(full_path.iterdir()):
                if item.is_dir():
                    entries.append(f"  [DIR]  {item.name}/")
                else:
                    size = item.stat().st_size
                    entries.append(f"  [FILE] {item.name} ({size} bytes)")
            return "\n".join(entries) if entries else "(empty directory)"
        except Exception as e:
            return f"Error listing directory: {e}"

    return [read_file, write_file, list_directory]


def _resolve_path(path: str, project_root: str) -> Path:
    """Resolve path to absolute."""
    p = Path(path)
    if p.is_absolute():
        return p
    return Path(project_root) / p
