"""`make readme`: scripts/readme/use-of-ai.py gives every README the same "Use of AI." paragraph (run on scratch folders, never on ./projects)."""

import shutil
import subprocess
import sys

import pytest

from tests.paths import ROOT, SCRIPTS

SCRIPT = SCRIPTS / "readme" / "use-of-ai.py"
TEXT = ("**Use of AI.** An AI assistant (Claude) reviewed the finished project against the subject, pointed out failures and explained why "
        "they did not match the subject, and proposed fixes.")


def run(folder, *args):
    return subprocess.run([sys.executable, "-I", str(SCRIPT), str(folder), *args], capture_output=True, text=True, timeout=60)


def put(folder, name, text):
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode())
    return path


def test_a_paragraph_of_any_length_becomes_the_one_line(tmp_path):
    wrapped = put(tmp_path, "a/README.md", "# A\n\n**Use of AI.** An AI assistant (Claude) reviewed the project and\nfound things,\nthen rewrote it.\n\n## Next\n\ntext\n")
    other = put(tmp_path, "b/README.md", "# B\n\n**Use of AI.** Something else entirely.\n")
    done = run(tmp_path)
    assert done.returncode == 0, done.stderr
    assert wrapped.read_text() == f"# A\n\n{TEXT}\n\n## Next\n\ntext\n"                  # what follows the blank line is not touched
    assert other.read_text() == f"# B\n\n{TEXT}\n"
    assert "2 changed" in done.stdout and "(had other wording)" in done.stdout


def test_the_same_words_on_several_lines_are_put_on_one_but_not_called_other_wording(tmp_path):
    words = TEXT.split(" ")
    path = put(tmp_path, "README.md", "\n".join([" ".join(words[:12]), " ".join(words[12:])]) + "\n\nend\n")
    done = run(tmp_path)
    assert path.read_text() == f"{TEXT}\n\nend\n"
    assert "other wording" not in done.stdout


def test_a_readme_that_is_right_is_not_rewritten_and_a_second_run_changes_nothing(tmp_path):
    right = put(tmp_path, "README.md", f"# P\n\n{TEXT}\n")
    wrong = put(tmp_path, "x/README.md", "**Use of AI.** old\n")
    before = right.stat().st_mtime_ns
    assert "1 changed, 1 already right" in run(tmp_path).stdout
    assert right.stat().st_mtime_ns == before
    after = wrong.read_bytes()
    assert "0 changed, 2 already right" in run(tmp_path).stdout
    assert wrong.read_bytes() == after


def test_line_endings_and_a_missing_final_newline_are_kept(tmp_path):
    crlf = put(tmp_path, "crlf/README.md", "# P\r\n\r\n**Use of AI.** old,\r\nwrapped\r\n\r\nend\r\n")
    bare = put(tmp_path, "bare/README.md", "# P\n\n**Use of AI.** old")
    run(tmp_path)
    assert crlf.read_bytes() == f"# P\r\n\r\n{TEXT}\r\n\r\nend\r\n".encode()
    assert bare.read_bytes() == f"# P\n\n{TEXT}".encode()


def test_a_readme_without_the_paragraph_is_left_alone_and_nothing_is_added(tmp_path):
    path = put(tmp_path, "README.md", "# P\n\nno paragraph here. Use of AI. mentioned in a sentence\n")
    before = path.read_bytes()
    done = run(tmp_path)
    assert path.read_bytes() == before
    assert "0 README(s)" in done.stdout


def test_only_a_paragraph_that_starts_a_line_outside_a_code_block_counts(tmp_path):
    text = "```\n**Use of AI.** in a code block\n```\n\n  **Use of AI.** indented, so not the paragraph\n\nsee **Use of AI.** here\n"
    path = put(tmp_path, "README.md", text)
    run(tmp_path)
    assert path.read_text() == text


def test_other_files_and_git_and_node_modules_are_not_touched(tmp_path):
    keep = {name: put(tmp_path, name, "**Use of AI.** old\n") for name in ("notes.md", "a/.git/README.md", "a/node_modules/pkg/README.md", "docs/readme.txt")}
    changed = put(tmp_path, "docs/ReadMe.md", "**Use of AI.** old\n")
    run(tmp_path)
    assert changed.read_text() == f"{TEXT}\n"
    assert all(path.read_text() == "**Use of AI.** old\n" for path in keep.values())


def test_dry_run_lists_what_would_change_and_writes_nothing(tmp_path):
    path = put(tmp_path, "p/README.md", "**Use of AI.** old\n")
    done = run(tmp_path, "--dry-run")
    assert done.returncode == 0 and path.read_text() == "**Use of AI.** old\n"
    assert "would change:" in done.stdout and "p/README.md" in done.stdout and "1 would change" in done.stdout


def test_not_a_folder_is_an_error(tmp_path):
    done = run(tmp_path / "missing")
    assert done.returncode == 1 and "is not a folder" in done.stderr


@pytest.mark.skipif(shutil.which("make") is None, reason="needs make")
def test_make_readme_runs_the_script_on_the_projects_folder_and_takes_arguments(tmp_path):
    shutil.copy(ROOT / "Makefile", tmp_path / "Makefile")
    out = subprocess.run(["make", "-n", "readme", "ARGS=--dry-run"], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert "scripts/readme/use-of-ai.py ./projects --dry-run" in out.stdout
    other = subprocess.run(["make", "-n", "readme", "PROJECTS_DIR=/somewhere"], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert "use-of-ai.py /somewhere" in other.stdout


# ---------------------------------------------------------------- a project that has no paragraph yet gets it


def test_a_project_readme_without_the_paragraph_gets_it_after_its_last_line(tmp_path):
    new = put(tmp_path, "libasm/README.md", "# libasm\n\nSome text.\n")
    done = run(tmp_path)
    assert done.returncode == 0, done.stderr
    assert new.read_text() == f"# libasm\n\nSome text.\n\n{TEXT}\n"
    assert "added:" in done.stdout and "1 project README(s) without it got one" in done.stdout
    again = run(tmp_path)
    assert new.read_text() == f"# libasm\n\nSome text.\n\n{TEXT}\n" and "added:" not in again.stdout        # once


def test_it_goes_at_the_end_of_the_resources_section_before_the_next_heading(tmp_path):
    new = put(tmp_path, "proj/README.md", "# P\n\n## Resources\n\n- a\n- b\n\n\n## Notes\n\ntext\n")
    run(tmp_path)
    assert new.read_text() == f"# P\n\n## Resources\n\n- a\n- b\n\n{TEXT}\n\n## Notes\n\ntext\n"
    last = put(tmp_path, "other/README.md", "# O\n\n## Resources\n\n- a\n")
    run(tmp_path)
    assert last.read_text() == f"# O\n\n## Resources\n\n- a\n\n{TEXT}\n"
    fenced = put(tmp_path, "fenced/README.md", "# F\n\n```\n## Resources\n```\n\ntext\n")                       # a heading in a code block is not one
    run(tmp_path)
    assert fenced.read_text() == f"# F\n\n```\n## Resources\n```\n\ntext\n\n{TEXT}\n"


def test_only_the_readme_of_a_project_is_given_it_not_what_a_project_holds(tmp_path):
    group = put(tmp_path, "cpp-modules/cpp00/README.md", "# cpp00\n")                       # a group without a README of its own: its folders are projects
    held = [put(tmp_path, "proj/libs/libft/README.md", "# libft\n"), put(tmp_path, "proj/eval_helper/x/README.md", "# x\n"),
            put(tmp_path, "proj/website/README.md", "# site\n"), put(tmp_path, "README.md", "# top\n"),
            put(tmp_path, "proj/README.md", f"# proj\n\n{TEXT}\n")]
    inside = put(tmp_path, "B/B_code/README.md", "# B_code\n")                               # B has a README: B_code is something B holds
    put(tmp_path, "B/README.md", f"# B\n\n{TEXT}\n")
    done = run(tmp_path)
    assert group.read_text() == f"# cpp00\n\n{TEXT}\n"
    assert [p.read_text() for p in held[:4]] == ["# libft\n", "# x\n", "# site\n", "# top\n"] and inside.read_text() == "# B_code\n"
    assert "1 project README(s) without it got one" in done.stdout


def test_a_dry_run_says_which_project_would_get_it_and_writes_nothing(tmp_path):
    new = put(tmp_path, "libasm/README.md", "# libasm\n")
    done = run(tmp_path, "--dry-run")
    assert new.read_text() == "# libasm\n" and "would add:" in done.stdout and "would get one" in done.stdout


def test_line_endings_and_a_missing_final_newline_are_kept_when_it_is_added(tmp_path):
    crlf = put(tmp_path, "a/README.md", "# A\r\n\r\ntext\r\n")
    bare = put(tmp_path, "b/README.md", "# B\n\ntext")
    run(tmp_path)
    assert crlf.read_bytes() == f"# A\r\n\r\ntext\r\n\r\n{TEXT}\r\n".encode()
    assert bare.read_text() == f"# B\n\ntext\n\n{TEXT}\n"
