"""文件接口业务链路测试：护栏拒绝破坏性操作，正常流程不受影响。"""

import pytest

from agent.file_ops import delete_path, list_directory, rename_path, write_file


def test_delete_project_root_is_refused(tmp_path):
    (tmp_path / "keep.txt").write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="根目录"):
        delete_path(tmp_path, ".")
    assert (tmp_path / "keep.txt").exists()


def test_rename_onto_existing_file_is_refused(tmp_path):
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    (tmp_path / "b.txt").write_text("b", encoding="utf-8")
    with pytest.raises(ValueError, match="已存在"):
        rename_path(tmp_path, "a.txt", "b.txt")
    assert (tmp_path / "b.txt").read_text(encoding="utf-8") == "b"


def test_list_a_file_is_human_error_not_crash(tmp_path):
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    with pytest.raises(ValueError, match="不是目录"):
        list_directory(tmp_path, "a.txt")


def test_write_onto_directory_is_refused(tmp_path):
    (tmp_path / "sub").mkdir()
    with pytest.raises(ValueError, match="目录"):
        write_file(tmp_path, "sub", "content")


def test_traversal_and_absolute_paths_refused(tmp_path):
    with pytest.raises(ValueError):
        delete_path(tmp_path, "../outside.txt")
    with pytest.raises(ValueError):
        write_file(tmp_path, "/etc/passwd", "x")


def test_normal_write_rename_delete_flow(tmp_path):
    write_file(tmp_path, "sub/a.txt", "hello")
    rename_path(tmp_path, "sub/a.txt", "sub/b.txt")
    assert (tmp_path / "sub" / "b.txt").read_text(encoding="utf-8") == "hello"
    delete_path(tmp_path, "sub/b.txt")
    assert not (tmp_path / "sub" / "b.txt").exists()
