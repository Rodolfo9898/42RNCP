"""Give the tests of every project the right access rights, so that whoever clones the repository can run them (used by `make permission`).

In every folder called `tests` under FOLDER (and in the repos nested in a project: libs/libft, libs/ft_ssl_md5, ...):

  the scripts directly in tests/   rwxr-xr-x (755)  a file that starts with `#!`, or ends in `.sh`: `./tests/mandatory.sh` works, not
                                   only `bash tests/mandatory.sh`. These are the ones a person runs.
  everything else                  its executable bit stays as the author set it, the rest is made regular: rwxr-xr-x (755) if it is
                                   executable, rw-r--r-- (644) if not. Files in the sub-folders of tests/ are fixtures and helpers, and
                                   their mode can be part of the test: webserv's tests/cgi/noexec.py must NOT be executable (the server has
                                   to refuse to run it), so it is never made so. Nothing is ever made less executable either.
  folders                          rwxr-xr-x (755)

Never 777, never writable by group or others. Only the files git knows (tracked, or new and not ignored) are touched: what the tests
build or write (test_out/, binaries...) is left as it is. Git records one bit of a file's rights, the executable one, so this is what
makes the clone of a repository runnable: the change shows up in `git status` as a mode change, to commit in the project's own repo.

    python3 -I scripts/permission/tests-permission.py [FOLDER] [--check]

FOLDER is ./projects by default. With --check nothing is changed: it prints what is wrong (and why a script could not be started
anyway: a Windows line ending in the `#!` line, an interpreter that is not installed) and exits with 1 if anything has to be fixed.
"""

import argparse
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

SKIP_DIRS = {".git", "node_modules"}
SCRIPT, PLAIN, FOLDER_MODE = 0o755, 0o644, 0o755


def is_script(path: Path, head: bytes) -> bool:
    return head.startswith(b"#!") or path.suffix == ".sh"


def tracked_files(folder: Path):
    """The files of `folder` that git knows (tracked, or new and not ignored); every regular file when it is not in a repository."""
    done = subprocess.run(["git", "-C", str(folder), "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "."],
                          capture_output=True)
    if done.returncode == 0:
        names = {n for n in done.stdout.decode("utf-8", "surrogateescape").split("\0") if n}
        return sorted(folder / n for n in names)
    found = []                                                      # (not a repository: every regular file, but not .git or node_modules)
    for dirpath, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        found.extend(Path(dirpath, f) for f in sorted(files))
    return found


def tests_folders(root: Path):
    for folder, dirs, _ in os.walk(root):                           # (symlinked folders are not followed)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        if os.path.basename(folder) == "tests":
            dirs[:] = []                                            # what is inside is handled with it
            yield Path(folder)


def interpreter_problem(path: Path, first_line: bytes):
    """Why a script that is executable would still not start, or None. A missing interpreter depends on the machine: only a note."""
    if first_line.rstrip(b"\n").endswith(b"\r"):
        return "problem", "its #! line ends with a Windows line ending (\\r), so the interpreter is 'bash\\r': convert the file to \\n"
    words = first_line[2:].decode("utf-8", "replace").split()
    if first_line.startswith(b"#!") and words:
        program = words[1] if words[0].endswith("/env") and len(words) > 1 else words[0]
        found = os.path.exists(program) if "/" in program else shutil.which(program)
        if not found:
            return "note", f"its interpreter {program} is not installed on this computer"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", nargs="?", default="projects")
    parser.add_argument("--check", action="store_true", help="change nothing; list what is wrong; exit 1 if something has to be fixed")
    args = parser.parse_args()
    root = Path(args.folder)
    if not root.is_dir():
        print(f"{root} is not a folder.", file=sys.stderr)
        return 1
    folders = right = wrong = problems = 0
    for tests in tests_folders(root):
        folders += 1
        wanted = [(tests, FOLDER_MODE)]                             # (path, mode it should have)
        seen_dirs = {tests}
        for path in tracked_files(tests):
            if path.is_symlink() or not path.is_file():
                continue
            for parent in path.relative_to(tests).parents:          # the folders that hold a file we handle (not test_out/ and the like)
                if parent != Path(".") and tests / parent not in seen_dirs:
                    seen_dirs.add(tests / parent)
                    wanted.append((tests / parent, FOLDER_MODE))
            try:
                with open(path, "rb") as f:
                    first = f.readline(512)
            except OSError as error:
                print(f"problem: {path}: cannot be read ({error.strerror})")
                problems += 1
                continue
            entry_point = path.parent == tests and is_script(path, first)
            executable = entry_point or bool(path.stat().st_mode & 0o111)
            wanted.append((path, SCRIPT if executable else PLAIN))
            if executable and is_script(path, first):
                found = interpreter_problem(path, first)
                if found:
                    print(f"{found[0]}: {path}: {found[1]}")
                    problems += found[0] == "problem"
        for path, mode in wanted:
            now = stat.S_IMODE(path.stat().st_mode)
            if now == mode:
                right += 1
                continue
            wrong += 1
            print(f"{'wrong' if args.check else 'fixed'}: {path}  {now:03o} -> {mode:03o}")
            if not args.check:
                os.chmod(path, mode)
    verb = "to fix" if args.check else "fixed"
    print(f"{folders} tests folder(s) under {root}: {wrong} {verb}, {right} already right" + (f", {problems} problem(s) to fix by hand" if problems else "") + ".")
    return 1 if problems or (args.check and wrong) else 0


if __name__ == "__main__":
    sys.exit(main())
