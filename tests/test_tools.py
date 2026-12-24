"""Tests for the built-in file tools exposed by ToolRegistry.

These exercise pure local logic only: no network, no API keys.
"""

import pytest

from agent.tools.registry import ToolRegistry


@pytest.fixture()
def tools(tmp_path):
    registry = ToolRegistry(str(tmp_path))
    return registry.tools


def test_registry_registers_builtin_tools(tools):
    for name in (
        "read_file",
        "write_file",
        "replace_in_file",
        "list_directory",
        "execute_command",
        "search_files",
    ):
        assert name in tools


def test_read_file(tools, tmp_path):
    (tmp_path / "test.txt").write_text("hello\nworld\n", encoding="utf-8")
    result = tools["read_file"].invoke({"path": "test.txt"})
    assert "hello" in result
    assert "world" in result


def test_read_file_line_range(tools, tmp_path):
    (tmp_path / "test.txt").write_text("one\ntwo\nthree\n", encoding="utf-8")
    result = tools["read_file"].invoke(
        {"path": "test.txt", "start_line": 2, "end_line": 2}
    )
    assert result == "two"


def test_read_nonexistent_file(tools):
    result = tools["read_file"].invoke({"path": "nonexistent.txt"})
    assert "Error" in result


def test_write_file_creates_directories(tools, tmp_path):
    result = tools["write_file"].invoke(
        {"path": "sub/output.txt", "content": "test content"}
    )
    assert "Successfully wrote" in result
    assert (tmp_path / "sub" / "output.txt").read_text(encoding="utf-8") == "test content"


def test_replace_in_file(tools, tmp_path):
    (tmp_path / "test.txt").write_text("hello world\n", encoding="utf-8")
    result = tools["replace_in_file"].invoke(
        {"path": "test.txt", "old_text": "world", "new_text": "haocode"}
    )
    assert "Replaced 1" in result
    assert (tmp_path / "test.txt").read_text(encoding="utf-8") == "hello haocode\n"


def test_list_directory(tools, tmp_path):
    (tmp_path / "file1.txt").write_text("a", encoding="utf-8")
    (tmp_path / "file2.txt").write_text("b", encoding="utf-8")
    (tmp_path / "subdir").mkdir()
    result = tools["list_directory"].invoke({"path": "."})
    assert "file1.txt" in result
    assert "file2.txt" in result
    assert "subdir" in result


def test_search_files(tools, tmp_path):
    (tmp_path / "a.py").write_text("def hello():\n    pass\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("x = 1\n", encoding="utf-8")
    result = tools["search_files"].invoke({"pattern": "hello"})
    assert "a.py" in result
    assert "b.py" not in result
