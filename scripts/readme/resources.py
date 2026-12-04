"""Make every entry of the `## Resources` section of the READMEs a hyperlink (used by `make readme`; `make readme-links` checks them).

In every README under FOLDER that has a `## Resources` heading, each list entry of that section (up to the next heading, or the
"Use of AI." paragraph) becomes a markdown link, `[text](https://...)`, as GitHub shows it and as a reviewer can click it:

  - an entry with a bare URL (`- Default gateway - https://en.wikipedia.org/wiki/Default_gateway`, `<https://...>`, or the URL on the
    next line) keeps its text and becomes `- [Default gateway](https://en.wikipedia.org/wiki/Default_gateway)`. Several
    `text - URL ; text - URL` on one entry give several links. The URLs are the ones the author wrote: none is invented.
  - an entry without a URL gets the links that can be derived without guessing: `man 2 sigaction` and `strlen(3)` (the Linux man-pages at
    man7.org for sections 2, 3, 4 and 7, OpenBSD for what is BSD only, the OpenSSL docs for `openssl-*`, man.archlinux.org for programs),
    and `RFC 4648` (rfc-editor.org), then the books, papers and standards of CURATED below (one canonical address each).
  - an entry that has a link is not touched, so the command can be repeated. What cannot be linked (a 42 subject PDF has no public
    address) is listed at the end: those entries have no hyperlink yet.

    python3 -I scripts/readme/resources.py [FOLDER] [--dry-run | --check-links]

FOLDER is ./projects by default. --dry-run prints what would change and writes nothing. --check-links changes nothing either: it asks
every link of the Resources sections for its page (needs internet: run it on your computer) and exits with 1 if one is gone.
Exit status: 0, or 1 when FOLDER is not a folder (or, with --check-links, when a link is broken).
"""

import argparse
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SKIP_DIRS = {".git", "node_modules"}
HEADING = re.compile(r"^#{1,6}[ \t]+Resources[ \t]*$", re.I)
ANY_HEADING = re.compile(r"^#{1,6}[ \t]+\S")
ITEM = re.compile(r"^([ \t]*)([-*+])[ \t]+(.*)$")
HAS_LINK = re.compile(r"\]\([^)\s]+\)")
URL = re.compile(r"https?://(?:[^\s<>()\[\]]|\([^\s<>()]*\))+")           # (a URL may hold balanced parentheses: .../Router_(computing))
AI_PARAGRAPH = "**Use of AI.**"

# --- man pages and RFCs -------------------------------------------------------------------------------------------------------------
MAN = re.compile(r"`(?:man (?:([1-9][a-z]*) )?([A-Za-z_][\w.+-]*)|([A-Za-z_][\w.+-]*)\(([1-9][a-z]*)\))`")
RFC = re.compile(r"\bRFC ?(\d{1,5})\b")
BSD_ONLY = {"strlcpy", "strlcat"}                                          # not in the Linux man-pages: the OpenBSD page, which the READMEs name
NOT_IN_MAN_PAGES = {"termcap", "tgetent", "tgetstr", "tgoto", "tputs"}       # ncurses, not the Linux man-pages project
MAN_PAGE_OF = {("pty", "4"): ("pty", "7"),                                   # Linux has pty(7), BSD and macOS have pty(4)
               ("getpagesize", "3"): ("getpagesize", "2")}                   # Linux has getpagesize(2), macOS getpagesize(3)
SECTION_OF = {"tar": "1", "cmp": "1", "bash": "1", "md5sum": "1", "sha256sum": "1", "bc": "1", "python3": "1", "chage": "1", "wall": "1",
              "script": "1", "ls": "1", "ss": "8", "ufw": "8", "lvm": "8", "cryptsetup": "8", "pam_pwquality": "8", "sshd_config": "5",
              "sudoers": "5", "login.defs": "5", "dir_colors": "5", "crontab": "5"}   # what `man name` opens when the README gives no section


def man_url(name: str, section: str | None) -> str:
    name, section = MAN_PAGE_OF.get((name, section or ""), (name, section))
    if name in BSD_ONLY:
        return f"https://man.openbsd.org/{name}.{section or '3'}"
    if name.startswith(("openssl-", "EVP_")) or name == "enc":
        page = "openssl-enc" if name == "enc" else name
        return f"https://docs.openssl.org/3.0/{'man3' if name.startswith('EVP_') else 'man1'}/{page}/"
    section = section or SECTION_OF.get(name)
    if section and section[0] in "2347" and name not in NOT_IN_MAN_PAGES:
        return f"https://man7.org/linux/man-pages/man{section[0]}/{name}.{section}.html"
    return f"https://man.archlinux.org/man/{name}.{section}" if section else f"https://man.archlinux.org/man/{name}"


def link_man_pages(text: str) -> str:
    def one(m):
        name, section = (m.group(2), m.group(1)) if m.group(2) else (m.group(3), m.group(4))
        return f"[{m.group(0)}]({man_url(name, section)})"
    return MAN.sub(one, text)


def link_rfcs(text: str) -> str:
    return RFC.sub(lambda m: f"[{m.group(0)}](https://www.rfc-editor.org/rfc/rfc{int(m.group(1))})", text)


# --- books, papers, standards: one canonical address each (phrase as the READMEs write it -> what it becomes) ---------------------------
NORM = "https://github.com/42School/norminette/blob/master/pdf/en.norm.pdf"
B_LANGUAGE = "https://en.wikipedia.org/wiki/B_%28programming_language%29"     # (the two papers on B are cited from there)
CURATED = [
    (r"FIPS 186-4", "[FIPS 186-4](https://csrc.nist.gov/pubs/fips/186-4/final)"),
    (r"FIPS 46-3", "[FIPS 46-3](https://csrc.nist.gov/pubs/fips/46-3/final)"),
    (r"NIST SP 800-38A", "[NIST SP 800-38A](https://csrc.nist.gov/pubs/sp/800/38/a/final)"),
    (r"ITU-T X\.690", "[ITU-T X.690](https://www.itu.int/rec/T-REC-X.690)"),
    (r"\*Handbook of Applied Cryptography\*", "[*Handbook of Applied Cryptography*](https://cacr.uwaterloo.ca/hac/)"),
    (r"`openssl` 3", "[`openssl` 3](https://docs.openssl.org/3.0/)"),
    (r"`valgrind`", "[`valgrind`](https://valgrind.org/docs/manual/manual.html)"),
    (r"`norminette`", "[`norminette`](https://github.com/42School/norminette)"),
    (r"\*Efficient string matching: an aid to bibliographic search\*", "[*Efficient string matching: an aid to bibliographic search*](https://doi.org/10.1145/360825.360855)"),
    (r"\*Compilers: Principles, Techniques, and Tools\*", "[*Compilers: Principles, Techniques, and Tools*](https://en.wikipedia.org/wiki/Compilers:_Principles,_Techniques,_and_Tools)"),
    (r"\*Efficient Computation of LALR\(1\) Look-Ahead Sets\*", "[*Efficient Computation of LALR(1) Look-Ahead Sets*](https://doi.org/10.1145/69622.357187)"),
    (r"\*Introduction to Automata Theory, Languages, and Computation\*", "[*Introduction to Automata Theory, Languages, and Computation*](https://infolab.stanford.edu/~ullman/ialc.html)"),
    (r"\*Regular Expression Search Algorithm\*", "[*Regular Expression Search Algorithm*](https://doi.org/10.1145/363347.363387)"),
    (r"\*Yacc: Yet Another Compiler-Compiler\*", "[*Yacc: Yet Another Compiler-Compiler*](https://web.archive.org/web/2023/https://dinosaur.compilertools.net/yacc/)"),
    (r"\*A floating-point technique for extending the available precision\*", "[*A floating-point technique for extending the available precision*](https://doi.org/10.1007/BF01397083)"),
    (r"\*The Art of Computer Programming\*", "[*The Art of Computer Programming*](https://www-cs-faculty.stanford.edu/~knuth/taocp.html)"),
    (r"\*Advanced Programming in the UNIX Environment\*", "[*Advanced Programming in the UNIX Environment*](http://www.apuebook.com/)"),
    (r"\*A Tutorial Introduction to the Language B\*", f"[*A Tutorial Introduction to the Language B*]({B_LANGUAGE})"),
    (r"\*Users' Reference to B\*", f"[*Users' Reference to B*]({B_LANGUAGE})"),
    (r"ISO C11 standard", "[ISO C11 standard](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf)"),
    (r"Intel 64 and IA-32 Architectures Software Developer's Manual", "[Intel 64 and IA-32 Architectures Software Developer's Manual](https://www.intel.com/content/www/us/en/developer/articles/technical/intel-sdm.html)"),
    (r"The GNU C Library manual, \*Job Control\*", "The GNU C Library manual, [*Job Control*](https://www.gnu.org/software/libc/manual/html_node/Job-Control.html)"),
    (r"The GNU assembler manual, \*i386 Dependent Features\*", "The GNU assembler manual, [*i386 Dependent Features*](https://sourceware.org/binutils/docs/as/i386_002dDependent.html)"),
    (r"The GNU bison and flex manuals", "The [GNU bison](https://www.gnu.org/software/bison/manual/) and [flex](https://westes.github.io/flex/manual/) manuals"),
    (r"GNU coreutils `ls\.c`", "GNU coreutils [`ls.c`](https://github.com/coreutils/coreutils/blob/master/src/ls.c)"),
    (r"the BSD `ls` \(`print\.c`, `ls\.c`\)", "the [BSD `ls`](https://cgit.freebsd.org/src/tree/bin/ls) (`print.c`, `ls.c`)"),
    (r"util-linux `script\.c`", "[util-linux `script.c`](https://github.com/util-linux/util-linux/blob/master/term-utils/script.c)"),
    (r"the BSD `script\.c`", "the [BSD `script.c`](https://cgit.freebsd.org/src/tree/usr.bin/script)"),
    (r"Documentation/admin-guide/sysctl/kernel\.rst", "[Documentation/admin-guide/sysctl/kernel.rst](https://docs.kernel.org/admin-guide/sysctl/kernel.html)"),
    (r"42 Norm \(`en\.norm\.pdf`\)", f"[42 Norm]({NORM})"),
    (r"the norm `en\.norm\.pdf`", f"the norm [`en.norm.pdf`]({NORM})"),
    (r"42 Norm", f"[42 Norm]({NORM})"),
    (r"^MDN(?=:)", "[MDN](https://developer.mozilla.org/en-US/)"),
]


def link_curated(text: str) -> str:
    """The first occurrence of each known phrase becomes its link (not when it already sits inside a link)."""
    for phrase, replacement in CURATED:
        if not _inside_link(text, phrase):
            text = re.sub(phrase, lambda m, r=replacement: r, text, count=1)
    return text


def _inside_link(text: str, phrase: str) -> bool:
    """Is the first match of `phrase` already part of a link (`[...](...)`) in `text`?"""
    m = re.search(phrase, text)
    if not m:
        return True                                                 # (nothing to link)
    for link in re.finditer(r"\[[^\]]*\]\([^)]*\)", text):
        if link.start() <= m.start() < link.end():
            return True
    return False


# --- a bare URL becomes a link --------------------------------------------------------------------------------------------------------
def bare_urls_to_links(text: str) -> str | None:
    """`text - URL`, `text: <URL>` and `a - URL ; b - URL` as links; None when there is no URL."""
    text = re.sub(r"<(https?://[^<>\s]+)>", r"\1", text)
    spans = []
    for m in URL.finditer(text):
        url = m.group(0).rstrip(".,;:!?'\"")
        spans.append((m.start(), m.start() + len(url), url))
    if not spans:
        return None
    out, cursor = [], 0
    for i, (start, end, url) in enumerate(spans):
        between = text[cursor:start]
        before = ""
        if i and ";" in between:                                   # `a - URL ; b - URL`: what precedes the `;` belongs to the previous link
            k = between.rindex(";")
            before, between = between[:k + 1] + " ", between[k + 1:]
        label = re.sub(r"^(?:and|or)\s+", "", between.strip().rstrip(" -–—:").strip())
        if not label:
            label = re.sub(r"^https?://", "", url).rstrip("/")
        label = label.replace("[", "\\[").replace("]", "\\]")
        out.append(f"{before}[{label}]({url.replace('(', '%28').replace(')', '%29')})")
        cursor = end
    return "".join(out) + text[cursor:]


def linkify(entry: str) -> str:
    """The entry (one line, without its list marker) with its hyperlinks; unchanged when it has one already."""
    if HAS_LINK.search(entry):
        return entry
    linked = bare_urls_to_links(entry)
    if linked is not None:
        return linked
    return link_curated(link_rfcs(link_man_pages(entry)))


# --- the README ------------------------------------------------------------------------------------------------------------------------
def section_bounds(lines: list[str]):
    """(first line, last line + 1) of the Resources section, outside code blocks; None when the README has none."""
    fence, start = None, None
    for i, line in enumerate(lines):
        mark = line.lstrip()[:3]
        if mark in ("```", "~~~"):
            fence = None if fence == mark else (fence or mark)
            continue
        if fence:
            continue
        if start is None:
            if HEADING.match(line.rstrip("\r\n")):
                start = i + 1
        elif ANY_HEADING.match(line) or line.startswith(AI_PARAGRAPH):
            return start, i
    return (start, len(lines)) if start is not None else None


def rewrite(text: str):
    """(new text, entries rewritten, entries still without a link as (text,))."""
    lines = text.splitlines(keepends=True)
    bounds = section_bounds(lines)
    if not bounds:
        return text, 0, []
    first, last = bounds
    out, changed, unlinked, i = lines[:first], 0, [], first
    while i < last:
        m = ITEM.match(lines[i].rstrip("\r\n"))
        if not m:
            out.append(lines[i])
            i += 1
            continue
        j = i + 1
        while j < last and lines[j].strip() and not ITEM.match(lines[j]):
            j += 1                                                  # (the lines that wrap the entry)
        eol = lines[j - 1][len(lines[j - 1].rstrip("\r\n")):] or "\n"
        entry = " ".join([m.group(3)] + [l.strip() for l in lines[i + 1:j]])
        new = linkify(entry)
        if not HAS_LINK.search(new) and not entry.endswith(":"):       # (an entry ending in `:` introduces the indented ones below it)
            unlinked.append(entry)
        if new != entry:
            changed += 1
            out.append(f"{m.group(1)}{m.group(2)} {new}{eol}")
        else:
            out.extend(lines[i:j])
        i = j
    out.extend(lines[last:])
    return "".join(out), changed, unlinked


def readmes(root: Path):
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            path = Path(folder, name)
            if name.lower().startswith("readme") and name.lower().endswith((".md", ".markdown")) and path.is_file() and not path.is_symlink():
                yield path


def read(path: Path):
    try:
        with open(path, encoding="utf-8", newline="") as f:
            return f.read()
    except (UnicodeDecodeError, OSError):
        return None


# --- --check-links ---------------------------------------------------------------------------------------------------------------------
BROWSER = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",
           "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.8", "Accept-Language": "en-US,en;q=0.9"}
ATTEMPTS = 3                                                        # (a 503, a reset, a timeout is often a server that is busy or that limits a script)
PAUSE = 2.0                                                         # seconds before an attempt is repeated
HOST_GAP = 0.4                                                      # seconds between two questions to the same site
NAME_UNKNOWN = re.compile(r"nodename nor servname|Name or service not known|getaddrinfo|Temporary failure in name resolution|No address associated", re.I)


def ask_once(url: str):
    """(state, detail, repeat): 'ok', 'unsure' (the site refuses a script), 'broken' (gone for sure), and whether asking again may change it."""
    detail = ""
    for method in ("HEAD", "GET"):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method=method, headers=BROWSER), timeout=20) as answer:
                return "ok", str(answer.status), False
        except urllib.error.HTTPError as error:
            detail = f"HTTP {error.code}"
            if error.code in (401, 403, 405, 429, 999):             # (sites that refuse a script are not proof that the page is gone)
                if method == "GET":
                    return "unsure", detail, error.code == 429
                continue
            if method == "HEAD" and error.code in (400, 404, 501):
                continue                                           # (some servers answer HEAD badly: ask again with GET)
            if error.code >= 500:
                return "unsure", detail, True                      # (the server is busy, or limits scripts: the page is not known to be gone)
            return "broken", detail, False
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            reason = getattr(error, "reason", error)
            detail = str(reason)
            if NAME_UNKNOWN.search(detail) or isinstance(reason, ssl.SSLCertVerificationError):
                return "broken", detail, False                     # no such site any more, or a certificate no browser accepts
            if method == "GET":
                return "unsure", detail, True                      # (a reset, a refusal, a timeout: asked again, then left to a browser)
    return "broken", detail, False


def check_link(url: str):
    """(url, 'ok' | 'unsure' | 'broken', detail)."""
    for attempt in range(ATTEMPTS):
        state, detail, repeat = ask_once(url)
        if not repeat or attempt == ATTEMPTS - 1:
            return url, state, detail
        time.sleep(PAUSE * (attempt + 1))
    return url, "unsure", detail


def check_site(urls):
    """The links of one site, one after the other: a site that sees eight questions at once refuses some of them."""
    out = []
    for url in urls:
        out.append(check_link(url))
        time.sleep(HOST_GAP)
    return out


def links_of_section(text: str):
    lines = text.splitlines()
    bounds = section_bounds(lines)
    if not bounds:
        return []
    return re.findall(r"\]\((https?://[^)\s]+)\)", "\n".join(lines[bounds[0]:bounds[1]]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", nargs="?", default="projects")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="print what would change and write nothing")
    mode.add_argument("--check-links", action="store_true", help="ask every link of the Resources sections for its page (needs internet)")
    args = parser.parse_args()
    root = Path(args.folder)
    if not root.is_dir():
        print(f"{root} is not a folder.", file=sys.stderr)
        return 1
    if args.check_links:
        where = {}
        for path in readmes(root):
            text = read(path)
            for url in links_of_section(text or ""):
                where.setdefault(url.replace("%28", "(").replace("%29", ")"), set()).add(path)
        print(f"{len(where)} distinct link(s) in the Resources sections under {root}; asking each for its page...")
        sites = {}
        for url in sorted(where):
            sites.setdefault(urllib.parse.urlsplit(url).netloc, []).append(url)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = sorted((r for chunk in pool.map(check_site, sites.values()) for r in chunk), key=lambda r: r[0])
        for url, state, detail in results:
            if state != "ok":
                first = sorted(where[url])[0]
                print(f"{state:7}  {url}  ({detail}; in {first}{' and %d more' % (len(where[url]) - 1) if len(where[url]) > 1 else ''})")
        broken = sum(1 for _, s, _ in results if s == "broken")
        unsure = sum(1 for _, s, _ in results if s == "unsure")
        print(f"{len(results) - broken - unsure} ok, {unsure} unsure (the site refused a script or did not answer: open it in a browser), {broken} broken.")
        return 1 if broken else 0
    files = changed_entries = 0
    unlinked_by_text = {}
    for path in readmes(root):
        text = read(path)
        if text is None:
            continue
        new, changed, unlinked = rewrite(text)
        for entry in unlinked:
            unlinked_by_text.setdefault(entry, []).append(path)
        if not changed:
            continue
        files += 1
        changed_entries += changed
        print(f"{'would change' if args.dry_run else 'changed'}: {path}  ({changed} entr{'y' if changed == 1 else 'ies'})")
        if not args.dry_run:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(new)
    print(f"{changed_entries} Resources entr{'y' if changed_entries == 1 else 'ies'} in {files} README(s) {'would become' if args.dry_run else 'became'} hyperlinks.")
    if unlinked_by_text:
        print(f"{len(unlinked_by_text)} distinct entr{'y has' if len(unlinked_by_text) == 1 else 'ies have'} no hyperlink (nothing public to link, or not known: add one by hand):")
        for entry, paths in sorted(unlinked_by_text.items()):
            print(f"  - {entry[:110]}  [{paths[0]}{' +%d' % (len(paths) - 1) if len(paths) > 1 else ''}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
