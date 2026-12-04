"""`make readme` (Resources): scripts/readme/resources.py makes every entry of the `## Resources` section of the READMEs a hyperlink (scratch folders only)."""

import functools
import http.server
import shutil
import subprocess
import sys
import threading

import pytest

from tests.paths import ROOT, SCRIPTS

SCRIPT = SCRIPTS / "readme" / "resources.py"
AI = "**Use of AI.** An AI assistant (Claude) reviewed the finished project against the subject, pointed out failures and explained why they did not match the subject, and proposed fixes."


def run(folder, *args):
    return subprocess.run([sys.executable, "-I", str(SCRIPT), str(folder), *args], capture_output=True, text=True, timeout=120)


def readme(tmp_path, entries, name="p/README.md", before="# P\n\n", after=""):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((before + "## Resources\n\n" + entries + after).encode())
    return path


def resources_of(path):
    text = path.read_text()
    return text.split("## Resources\n\n", 1)[1]


def test_a_bare_url_keeps_its_text_and_becomes_a_hyperlink(tmp_path):
    path = readme(tmp_path, "- Default gateway - https://en.wikipedia.org/wiki/Default_gateway\n- *MiniLibX* documentation (42 Docs) - https://harm-smits.github.io/42docs/libs/minilibx\n")
    done = run(tmp_path)
    assert done.returncode == 0, done.stderr
    assert resources_of(path) == ("- [Default gateway](https://en.wikipedia.org/wiki/Default_gateway)\n"
                                  "- [*MiniLibX* documentation (42 Docs)](https://harm-smits.github.io/42docs/libs/minilibx)\n")
    assert "2 Resources entries in 1 README(s) became hyperlinks" in done.stdout


def test_the_other_ways_an_url_is_written(tmp_path):
    path = readme(tmp_path, "\n".join([
        "- Linux man pages online: <https://man7.org/linux/man-pages/>",
        "- Beej's Guide to C Programming, for pointers and memory:",
        "  <https://beej.us/guide/bgc/>",
        "- TCP/IP addressing: IPv4 addresses, the network and the broadcast address -",
        "  https://datatracker.ietf.org/doc/html/rfc791",
        "- https://example.org/just/the/url/",
        "- Docker documentation - https://docs.docker.com/ (Dockerfile reference, secrets)",
        "- PyJWT - https://pyjwt.readthedocs.io/ ; pyotp - https://pyauth.github.io/pyotp/",
        "- Routers - https://en.wikipedia.org/wiki/Router_(computing)", ""]))
    run(tmp_path)
    assert resources_of(path).splitlines() == [
        "- [Linux man pages online](https://man7.org/linux/man-pages/)",
        "- [Beej's Guide to C Programming, for pointers and memory](https://beej.us/guide/bgc/)",
        "- [TCP/IP addressing: IPv4 addresses, the network and the broadcast address](https://datatracker.ietf.org/doc/html/rfc791)",
        "- [example.org/just/the/url](https://example.org/just/the/url/)",
        "- [Docker documentation](https://docs.docker.com/) (Dockerfile reference, secrets)",
        "- [PyJWT](https://pyjwt.readthedocs.io/) ; [pyotp](https://pyauth.github.io/pyotp/)",
        "- [Routers](https://en.wikipedia.org/wiki/Router_%28computing%29)"]


def test_man_pages_and_rfcs_get_the_link_that_can_be_derived(tmp_path):
    path = readme(tmp_path, "\n".join([
        "- `man 2 sigaction`, `man 7 signal`, and `strlen(3)`",
        "- `man tar`, `man 3 strlcat`, `man openssl-enc`, `man 4 pty`, `man 3 termcap`",
        "- RFC 3629, UTF-8; RFC 4648 and RFC 7468", ""]))
    run(tmp_path)
    first, second, third = resources_of(path).splitlines()
    assert first == ("- [`man 2 sigaction`](https://man7.org/linux/man-pages/man2/sigaction.2.html), [`man 7 signal`](https://man7.org/linux/man-pages/man7/signal.7.html), "
                     "and [`strlen(3)`](https://man7.org/linux/man-pages/man3/strlen.3.html)")
    assert "[`man tar`](https://man.archlinux.org/man/tar.1)" in second                          # a program: no section given, the usual one
    assert "[`man 3 strlcat`](https://man.openbsd.org/strlcat.3)" in second                        # BSD only
    assert "[`man openssl-enc`](https://docs.openssl.org/3.0/man1/openssl-enc/)" in second
    assert "[`man 4 pty`](https://man7.org/linux/man-pages/man7/pty.7.html)" in second             # Linux has pty(7)
    assert "[`man 3 termcap`](https://man.archlinux.org/man/termcap.3)" in second                  # ncurses, not the Linux man-pages
    assert third == ("- [RFC 3629](https://www.rfc-editor.org/rfc/rfc3629), UTF-8; [RFC 4648](https://www.rfc-editor.org/rfc/rfc4648) and "
                     "[RFC 7468](https://www.rfc-editor.org/rfc/rfc7468)")


def test_a_book_a_paper_or_a_standard_gets_its_known_address_and_the_rest_of_the_entry_stays(tmp_path):
    path = readme(tmp_path, "\n".join([
        "- Ken Thompson, *Regular Expression Search Algorithm* (1968), the construction of the NFA",
        "- FIPS 46-3, *Data Encryption Standard*: the algorithm and its tables.",
        "- The ft_ls subject and the 42 Norm",
        "- The scop subject, version 5.0.", ""]))
    done = run(tmp_path)
    one, two, three, four = resources_of(path).splitlines()
    assert one == "- Ken Thompson, [*Regular Expression Search Algorithm*](https://doi.org/10.1145/363347.363387) (1968), the construction of the NFA"
    assert two.startswith("- [FIPS 46-3](https://csrc.nist.gov/pubs/fips/46-3/final), *Data Encryption Standard*")
    assert three == "- The ft_ls subject and the [42 Norm](https://github.com/42School/norminette/blob/master/pdf/en.norm.pdf)"
    assert four == "- The scop subject, version 5.0."                                            # nothing public to link: left, and said
    assert "1 distinct entry has no hyperlink" in done.stdout and "The scop subject, version 5.0." in done.stdout


def test_an_entry_that_has_a_link_is_not_touched_so_a_second_run_changes_nothing(tmp_path):
    path = readme(tmp_path, "- [Already](https://example.org/a) - and the rest, https://example.org/b\n- Plain - https://example.org/c\n")
    run(tmp_path)
    once = path.read_bytes()
    assert resources_of(path).splitlines()[0] == "- [Already](https://example.org/a) - and the rest, https://example.org/b"
    again = run(tmp_path)
    assert path.read_bytes() == once and "0 Resources entries in 0 README(s)" in again.stdout


def test_only_the_resources_section_is_looked_at_and_it_ends_at_the_next_heading_or_the_ai_paragraph(tmp_path):
    path = readme(tmp_path, f"- Inside - https://example.org/in\n\n{AI}\n\nA bullet after the paragraph:\n- Out - https://example.org/out\n",
                  before="# P\n\n- Before - https://example.org/before\n\n",
                  after="\n## Notes\n\n- After - https://example.org/after\n")
    run(tmp_path)
    text = path.read_text()
    assert "- [Inside](https://example.org/in)" in text
    for untouched in ("- Before - https://example.org/before", "- Out - https://example.org/out", "- After - https://example.org/after"):
        assert untouched in text


def test_a_resources_heading_in_a_code_block_is_not_a_section_and_a_readme_without_one_is_left_alone(tmp_path):
    fenced = tmp_path / "a" / "README.md"
    fenced.parent.mkdir()
    fenced.write_text("```\n## Resources\n\n- X - https://example.org/x\n```\n")
    none = tmp_path / "b" / "README.md"
    none.parent.mkdir()
    none.write_text("# B\n\n- Y - https://example.org/y\n")
    before = (fenced.read_bytes(), none.read_bytes())
    done = run(tmp_path)
    assert (fenced.read_bytes(), none.read_bytes()) == before and "0 Resources entries" in done.stdout


def test_an_entry_that_only_introduces_the_ones_below_it_is_not_reported_and_the_nested_ones_are_linked(tmp_path):
    path = readme(tmp_path, "- Networking concepts the levels are about:\n  - TCP/IP addressing - https://datatracker.ietf.org/doc/html/rfc791\n")
    done = run(tmp_path)
    assert resources_of(path) == "- Networking concepts the levels are about:\n  - [TCP/IP addressing](https://datatracker.ietf.org/doc/html/rfc791)\n"
    assert "no hyperlink" not in done.stdout


def test_line_endings_are_kept_and_a_dry_run_writes_nothing(tmp_path):
    crlf = tmp_path / "a" / "README.md"
    crlf.parent.mkdir()
    crlf.write_bytes(b"## Resources\r\n\r\n- Wrapped entry,\r\n  as the text goes on - https://example.org/w\r\n\r\n## Next\r\n")
    plain = readme(tmp_path, "- P - https://example.org/p\n")
    before = plain.read_bytes()
    dry = run(tmp_path, "--dry-run")
    assert plain.read_bytes() == before and b"https://example.org/w)" not in crlf.read_bytes()
    assert "would change:" in dry.stdout and "would become hyperlinks" in dry.stdout
    run(tmp_path)
    assert crlf.read_bytes() == b"## Resources\r\n\r\n- [Wrapped entry, as the text goes on](https://example.org/w)\r\n\r\n## Next\r\n"


def test_not_a_folder_is_an_error(tmp_path):
    done = run(tmp_path / "missing")
    assert done.returncode == 1 and "is not a folder" in done.stderr


# ---------------------------------------------------------------- --check-links (against a web server of our own: nothing leaves the computer)


class Quiet(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.send_response(200 if self.path == "/ok" else 404)
        self.end_headers()

    def do_GET(self):
        self.do_HEAD()


@pytest.fixture
def server():
    try:
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
    except OSError:
        pytest.skip("cannot open a local port here")
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_check_links_lists_the_broken_ones_and_exits_with_1(tmp_path, server):
    readme(tmp_path, f"- Fine - {server}/ok\n- Gone - {server}/gone\n", name="a/README.md")
    readme(tmp_path, f"- Fine again - {server}/ok\n", name="b/README.md")
    run(tmp_path)                                                                                  # (make them links first)
    done = run(tmp_path, "--check-links")
    assert done.returncode == 1, done.stdout
    assert "2 distinct link(s)" in done.stdout and f"broken   {server}/gone" in done.stdout and "HTTP 404" in done.stdout
    listing = [line for line in done.stdout.splitlines() if line.startswith(("broken", "unsure"))]
    assert len(listing) == 1 and "/gone" in listing[0]                                             # the page that answers is not listed
    assert "1 ok, 0 unsure" in done.stdout and "1 broken" in done.stdout


def test_check_links_exits_with_0_when_every_link_answers(tmp_path, server):
    readme(tmp_path, f"- Fine - {server}/ok\n")
    run(tmp_path)
    done = run(tmp_path, "--check-links")
    assert done.returncode == 0 and "1 ok, 0 unsure" in done.stdout and "0 broken" in done.stdout


@pytest.mark.skipif(shutil.which("make") is None, reason="needs make")
def test_make_readme_runs_both_scripts_and_make_readme_links_checks_the_links(tmp_path):
    shutil.copy(ROOT / "Makefile", tmp_path / "Makefile")
    both = subprocess.run(["make", "-n", "readme", "ARGS=--dry-run"], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert both.returncode == 0, both.stderr
    assert both.stdout.index("use-of-ai.py ./projects --dry-run") < both.stdout.index("resources.py ./projects --dry-run")
    links = subprocess.run(["make", "-n", "readme-links", "PROJECTS_DIR=/somewhere"], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert "resources.py /somewhere --check-links" in links.stdout


# ---------------------------------------------------------------- the same checks without any network or port: urlopen is replaced


def load_script():
    import importlib.util
    spec = importlib.util.spec_from_file_location("readme_resources", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Answer:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def fake_urlopen(table):
    """`table` maps (method, url) to a status, or to an exception to raise; anything else is a 404."""
    import urllib.error

    def urlopen(request, timeout=None):
        outcome = table.get((request.get_method(), request.full_url), 404)
        if isinstance(outcome, Exception):
            raise outcome
        if outcome >= 400:
            raise urllib.error.HTTPError(request.full_url, outcome, "x", {}, None)
        return Answer(outcome)
    return urlopen


def test_the_link_check_tells_ok_from_unsure_from_broken(monkeypatch):
    import urllib.error
    module = load_script()
    monkeypatch.setattr(module.urllib.request, "urlopen", fake_urlopen({
        ("HEAD", "https://a.example/ok"): 200,
        ("HEAD", "https://b.example/head-refused"): 405, ("GET", "https://b.example/head-refused"): 200,       # HEAD refused, the page is there
        ("HEAD", "https://c.example/bot-wall"): 403, ("GET", "https://c.example/bot-wall"): 403,              # refuses scripts: not proof it is gone
        ("HEAD", "https://d.example/rate"): 429, ("GET", "https://d.example/rate"): 429,
        ("HEAD", "https://e.example/gone"): 404, ("GET", "https://e.example/gone"): 404,
        ("HEAD", "https://f.example/head-wrong"): 404, ("GET", "https://f.example/head-wrong"): 200,          # a server that answers HEAD badly
        ("HEAD", "https://g.example/down"): urllib.error.URLError("Name or service not known"),
        ("GET", "https://g.example/down"): urllib.error.URLError("Name or service not known"),
    }))
    states = {url.split("/")[2][0]: module.check_link(url)[1] for url in (
        "https://a.example/ok", "https://b.example/head-refused", "https://c.example/bot-wall", "https://d.example/rate",
        "https://e.example/gone", "https://f.example/head-wrong", "https://g.example/down")}
    assert states == {"a": "ok", "b": "ok", "c": "unsure", "d": "unsure", "e": "broken", "f": "ok", "g": "broken"}
    assert module.check_link("https://g.example/down")[2] == "Name or service not known"
    assert module.check_link("https://e.example/gone")[2] == "HTTP 404"


def test_check_links_reads_the_links_of_the_resources_sections_only_and_exits_with_1_for_a_broken_one(tmp_path, monkeypatch, capsys):
    module = load_script()
    readme(tmp_path, "- [Fine](https://a.example/ok)\n- [Gone](https://e.example/gone)\n- [Paren](https://en.example/wiki/R_%28c%29)\n", name="x/README.md",
           before="# X\n\n[Outside](https://never.example/asked)\n\n", after="\n## Notes\n\n[Also outside](https://never2.example/asked)\n")
    asked = []
    table = {("HEAD", "https://a.example/ok"): 200, ("HEAD", "https://en.example/wiki/R_(c)"): 200}

    def urlopen(request, timeout=None):
        asked.append(request.full_url)
        return fake_urlopen(table)(request, timeout)
    monkeypatch.setattr(module.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(sys, "argv", ["resources.py", str(tmp_path), "--check-links"])
    assert module.main() == 1
    out = capsys.readouterr().out
    assert "3 distinct link(s)" in out and "broken   https://e.example/gone" in out and "2 ok, 0 unsure" in out and "1 broken" in out
    assert not any("never" in url for url in asked)                                               # only the Resources section is asked about


def test_a_server_that_is_busy_or_refuses_is_unsure_not_broken_and_a_gone_page_or_site_is_broken(monkeypatch):
    import ssl
    import urllib.error
    module = load_script()
    monkeypatch.setattr(module.time, "sleep", lambda s: None)
    both = lambda url, answer: {("HEAD", url): answer, ("GET", url): answer}
    table = {}
    for name, answer in {"busy": 503, "gone": 410, "limit": 429,
                         "reset": urllib.error.URLError(ConnectionResetError(54, "Connection reset by peer")),
                         "refused": urllib.error.URLError(ConnectionRefusedError(61, "Connection refused")),
                         "slow": TimeoutError("timed out"),
                         "nohost": urllib.error.URLError("[Errno 8] nodename nor servname provided, or not known"),
                         "cert": urllib.error.URLError(ssl.SSLCertVerificationError("certificate verify failed"))}.items():
        table.update(both(f"https://{name}.example/", answer))
    monkeypatch.setattr(module.urllib.request, "urlopen", fake_urlopen(table))
    states = {name: module.check_link(f"https://{name}.example/")[1] for name in ("busy", "gone", "limit", "reset", "refused", "slow", "nohost", "cert")}
    assert states == {"busy": "unsure", "gone": "broken", "limit": "unsure", "reset": "unsure", "refused": "unsure", "slow": "unsure", "nohost": "broken", "cert": "broken"}


def test_a_busy_server_is_asked_again_and_answers_the_second_time(monkeypatch):
    module = load_script()
    monkeypatch.setattr(module.time, "sleep", lambda s: None)
    answers = iter([503, 503, 200])                                       # HEAD 503, HEAD 503 (attempt 2), then ok
    import urllib.error

    class Answer:
        status = 200

        def __enter__(self): return self
        def __exit__(self, *a): return False

    def urlopen(request, timeout=None):
        code = next(answers)
        if code >= 400:
            raise urllib.error.HTTPError(request.full_url, code, "x", {}, None)
        return Answer()
    monkeypatch.setattr(module.urllib.request, "urlopen", urlopen)
    assert module.check_link("https://slow.example/")[1] == "ok"


def test_the_questions_look_like_a_browser_and_one_site_is_asked_one_link_at_a_time(monkeypatch, tmp_path, capsys):
    module = load_script()
    monkeypatch.setattr(module.time, "sleep", lambda s: None)
    seen, active, overlap = [], [0], [0]

    def urlopen(request, timeout=None):
        seen.append(request.headers)
        active[0] += 1
        overlap[0] = max(overlap[0], active[0])
        active[0] -= 1
        return fake_urlopen({("HEAD", request.full_url): 200})(request, timeout)
    monkeypatch.setattr(module.urllib.request, "urlopen", urlopen)
    readme(tmp_path, "- [A](https://s.example/a)\n- [B](https://s.example/b)\n- [C](https://t.example/c)\n", name="x/README.md")
    monkeypatch.setattr(sys, "argv", ["resources.py", str(tmp_path), "--check-links"])
    assert module.main() == 0
    assert all("Mozilla" in h.get("User-agent", "") and "Accept-language" in h for h in seen)
    assert "3 ok, 0 unsure" in capsys.readouterr().out


def test_getpagesize_is_a_page_of_section_2_on_linux_even_when_the_readme_says_man_3():
    module = load_script()
    assert module.man_url("getpagesize", "3") == "https://man7.org/linux/man-pages/man2/getpagesize.2.html"
