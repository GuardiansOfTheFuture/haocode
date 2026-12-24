"""Tool registry with logging and output cleaning."""

import logging
import os
import subprocess
from pathlib import Path

from langchain_core.tools import BaseTool, tool

logger = logging.getLogger(__name__)


class ToolRegistry:
    """工具注册中心 - 管理所有可用工具"""

    def __init__(self, project_root: str, shared_ppt_state: dict = None, llm=None):
        self.project_root = project_root
        self.tools: dict[str, BaseTool] = {}
        self._register_built_in_tools()
        self._register_ppt_tools(shared_ppt_state, llm)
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
                logger.warning("[Tool] write_file rejected: content appears to be tool output format")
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
                timeout: Timeout in seconds (default 30, max 120)
            """
            logger.info(f"[Tool] execute_command: {command}")
            
            # 危险命令黑名单
            BLOCKED_COMMANDS = [
                'rm -rf /', 'rm -rf /*', 'format ', 'mkfs', 
                'dd if=', '> /dev/', 'chmod 777', 'chmod -R 777',
                'curl.*|.*bash', 'wget.*|.*sh', ':(){:|:&};:',
                'mv / ', 'rm -f /', 'shutdown', 'reboot', 'halt',
                'systemctl', 'service ', 'kill -9 1', 'killall',
            ]
            MAX_TIMEOUT = 120
            
            # 检查危险命令
            cmd_lower = command.lower()
            for blocked in BLOCKED_COMMANDS:
                if blocked in cmd_lower:
                    logger.warning(f"[Tool] execute_command blocked: {blocked}")
                    return f"Error: 命令包含危险操作 '{blocked}'，已被安全策略阻止"
            
            # 限制 timeout
            timeout = min(timeout, MAX_TIMEOUT)
            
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

        @tool
        def replace_in_file(path: str, old_text: str, new_text: str, count: int = 0) -> str:
            """Replace occurrences of old_text with new_text in a file.

            Args:
                path: File path (absolute or relative to project root)
                old_text: The exact text to find (must match exactly including whitespace)
                new_text: The replacement text
                count: Number of replacements (0 = replace all occurrences)
            """
            logger.info(f"[Tool] replace_in_file: path={path}, old_len={len(old_text)}, new_len={len(new_text)}, count={count}")
            full_path = _resolve_path(path, project_root)

            if not full_path.exists():
                return f"Error: File not found: {path}"

            try:
                content = full_path.read_text(encoding="utf-8")

                if old_text not in content:
                    return f"Error: Text not found in {path}. Make sure old_text matches exactly."

                if count == 0:
                    new_content = content.replace(old_text, new_text)
                    replacements = content.count(old_text)
                else:
                    new_content = content.replace(old_text, new_text, count)
                    replacements = min(count, content.count(old_text))

                full_path.write_text(new_content, encoding="utf-8")
                logger.info(f"[Tool] replace_in_file success: {replacements} replacements in {path}")
                return f"Replaced {replacements} occurrence(s) in {path}"
            except Exception as e:
                logger.error(f"[Tool] replace_in_file error: {e}")
                return f"Error replacing in file: {e}"

        self.tools = {
            "read_file": read_file,
            "write_file": write_file,
            "replace_in_file": replace_in_file,
            "list_directory": list_directory,
            "execute_command": execute_command,
            "search_files": search_files,
        }

    def _register_ppt_tools(self, shared_ppt_state=None, llm=None):
        """注册 PPT 相关工具
        
        Args:
            shared_ppt_state: 共享的 PPT 状态字典，用于与 REST API 同步
            llm: LLM 实例，用于生成高质量内容
        """
        import asyncio
        import json
        import uuid

        from .ppt_tools import (
            SlideContent,
            add_slide,
            create_ppt_file,
            generate_ppt_content,
            generate_ppt_content_with_llm,
            update_slide_content,
        )
        
        # 使用共享状态或创建新状态
        current_ppt = shared_ppt_state if shared_ppt_state is not None else {"data": None}

        @tool
        def generate_ppt(topic: str, num_slides: int = 8, style: str = "professional", template: str = "default") -> str:
            """生成 PPT 演示文稿。当用户要求制作PPT、演示文稿、幻灯片时使用。

            Args:
                topic: PPT 主题（必须忠实反映用户的原始需求，不得擅自修改或替换主题内容）
                num_slides: 幻灯片数量 (4-20, 默认8)
                style: 风格 - professional(商务), creative(创意), academic(学术), business(商业)
                template: 模板 - default(商务蓝), modern(现代紫), dark(暗夜黑), gradient(活力橙)
            """
            logger.info(f"[Tool] generate_ppt: topic={topic}, slides={num_slides}, style={style}")
            try:
                # 优先使用 LLM 生成高质量内容
                if llm is not None:
                    try:
                        ppt_data = asyncio.run(generate_ppt_content_with_llm(
                            topic=topic,
                            num_slides=num_slides,
                            style=style,
                            template=template,
                            llm=llm
                        ))
                    except Exception as e:
                        logger.warning(f"[Tool] LLM 生成失败，降级到基础生成: {e}")
                        ppt_data = generate_ppt_content(topic, num_slides, style)
                else:
                    ppt_data = generate_ppt_content(topic, num_slides, style)
                
                ppt_data.template = template
                current_ppt["data"] = ppt_data
                result = {
                    "success": True,
                    "title": ppt_data.title,
                    "subtitle": ppt_data.subtitle,
                    "slides_count": len(ppt_data.slides),
                    "slides": [{
                        "index": i,
                        "title": s.title,
                        "content": s.content,
                        "layout": s.layout,
                        "notes": s.notes,
                        "subtitle": s.subtitle
                    } for i, s in enumerate(ppt_data.slides)]
                }
                return json.dumps(result, ensure_ascii=False)
            except Exception as e:
                return json.dumps({"error": str(e)})

        @tool
        def update_ppt_slide(slide_index: int, title: str = "", content: list[str] = []) -> str:
            """更新 PPT 幻灯片内容。当用户要求修改某一页时使用。

            Args:
                slide_index: 幻灯片索引 (从0开始)
                title: 新标题 (可选)
                content: 新内容要点列表 (可选)
            """
            if not current_ppt["data"]:
                return json.dumps({"error": "没有 PPT 数据，请先生成 PPT"})
            try:
                updates = {}
                if title:
                    updates["title"] = title
                if content:
                    updates["content"] = content
                update_slide_content(current_ppt["data"], slide_index, updates)
                return json.dumps({"success": True, "slide_index": slide_index})
            except Exception as e:
                return json.dumps({"error": str(e)})

        @tool
        def add_ppt_slide(slide_index: int, title: str = "新幻灯片", content: list[str] = []) -> str:
            """添加新的幻灯片。当用户要求增加一页时使用。

            Args:
                slide_index: 插入位置索引
                title: 幻灯片标题
                content: 内容要点列表
            """
            if not current_ppt["data"]:
                return json.dumps({"error": "没有 PPT 数据，请先生成 PPT"})
            try:
                new_slide = SlideContent(title=title, content=content or ["• 要点一", "• 要点二", "• 要点三"])
                add_slide(current_ppt["data"], slide_index, new_slide)
                return json.dumps({"success": True, "total_slides": len(current_ppt["data"].slides)})
            except Exception as e:
                return json.dumps({"error": str(e)})

        @tool
        def export_ppt() -> str:
            """导出 PPT 为 .pptx 文件。当用户要求导出、下载PPT时使用。"""
            if not current_ppt["data"]:
                return json.dumps({"error": "没有 PPT 数据，请先生成 PPT"})
            try:
                filename = f"ppt_{uuid.uuid4().hex[:8]}.pptx"
                output_path = Path(self.project_root) / "output" / "ppt" / filename
                output_path.parent.mkdir(parents=True, exist_ok=True)
                create_ppt_file(current_ppt["data"], str(output_path))
                return json.dumps({"success": True, "download_url": f"/api/ppt/download/{filename}"})
            except Exception as e:
                return json.dumps({"error": str(e)})

        self.tools.update({
            "generate_ppt": generate_ppt,
            "update_ppt_slide": update_ppt_slide,
            "add_ppt_slide": add_ppt_slide,
            "export_ppt": export_ppt,
        })


def _resolve_path(path: str, project_root: str) -> Path:
    """将路径解析为绝对路径，防止路径遍历攻击"""
    root = Path(project_root).resolve()
    p = Path(path)
    
    # 拒绝绝对路径
    if p.is_absolute():
        raise ValueError(f"安全错误: 绝对路径不允许访问: {path}")
    
    # 解析并规范化路径
    resolved = (root / p).resolve()
    
    # 检查是否在项目根目录内
    if not resolved.is_relative_to(root):
        raise ValueError(f"安全错误: 路径遍历不允许: {path}")
    
    return resolved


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
