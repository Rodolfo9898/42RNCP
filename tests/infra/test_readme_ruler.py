"""`make readme-ruler`: scripts/readme/ruler.py takes the pages of the subject out of the READMEs and comments, and flags the other projects (scratch folders only)."""

import subprocess
import sys

from tests.paths import ROOT, SCRIPTS

SCRIPT = SCRIPTS / "readme" / "ruler.py"


def run(folder, *args):
    return subprocess.run([sys.executable, "-I", str(SCRIPT), str(folder), *args], capture_output=True, text=True, timeout=120)


def write(tmp_path, name, text):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_a_page_of_the_subject_goes_and_the_sentence_stays(tmp_path):
    c = write(tmp_path, "p/sources/a.c", "/* The main of the subject (libasm.pdf p.8), linked. */\n/* flags (p.10): -in, and (p.11: it changes) */\nint x; // see (subject p.7)\n")
    done = run(tmp_path)
    assert done.returncode == 0, done.stdout
    assert c.read_text() == "/* The main of the subject, linked. */\n/* flags: -in, and (it changes) */\nint x; // see\n"


def test_pages_in_a_makefile_a_readme_and_the_texts_a_test_prints(tmp_path):
    make = write(tmp_path, "p/Makefile", "# the check the subject asks for (malloc.pdf p.4)\nall:\n\techo p.8 is not a comment\n")
    readme = write(tmp_path, "p/README.md", "As the subject asks (p.8): free form, (ft_printf.pdf p.3 and p.7) and (p.9-10).\n")
    test = write(tmp_path, "p/tests/mandatory.sh", 'ui_section "password policy (subject p.8-9)"\ncheck $? "no crash (p.9)"\n')
    assert run(tmp_path).returncode == 0
    assert make.read_text() == "# the check the subject asks for\nall:\n\techo p.8 is not a comment\n"
    assert readme.read_text() == "As the subject asks: free form, and.\n"
    assert test.read_text() == 'ui_section "password policy"\ncheck $? "no crash"\n'


def test_a_citation_of_a_book_is_not_a_page_of_the_subject(tmp_path):
    readme = write(tmp_path, "p/README.md", "- Knuth, Vol. 3, 5.3.1, p. 184\n// q^-1 mod p. 0 when e has no inverse\n")
    done = run(tmp_path)
    assert done.returncode == 0
    assert "p. 184" in readme.read_text()


def test_a_page_that_is_part_of_the_sentence_is_listed_not_guessed(tmp_path):
    c = write(tmp_path, "p/a.c", "/* The invalid arguments of libasm.pdf p.10: each gives 0. */\n")
    done = run(tmp_path)
    assert done.returncode == 1
    assert "p/a.c:1: a page of the subject" in done.stdout
    assert "libasm.pdf p.10" in c.read_text()                      # untouched


def test_a_reference_that_begins_the_line_is_left_for_a_human(tmp_path):
    c = write(tmp_path, "p/a.c", "/* must report an error\n   (libasm.pdf p.8). The NULL buffer is on purpose. */\n")
    done = run(tmp_path)
    assert done.returncode == 1
    assert "libasm.pdf p.8" in c.read_text()


def test_another_project_is_flagged_in_a_comment_and_a_readme_but_not_in_a_structure(tmp_path):
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "x").write_text("")
    write(tmp_path, "p/a.c", "/* laid out like other */\nint other;\n")
    write(tmp_path, "p/README.md", "Two programs, as in other.\n\n## Structure\n\nsources/ and other\n\n```\nlibs/other   the project\n```\n")
    out = run(tmp_path).stdout
    assert "p/a.c:1: another project (other)" in out
    assert "p/README.md:1: another project (other)" in out
    assert "p/README.md:5" not in out and "p/README.md:8" not in out
    assert "int other" not in out                                  # code is not a comment


def test_what_a_project_contains_may_be_named(tmp_path):
    (tmp_path / "libft").mkdir()
    (tmp_path / "ft_ls" / "libs" / "ft_printf").mkdir(parents=True)
    (tmp_path / "ft_printf").mkdir()
    write(tmp_path, "ft_ls/a.c", "/* ft_printf prints, and no libft is used */\n")
    write(tmp_path, "cub3d/a.c", "/* the rule of the subject: libft allowed; ft_ls is not */\n")
    out = run(tmp_path).stdout
    assert "ft_ls/a.c" not in out
    assert "cub3d/a.c:1: another project (ft_ls)" in out
    assert "(libft)" not in out                                    # a rule of the subjects, named anywhere


def test_the_project_may_name_itself_and_nested_repositories_are_not_read(tmp_path):
    (tmp_path / "ft_ls").mkdir()
    write(tmp_path, "ft_ls/a.c", "/* ft_ls lists */\n")
    write(tmp_path, "ft_ls/libs/libft/a.c", "/* the subject (p.8) of ft_ls and malloc */\n")
    write(tmp_path, "ft_ls/test_out/a.c", "/* p.8 */\n")
    done = run(tmp_path)
    assert done.returncode == 0, done.stdout
    assert "p.8" in (tmp_path / "ft_ls/libs/libft/a.c").read_text()


def test_dry_run_changes_nothing_and_exits_1(tmp_path):
    c = write(tmp_path, "p/a.c", "/* flags (p.10) */\n")
    done = run(tmp_path, "--dry-run")
    assert done.returncode == 1
    assert "to change: p/a.c" in done.stdout
    assert c.read_text() == "/* flags (p.10) */\n"


def test_a_second_run_changes_nothing_and_the_mode_is_kept(tmp_path):
    c = write(tmp_path, "p/tests/mandatory.sh", 'ui_section "a (p.8)"\n')
    c.chmod(0o755)
    run(tmp_path)
    assert (c.stat().st_mode & 0o777) == 0o755
    again = run(tmp_path)
    assert again.returncode == 0 and "0 file(s) lost 0" in again.stdout


def test_the_make_rule_runs_it():
    out = subprocess.run(["make", "-n", "readme-ruler", "ARGS=--dry-run"], cwd=ROOT, capture_output=True, text=True).stdout
    assert "scripts/readme/ruler.py" in out and "--dry-run" in out


def test_a_phrase_that_speaks_of_another_project_without_its_name_is_flagged(tmp_path):
    write(tmp_path, "p/README.md", "This is the third ft_ssl project and builds upon the two before it.\n\nThe checks follow the layout of our other projects.\n"
                                    "As in the C projects, both programs come from one folder.\n")
    write(tmp_path, "p/Makefile", "# the previous project, which this one builds upon\n# the one before it in the list\n")
    out = run(tmp_path).stdout
    assert "p/README.md:1: another project" in out
    assert "p/README.md:3: another project" in out
    assert "p/README.md:4: another project" in out
    assert "p/Makefile:1: another project" in out
    assert "p/Makefile:2" not in out                              # "the one before it" is an order, not a project


def test_a_project_a_readme_contains_is_named_only_in_its_structure(tmp_path):
    (tmp_path / "ft_ssl_md5").mkdir()
    (tmp_path / "ft_ssl_des" / "libs" / "ft_ssl_md5").mkdir(parents=True)
    write(tmp_path, "ft_ssl_des/README.md", "The md5 and sha256 are those of ft_ssl_md5.\n\n## Structure\n\n```\nlibs/ft_ssl_md5   md5 and sha256\n```\n")
    write(tmp_path, "ft_ssl_des/sources/a.c", "/* md5 of libs/ft_ssl_md5, see ft_ssl_md5 */\n")
    out = run(tmp_path).stdout
    assert "ft_ssl_des/README.md:1: another project (ft_ssl_md5)" in out
    assert "ft_ssl_des/README.md:6" not in out
    assert "ft_ssl_des/sources/a.c" not in out                    # a comment may name what the project contains


def test_other_spellings_of_a_project_name_are_found(tmp_path):
    (tmp_path / "computorv1").mkdir()
    (tmp_path / "lem_in").mkdir()
    write(tmp_path, "p/README.md", "As in computor-v1, and unlike lem-in.\n")
    out = run(tmp_path).stdout
    assert "(computor-v1)" in out and "(lem-in)" in out


def test_the_name_of_the_project_itself_in_any_spelling_is_fine(tmp_path):
    (tmp_path / "computorv2").mkdir()
    write(tmp_path, "computorv2/README.md", "computor-v2 solves equations.\n")
    assert run(tmp_path).returncode == 0


def test_a_comparison_with_a_project_is_flagged_even_in_a_structure_but_a_listing_is_not(tmp_path):
    (tmp_path / "minitalk").mkdir()
    (tmp_path / "ft_ls" / "libs" / "ft_printf").mkdir(parents=True)
    write(tmp_path, "p/README.md", "## Structure\n\n```\nsources/      one folder per program, as in minitalk\nlibs/ft_printf   the printf\n```\n\nBoth programs come from one source, as in ft_ping.\n")
    out = run(tmp_path).stdout
    assert "p/README.md:4: another project (minitalk)" in out
    assert "p/README.md:5" not in out
    assert "p/README.md:8: another project (ft_ping)" in out


def test_a_phrase_that_goes_over_the_end_of_a_line_is_found(tmp_path):
    write(tmp_path, "p/README.md", "The library keeps one source of truth, as in the other\nprojects of the author.\n")
    assert "p/README.md:1: another project" in run(tmp_path).stdout
