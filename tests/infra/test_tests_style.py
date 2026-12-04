"""scripts/tests: restyle.py gives every project's tests one look (ui.sh), run-all.sh runs them all and shows what passed (scratch projects only)."""

import os
import re
import shutil
import subprocess
import sys
import textwrap

import pytest

from tests.paths import ROOT, SCRIPTS

RESTYLE = SCRIPTS / "tests" / "restyle.py"
RUNNER = SCRIPTS / "tests" / "run-all.sh"
UI = SCRIPTS / "tests" / "ui.sh"
ANSI = re.compile(r"\x1b\[[0-9;]*m")
pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")

SETUP = textwrap.dedent('''\
    #!/bin/bash
    # Shared setup of the checks.

    ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
    FAILS=0
    check() { # $1 = condition result (0 = ok), $2 = description
    	if [ "$1" -eq 0 ]; then
    		echo "  PASS  $2"
    	else
    		echo "  FAIL  $2"
    		FAILS=$((FAILS + 1))
    	fi
    }
    skip() { echo "  SKIP  $1"; }
    ''')
MANDATORY = textwrap.dedent('''\
    #!/bin/bash
    source "$(dirname "$0")/setup.sh"
    echo "### the first section"
    check 0 "one is one"
    check $FAILS "still no failure"
    echo "### neither tool is available: leak checks skipped"
    skip "valgrind is not installed"
    echo
    echo "### mandatory: $FAILS failed check(s)"
    exit "$FAILS"
    ''')


def make_project(root, name, mandatory=MANDATORY, bonus=None, extra=None):
    tests = root / name / "tests"
    tests.mkdir(parents=True)
    (tests / "setup.sh").write_text(SETUP)
    (tests / "mandatory.sh").write_text(mandatory)
    if bonus is not None:
        (tests / "bonus.sh").write_text(bonus)
    for file, text in (extra or {}).items():
        (tests / file).write_text(text)
    (root / name / "Makefile").write_text("all re:\n\t@echo built >> trace.txt\nbonus:\n\t@echo bonus >> trace.txt\n")
    return root / name


def restyle(root, *args):
    return subprocess.run([sys.executable, "-I", str(RESTYLE), str(root), "--no-makefile-checks", *args], capture_output=True, text=True, timeout=60)


def run_tests(project, part="mandatory", **env):
    done = subprocess.run(["bash", f"tests/{part}.sh"], cwd=project, capture_output=True, text=True, timeout=60, env={**os.environ, **env})
    return done.returncode, done.stdout


def checks(output):
    return [line for line in ANSI.sub("", output).splitlines() if re.match(r" +(PASS|FAIL|SKIP) ", line)]


def test_restyling_changes_only_what_is_printed_not_the_checks_nor_the_exit_status(tmp_path):
    project = make_project(tmp_path, "libft", mandatory=MANDATORY.replace("check 0 \"one is one\"", "check 1 \"one is two\""))
    before_rc, before_out = run_tests(project)
    done = restyle(tmp_path)
    assert done.returncode == 0, done.stderr
    assert "restyled: libft" in done.stdout and (project / "tests" / "ui.sh").read_text() == UI.read_text()
    after_rc, after_out = run_tests(project)
    assert after_rc == before_rc == 2                                                      # the exit status: the number of failed checks
    verdicts = lambda out: [re.sub(r"^ +(\w+) +", r"\1 ", c) for c in checks(out) if " SKIP " not in c]            # noqa: E731
    assert verdicts(after_out) == verdicts(before_out)                                     # every PASS and FAIL, in the same order
    assert len(checks(after_out)) == len(checks(before_out)) + 1                           # ...and the "### ... skipped" note is a SKIP line now
    for script in ("setup.sh", "mandatory.sh"):
        assert subprocess.run(["bash", "-n", str(project / "tests" / script)]).returncode == 0
    text = (project / "tests" / "mandatory.sh").read_text()
    assert 'ui_section "the first section"' in text and 'ui_skip "neither tool is available: leak checks skipped"' in text
    assert 'ui_summary mandatory "$FAILS"' in text and text.rstrip().endswith('exit "$FAILS"')
    assert 'ui_pass "$2"' in (project / "tests" / "setup.sh").read_text() and "check()" in (project / "tests" / "setup.sh").read_text()


def test_the_new_output_has_the_platform_the_sections_and_a_verdict(tmp_path):
    project = make_project(tmp_path, "libft")
    restyle(tmp_path)
    rc, out = run_tests(project, FORCE_COLOR="1")
    plain = ANSI.sub("", out)
    assert rc == 0 and out != plain                                                         # coloured when asked
    lines = plain.splitlines()
    assert lines[0].startswith("▶ libft · mandatory on ") and os.uname().sysname in lines[0]
    assert "── the first section ──" in plain and "── Summary: libft · mandatory · " in plain
    assert "Passed: 2   Failed: 0   Skipped: 2" in plain and "✔ ALL OK  libft mandatory" in plain
    assert lines[-1] == "### mandatory: 0 failed check(s)"                                  # the line the tests always ended with
    assert "\x1b" not in run_tests(project, NO_COLOR="1")[1] and "\x1b" not in run_tests(project)[1]     # no colour into a pipe, nor with NO_COLOR


def test_a_failing_check_is_red_and_the_verdict_says_how_many(tmp_path):
    project = make_project(tmp_path, "libft", mandatory=MANDATORY.replace('check 0 "one is one"', 'check 1 "broken"'))
    restyle(tmp_path)
    rc, out = run_tests(project, FORCE_COLOR="1")
    assert rc == 2 and "\x1b[0;31mFAIL\x1b[0m  broken" in out                              # (the next check, "no failure", fails too)
    assert "✘ 2 FAILED  libft mandatory" in ANSI.sub("", out) and "Failed: 2" in ANSI.sub("", out)


def test_restyling_twice_changes_nothing_and_check_lists_what_is_left(tmp_path):
    make_project(tmp_path, "libft"), make_project(tmp_path, "push_swap")
    assert restyle(tmp_path, "--check").returncode == 1
    assert "to restyle: libft" in restyle(tmp_path, "--check").stdout
    assert restyle(tmp_path).returncode == 0
    again = restyle(tmp_path, "--check")
    assert again.returncode == 0 and "0 to restyle, 2 already in the shared look" in again.stdout


def test_a_cpp_module_exercise_ends_with_its_own_summary_and_what_a_project_holds_is_left_alone(tmp_path):
    ex = "#!/bin/bash\n. \"$(dirname \"${BASH_SOURCE[0]}\")/setup.sh\"\ntitle \"ex00\"\ncheck 0 \"works\"\n\nexit $FAILS\n"
    module = tmp_path / "cpp-modules" / "cpp00"
    (module / "tests").mkdir(parents=True)
    (module / "tests" / "setup.sh").write_text(SETUP + 'title() { echo; echo "== $1"; }\n')
    (module / "tests" / "ex00.sh").write_text(ex)
    nested = tmp_path / "push_swap" / "libs" / "libft" / "tests"
    nested.mkdir(parents=True)
    (nested / "setup.sh").write_text(SETUP)
    done = restyle(tmp_path)
    assert "restyled: cpp-modules/cpp00" in done.stdout and "libs" not in done.stdout
    assert (nested / "setup.sh").read_text() == SETUP and not (nested / "ui.sh").exists()
    text = (module / "tests" / "ex00.sh").read_text()
    assert 'ui_summary "$(basename "$0" .sh)" "$FAILS"\nexit $FAILS' in text or 'ui_summary "$(basename "$0" .sh)" "$FAILS"\nexit "$FAILS"' in text
    assert 'title() { ui_section "$1"; }' in (module / "tests" / "setup.sh").read_text()
    out = subprocess.run(["bash", "tests/ex00.sh"], cwd=module, capture_output=True, text=True).stdout
    assert "── ex00 ──" in out and "Passed: 1" in out


# ---------------------------------------------------------------- the runner


def runner(root, *args, **env):
    done = subprocess.run(["bash", str(RUNNER), *args], capture_output=True, text=True, timeout=120,
                          env={**os.environ, "PROJECTS_DIR": str(root), "TEST_TIMEOUT": "60", **env})
    return done.returncode, ANSI.sub("", done.stdout + done.stderr)


def test_the_runner_builds_runs_mandatory_then_bonus_and_shows_a_table(tmp_path):
    ok_bonus = MANDATORY.replace("mandatory", "bonus")
    make_project(tmp_path, "alpha", bonus=ok_bonus)
    make_project(tmp_path, "beta")
    (tmp_path / "gamma").mkdir()
    (tmp_path / "gamma" / "Makefile").write_text("all:\n")
    restyle(tmp_path)
    code, out = runner(tmp_path)
    assert code == 0, out
    assert "build      ✔ make re && make bonus" in out and "mandatory  ✔ 2 ok, 2 skipped" in out and "bonus      ✔ 2 ok, 2 skipped" in out
    assert out.index("make re") < out.index("mandatory  ✔") < out.index("bonus      ✔")
    table = out.split("══ Results")[1]
    assert re.search(r"alpha +✔ +✔ 2 ok, 2 skipped +✔ 2 ok, 2 skipped", table) and re.search(r"beta +✔ +✔ 2 ok, 2 skipped +—", table)
    assert re.search(r"gamma +— +no tests", table) and "✔ ALL OK  2 project(s) passed, 1 without tests" in table
    assert (tmp_path / "alpha" / "trace.txt").read_text().split() == ["built", "bonus", "bonus"]       # make re, make bonus, and again before bonus.sh
    assert (tmp_path / ".test-logs" / "alpha" / "mandatory.log").exists() and (tmp_path / ".test-logs" / "alpha" / "bonus.log").exists()


def test_a_failing_project_is_listed_with_its_failed_checks_and_the_exit_status_counts_projects(tmp_path):
    make_project(tmp_path, "alpha")
    make_project(tmp_path, "beta", mandatory=MANDATORY.replace('check 0 "one is one"', 'check 1 "one is two"'))
    make_project(tmp_path, "delta", mandatory=MANDATORY.replace('check 0 "one is one"', 'check 1 "x"').replace('check $FAILS "still no failure"', 'check 1 "y"'))
    restyle(tmp_path)
    code, out = runner(tmp_path)
    assert code == 2 and "✘ 2 project(s) FAILED, 1 passed" in out
    assert "✘ one is two" in out.split("▶ beta")[1].split("▶ delta")[0]
    assert re.search(r"beta +✔ +✘ 2 failed", out) and re.search(r"delta +✔ +✘ 2 failed", out)


def test_a_project_that_does_not_build_is_reported_and_its_tests_are_not_run(tmp_path):
    project = make_project(tmp_path, "alpha")
    (project / "Makefile").write_text("all re:\n\t@echo 'boom' >&2; exit 2\n")
    restyle(tmp_path)
    code, out = runner(tmp_path)
    assert code == 1 and "✘ the build failed" in out and "boom" in out and re.search(r"alpha +✘ build failed +not run", out)
    assert not (tmp_path / ".test-logs" / "alpha" / "mandatory.log").exists()


def test_a_step_that_takes_too_long_is_stopped_and_said(tmp_path):
    make_project(tmp_path, "alpha", mandatory="#!/bin/bash\nsleep 30\n")
    code, out = runner(tmp_path, TEST_TIMEOUT="1")
    assert code == 1 and "✘ timeout (1s)" in out


def test_the_c_plus_plus_exercises_run_in_order_as_one_mandatory_step_and_names_select_projects(tmp_path):
    module = tmp_path / "cpp-modules" / "cpp00"
    (module / "tests").mkdir(parents=True)
    (module / "Makefile").write_text("all re:\n\t@:\n")
    (module / "tests" / "setup.sh").write_text(SETUP)
    for ex in ("ex01", "ex00"):
        (module / "tests" / f"{ex}.sh").write_text(f'#!/bin/bash\n. "$(dirname "$0")/setup.sh"\necho "{ex} ran" >> "$ROOT/order.txt"\ncheck 0 "{ex}"\nexit $FAILS\n')
    make_project(tmp_path, "alpha")
    code, out = runner(tmp_path, "cpp00")
    assert code == 0 and "▶ cpp-modules/cpp00" in out and "alpha" not in out.split("══ Results")[0]
    assert (module / "order.txt").read_text().split("\n")[:2] == ["ex00 ran", "ex01 ran"]
    assert "mandatory  ✔ 2 ok" in out
    listed = runner(tmp_path, "--list")[1].split()
    assert listed == ["alpha", "cpp-modules/cpp00"]


def test_no_build_uses_what_is_built_and_help_is_the_header(tmp_path):
    project = make_project(tmp_path, "alpha")
    code, out = runner(tmp_path, "--no-build", "alpha")
    assert code == 0 and not (project / "trace.txt").exists() and "make re" not in out
    code, out = runner(tmp_path, "--help")
    assert code == 0 and "make re" in out and "run-tests.sh" in out


def test_make_tests_and_tests_style_run_the_scripts(tmp_path):
    if shutil.which("make") is None:
        pytest.skip("needs make")
    shutil.copy(ROOT / "Makefile", tmp_path / "Makefile")
    out = subprocess.run(["make", "-n", "tests", "ONLY=libft nm", "ARGS=-v"], cwd=tmp_path, capture_output=True, text=True, timeout=60).stdout
    assert "bash scripts/tests/run-all.sh -v libft nm" in out
    out = subprocess.run(["make", "-n", "tests-style", "ARGS=--check"], cwd=tmp_path, capture_output=True, text=True, timeout=60).stdout
    assert "scripts/tests/restyle.py ./projects --check" in out and "run-tests.sh" in out


def test_a_docker_compose_stack_is_never_built_by_the_runner_because_its_make_re_deletes_volumes(tmp_path):
    stack = make_project(tmp_path, "stack", bonus=MANDATORY.replace("mandatory", "bonus"))
    (stack / "sources").mkdir()
    (stack / "sources" / "docker-compose.yml").write_text("services: {}\n")
    (stack / "Makefile").write_text("all re:\n\t@echo DESTROYED >> trace.txt\nbonus:\n\t@echo DESTROYED >> trace.txt\n")
    restyle(tmp_path)
    code, out = runner(tmp_path)
    assert code == 0, out
    assert "skipped: docker-compose.yml is a Docker Compose stack" in out and "mandatory  ✔" in out and "bonus      ✔" in out
    assert not (stack / "trace.txt").exists()                                               # neither make re nor make bonus ran
    assert re.search(r"stack +skipped +✔", out.split("══ Results")[1])


# ---------------------------------------------------------------- the Makefile checks every project gets (tests/makefile.sh)

C_SOURCE = "#include <stdio.h>\nint main(void) { puts(\"hi\"); return 0; }\n"
GOOD_MAKEFILE = (
    "NAME = prog\nCC = cc\nCFLAGS = -Wall -Wextra -Werror\nOBJ = build/main.o\n"
    "all: $(NAME)\n$(NAME): $(OBJ)\n\t$(CC) $(CFLAGS) $(OBJ) -o $(NAME)\n"
    "build/%.o: sources/%.c include/prog.h\n\t@mkdir -p build\n\t$(CC) $(CFLAGS) -MMD -c $< -o $@\n"
    "clean:\n\trm -rf build\nfclean: clean\n\trm -f $(NAME)\nre: fclean all\n.PHONY: all clean fclean re\n-include build/main.d\n")


def c_project(root, makefile=GOOD_MAKEFILE, name="cprog"):
    project = make_project(root, name, mandatory=MANDATORY)
    (project / "sources").mkdir()
    (project / "include").mkdir()
    (project / "sources" / "main.c").write_text(C_SOURCE.replace("int main", '#include "../include/prog.h"\nint main'))
    (project / "include" / "prog.h").write_text("#ifndef PROG_H\n# define PROG_H\n#endif\n")
    (project / "Makefile").write_text(makefile)
    (project / "tests" / "setup.sh").write_text(SETUP + 'ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)\n')
    subprocess.run([sys.executable, "-I", str(RESTYLE), str(root)], capture_output=True, text=True, check=True)       # (with the Makefile checks)
    return project


def makefile_run(project):
    code, out = run_tests(project)
    return code, [re.sub(r"^ +(\w+) +", r"\1 ", c) for c in checks(out)]


@pytest.mark.skipif(shutil.which("make") is None or shutil.which("cc") is None, reason="needs make and cc")
def test_a_correct_makefile_passes_every_check_and_the_project_is_left_built(tmp_path):
    project = c_project(tmp_path)
    assert (project / "tests" / "makefile.sh").read_text() == (SCRIPTS / "tests" / "makefile_checks.sh").read_text()
    code, lines = makefile_run(project)
    assert code == 0 and not [l for l in lines if l.startswith("FAIL")], lines
    wanted = ["make clean is a rule", "every compilation uses -Wall -Wextra -Werror", "make produces: prog", "make again does not relink",
              "make again has nothing to build", "touching sources/main.c rebuilds", "include/prog.h rebuilds the program",
              "make clean removes the object files", "make clean keeps the program", "make fclean removes the program",
              "make fclean removes the object files", "make re builds the program again"]
    for text in wanted:
        assert any(text in l for l in lines), text
    assert (project / "prog").exists()                                                      # built again as it was found
    assert (project / "test_out").is_dir()                                                  # and the folder the tests write in is back


@pytest.mark.skipif(shutil.which("make") is None or shutil.which("cc") is None, reason="needs make and cc")
@pytest.mark.parametrize("fault, expected", [
    ("-Werror", "every compilation uses -Wall -Wextra -Werror"),
    ("always relinks", "make again does not relink"),
    ("clean removes the program", "make clean keeps the program"),
    ("fclean keeps the program", "make fclean removes the program"),
    ("clean keeps objects", "make clean removes the object files"),
])
def test_each_fault_of_a_makefile_is_reported_by_its_own_check(tmp_path, fault, expected):
    mk = GOOD_MAKEFILE
    if fault == "-Werror":
        mk = mk.replace("-Wall -Wextra -Werror", "-Wall -Wextra")
    elif fault == "always relinks":
        mk = mk.replace("all: $(NAME)\n", "all: relink\nrelink:\n\t$(CC) $(CFLAGS) $(OBJ) -o $(NAME)\n$(OBJ): ;\n.PHONY: relink\n", 1).replace("$(NAME): $(OBJ)\n\t$(CC) $(CFLAGS) $(OBJ) -o $(NAME)\n", "$(NAME): $(OBJ)\n\t$(CC) $(CFLAGS) $(OBJ) -o $(NAME)\n", 1)
        mk = mk.replace("$(OBJ): ;\n", "")
        mk = mk.replace("relink:\n", "relink: $(OBJ)\n")
    elif fault == "clean removes the program":
        mk = mk.replace("clean:\n\trm -rf build\n", "clean:\n\trm -rf build $(NAME)\n", 1)
    elif fault == "fclean keeps the program":
        mk = mk.replace("fclean: clean\n\trm -f $(NAME)\n", "fclean: clean\n", 1)
    elif fault == "clean keeps objects":
        mk = mk.replace("clean:\n\trm -rf build\n", "clean:\n\t@:\n", 1)
    project = c_project(tmp_path, makefile=mk)
    code, lines = makefile_run(project)
    failed = [l for l in lines if l.startswith("FAIL")]
    assert code > 0 and any(expected in l for l in failed), (failed, lines)


@pytest.mark.skipif(shutil.which("make") is None or shutil.which("cc") is None, reason="needs make and cc")
def test_the_makefile_checks_can_be_turned_off_and_a_makefile_that_builds_nothing_is_not_judged(tmp_path):
    project = c_project(tmp_path)
    code, out = run_tests(project, MAKEFILE_CHECKS="0")
    assert "the Makefile checks are turned off" in ANSI.sub("", out) and code == 0
    nothing = c_project(tmp_path / "other", makefile="all clean fclean re:\n\t@:\n.PHONY: all clean fclean re\n", name="docs")
    code, lines = makefile_run(nothing)
    assert code == 0 and any("make builds no program or library here" in l for l in lines) and not [l for l in lines if l.startswith("FAIL")]


def test_projects_whose_make_builds_nothing_or_deletes_volumes_get_no_makefile_checks(tmp_path):
    for name in ("born2beroot", "inception", "ft_transcendence", "netpractice"):
        make_project(tmp_path, name)
    own = make_project(tmp_path, "libft")
    (own / "tests" / "mandatory.sh").write_text(MANDATORY + "# make fclean make re relink\n")
    done = subprocess.run([sys.executable, "-I", str(RESTYLE), str(tmp_path)], capture_output=True, text=True)
    for name in ("born2beroot", "inception", "ft_transcendence", "netpractice"):
        assert not (tmp_path / name / "tests" / "makefile.sh").exists(), name
    assert not (own / "tests" / "makefile.sh").exists()                                     # it has its own checks


@pytest.mark.skipif(shutil.which("make") is None or shutil.which("cc") is None, reason="needs make and cc")
def test_a_makefile_without_dependency_files_is_not_judged_on_headers_but_still_on_sources(tmp_path):
    mk = GOOD_MAKEFILE.replace(" include/prog.h", "").replace("-MMD ", "").replace("-include build/main.d\n", "")
    code, lines = makefile_run(c_project(tmp_path, makefile=mk))
    assert code == 0 and any("touching sources/main.c rebuilds" in l for l in lines)
    assert not any("include/prog.h" in l for l in lines)                                   # no .d file names a header: nothing to touch


def test_norminette_gets_a_time_limit_only_when_it_is_installed(tmp_path):
    import os as _os
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "norminette"
    fake.write_text("#!/bin/sh\nif [ \"$1\" = hang ]; then exec sleep 30; fi\necho ok \"$@\"\n")
    fake.chmod(0o755)
    script = f". {UI}\nnorminette \"$@\"; echo \"status=$?\"\n"
    env = {**_os.environ, "PATH": f"{bin_dir}:{_os.environ['PATH']}", "NORMINETTE_TIMEOUT": "1", "NO_COLOR": "1"}
    quick = subprocess.run(["bash", "-c", script, "x", "fine.c"], capture_output=True, text=True, env=env, timeout=30)
    assert "ok fine.c" in quick.stdout and "status=0" in quick.stdout
    hung = subprocess.run(["bash", "-c", script, "x", "hang"], capture_output=True, text=True, env=env, timeout=30)
    assert "status=142" in hung.stdout and "norminette did not answer within 1 s on: hang" in hung.stderr
    # not installed: no function, so `command -v norminette` still says so and the checks skip
    bare = {**env, "PATH": "/usr/bin:/bin"}
    absent = subprocess.run(["bash", "-c", f". {UI}\ncommand -v norminette >/dev/null && echo FOUND || echo ABSENT\n"], capture_output=True, text=True, env=bare, timeout=30)
    assert "ABSENT" in absent.stdout


# ---------------------------------------------------------------- run-tests.sh --compare: native, then the Docker image, and where they differ

DOCKER_RULES = ("docker-build:\n\t@:\ndocker-mandatory: docker-build\n\t@FAKE_DOCKER=1 bash tests/mandatory.sh\n"
                "docker-shell: docker-build\n\t@FAKE_DOCKER=1 bash -i\n")


def compare_project(root, name, mandatory, docker=True):
    project = make_project(root, name, mandatory=mandatory)
    if docker:
        with open(project / "Makefile", "a") as f:
            f.write(DOCKER_RULES)
    return project


def test_compare_runs_each_project_natively_and_in_docker_and_says_where_they_differ(tmp_path):
    same = MANDATORY
    differs = MANDATORY.replace('check 0 "one is one"', 'check $([ -z "${FAKE_DOCKER:-}" ]; echo $?) "works the same everywhere"')
    only_here = MANDATORY.replace('check 0 "one is one"', '[ -n "${FAKE_DOCKER:-}" ] && check 0 "needs the container" || check 0 "needs this machine"')
    compare_project(tmp_path, "alpha", same)
    compare_project(tmp_path, "beta", differs)
    compare_project(tmp_path, "gamma", only_here)
    compare_project(tmp_path, "delta", same, docker=False)
    restyle(tmp_path)
    code, out = runner(tmp_path, "--compare")
    assert "alpha [native]" in out and "alpha [docker run]" in out and "alpha [docker shell]" in out and "beta [native]" in out                # both runs, one row each
    assert (tmp_path / ".test-logs" / "native" / "alpha" / "mandatory.log").exists()
    assert (tmp_path / ".test-logs" / "docker" / "alpha" / "mandatory.log").exists() and (tmp_path / ".test-logs" / "shell" / "alpha" / "mandatory.log").exists()
    report = out.split("native vs docker run, check by check")[1].split("docker run vs docker shell, check by check")[0]
    assert re.search(r"alpha +same verdicts", report)
    assert re.search(r"beta +DIFFERS", report) and "DIFFERENT  native PASS / docker run FAIL: works the same everywhere" in report
    assert "native only: needs this machine" in report and "docker run only: needs the container" in report
    assert re.search(r"gamma +same verdicts", report)                                                      # a check that exists on one side only is not a difference
    assert re.search(r"delta +not compared", report) and "not run on the docker run side" in report
    assert "1 that differ" in report and "1 not compared" in report
    assert code >= 2 and "difference(s) between the runs" in out                             # 1 failing run + 1 difference


def test_compare_exits_with_zero_when_both_sides_agree(tmp_path):
    compare_project(tmp_path, "alpha", MANDATORY)
    restyle(tmp_path)
    code, out = runner(tmp_path, "--compare", "alpha")
    assert code == 0, out
    assert "✔ ALL OK  native, docker run and docker shell agree" in out and "0 that differ" in out


def test_a_side_that_ran_but_produced_no_checks_is_a_difference_and_a_side_that_did_not_run_is_not(tmp_path):
    logs = tmp_path / "logs"
    for side, text in (("native", "  PASS  a\n  PASS  b\n"), ("docker", "the image could not run anything\n")):
        (logs / side / "p").mkdir(parents=True)
        (logs / side / "p" / "mandatory.log").write_text(text)
    (logs / "native" / "q").mkdir(parents=True)
    (logs / "native" / "q" / "mandatory.log").write_text("  PASS  a\n")
    done = subprocess.run([sys.executable, "-I", str(SCRIPTS / "tests" / "compare_runs.py"), str(logs / "native"), str(logs / "docker"), "p", "q"],
                          capture_output=True, text=True)
    assert done.returncode == 1                                                                           # only p differs
    assert re.search(r"p +DIFFERS", done.stdout) and "the Docker run produced no checks" in done.stdout
    assert re.search(r"q +not compared", done.stdout) and "not run on the Docker side" in done.stdout


def test_compare_started_through_the_projects_link_finds_its_helper_and_shows_each_run_in_full(tmp_path):
    """The bug: `projects/run-tests.sh` is a link, and the helper was looked for next to the link ("can't open file .../compare_runs.py")."""
    projects = tmp_path / "projects"
    projects.mkdir()
    compare_project(projects, "alpha", MANDATORY)
    restyle(projects)
    link = projects / "run-tests.sh"
    link.symlink_to(RUNNER)
    done = subprocess.run(["bash", str(link), "--compare", "alpha"], capture_output=True, text=True, timeout=120, cwd=projects,
                          env={**os.environ, "TEST_TIMEOUT": "60", "NO_COLOR": "1"})
    out = done.stdout + done.stderr
    assert "can't open file" not in out and "cannot compare" not in out, out
    assert done.returncode == 0 and "alpha                    same verdicts" in out and "✔ ALL OK  native, docker run and docker shell agree" in out
    assert out.count("── Summary: alpha · mandatory") == 3                                                 # the three runs, each in full, not an overview
    assert out.count("── the first section ──") == 3 and out.count("PASS  one is one") == 3
    quiet = subprocess.run(["bash", str(link), "--compare", "-q", "alpha"], capture_output=True, text=True, timeout=120, cwd=projects,
                           env={**os.environ, "TEST_TIMEOUT": "60", "NO_COLOR": "1"})
    assert "── the first section ──" not in quiet.stdout and "same verdicts" in quiet.stdout             # -q: the summary only


def test_a_missing_comparison_tool_is_reported_and_is_not_counted_as_differences(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for name in ("run-all.sh",):
        (scripts / name).write_text((SCRIPTS / "tests" / name).read_text())
    projects = tmp_path / "projects"
    projects.mkdir()
    compare_project(projects, "alpha", MANDATORY)
    restyle(projects)
    done = subprocess.run(["bash", str(scripts / "run-all.sh"), "--compare", "--no-shell", "-q", "alpha"], capture_output=True, text=True, timeout=120,
                          env={**os.environ, "PROJECTS_DIR": str(projects), "TEST_TIMEOUT": "60", "NO_COLOR": "1"})
    out = done.stdout + done.stderr
    assert "cannot compare" in out and "compare_runs.py is missing" in out
    assert "project(s) differ" not in out and done.returncode == 1                                         # one problem, not "2 projects differ"


def test_the_docker_shell_run_is_a_third_run_with_a_real_terminal_and_is_compared_with_docker_run(tmp_path):
    """`make docker-shell` and the script typed in it has a terminal; `docker run` does not: a check that depends on one flips between them."""
    needs_tty = MANDATORY.replace('check 0 "one is one"', 'check $([ -t 2 ]; echo $?) "the tests have a terminal"')
    compare_project(tmp_path, "alpha", needs_tty)
    restyle(tmp_path)
    code, out = runner(tmp_path, "--compare", "alpha", "-q")
    assert "alpha [docker shell]" in out
    first = out.split("native vs docker run, check by check")[1].split("docker run vs docker shell, check by check")[0]
    second = out.split("docker run vs docker shell, check by check")[1]
    assert "DIFFERENT  native FAIL / docker run FAIL" not in first                                          # without a terminal both fail alike
    assert "DIFFERENT  docker run FAIL / docker shell PASS: the tests have a terminal" in second
    assert (tmp_path / ".test-logs" / "shell" / "alpha" / "mandatory.log").exists()
    assert "\r" not in (tmp_path / ".test-logs" / "shell" / "alpha" / "mandatory.log").read_text()
    assert code >= 1


def test_no_shell_runs_only_native_and_docker_run_and_a_project_without_docker_shell_is_not_run_in_it(tmp_path):
    compare_project(tmp_path, "alpha", MANDATORY)
    project = compare_project(tmp_path, "beta", MANDATORY)
    mk = (project / "Makefile").read_text().replace("docker-shell: docker-build\n\t@FAKE_DOCKER=1 bash -i\n", "")
    (project / "Makefile").write_text(mk)
    restyle(tmp_path)
    code, out = runner(tmp_path, "--compare", "--no-shell", "-q")
    assert "[docker shell]" not in out and "docker run vs docker shell" not in out
    code, out = runner(tmp_path, "--compare", "-q")
    assert "no docker-shell rule: not run in the Docker shell" in out and "beta [docker shell]" in out


@pytest.mark.skipif(shutil.which("make") is None or shutil.which("cc") is None, reason="needs make and cc")
def test_a_given_file_the_makefile_copies_is_left_out_of_the_object_checks_by_makefile_ignore(tmp_path):
    """B copies brt0.o, the attachment of its subject, next to the program: `make clean` keeps it, and it is not built from the sources."""
    mk = GOOD_MAKEFILE.replace("all: $(NAME)\n", "all: $(NAME) given.o\ngiven.o: given/given.o\n\tcp given/given.o given.o\n", 1).replace("fclean: clean\n\trm -f $(NAME)\n", "fclean: clean\n\trm -f $(NAME) given.o\n", 1)
    project = c_project(tmp_path, makefile=mk)
    (project / "given").mkdir()
    subprocess.run(["cc", "-c", "-x", "c", "-", "-o", str(project / "given" / "given.o")], input="int given;\n", text=True, check=True)
    code, lines = makefile_run(project)
    assert any("make clean removes the object files (still there:./given.o" in l for l in lines if l.startswith("FAIL")), lines          # judged as one of ours
    (project / "tests" / "makefile.ignore").write_text("# given, not built from our sources\ngiven.o   # the attachment\n")
    code, lines = makefile_run(project)
    assert code == 0 and not [l for l in lines if l.startswith("FAIL")], lines
    assert not any("given.o" in l for l in lines)                                                         # not even named


def test_a_tests_folder_without_a_setup_is_left_alone(tmp_path):
    """A project being written, whose tests are a verify.sh of their own (no setup.sh to source ui.sh from): no crash, nothing added to it."""
    make_project(tmp_path, "libft")
    (tmp_path / "ft_traceroute" / "tests").mkdir(parents=True)
    (tmp_path / "ft_traceroute" / "tests" / "verify.sh").write_text("echo hello\n")
    (tmp_path / "ft_traceroute" / "Makefile").write_text("all:\n")
    done = subprocess.run([sys.executable, "-I", str(RESTYLE), str(tmp_path)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert sorted(p.name for p in (tmp_path / "ft_traceroute" / "tests").iterdir()) == ["verify.sh"]
