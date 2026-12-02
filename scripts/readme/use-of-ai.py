"""Give every README under a folder the same "Use of AI." paragraph (used by `make readme`).

The paragraph starts at a line that begins with `**Use of AI.**` and runs to the next blank line (or the end of the file); however many lines
it had, it becomes the one line in TEXT. A README that already has exactly that text is not touched. Line endings are kept, and so is a
missing newline at the end of the file.

A README that has no such paragraph gets it, but only when it is the README of a project: FOLDER/<project>/README.md, or
FOLDER/<group>/<project>/README.md when <group> is a folder of projects (cpp-modules/cpp00) with no README of its own. It goes at the end
of the `## Resources` section (before the next heading), or at the end of the file when there is none. The READMEs of what a project
holds (libs/, eval_helper/, a website...) and any README outside a project are left alone, so a new project is picked up and a
third-party library is not.

    python3 -I scripts/readme/use-of-ai.py [FOLDER] [--dry-run]

FOLDER is ./projects by default. With --dry-run nothing is written: it prints what would change. Exit status: 0, or 1 when FOLDER is not a folder.
"""

import argparse
import os
import re
import sys
from pathlib import Path

TEXT = ("**Use of AI.** An AI assistant (Claude) reviewed the finished project against the subject, pointed out failures and explained why "
        "they did not match the subject, and proposed fixes.")
START = "**Use of AI.**"
SKIP_DIRS = {".git", "node_modules"}


def is_readme(name: str) -> bool:
    return name.lower().startswith("readme") and name.lower().endswith((".md", ".markdown"))


def ending(line: str) -> str:
    """The line terminator of `line` ('' on the last line of a file with no final newline)."""
    return line[len(line.rstrip("\r\n")):]


def rewrite(text: str):
    """(new text, paragraphs replaced, paragraphs that had other wording). A paragraph inside a ``` or ~~~ block is not one."""
    lines = text.splitlines(keepends=True)
    out, replaced, customised, i, fence = [], 0, 0, 0, None
    while i < len(lines):
        line = lines[i]
        mark = line.lstrip()[:3]
        if mark in ("```", "~~~"):
            fence = None if fence == mark else (fence or mark)
        if fence is None and line.startswith(START):
            j = i
            while j < len(lines) and lines[j].strip():
                j += 1
            new = TEXT + ending(lines[j - 1])
            if lines[i:j] != [new]:
                replaced += 1
                customised += " ".join(part.strip() for part in lines[i:j]) != TEXT      # (same words on several lines are not "other wording")
            out.append(new)
            i = j
            continue
        out.append(line)
        i += 1
    return "".join(out), replaced, customised


def is_project_readme(path: Path, root: Path) -> bool:
    """FOLDER/<project>/README.md, or FOLDER/<group>/<project>/README.md under a group that has no README and is not a repository."""
    parts = path.relative_to(root).parts
    if len(parts) == 2:
        return True
    group = root / parts[0]
    return len(parts) == 3 and not (group / "README.md").exists() and not (group / ".git").exists()


def add_paragraph(text: str) -> str:
    """`text` with the paragraph at the end of its Resources section (before the next heading), or at the end of the file."""
    eol = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    at, fence, in_resources = len(lines), None, False
    for i, line in enumerate(lines):
        mark = line.lstrip()[:3]
        if mark in ("```", "~~~"):
            fence = None if fence == mark else (fence or mark)
        elif fence is None and re.match(r"#{1,6}[ \t]+\S", line):
            if in_resources:
                at = i
                break
            in_resources = bool(re.match(r"#{1,6}[ \t]+Resources[ \t]*$", line.rstrip("\r\n"), re.I))
    while at > 0 and not lines[at - 1].strip():
        at -= 1                                                 # (right after the last line of text, not after the blank lines)
    head, tail = lines[:at], lines[at:]
    if head and not head[-1].endswith(("\n", "\r")):
        head[-1] += eol
    rest = tail[next((k for k, l in enumerate(tail) if l.strip()), len(tail)):]       # (what follows, without the blank lines before it)
    return "".join(head + ([eol] if head else []) + [TEXT + eol] + ([eol] if rest else []) + rest)


def readmes(root: Path):
    for folder, dirs, files in os.walk(root):                       # (symlinked folders are not followed)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            path = Path(folder, name)
            if is_readme(name) and path.is_file() and not path.is_symlink():
                yield path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", nargs="?", default="projects")
    parser.add_argument("--dry-run", action="store_true", help="print what would change and write nothing")
    args = parser.parse_args()
    root = Path(args.folder)
    if not root.is_dir():
        print(f"{root} is not a folder.", file=sys.stderr)
        return 1
    seen = changed = added = 0
    for path in readmes(root):
        try:
            with open(path, encoding="utf-8", newline="") as f:         # newline="": the line endings stay as they are
                old = f.read()
        except (UnicodeDecodeError, OSError):
            continue
        if START not in old:
            if is_project_readme(path, root):
                added += 1
                print(f"{'would add' if args.dry_run else 'added'}: {path}  (it had no Use of AI. paragraph)")
                if not args.dry_run:
                    with open(path, "w", encoding="utf-8", newline="") as f:
                        f.write(add_paragraph(old))
            continue
        seen += 1
        new, replaced, customised = rewrite(old)
        if not replaced:
            continue
        changed += 1
        note = "  (had other wording)" if customised else ""
        print(f"{'would change' if args.dry_run else 'changed'}: {path}{note}")
        if not args.dry_run:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(new)
    verb = "would change" if args.dry_run else "changed"
    extra = f"; {added} project README(s) without it {'would get' if args.dry_run else 'got'} one" if added else ""
    print(f"{seen} README(s) with a \"Use of AI.\" paragraph under {root}, {changed} {verb}, {seen - changed} already right{extra}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
