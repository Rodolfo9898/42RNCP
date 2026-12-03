"""Checks the include style of the projects (used by `make include-style`).

A project that has an include/core/ folder keeps its defines, enums and libs there, and
  - core/*structs.h (or .hpp) includes the others (libs, defines, enums), in that folder;
  - the main header, the one at the root of include/, includes core/ only through that structs file;
  - a source file (.c, .cpp) never reaches into core/ on its own: it includes the main header. (A header of include/ may include
    what it needs from core/, so that each header compiles on its own.)
A C++ module has no structs file (it holds classes, not structs): its main header includes core/'s files itself, libs first,
and the same rule applies to the sources.

    python3 -I scripts/tests/include-style.py [FOLDER]

FOLDER is ./projects by default. Prints each violation and exits with 1 if there is one.
"""

import os
import re
import sys
from pathlib import Path

INCLUDE = re.compile(r'^\s*#\s*include\s+"([^"]+)"', re.M)
SKIP = {".git", "node_modules", "libs", "libft", "eval_helper", "build", "test_out", "cpp_utils", "tests", "resources"}


def includes(path: Path):
    return INCLUDE.findall(path.read_text(errors="replace"))


def core_name(inc: str):
    """`core/x.h`, `../core/x.hpp`, `../../include/core/x.h` -> `x.h`; None when it is not a core header."""
    m = re.search(r"(?:^|/)core/([^/]+\.(?:h|hpp))$", inc)
    return m.group(1) if m else None


def check(include_dir: Path, root: Path):
    problems = []
    core = include_dir / "core"
    where = include_dir.parent.relative_to(root)
    heads = sorted(p for p in core.iterdir() if p.suffix in (".h", ".hpp"))
    structs = [p for p in heads if re.search(r"structs\.h(pp)?$", p.name)]
    mains = sorted(p for p in include_dir.iterdir() if p.suffix in (".h", ".hpp") and p.is_file())
    if not heads or not mains:
        return problems
    if structs:
        s = structs[0]
        got = {Path(i).name for i in includes(s)}
        for h in heads:
            if h != s and h.name not in got:
                problems.append(f"{where}: {s.relative_to(root)} does not include {h.name}")
        for m in mains:
            via = [i for i in includes(m) if core_name(i)]
            if [core_name(i) for i in via] != [s.name]:
                problems.append(f"{where}: {m.relative_to(root)} includes core/ as {[core_name(i) for i in via]}, it must include only core/{s.name}")
    else:
        for m in mains:
            got = [core_name(i) for i in includes(m) if core_name(i)]
            missing = [h.name for h in heads if h.name not in got]
            if missing:
                problems.append(f"{where}: {m.relative_to(root)} does not include core/{', core/'.join(missing)}")
            elif got and got[0].split(".")[0] != "libs":
                problems.append(f"{where}: {m.relative_to(root)} includes core/{got[0]} before core/libs")
    # a source file includes the main header, not core/ (a header of include/ may include what it needs: each one compiles on its own)
    for folder, dirs, files in os.walk(include_dir.parent):
        dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith("test_out") and d not in ("core", "include")]
        for f in files:
            p = Path(folder, f)
            if p.suffix not in (".c", ".cpp"):
                continue
            for i in includes(p):
                if core_name(i):
                    problems.append(f"{where}: {p.relative_to(root)} includes {i} itself: include the main header")
    return problems


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "projects")
    if not root.is_dir():
        print(f"{root} is not a folder.", file=sys.stderr)
        return 1
    found, projects = [], 0
    for folder, dirs, _ in os.walk(root):
        dirs[:] = sorted(d for d in dirs if (d not in SKIP and not d.startswith("test_out")) or Path(folder) == root)
        if os.path.basename(folder) == "include" and (Path(folder) / "core").is_dir():
            projects += 1
            found += check(Path(folder), root)
    for line in sorted(set(found)):
        print(f"include style: {line}")
    print(f"{projects} include/ folder(s) with a core/ under {root}: {len(set(found))} problem(s).")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
