"""`make permission`: scripts/permission/tests-permission.py gives the tests of every project the rights that make a clone runnable (run on scratch folders, never on ./projects)."""

import os
import shutil
import stat
import subprocess
import sys

import pytest

from tests.paths import ROOT, SCRIPTS

SCRIPT = SCRIPTS / "permission" / "tests-permission.py"
git_needed = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")


def run(folder, *args):
    return subprocess.run([sys.executable, "-I", str(SCRIPT), str(folder), *args], capture_output=True, text=True, timeout=60)


def put(folder, name, text="data\n", mode=0o644):
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode())
    path.chmod(mode)
    return path


def mode(path):
    return stat.S_IMODE(path.stat().st_mode)


def test_the_scripts_of_a_tests_folder_become_755_whatever_they_had(tmp_path):
    sh = put(tmp_path, "p/tests/mandatory.sh", "#!/bin/bash\necho hi\n", 0o644)
    bare = put(tmp_path, "p/tests/setup.sh", "echo no shebang, but .sh\n", 0o600)
    js = put(tmp_path, "p/tests/levels.js", "#!/usr/bin/env sh\necho js\n", 0o664)
    wide = put(tmp_path, "p/tests/bonus.sh", "#!/bin/bash\n", 0o777)
    done = run(tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    assert [mode(p) for p in (sh, bare, js, wide)] == [0o755] * 4          # 777 comes down to 755 too: nobody else may write
    assert "4 fixed" in done.stdout


def test_data_files_are_644_and_never_writable_by_others(tmp_path):
    fixture = put(tmp_path, "p/tests/expected.txt", "x\n", 0o666)
    makefile = put(tmp_path, "p/tests/Makefile", "all:\n", 0o600)
    run(tmp_path)
    assert mode(fixture) == 0o644 and mode(makefile) == 0o644


def test_a_fixture_in_a_subfolder_keeps_its_executable_bit_as_the_author_set_it(tmp_path):
    """webserv's tests/cgi/noexec.py must NOT be executable (the server has to refuse it); tests/cgi/echo.py must be."""
    noexec = put(tmp_path, "webserv/tests/cgi/noexec.py", "#!/usr/bin/python3\nprint('never seen')\n", 0o644)
    echo = put(tmp_path, "webserv/tests/cgi/echo.py", "#!/usr/bin/python3\n", 0o755)
    helper = put(tmp_path, "webserv/tests/programs/conventions.py", "#!/usr/bin/env python3\n", 0o664)
    odd = put(tmp_path, "webserv/tests/cgi/odd.py", "#!/usr/bin/python3\n", 0o777)
    run(tmp_path)
    assert mode(noexec) == 0o644 and mode(echo) == 0o755 and mode(helper) == 0o644
    assert mode(odd) == 0o755                                               # executable stays executable, but not 777
    assert "noexec.py" not in run(tmp_path, "--check").stdout


def test_a_program_somebody_put_in_tests_is_never_made_less_executable(tmp_path):
    program = put(tmp_path, "p/tests/driver", "\x7fELF not a script\n", 0o700)
    run(tmp_path)
    assert mode(program) == 0o755


def test_folders_that_hold_tests_become_755_but_not_other_folders(tmp_path):
    inner = put(tmp_path, "p/tests/cgi/a.txt").parent
    outer = tmp_path / "p" / "tests"
    inner.chmod(0o700)
    outer.chmod(0o700)
    other = put(tmp_path, "p/src/main.c", "int main;\n", 0o600)
    other.parent.chmod(0o700)
    try:
        run(tmp_path)
        assert mode(inner) == 0o755 and mode(outer) == 0o755
        assert mode(other) == 0o600 and mode(other.parent) == 0o700
    finally:
        other.parent.chmod(0o755)


def test_only_folders_called_tests_are_looked_at(tmp_path):
    mine = [put(tmp_path, "p/src/run.sh", "#!/bin/bash\n", 0o644), put(tmp_path, "p/test/run.sh", "#!/bin/bash\n", 0o644),
            put(tmp_path, "p/run.sh", "#!/bin/bash\n", 0o644), put(tmp_path, "p/node_modules/x/tests/run.sh", "#!/bin/bash\n", 0o644),
            put(tmp_path, "p/.git/tests/run.sh", "#!/bin/bash\n", 0o644)]
    done = run(tmp_path)
    assert [mode(p) for p in mine] == [0o644] * 5
    assert "0 tests folder(s)" in done.stdout


def test_check_changes_nothing_and_says_what_is_wrong_and_the_exit_status_follows(tmp_path):
    script = put(tmp_path, "p/tests/mandatory.sh", "#!/bin/bash\n", 0o644)
    done = run(tmp_path, "--check")
    assert script.stat().st_mode & 0o777 == 0o644
    assert done.returncode == 1 and "wrong:" in done.stdout and "644 -> 755" in done.stdout and "1 to fix" in done.stdout
    assert run(tmp_path).returncode == 0
    again = run(tmp_path, "--check")
    assert again.returncode == 0 and "0 to fix" in again.stdout and "wrong:" not in again.stdout


def test_fixing_twice_changes_nothing_the_second_time(tmp_path):
    put(tmp_path, "p/tests/mandatory.sh", "#!/bin/bash\n", 0o644)
    put(tmp_path, "p/tests/data/in.txt", "x\n", 0o666)
    assert "fixed:" in run(tmp_path).stdout
    again = run(tmp_path)
    assert "fixed:" not in again.stdout and "0 fixed" in again.stdout


def test_a_windows_line_ending_in_the_shebang_is_a_problem_to_fix_by_hand(tmp_path):
    put(tmp_path, "p/tests/mandatory.sh", "#!/bin/bash\r\necho hi\r\n", 0o644)
    done = run(tmp_path)
    assert done.returncode == 1 and "problem:" in done.stdout and "Windows line ending" in done.stdout
    assert "1 problem(s)" in done.stdout


def test_an_interpreter_that_is_not_installed_is_only_a_note(tmp_path):
    put(tmp_path, "p/tests/mandatory.sh", "#!/no/such/interpreter\n", 0o644)
    put(tmp_path, "p/tests/other.sh", "#!/usr/bin/env no-such-program-anywhere\n", 0o644)
    done = run(tmp_path)
    assert done.returncode == 0 and done.stdout.count("note:") == 2 and "is not installed" in done.stdout


@git_needed
def test_in_a_repository_only_the_files_git_knows_are_touched(tmp_path):
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    git = lambda *a: subprocess.run(["git", "-C", str(tmp_path / "p"), *a], env=env, capture_output=True, check=True)   # noqa: E731
    (tmp_path / "p").mkdir()
    git("init", "-q")
    tracked = put(tmp_path, "p/tests/mandatory.sh", "#!/bin/bash\n", 0o644)
    new = put(tmp_path, "p/tests/new.sh", "#!/bin/bash\n", 0o644)                       # not added yet: still a test of the project
    built = put(tmp_path, "p/tests/test_out/run.sh", "#!/bin/bash\n", 0o644)             # what the tests write: ignored
    put(tmp_path, "p/.gitignore", "test_out/\n")
    git("add", "tests/mandatory.sh", ".gitignore")
    built.parent.chmod(0o700)
    run(tmp_path)
    assert mode(tracked) == 0o755 and mode(new) == 0o755
    assert mode(built) == 0o644 and mode(built.parent) == 0o700
    changed = git("diff", "--summary").stdout.decode()
    assert "mode change 100644 => 100755 tests/mandatory.sh" in changed               # what git will record, to commit


def test_what_the_fix_makes_can_really_be_started_directly(tmp_path):
    script = put(tmp_path, "p/tests/mandatory.sh", "#!/bin/bash\nsource \"$(dirname \"$0\")/setup.sh\"\necho \"ran $HELPER\"\n", 0o644)
    put(tmp_path, "p/tests/setup.sh", "#!/bin/bash\nHELPER=ok\n", 0o644)
    with pytest.raises(PermissionError):
        subprocess.run([str(script)], cwd=tmp_path / "p")                              # before: what a fresh clone gives
    run(tmp_path)
    done = subprocess.run(["./tests/mandatory.sh"], cwd=tmp_path / "p", capture_output=True, text=True, timeout=30)
    assert done.returncode == 0 and done.stdout == "ran ok\n"


def test_not_a_folder_is_an_error(tmp_path):
    done = run(tmp_path / "missing")
    assert done.returncode == 1 and "is not a folder" in done.stderr


@pytest.mark.skipif(shutil.which("make") is None, reason="needs make")
def test_make_permission_runs_the_script_on_the_projects_folder_and_takes_arguments(tmp_path):
    shutil.copy(ROOT / "Makefile", tmp_path / "Makefile")
    out = subprocess.run(["make", "-n", "permission", "ARGS=--check"], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert "scripts/permission/tests-permission.py ./projects --check" in out.stdout
    other = subprocess.run(["make", "-n", "permission", "PROJECTS_DIR=/somewhere"], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert "tests-permission.py /somewhere" in other.stdout


# ---------------------------------------------------------------- always editable by you


def test_a_read_only_script_or_folder_becomes_editable(tmp_path):
    script = put(tmp_path, "p/tests/mandatory.sh", "#!/bin/bash\n", 0o555)                 # (an editor says "access denied" on it)
    data = put(tmp_path, "p/tests/data/in.txt", "x\n", 0o444)
    data.parent.chmod(0o555)
    tests = tmp_path / "p" / "tests"
    tests.chmod(0o555)
    try:
        done = run(tmp_path)
        assert done.returncode == 0, done.stdout
        for path in (script, data, data.parent, tests):
            assert os.access(path, os.W_OK), path
        script.write_text("#!/bin/bash\necho edited\n")                                    # what the editor does
        assert mode(script) == 0o755 and mode(data) == 0o644 and mode(tests) == 0o755
    finally:
        tests.chmod(0o755)
        data.parent.chmod(0o755)


@pytest.mark.skipif(not hasattr(os, "chflags") or not hasattr(stat, "UF_IMMUTABLE"), reason="needs the BSD file flags of macOS")
def test_a_script_locked_with_uchg_is_unlocked(tmp_path):
    script = put(tmp_path, "p/tests/mandatory.sh", "#!/bin/bash\n", 0o755)
    os.chflags(script, stat.UF_IMMUTABLE)
    try:
        check = run(tmp_path, "--check")
        assert check.returncode == 1 and "locked (uchg): not editable" in check.stdout
        with pytest.raises(PermissionError):
            script.write_text("x")
        done = run(tmp_path)
        assert done.returncode == 0 and "locked (uchg)" in done.stdout, done.stdout
        script.write_text("#!/bin/bash\necho edited\n")
        assert os.stat(script).st_flags & stat.UF_IMMUTABLE == 0
    finally:
        os.chflags(script, 0)


def test_a_file_that_somebody_else_owns_is_reported_with_the_command_that_fixes_it(tmp_path, monkeypatch, capsys):
    import importlib.util
    spec = importlib.util.spec_from_file_location("tests_permission", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    other = put(tmp_path, "p/tests/mandatory.sh", "#!/bin/bash\n", 0o644)
    mine = put(tmp_path, "p/tests/setup.sh", "#!/bin/bash\n", 0o644)
    real_uid = os.getuid()
    real_stat = module.Path.stat

    def stat_as_root_owner(self, *args, **kwargs):
        info = real_stat(self, *args, **kwargs)
        if self.name == "mandatory.sh":                                                    # (as if a Docker run as root had written it)
            fields = list(info)
            fields[stat.ST_UID] = real_uid + 1
            return os.stat_result(fields)
        return info
    monkeypatch.setattr(module.Path, "stat", stat_as_root_owner)
    monkeypatch.setattr(module.pwd, "getpwuid", lambda uid: type("P", (), {"pw_name": "root" if uid != real_uid else "me"})())
    monkeypatch.setattr(sys, "argv", ["tests-permission.py", str(tmp_path)])
    assert module.main() == 1
    out = capsys.readouterr().out
    assert "mandatory.sh: is owned by root, so you cannot change or edit it: sudo chown -R me" in out
    assert mode(other) == 0o644                                                            # not touched: it could not be
    assert mode(mine) == 0o755                                                             # the others are still fixed
