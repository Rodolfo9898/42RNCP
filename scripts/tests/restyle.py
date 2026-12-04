"""Give the tests of every project the same look (used by `make tests-style`): the shared scripts/tests/ui.sh, as tests/ui.sh.

For each project's tests/ folder under FOLDER (and each C++ module's: cpp-modules/cpp00/tests), it
  - copies scripts/tests/ui.sh to tests/ui.sh, and sources it from tests/setup.sh;
  - turns what the scripts print into calls of it: `echo "  PASS  text"` -> `ui_pass "text"` (FAIL, SKIP likewise), `echo "### title"` -> `ui_section "title"`
    (`ui_skip` when the line says a check was skipped), the helpers `title()`/`section()` the same way, and the last line of a script,
    `echo "### mandatory: $FAILS failed check(s)"` (or the `finish` of libasm and computorv2, or the end of a C++ exercise), -> `ui_summary`.
Only what is printed changes: the checks, the counting of FAILS and the exit status (the number of failed checks) are not touched. A project
the repositories nested in a project (libs/...: they get it from their own project) are left alone.

    python3 -I scripts/tests/restyle.py [FOLDER] [--check]

FOLDER is ./projects by default. --check changes nothing, lists the projects whose tests are not in the shared look, and exits with 1 if there is one.
"""

import argparse
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
UI = HERE / "ui.sh"
MAKEFILE = HERE / "makefile_checks.sh"
# no program is built by their `make` (or it is a Docker stack whose `make fclean` deletes volumes): the Makefile checks are not added
NO_MAKEFILE_CHECKS = {"born2beroot", "netpractice", "inception", "ft_transcendence", "42run"}
SKIPPED_TEXT = re.compile(r"skipp|not available|not installed|cannot run|no display|needs ", re.I)
STRING = r'((?:[^"\\]|\\.)*)'                                   # the inside of a double-quoted shell string

# (pattern, replacement) applied to every script of a tests/ folder, in this order
PRINTS = [
    (re.compile(r'echo "  PASS  ' + STRING + '"'), r'ui_pass "\1"'),
    (re.compile(r'echo "  FAIL  ' + STRING + '"'), r'ui_fail "\1"'),
    (re.compile(r'echo "  SKIP  ' + STRING + '"'), r'ui_skip "\1"'),
    (re.compile(r'(?m)^(\s*)echo "### (mandatory|bonus): \$FAILS failed check\(s\)"\s*$'), r'\1ui_summary \2 "$FAILS"'),
    (re.compile(r'(?m)^(\s*)echo "(mandatory|bonus): \$FAILS failed check\(s\), (logs in [^"]*)"\s*$'), r'\1ui_summary \2 "$FAILS" "\3"'),
    (re.compile(r'title\(\) \{ echo; echo "== \$1"; \}'), r'title() { ui_section "$1"; }'),
    (re.compile(r"section\(\) \{ printf '\\n%s\\n' \"\$1\"; \}"), r'section() { ui_section "$1"; }'),
    (re.compile(r'section\(\) \{ # \$1 = title\n\techo\n\techo "\$1"\n\}'), 'section() { # $1 = title\n\tui_section "$1"\n}'),
    # the end of libasm's and computorv2's tests
    (re.compile(r'\techo\n\tif \[ "\$FAILS" -eq 0 \]; then\n\t\techo "All \$SUITE checks passed"\n\telse\n\t\techo "\$FAILS \$SUITE check\(s\) failed \((details in [^"]*)\)"\n\tfi\n'),
     r'\tui_summary "$SUITE" "$FAILS" "\1"\n'),
    (re.compile(r'\techo\n\tif \[ "\$FAILS" -eq 0 \]; then\n\t\techo "All checks passed\."\n\telse\n\t\techo "\$FAILS check\(s\) failed\."\n\tfi\n'),
     r'\tui_summary tests "$FAILS"\n'),
]
SECTION = re.compile(r'(?m)^(\s*)echo "### ' + STRING + r'"\s*$')


def section_line(m):
    text = m.group(2)
    return f'{m.group(1)}{"ui_skip" if SKIPPED_TEXT.search(text) else "ui_section"} "{text}"'


def restyle_text(name: str, text: str) -> str:
    for pattern, replacement in PRINTS:
        text = pattern.sub(replacement, text)
    text = SECTION.sub(section_line, text)
    if re.fullmatch(r"(ex\d+|brain)\.sh", name) and "ui_summary" not in text:
        # a C++ exercise: its own summary before the exit
        text = re.sub(r'(?m)^exit "?\$FAILS"?\s*$', 'ui_summary "$(basename "$0" .sh)" "$FAILS"\nexit "$FAILS"', text)
    return text


def source_line(text: str) -> str:
    """tests/setup.sh with the line that sources ui.sh, after its opening comment."""
    if re.search(r'(?m)^\s*(\.|source)\s+.*ui\.sh"?\s*$', text):                 # (a comment that names ui.sh does not count)
        return text
    lines = text.splitlines(keepends=True)
    at = 0
    while at < len(lines) and (at == 0 or lines[at].startswith("#") or not lines[at].strip()):
        at += 1
    lines.insert(at, '. "$(dirname "${BASH_SOURCE[0]}")/ui.sh"\n\n')
    return "".join(lines)


def has_own_makefile_checks(folder: Path) -> bool:
    """The tests already check clean, fclean, re and no relink by themselves (ft_script, libft...): they keep their own. (Those that call
    makefile_checks use the shared helper, which is refreshed like ui.sh.)"""
    text = "".join(p.read_text(errors="replace") for p in folder.glob("*.sh") if p.name not in ("ui.sh", "makefile.sh"))
    return "makefile_checks" not in text and "relink" in text and "fclean" in text and "make re" in text


def add_makefile_checks(folder: Path, new: dict):
    """Adds tests/makefile.sh, its source line in setup.sh and the call in the first script that runs the checks."""
    mk = MAKEFILE.read_text()
    target = folder / "makefile.sh"
    if not target.exists() or target.read_text() != mk:
        new[target] = mk
    setup = new.get(folder / "setup.sh", (folder / "setup.sh").read_text(errors="surrogateescape"))
    if not re.search(r'(?m)^\s*(\.|source)\s+.*makefile\.sh"?\s*$', setup):
        setup = re.sub(r'(?m)^(\s*(?:\.|source)\s+.*ui\.sh"?\s*)$', r'\1\n. "$(dirname "${BASH_SOURCE[0]}")/makefile.sh"', setup, count=1)
        new[folder / "setup.sh"] = setup
    first = folder / "mandatory.sh"
    if not first.exists():
        exercises = sorted(folder.glob("ex*.sh"))
        first = exercises[0] if exercises else None
    if first is None:
        return
    text = new.get(first, first.read_text(errors="surrogateescape"))
    if "makefile_checks" not in text:
        # right after the line that sources setup.sh (and the lines that set the program up from it)
        text, n = re.subn(r'(?m)^(\s*(?:\.|source)\s+.*setup\.sh"?\s*)$', r'\1\nmakefile_checks', text, count=1)
        if n:
            new[first] = text


def tests_folders(root: Path):
    nested = {"libs", "libft", "eval_helper", "test_out", "build"}          # (what a project holds: not at the top, where every folder is a project)
    for folder, dirs, _ in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in {".git", "node_modules"} and (Path(folder) == root or d not in nested))
        if os.path.basename(folder) != "tests":
            continue
        dirs[:] = []
        rel = Path(folder).relative_to(root).parts[:-1]
        group_is_repo = len(rel) == 2 and (root / rel[0] / ".git").exists()
        if len(rel) == 1 or (len(rel) == 2 and not group_is_repo):
            yield Path(folder)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", nargs="?", default="projects")
    parser.add_argument("--no-makefile-checks", action="store_true", help="do not add the Makefile checks (tests/makefile.sh)")
    parser.add_argument("--check", action="store_true", help="change nothing; list the projects not in the shared look; exit 1 if there is one")
    args = parser.parse_args()
    root = Path(args.folder)
    if not root.is_dir():
        print(f"{root} is not a folder.", file=sys.stderr)
        return 1
    ui = UI.read_text()
    changed = right = 0
    for folder in tests_folders(root):
        label = folder.parent.relative_to(root)
        if not (folder / "setup.sh").exists():                  # tests of another kind (a verify.sh of a project being written): not this look
            continue
        scripts = sorted(p for p in folder.glob("*.sh") if p.name not in ("ui.sh", "display.sh"))
        new = {}
        for script in scripts:
            text = script.read_text(encoding="utf-8", errors="surrogateescape")
            out = restyle_text(script.name, text)
            if script.name == "setup.sh":
                out = source_line(out)
            if out != text:
                new[script] = out
        if not args.no_makefile_checks and label.parts[0] not in NO_MAKEFILE_CHECKS and (folder.parent / "Makefile").exists() and not has_own_makefile_checks(folder):
            add_makefile_checks(folder, new)
        ui_copy = folder / "ui.sh"
        if not ui_copy.exists() or ui_copy.read_text() != ui:
            new[ui_copy] = ui
        if not new:
            right += 1
            continue
        changed += 1
        print(f"{'to restyle' if args.check else 'restyled'}: {label}  ({', '.join(sorted(p.name for p in new))})")
        if not args.check:
            for path, text in new.items():
                existed = path.exists()
                mode = path.stat().st_mode & 0o777 if existed else 0o755
                path.write_text(text, encoding="utf-8", errors="surrogateescape")
                path.chmod(mode)
    verb = "to restyle" if args.check else "restyled"
    print(f"{changed + right} project(s) under {root}: {changed} {verb}, {right} already in the shared look.")
    return 1 if args.check and changed else 0


if __name__ == "__main__":
    sys.exit(main())
