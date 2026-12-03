"""Give the tests of every project the right access rights, so that whoever clones the repository can run them (used by `make permission`).

In every folder called `tests` under FOLDER (and in the repos nested in a project: libs/libft, libs/ft_ssl_md5, ...):

  the scripts directly in tests/   rwxr-xr-x (755)  a file that starts with `#!`, or ends in `.sh`: `./tests/mandatory.sh` works, not
                                   only `bash tests/mandatory.sh`. These are the ones a person runs.
  everything else                  its executable bit stays as the author set it, the rest is made regular: rwxr-xr-x (755) if it is
                                   executable, rw-r--r-- (644) if not. Files in the sub-folders of tests/ are fixtures and helpers, and
                                   their mode can be part of the test: webserv's tests/cgi/noexec.py must NOT be executable (the server has
                                   to refuse to run it), so it is never made so. Nothing is ever made less executable either.
  folders                          rwxr-xr-x (755)

Always editable by you: no file or folder of a tests/ folder is left read-only, locked with the macOS `uchg` flag (cleared), or owned by
somebody else, such as root after a Docker run (that one only you, with sudo, can change: the command prints the `sudo chown` to run).
After the fix every one of them is checked to be writable by you, so an editor does not meet "access denied" on tests/mandatory.sh.

Never 777, never writable by group or others. Only the files git knows (tracked, or new and not ignored) are touched: what the tests
build or write (test_out/, binaries...) is left as it is. Git records one bit of a file's rights, the executable one, so this is what
makes the clone of a repository runnable: the change shows up in `git status` as a mode change, to commit in the project's own repo.

    python3 -I scripts/permission/tests-permission.py [FOLDER] [--check]

FOLDER is ./projects by default. With --check nothing is changed: it prints what is wrong (and why a script could not be started
anyway: a Windows line ending in the `#!` line, an interpreter that is not installed) and exits with 1 if anything has to be fixed.
"""

import argparse
import os
import pwd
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


LOCKS = getattr(stat, "UF_IMMUTABLE", 0) | getattr(stat, "UF_APPEND", 0)     # (macOS and BSD: `chflags uchg`; clearing them is the owner's right)
SYSTEM_LOCKS = getattr(stat, "SF_IMMUTABLE", 0) | getattr(stat, "SF_APPEND", 0)


def owner_problem(path: Path):
    """Why `path` cannot be changed by this user, or None: it belongs to somebody else (root, after a Docker run...)."""
    uid = os.getuid()
    owner = path.stat().st_uid
    if uid == 0 or owner == uid:
        return None
    try:
        name = pwd.getpwuid(owner).pw_name
    except KeyError:
        name = str(owner)
    return f"is owned by {name}, so you cannot change or edit it: sudo chown -R {pwd.getpwuid(uid).pw_name} '{path}'"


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
            why = owner_problem(path)
            if why:
                print(f"problem: {path}: {why}")
                problems += 1
                continue
            info = path.stat()
            now, flags = stat.S_IMODE(info.st_mode), getattr(info, "st_flags", 0)
            if flags & SYSTEM_LOCKS:
                print(f"problem: {path}: has a system lock (schg) that only root can clear: sudo chflags noschg '{path}'")
                problems += 1
                continue
            locked = bool(flags & LOCKS)
            if now == mode and not locked:
                right += 1
            else:
                wrong += 1
                what = f"{now:03o} -> {mode:03o}" if now != mode else ""
                print(f"{'wrong' if args.check else 'fixed'}: {path}  {what}{'  ' if what and locked else ''}{'locked (uchg): not editable' if locked else ''}")
                if not args.check:
                    if locked:
                        os.chflags(path, flags & ~LOCKS)               # (before the chmod: a locked file refuses it)
                    os.chmod(path, mode)
            if not args.check and not os.access(path, os.W_OK):
                print(f"problem: {path}: is still not writable by you after the fix")
                problems += 1
    verb = "to fix" if args.check else "fixed"
    print(f"{folders} tests folder(s) under {root}: {wrong} {verb}, {right} already right" + (f", {problems} problem(s) to fix by hand" if problems else "") + ".")
    return 1 if problems or (args.check and wrong) else 0


if __name__ == "__main__":
    sys.exit(main())
