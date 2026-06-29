"""Tests for tools."""

import tempfile
from pathlib import Path
from agent.tools.file_ops import get_tools


def test_read_file():
    with tempfile.TemporaryDirectory() as tmpdir:
        test_file = Path(tmpdir) / "test.txt"
        test_file.write_text("hello\nworld\n")

        tools = get_tools(tmpdir)
        read_file = tools[0]

        result = read_file.invoke({"path": "test.txt"})
        assert "hello" in result
        assert "world" in result


def test_write_file():
    with tempfile.TemporaryDirectory() as tmpdir:
        tools = get_tools(tmpdir)
        write_file = tools[1]

        result = write_file.invoke({"path": "output.txt", "content": "test content"})
        assert "Successfully wrote" in result

        written = Path(tmpdir) / "output.txt"
        assert written.read_text() == "test content"


def test_read_nonexistent_file():
    with tempfile.TemporaryDirectory() as tmpdir:
        tools = get_tools(tmpdir)
        read_file = tools[0]

        result = read_file.invoke({"path": "nonexistent.txt"})
        assert "Error" in result


def test_list_directory():
    with tempfile.TemporaryDirectory() as tmpdir:
        (Path(tmpdir) / "file1.txt").write_text("a")
        (Path(tmpdir) / "file2.txt").write_text("b")
        (Path(tmpdir) / "subdir").mkdir()

        tools = get_tools(tmpdir)
        list_dir = tools[2]

        result = list_dir.invoke({"path": "."})
        assert "file1.txt" in result
        assert "file2.txt" in result
        assert "subdir" in result
