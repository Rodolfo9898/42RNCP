"""The ruler of the READMEs and of the comments of the projects (used by `make readme-ruler`).

What a README and the comments of a project talk about is that project, not the subject's PDF and not the other projects. Under FOLDER
(./projects by default), in the READMEs, in the comments of every source, Makefile, script and test of a project (and in the texts a test prints):

  - a page of the subject is never named: `(libasm.pdf p.8)`, `(p.10)`, `(subject p.7)`, `(ft_printf.pdf p.3 and p.7)`, `, p.9)`, `(p.11: it changes...)`
    lose the reference and keep the sentence (`foo (libasm.pdf p.8) bar` -> `foo bar`; `(p.11: it changes)` -> `(it changes)`). This is done by
    the command itself. A reference it cannot take out without changing the sentence (one that is part of it: "the arguments of libasm.pdf p.10:")
    is listed, to be rewritten by hand;
  - another project is never named, except where it IS used: a project may name the libraries it contains (libft, ft_printf, get_next_line, a
    submodule of libs/...), and a README may name any project in its structure (a code block, or a section titled structure, layout, files,
    dependencies...): "libs/ft_ssl_md5  the md5 and sha256 of the other project" belongs there. Anywhere else the mention is listed, to be reworded.

    python3 -I scripts/readme/ruler.py [FOLDER] [--dry-run]

--dry-run changes nothing and lists everything it would change or flags. Without it the page references are removed in place (a file's mode is
kept) and what remains is listed. Exit status: 1 when something is left to rewrite by hand (or, with --dry-run, when anything is wrong), else 0.
Not looked at: nested repositories (libs/, libft/, eval_helper/, cpp_utils/), test_out/, build/, the verdict.md files, and the copies of the
shared tests/ui.sh and tests/makefile.sh (their source, scripts/tests/, is looked at instead).
"""

import argparse
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SKIP_DIRS = {".git", "node_modules", "libs", "libft", "eval_helper", "cpp_utils", "build", "test_out", "test_out_bonus", ".test-logs", "__pycache__",
             "objects", "uploads", "resources", ".stack-work", "target", "dist-newstyle", "vm-release"}
SKIP_FILES = {"verdict.md", "changes.md", "run-tests.sh", "package-lock.json"}
SHARED_COPIES = {"ui.sh", "makefile.sh"}                       # in a tests/ folder: copies of scripts/tests/ui.sh and makefile_checks.sh
SHARED_SOURCES = ["scripts/tests/ui.sh", "scripts/tests/makefile_checks.sh", "scripts/tests/include-style.py"]
EXTRA_NAMES = {"ft_ping", "ft_nm", "ft_malcolm", "ft_strace", "ft_shield", "ft_kalman", "so_long", "pipex", "fdf", "cub3d", "42sh", "ft_irc", "ft_containers"}   # projects not in ./projects
EVERYWHERE = {"libft"}                                         # a rule of the subjects ("no libft", "libft allowed"), named by projects that do not contain it
NOT_A_NAME = {"B", "malloc", "inception"}                      # a letter, a libc function, an English word
STRUCTURE_HEADING = re.compile(r"^#{1,6}\s+.*\b(structure|layout|files?|folders?|tree|organi[sz]ation|architecture|dependenc|submodule|librar|contents)", re.I)

# Phrases that speak of another project without its name: "the earlier projects", "builds upon the two before it", "like the other projects".
PROJECT_WORD = r"(?:42[ ]|C[ ]|C\+\+[ ]|school[ ])?projects?"
OTHER_PROJECTS = re.compile("|".join([
    rf"\b(?:previous|earlier|other|another|former|sibling|older|prior|preceding|later|following|next)[ ]{PROJECT_WORD}\b",
    rf"\b(?:the[ ])?(?:first|second|third|fourth|last)[ ](?:ft_\w+|42|C)[ ]project\b",
    r"\bbuilds?[ ]upon[ ](?:the[ ])?(?:first|second|third|two|three|previous)\b",
    r"\bbuilds?[ ](?:up)?on[ ](?:the[ ](?:work|code|sources)|our[ ]|computor|ft_|libs?/|a[ ]previous|top[ ]of[ ](?:the|our))",
    r"\bbased[ ]on[ ](?:the[ ]|our[ ]|a[ ])?(?:\w+[ ])?(?:project|work|code)\b",
    rf"\b(?:borrowed|ported|inherited|copied|adapted|carried|taken|reused|imported)[ ](?:over[ ])?from[ ](?:the|our|a|an|another|other|earlier|previous)[ ](?:\w+[ ])?{PROJECT_WORD}\b",
    rf"\b(?:reuses?|reused)[ ](?:the|our)[ ](?:\w+[ ])?{PROJECT_WORD}\b",
    rf"\b(?:as|like)[ ](?:in|with|for)?[ ]?(?:the|our)[ ](?:other|C|C\+\+|Go|Rust|Haskell|earlier|previous)[ ]{PROJECT_WORD}\b",
    rf"\b(?:style|layout|conventions?|structure|approach|design)[ ]of[ ](?:the|our)[ ](?:other|earlier|previous)[ ]{PROJECT_WORD}\b",
    r"\bown[ ]work[ ]from[ ]the[ ](?:earlier|previous)\b",
    r"\bour[ ]other[ ]projects?\b",
    r"\bthe[ ]author's[ ]own[ ]work\b",
]), re.I)

# --- the page references ---------------------------------------------------------------------------------------------------------------
NUM = r"pp?\.\d+"                                              # written "p.8" (no space): "mod p. 0" and "Knuth, p. 184" are not the subject
PAGE = rf"(?:[\w.+-]+\.pdf[ ])?(?:subject[ ])?{NUM}(?:(?:-|[ ]to[ ]|,[ ]|[ ]and[ ]|,[ ]and[ ])(?:pp?\.)?\d+)*"
PAGE_ONLY = re.compile(rf"[ ]?\({PAGE}\)")                     # "(p.8)", "(libasm.pdf p.8)", "(ft_printf.pdf p.3 and p.7)"
PAGE_HEAD = re.compile(rf"\({PAGE}[:,;] ")                     # "(p.11: it changes every time)" -> "(it changes every time)"
PAGE_TAIL = re.compile(rf",[ ]{PAGE}\)")                       # "(the one of the subject's genrsa, p.9)" -> "(the one of the subject's genrsa)"
PAGE_ANY = re.compile(rf"(?<![\w%])({PAGE})(?!\d)")            # what is left after those (a reference that is part of the sentence)
PDF_WORD = re.compile(r"\b[\w+-]+\.pdf\b(?!\))", re.I)         # "libasm.pdf" with no page (the file name of a subject)
PAGE_WORD = re.compile(r"(?:[ ]?\((?:pdf |subject )?pages? \d+(?:[-–]\d+)?\)|\bsubject pages? \d+)", re.I)


def strip_pages(text: str) -> str:
    text = PAGE_ONLY.sub("", text)
    text = PAGE_HEAD.sub("(", text)
    text = PAGE_TAIL.sub(")", text)
    return PAGE_WORD.sub(lambda m: "" if m.group(0).lstrip().startswith("(") else "the subject", text)


# --- the comments of a file ------------------------------------------------------------------------------------------------------------
def c_like_comments(lines, line_marks=("//",), block=("/*", "*/")):
    """[(line number, comment text)] of C, C++, Rust, JS, assembly (';' as line mark) sources: quotes are skipped, block comments span lines."""
    out, in_block = [], False
    for number, line in enumerate(lines, 1):
        i, text, quote = 0, [], None
        while i < len(line):
            if in_block:
                end = line.find(block[1], i)
                text.append(line[i:] if end < 0 else line[i:end])
                if end < 0:
                    break
                in_block, i = False, end + len(block[1])
            elif quote:
                if line[i] == "\\":
                    i += 1
                elif line[i] == quote:
                    quote = None
                i += 1
            elif block and line.startswith(block[0], i):
                in_block, i = True, i + len(block[0])
            elif any(line.startswith(m, i) for m in line_marks):
                text.append(line[i:])
                break
            elif line[i] in "\"'" and not (line[i] == "'" and i > 0 and (line[i - 1].isalnum() or line[i - 1] == "_")):
                quote, i = line[i], i + 1
            else:
                i += 1
        if text:
            out.append((number, " ".join(text)))
    return out


def hash_comments(lines, python=False):
    """[(line number, comment text)] of Makefile, shell, Python, YAML: '#' outside quotes, and the docstrings of Python."""
    out, in_doc = [], None
    for number, line in enumerate(lines, 1):
        if python:
            if in_doc:
                out.append((number, line))
                if in_doc in line:
                    in_doc = None
                continue
            m = re.match(r'\s*[rbf]*("""|\'\'\')', line)
            if m:
                out.append((number, line))
                if line.count(m.group(1)) < 2:
                    in_doc = m.group(1)
                continue
        i, quote = 0, None
        while i < len(line):
            c = line[i]
            if quote:
                if c == "\\" and quote == '"':
                    i += 1
                elif c == quote:
                    quote = None
            elif c in "\"'" and not (c == "'" and i > 0 and line[i - 1].isalnum()):
                quote = c
            elif c == "#" and (i == 0 or line[i - 1] in " \t;|&(" or line[i - 1:i + 1] == "\t#"):
                out.append((number, line[i:]))
                break
            i += 1
    return out


def shown_texts(lines):
    """The texts a test prints: `ui_pass "..."`, `check $? "..."`, `section "..."`, `ui_section "..."`, `echo "..."`."""
    out = []
    for number, line in enumerate(lines, 1):
        m = re.match(r'\s*(?:ui_\w+|check\b.*?|section|title|echo)\s+(.*)', line)
        if m and '"' in m.group(1):
            out.append((number, " ".join(re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1)))))
    return out


def comments_of(path: Path, lines, is_test: bool):
    name, ext = path.name, path.suffix
    if ext in {".c", ".h", ".cpp", ".hpp", ".rs", ".js", ".ts", ".go"}:
        found = c_like_comments(lines)
    elif ext == ".s":
        found = c_like_comments(lines, line_marks=(";",), block=("/*", "*/"))
    elif ext == ".hs":
        found = c_like_comments(lines, line_marks=("--",), block=("{-", "-}"))
    elif ext == ".py":
        found = hash_comments(lines, python=True)
    elif ext in {".mk", ".sh", ".yml", ".yaml", ".tpl"} or name in {"Makefile", "Dockerfile", ".gitignore", ".dockerignore"} or name.startswith("Dockerfile"):
        found = hash_comments(lines)
    else:
        return []
    if is_test and ext == ".sh":
        found += shown_texts(lines)
    return sorted(found)


# --- the other projects ----------------------------------------------------------------------------------------------------------------
def project_names(projects: Path):
    names = {d.name for d in projects.iterdir() if d.is_dir() and not d.name.startswith(".") and d.name != "cpp-modules"}
    modules = projects / "cpp-modules"
    if modules.is_dir():
        names |= {d.name for d in modules.iterdir() if d.is_dir() and not d.name.startswith(".")}
    return {n for n in names if n not in NOT_A_NAME} | {"Born2beRoot"} if (projects / "born2beroot").is_dir() else names


def project_of(rel: Path):
    parts = rel.parts
    return "/".join(parts[:2]) if parts[0] == "cpp-modules" and len(parts) > 2 else parts[0]


def contained(root: Path):
    """The names of what a project contains as a library: the folders of libs/ and libft/ (git submodules, copies), and its .gitmodules."""
    names = {f.name for f in root.iterdir()} if root.is_dir() else set()        # what is at its root: folders, and files like born2beroot's ft_script
    libs = root / "libs"
    if libs.is_dir():
        names |= {d.name for d in libs.iterdir() if d.is_dir()}
    gm = root / ".gitmodules"
    if gm.is_file():
        names |= {Path(p.strip()).name for p in re.findall(r"path\s*=\s*(.+)", gm.read_text(errors="replace"))}
        names |= {Path(u.strip()).stem for u in re.findall(r"url\s*=\s*(.+)", gm.read_text(errors="replace"))}
    return names


def mention_pattern(names):
    """The names, and their other spellings: computor-v1 for computorv1, lem-in for lem_in, Born2beRoot."""
    spellings = set(names)
    for n in names:
        if re.fullmatch(r"computorv\d", n):
            spellings.add(n.replace("computor", "computor-"))
        if "_" in n:
            spellings.add(n.replace("_", "-"))
    return re.compile(r"(?<![\w/.-])(" + "|".join(sorted(map(re.escape, spellings), key=len, reverse=True)) + r")(?![\w-]|\()", re.I)


COMPARISON = re.compile(r"(?!)")                                # replaced by compile_comparison() once the names are known


def compile_comparison(names):
    global COMPARISON
    spellings = set(names) | set(EXTRA_NAMES)
    for n in list(spellings):
        spellings |= {n.replace("_", "-"), n.replace("computor", "computor-")} if n.startswith("computor") or "_" in n else set()
    alt = "|".join(sorted(map(re.escape, spellings), key=len, reverse=True))
    one = rf"(?:{alt})"
    COMPARISON = re.compile(rf"\b(?:as[ ]in|as[ ]with|as[ ]for|like|unlike|same[ ]as|similar[ ]to|inspired[ ]by|mirrors?|after|the[ ]way|the[ ]style[ ]of|the[ ]layout[ ]of)"
                            rf"[ ](?:the[ ]|our[ ])?({one})(?![\w-])(?:'s)?(?:(?:,[ ]|[ ]and[ ]|[ ]or[ ])(?:{one}))*", re.I)


def same_project(name: str, own: str):
    squash = lambda t: re.sub(r"[-_ ]", "", t.lower())
    return squash(name) == squash(own)


def readme_regions(lines):
    """[bool] per line: True where a README may name other projects (a code block, or a section on the structure, the files, the dependencies)."""
    out, fenced, section = [], False, False
    for line in lines:
        if line.lstrip().startswith("```"):
            fenced = not fenced
            out.append(True)
            continue
        if not fenced and re.match(r"#{1,6}\s", line):
            section = bool(STRUCTURE_HEADING.match(line))
        out.append(fenced or section)
    return out


# --- the walk ---------------------------------------------------------------------------------------------------------------------------
def files_of(root: Path):
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".stack"))
        if Path(folder) == root:
            continue
        for name in sorted(names):
            if name in SKIP_FILES:
                continue
            path = Path(folder) / name
            if path.is_symlink() or path.stat().st_size > 2_000_000:
                continue
            rel = path.relative_to(root)
            if "tests" in rel.parts and name in SHARED_COPIES:
                continue
            yield path


def rewrite_pages(lines):
    """The lines with the page references taken out where the sentence stays whole, and the new text of each changed line."""
    new = [strip_pages(l) for l in lines]
    return new, [i for i, (a, b) in enumerate(zip(lines, new)) if a != b]


def mentions(path: Path, rel: Path, lines, known, own, inside):
    is_readme = path.name.lower().startswith("readme") and path.suffix.lower() == ".md"
    if is_readme:
        allowed = readme_regions(lines)
        every = [(n, l) for n, l in enumerate(lines, 1)]
    else:
        allowed = None
        every = comments_of(path, lines, "tests" in rel.parts)
    def prose_of(text):
        # what is in backticks, and the addresses of links, is not prose
        return re.sub(r"`[^`]*`|\]\([^)]*\)|https?://\S+", " ", text) if is_readme else text
    found = []
    following = {n: t for n, t in every}
    for number, text in every:
        prose = prose_of(text)
        window = prose + " " + prose_of(following.get(number + 1, ""))                # a phrase may go over the end of a line
        for m in OTHER_PROJECTS.finditer(window):
            if m.start() < len(prose):
                found.append((number, f'"{m.group(0)}"', text.strip()))
        for m in COMPARISON.finditer(prose):                                          # "as in minitalk", "like fract-ol": a comparison, anywhere
            if not same_project(m.group(1), own.split("/")[-1]) and m.group(1).lower() not in EVERYWHERE:
                found.append((number, m.group(1), text.strip()))
        if is_readme and allowed[number - 1]:
            continue                                                                  # its structure may name the projects it uses
        for m in known.finditer(prose):
            name = m.group(1)
            if same_project(name, own.split("/")[-1]) or name.lower() in EVERYWHERE:
                continue
            if any(same_project(name, i) for i in inside) and not is_readme:          # a comment may name what the project contains
                continue
            if COMPARISON.search(prose) and any(c.start(1) == m.start(1) for c in COMPARISON.finditer(prose)):
                continue                                                              # (already listed as a comparison)
            found.append((number, name, text.strip()))
    return found


def page_leftovers(lines):
    out = []
    for number, line in enumerate(lines, 1):
        m = PAGE_ANY.search(line)
        if m:
            out.append((number, m.group(1)))
        elif re.search(r"[\w+-]+\.pdf\b", line) and not re.search(r"https?://\S*\.pdf|\(https?://", line):
            out.append((number, "a .pdf name"))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", nargs="?", default="projects")
    parser.add_argument("--dry-run", action="store_true", help="change nothing; list what would change and what is flagged")
    args = parser.parse_args()
    root = Path(args.folder)
    if not root.is_dir():
        print(f"{root} is not a folder.", file=sys.stderr)
        return 1
    names = project_names(root)
    known = mention_pattern(names | EXTRA_NAMES)
    compile_comparison(names)
    changed = removed = 0
    flags = []
    paths = [(p, p.relative_to(root)) for p in files_of(root)]
    for source in SHARED_SOURCES:
        if (REPO / source).is_file():
            paths.append((REPO / source, Path("tests") / Path(source).name))
    for path, rel in paths:
        try:
            raw = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue
        if "\0" in raw:
            continue
        lines = raw.split("\n")
        own = project_of(rel)
        is_readme = path.name.lower().startswith("readme") and path.suffix.lower() == ".md"
        text_lines = {n for n, _ in (comments_of(path, lines, "tests" in rel.parts) if not is_readme else [(i + 1, 0) for i in range(len(lines))])}
        if not text_lines and not is_readme:
            continue
        # the page references: only on the lines that are comments (or shown texts) of a source, or any line of a README
        new = list(lines)
        for n in sorted(text_lines):
            fixed = strip_pages(lines[n - 1])
            if re.match(r"\s*(?:/?\*+|//+|#|;|--)?\s*[.,;:)]", fixed) and not re.match(r"\s*(?:/?\*+|//+|#|;|--)?\s*[.,;:)]", lines[n - 1]):
                continue                    # the reference was the start of the line: the sentence of the line before ends on it, by hand
            if fixed != lines[n - 1]:
                new[n - 1] = fixed
                removed += 1
        shown = rel if path.is_relative_to(root) else path.relative_to(REPO)
        if new != lines:
            changed += 1
            print(f"{'to change' if args.dry_run else 'changed'}: {shown}  ({sum(a != b for a, b in zip(lines, new))} line(s))")
            if not args.dry_run:
                mode = path.stat().st_mode & 0o777
                path.write_bytes("\n".join(new).encode("utf-8"))
                path.chmod(mode)
        for number, ref in page_leftovers(new):
            if number in text_lines:
                flags.append((shown, number, f"a page of the subject ({ref})", new[number - 1].strip()))
        inside = contained(root / own) if path.is_relative_to(root) else set()
        for number, name, text in mentions(path, rel, new, known, own, inside):
            flags.append((shown, number, f"another project ({name})", text))
    for shown, number, what, text in flags:
        print(f"{shown}:{number}: {what}: {text[:150]}")
    print(f"\n{changed} file(s) {'would lose' if args.dry_run else 'lost'} {removed} page reference(s) taken out by the command; "
          f"{len(flags)} line(s) to reword by hand.")
    return 1 if flags or (args.dry_run and changed) else 0


if __name__ == "__main__":
    sys.exit(main())
