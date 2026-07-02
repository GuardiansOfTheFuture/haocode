"""Tool registry with logging and output cleaning."""

import os
import logging
import subprocess
from pathlib import Path
from langchain_core.tools import tool, BaseTool

logger = logging.getLogger(__name__)


class ToolRegistry:
    """工具注册中心 - 管理所有可用工具"""

    def __init__(self, project_root: str):
        self.project_root = project_root
        self.tools: dict[str, BaseTool] = {}
        self._register_built_in_tools()
        logger.info(f"ToolRegistry initialized with {len(self.tools)} tools: {list(self.tools.keys())}")

    def get_tools(self) -> list[BaseTool]:
        """获取所有工具列表"""
        return list(self.tools.values())

    def _register_built_in_tools(self):
        """注册内置工具"""
        project_root = self.project_root

        @tool
        def read_file(path: str, start_line: int | None = None, end_line: int | None = None) -> str:
            """Read the contents of a file. Returns clean code without line numbers.

            Args:
                path: File path (absolute or relative to project root)
                start_line: Start line number (1-indexed, optional)
                end_line: End line number (inclusive, optional)
            """
            logger.info(f"[Tool] read_file: path={path}, start={start_line}, end={end_line}")
            full_path = _resolve_path(path, project_root)

            if not full_path.exists():
                logger.warning(f"[Tool] read_file failed: File not found: {path}")
                return f"Error: File not found: {path}"

            if not full_path.is_file():
                logger.warning(f"[Tool] read_file failed: Not a file: {path}")
                return f"Error: Not a file: {path}"

            try:
                content = full_path.read_text(encoding="utf-8")
                lines = content.splitlines()

                if start_line is not None or end_line is not None:
                    start = (start_line or 1) - 1
                    end = end_line or len(lines)
                    lines = lines[start:end]

                # Return clean code WITHOUT line numbers
                result = "\n".join(lines)

                if len(result) > 50000:
                    result = result[:50000] + "\n... (truncated)"

                logger.info(f"[Tool] read_file success: {len(result)} chars from {path}")
                return result
            except Exception as e:
                logger.error(f"[Tool] read_file error: {e}")
                return f"Error reading file: {e}"

        @tool
        def write_file(path: str, content: str) -> str:
            """Write content to a file, creating directories as needed.

            Args:
                path: File path (absolute or relative to project root)
                content: Content to write to the file
            """
            logger.info(f"[Tool] write_file: path={path}, content_len={len(content)}")
            full_path = _resolve_path(path, project_root)

            # Validate content - reject tool output format
            if _is_tool_output(content):
                logger.warning(f"[Tool] write_file rejected: content appears to be tool output format")
                return "Error: Invalid content format. Please write clean code without line numbers or metadata."

            try:
                full_path.parent.mkdir(parents=True, exist_ok=True)
                full_path.write_text(content, encoding="utf-8")
                logger.info(f"[Tool] write_file success: {len(content)} chars to {path}")
                return f"Successfully wrote {len(content)} characters to {path}"
            except Exception as e:
                logger.error(f"[Tool] write_file error: {e}")
                return f"Error writing file: {e}"

        @tool
        def list_directory(path: str = ".") -> str:
            """List files and directories at the given path.

            Args:
                path: Directory path (absolute or relative to project root)
            """
            logger.info(f"[Tool] list_directory: path={path}")
            full_path = _resolve_path(path, project_root)

            if not full_path.exists():
                return f"Error: Path not found: {path}"

            if not full_path.is_dir():
                return f"Error: Not a directory: {path}"

            try:
                entries = []
                for item in sorted(full_path.iterdir()):
                    if item.name.startswith('.'):
                        continue
                    if item.is_dir():
                        entries.append(f"  [DIR]  {item.name}/")
                    else:
                        size = item.stat().st_size
                        entries.append(f"  [FILE] {item.name} ({size} bytes)")
                result = "\n".join(entries) if entries else "(empty directory)"
                logger.info(f"[Tool] list_directory success: {len(entries)} entries")
                return result
            except Exception as e:
                logger.error(f"[Tool] list_directory error: {e}")
                return f"Error listing directory: {e}"

        @tool
        def execute_command(command: str, timeout: int = 30) -> str:
            """Execute a shell command and return the output.

            Args:
                command: Shell command to execute
                timeout: Timeout in seconds (default 30)
            """
            logger.info(f"[Tool] execute_command: {command}")
            try:
                result = subprocess.run(
                    command,
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    cwd=project_root,
                )
                output = result.stdout + result.stderr
                if len(output) > 10000:
                    output = output[:10000] + "\n... (truncated)"
                logger.info(f"[Tool] execute_command success: exit_code={result.returncode}, output_len={len(output)}")
                return output if output else "(no output)"
            except subprocess.TimeoutExpired:
                logger.warning(f"[Tool] execute_command timeout: {command}")
                return f"Error: Command timed out after {timeout} seconds"
            except Exception as e:
                logger.error(f"[Tool] execute_command error: {e}")
                return f"Error executing command: {e}"

        @tool
        def search_files(pattern: str, path: str = ".", file_pattern: str = "*") -> str:
            """Search for a pattern in files using grep.

            Args:
                pattern: Search pattern (regex supported)
                path: Directory to search in (default: project root)
                file_pattern: File name pattern (e.g., "*.py")
            """
            logger.info(f"[Tool] search_files: pattern={pattern}, path={path}, file_pattern={file_pattern}")
            full_path = _resolve_path(path, project_root)

            try:
                # Use Python's built-in search for cross-platform compatibility
                import re
                results = []
                regex = re.compile(pattern, re.IGNORECASE)

                for root, dirs, files in os.walk(full_path):
                    # Skip hidden directories
                    dirs[:] = [d for d in dirs if not d.startswith('.')]

                    for file in files:
                        if file_pattern != "*" and not file.endswith(file_pattern.replace("*", "")):
                            continue

                        filepath = Path(root) / file
                        try:
                            content = filepath.read_text(encoding="utf-8", errors="ignore")
                            for i, line in enumerate(content.splitlines(), 1):
                                if regex.search(line):
                                    rel_path = filepath.relative_to(project_root)
                                    results.append(f"{rel_path}:{i}: {line.strip()}")
                                    if len(results) >= 100:
                                        break
                        except Exception:
                            continue

                    if len(results) >= 100:
                        break

                result = "\n".join(results) if results else "No matches found"
                logger.info(f"[Tool] search_files success: {len(results)} matches")
                return result
            except Exception as e:
                logger.error(f"[Tool] search_files error: {e}")
                return f"Error searching files: {e}"

        self.tools = {
            "read_file": read_file,
            "write_file": write_file,
            "list_directory": list_directory,
            "execute_command": execute_command,
            "search_files": search_files,
        }


def _resolve_path(path: str, project_root: str) -> Path:
    """将路径解析为绝对路径"""
    p = Path(path)
    if p.is_absolute():
        return p
    return Path(project_root) / p


def _is_tool_output(content: str) -> bool:
    """检查内容是否是工具输出格式 (防止误写入)"""
    lines = content.split('\n')[:5]
    for line in lines:
        # Check for line number format "   1 | "
        if '|' in line[:10]:
            parts = line.split('|', 1)
            if len(parts) == 2 and parts[0].strip().isdigit():
                return True
    # Check for tool_call_id
    if 'tool_call_id=' in content:
        return True
    return False
