"""scripts/cursus/cursus.sh: bare repositories on disk stand in for GitHub; nothing here touches the real 42Cursus or the real projects."""

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
from tests.paths import ROOT, SCRIPTS

SCRIPT = SCRIPTS / "cursus" / "cursus.sh"
pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")

ENV = {**os.environ, "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "protocol.file.allow", "GIT_CONFIG_VALUE_0": "always",     # (file:// remotes)
       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t", "GIT_TERMINAL_PROMPT": "0"}
for name in ("CURSUS_PUSH", "CURSUS_DIR", "CURSUS_URL", "CURSUS_REPO", "CURSUS_DRY_RUN", "CURSUS_VISIBILITY", "PROJECTS_DIR", "GIT_ALLOW_PROTOCOL"):
    ENV.pop(name, None)


def git(*args, cwd):
    done = subprocess.run(["git", *args], cwd=cwd, env=ENV, capture_output=True, text=True)
    assert done.returncode == 0, f"git {' '.join(args)}: {done.stderr}"
    return done.stdout.strip()


class World:
    """Projects with a 'GitHub' each (a bare repository), a projects folder with a clone of some of them, and a 42Cursus 'GitHub'."""

    def __init__(self, base: Path):
        self.base = base
        for d in ("remotes", "work", "projects", "tmp"):
            (base / d).mkdir()
        self.cursus = base / "remotes" / "42Cursus.git"          # the 'GitHub' of 42Cursus
        self.projects = base / "projects"

    def remote(self, name: str) -> Path:
        return self.base / "remotes" / f"{name}.git"

    def project(self, name: str) -> str:
        """A project repository: its bare 'GitHub', and a working clone (in `work`) to make new commits in."""
        work = self.base / "work" / name
        git("init", "-q", "--bare", "-b", "main", str(self.remote(name)), cwd=self.base)
        git("init", "-q", "-b", "main", str(work), cwd=self.base)
        git("remote", "add", "origin", str(self.remote(name)), cwd=work)
        return self.commit(name, "first")

    def commit(self, name: str, message: str, where: Path | None = None) -> str:
        """A commit pushed to the project's 'GitHub' from its working clone (or from `where`)."""
        work = where or self.base / "work" / name
        (work / f"{message}.txt").write_text(message)
        git("add", "-A", cwd=work)
        git("commit", "-q", "-m", message, cwd=work)
        git("push", "-q", "-u", "origin", "main", cwd=work)
        return git("rev-parse", "HEAD", cwd=work)

    def local(self, name: str) -> Path:
        """The project in the projects folder: a clone of its 'GitHub', like the ones this app makes."""
        git("clone", "-q", str(self.remote(name)), str(self.projects / name), cwd=self.base)
        return self.projects / name

    def build(self, *paths: str):
        """42Cursus with one submodule per `track/name` path, pushed to its 'GitHub'."""
        work = self.base / "work" / "42Cursus"
        git("init", "-q", "--bare", "-b", "main", str(self.cursus), cwd=self.base)
        git("init", "-q", "-b", "main", str(work), cwd=self.base)
        for path in paths:
            git("submodule", "add", "-q", str(self.remote(Path(path).name)), path, cwd=work)
        git("commit", "-q", "-m", "Add projects", "--allow-empty", cwd=work)
        git("remote", "add", "origin", str(self.cursus), cwd=work)
        git("push", "-q", "-u", "origin", "main", cwd=work)

    def position(self, path: str) -> str:
        return git("rev-parse", f"HEAD:{path}", cwd=self.cursus)

    def commits(self) -> int:
        return int(git("rev-list", "--count", "HEAD", cwd=self.cursus))

    def run(self, *args, **env):
        done = subprocess.run(["sh", str(SCRIPT), *args], capture_output=True, text=True, timeout=120,
                              env={**ENV, "CURSUS_URL": str(self.cursus), "PROJECTS_DIR": str(self.projects), "TMPDIR": str(self.base / "tmp"), **env})
        return done.returncode, done.stdout + done.stderr

    def update(self, **env):
        return self.run("update", **env)

    def leftovers(self):
        """Temporary folders the script forgot to delete."""
        return sorted(p.name for p in (self.base / "tmp").iterdir())


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


# ---------------------------------------------------------------- update


def test_a_project_with_new_commits_is_moved_committed_and_pushed_and_the_others_are_left_alone(world):
    libft, nm = world.project("libft"), world.project("nm")
    world.build("common-core/libft", "rncp/nm")
    newest = world.commit("libft", "second")
    before = world.commits()
    code, out = world.update()
    assert code == 0, out
    assert f"up   common-core/libft: {libft[:7]} -> {newest[:7]}" in out and "ok   rncp/nm: already the newest" in out
    assert world.position("common-core/libft") == newest and world.position("rncp/nm") == nm                  # (on 'GitHub' itself)
    assert world.commits() == before + 1 and git("log", "-1", "--format=%s", cwd=world.cursus) == "Update 1 project(s)"
    assert "pushed to Rodolfo9898/42Cursus (1 project(s) updated)" in out
    assert world.leftovers() == []                                                                              # the temporary clone is gone


def test_nothing_is_kept_on_this_machine_so_no_local_copy_of_42cursus_is_needed(world):
    world.project("libft")
    world.build("common-core/libft")
    newest = world.commit("libft", "second")
    assert not (world.base.parent / "42Cursus").exists()
    code, out = world.update(CURSUS_DIR=str(world.base / "does-not-exist"))                                      # (the old setting is ignored)
    assert code == 0 and world.position("common-core/libft") == newest
    assert sorted(p.name for p in world.base.iterdir()) == ["projects", "remotes", "tmp", "work"]              # (no folder was made for it)


def test_everything_up_to_date_changes_and_pushes_nothing(world):
    world.project("libft")
    world.build("common-core/libft")
    before = world.commits()
    code, out = world.update()
    assert code == 0 and "nothing to update" in out and world.commits() == before and "pushed" not in out


def test_several_projects_one_commit_and_a_folder_name_with_a_space_works(world):
    world.project("libft"), world.project("my proj")
    world.build("common-core/libft", "common-core/my proj")
    a, b = world.commit("libft", "second"), world.commit("my proj", "second")
    before = world.commits()
    code, out = world.update()
    assert code == 0, out
    assert world.position("common-core/libft") == a and world.position("common-core/my proj") == b
    body = git("log", "-1", "--format=%b", cwd=world.cursus)
    assert world.commits() == before + 1 and "Update 2 project(s)" in git("log", "-1", "--format=%s", cwd=world.cursus)
    assert body.splitlines() == ["common-core/libft", "common-core/my proj"]


def test_a_project_that_cannot_be_read_is_reported_and_does_not_stop_the_others(world):
    world.project("libft"), world.project("nm")
    world.build("common-core/libft", "rncp/nm")
    world.commit("libft", "second")
    nm_new = world.commit("nm", "second")
    shutil.rmtree(world.remote("libft"))                                                                        # its 'GitHub' is gone
    code, out = world.update()
    assert code == 1 and "fail common-core/libft: could not read the newest commit of its origin" in out and "1 project(s) could not be updated" in out
    assert world.position("rncp/nm") == nm_new                                                                  # the other one was still done and pushed


def test_a_dry_run_does_everything_but_push(world):
    world.project("libft")
    world.build("common-core/libft")
    before = world.position("common-core/libft")
    world.commit("libft", "second")
    code, out = world.update(CURSUS_DRY_RUN="1")
    assert code == 0 and "up   common-core/libft" in out and "dry run, nothing pushed" in out
    assert world.position("common-core/libft") == before and world.leftovers() == []


def test_a_branch_named_in_gitmodules_is_followed_instead_of_the_default_one(world):
    world.project("libft")
    world.build("common-core/libft")
    work = world.base / "work" / "libft"
    git("checkout", "-q", "-b", "dev", cwd=work)
    (work / "dev.txt").write_text("dev")
    git("add", "-A", cwd=work)
    git("commit", "-q", "-m", "dev work", cwd=work)
    git("push", "-q", "origin", "dev", cwd=work)
    on_dev = git("rev-parse", "HEAD", cwd=work)
    editor = world.base / "work" / "42Cursus"
    git("config", "-f", ".gitmodules", "submodule.common-core/libft.branch", "dev", cwd=editor)
    git("commit", "-q", "-am", "follow dev", cwd=editor)
    git("push", "-q", cwd=editor)
    code, out = world.update()
    assert code == 0 and world.position("common-core/libft") == on_dev, out


def test_a_push_that_is_refused_is_an_error_and_says_so(world):
    world.project("libft")
    world.build("common-core/libft")
    world.commit("libft", "second")
    hook = world.cursus / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'no pushes today' >&2\nexit 1\n")
    hook.chmod(hook.stat().st_mode | stat.S_IXUSR)
    code, out = world.update()
    assert code == 1 and "could not push to Rodolfo9898/42Cursus" in out and world.leftovers() == []


def test_a_gitlink_without_its_gitmodules_entry_is_skipped_not_guessed(world):
    world.project("libft")
    world.build("common-core/libft")
    editor = world.base / "work" / "42Cursus"
    git("rm", "-q", "-f", ".gitmodules", cwd=editor)                                  # the commit stays a gitlink, but nothing says where it lives
    git("commit", "-q", "-m", "oops", cwd=editor)
    git("push", "-q", cwd=editor)
    code, out = world.update()
    assert code == 0 and "skip common-core/libft: .gitmodules has no URL for it" in out and "1 project(s) skipped" in out


def test_an_address_that_would_run_a_command_or_is_an_option_is_never_followed(world, tmp_path):
    world.project("libft")
    marker = tmp_path / "ran"
    world.build("common-core/libft")
    editor = world.base / "work" / "42Cursus"
    for url in (f"ext::sh -c 'touch {marker}'", f"--upload-pack=touch {marker}"):
        git("config", "-f", ".gitmodules", "submodule.common-core/libft.url", url, cwd=editor)
        git("commit", "-q", "-am", "evil", cwd=editor)
        git("push", "-q", cwd=editor)
        code, out = world.update()
        assert code == 1 and "fail common-core/libft" in out and not marker.exists(), url


def test_it_explains_when_there_is_no_repository_no_commit_or_no_project_yet(world):
    code, out = world.update()
    assert code == 1 and f"cannot reach {world.cursus}" in out and "make cursus" in out
    git("init", "-q", "--bare", "-b", "main", str(world.cursus), cwd=world.base)
    code, out = world.update()
    assert code == 1 and "has no commits yet: run: make cursus" in out
    work = world.base / "work" / "empty"
    git("init", "-q", "-b", "main", str(work), cwd=world.base)
    git("commit", "-q", "--allow-empty", "-m", "Initial commit", cwd=work)
    git("push", "-q", str(world.cursus), "main", cwd=work)
    code, out = world.update()
    assert code == 0 and "no projects in" in out and "make cursus-sort" in out and world.leftovers() == []


# ---------------------------------------------------------------- sort


def test_sorting_adds_each_project_at_the_commit_github_has_and_pushes_it(world):
    libft, nm = world.project("libft"), world.project("nm")
    world.local("libft"), world.local("nm")
    (world.projects / "notes").mkdir()                                                    # not a git repository
    git("init", "-q", "-b", "main", str(world.projects / "bare-start"), cwd=world.base)  # a git repository with no origin
    world.build()
    code, out = world.run("sort", "libft=common-core", "nm=rncp")
    assert code == 0, out
    assert f"add  libft -> common-core/ ({libft[:7]})" in out and f"add  nm -> rncp/ ({nm[:7]})" in out
    assert "skip notes: not a git repository" in out and "skip bare-start: no origin remote" in out
    assert world.position("common-core/libft") == libft and world.position("rncp/nm") == nm
    assert git("ls-tree", "HEAD", "common-core/libft", cwd=world.cursus).startswith("160000 commit")           # a real gitlink
    assert git("log", "-1", "--format=%s", cwd=world.cursus) == "Add 2 project(s)" and "pushed to" in out and world.leftovers() == []
    fresh = world.base / "fresh"
    git("clone", "-q", "--recurse-submodules", str(world.cursus), str(fresh), cwd=world.base)                    # and git can really use it
    assert git("rev-parse", "HEAD", cwd=fresh / "common-core" / "libft") == libft and (fresh / "rncp" / "nm" / "first.txt").exists()


def test_sorting_twice_adds_nothing_the_second_time(world):
    world.project("libft")
    world.local("libft")
    world.build()
    world.run("sort", "libft=common-core")
    before = world.commits()
    code, out = world.run("sort", "libft=common-core")
    assert code == 0 and "ok   libft: already in common-core/" in out and "nothing to add" in out and world.commits() == before


def test_unpushed_work_is_warned_about_and_the_commit_recorded_is_the_one_github_has(world):
    on_github = world.project("libft")
    local = world.local("libft")
    (local / "mine.txt").write_text("not pushed")
    git("add", "-A", cwd=local)
    git("commit", "-q", "-m", "local only", cwd=local)
    (local / "dirty.txt").write_text("not even committed")
    world.build()
    code, out = world.run("sort", "libft=common-core")
    assert code == 0 and "warn libft: unpushed commits or uncommitted changes" in out and "make cursus-push" in out
    assert world.position("common-core/libft") == on_github


def test_a_project_whose_github_cannot_be_read_is_reported_and_the_others_are_still_added(world):
    world.project("libft"), world.project("nm")
    world.local("libft")
    nm = world.local("nm")
    world.build()
    git("remote", "set-url", "origin", str(world.base / "remotes" / "gone.git"), cwd=world.projects / "libft")
    code, out = world.run("sort", "libft=common-core", "nm=rncp")
    assert code == 1 and "fail libft: could not read" in out and "1 project(s) could not be added" in out
    assert git("ls-tree", "--name-only", "HEAD", "rncp/nm", cwd=world.cursus) == "rncp/nm" and git("ls-tree", "--name-only", "HEAD", "common-core/libft", cwd=world.cursus) == ""


def test_a_project_with_no_subject_pdf_of_its_name_needs_a_track_and_a_wrong_one_is_refused(world):
    world.project("zzz_not_a_subject")
    world.local("zzz_not_a_subject")
    world.build()
    code, out = world.run("sort")
    assert code == 0 and "skip zzz_not_a_subject: no subject PDF with this name; run again with zzz_not_a_subject=<track>" in out and "nothing to add" in out
    code, out = world.run("sort", "zzz_not_a_subject=nowhere")
    assert code == 1 and "unknown track 'nowhere'" in out
    code, out = world.run("sort", "libft")
    assert code == 1 and "expected name=track" in out


def test_a_folder_of_repositories_is_kept_as_a_folder_under_the_track_of_its_projects(world):
    cpp00, utils = world.project("cpp00"), world.project("cpp_utils")
    group = world.projects / "cpp-modules"
    group.mkdir()
    for name in ("cpp00", "cpp_utils"):
        git("clone", "-q", str(world.remote(name)), str(group / name), cwd=world.base)
    (group / "notes").mkdir()                                                             # not a repository: ignored
    (world.projects / "empty").mkdir()
    world.build()
    code, out = world.run("sort")
    assert code == 0, out
    assert f"add  cpp-modules/cpp00 -> common-core/cpp-modules/ ({cpp00[:7]})" in out          # cpp00.pdf is in common-core
    assert f"add  cpp-modules/cpp_utils -> common-core/cpp-modules/ ({utils[:7]})" in out      # and the whole group follows it
    assert "skip empty: not a git repository" in out and "notes" not in out
    assert world.position("common-core/cpp-modules/cpp00") == cpp00 and world.position("common-core/cpp-modules/cpp_utils") == utils
    code, out = world.run("sort")
    assert code == 0 and "ok   cpp-modules/cpp00: already in common-core/cpp-modules/" in out and "nothing to add" in out
    code, out = world.update()
    assert code == 0 and "ok   common-core/cpp-modules/cpp_utils: already the newest" in out


def test_a_group_with_no_subject_pdf_needs_a_track(world):
    world.project("zzz_a"), world.project("zzz_b")
    group = world.projects / "zzz-group"
    group.mkdir()
    for name in ("zzz_a", "zzz_b"):
        git("clone", "-q", str(world.remote(name)), str(group / name), cwd=world.base)
    world.build()
    code, out = world.run("sort")
    assert code == 0 and "skip zzz-group/: none of its projects has a subject PDF; run again with zzz-group=<track>" in out
    code, out = world.run("sort", "zzz-group=rncp")
    assert code == 0 and "add  zzz-group/zzz_a -> rncp/zzz-group/" in out and "add  zzz-group/zzz_b -> rncp/zzz-group/" in out


def test_a_dry_run_of_sort_pushes_nothing(world):
    world.project("libft")
    world.local("libft")
    world.build()
    before = world.commits()
    code, out = world.run("sort", "libft=common-core", CURSUS_DRY_RUN="1")
    assert code == 0 and "add  libft" in out and "dry run, nothing pushed" in out and world.commits() == before


# ---------------------------------------------------------------- push


def test_pushing_sends_the_new_commits_of_every_project_and_says_what_to_do_next(world):
    world.project("libft"), world.project("nm")
    libft, nm = world.local("libft"), world.local("nm")
    for repo, text in ((libft, "a"), (libft, "b")):
        (repo / f"{text}.txt").write_text(text)
        git("add", "-A", cwd=repo)
        git("commit", "-q", "-m", text, cwd=repo)
    (nm / "wip.txt").write_text("not committed")
    code, out = world.run("push")
    assert code == 0, out
    assert "push libft: 2 commit(s) of main" in out and "ok   nm: nothing to push (uncommitted changes are not pushed)" in out
    assert git("rev-parse", "main", cwd=world.remote("libft")) == git("rev-parse", "HEAD", cwd=libft)
    assert "pushed 1 project(s); run: make cursus-update" in out
    code, out = world.run("push")
    assert code == 0 and "ok   libft: nothing to push" in out and "pushed 0" not in out and "make cursus-update" not in out


def test_only_the_named_projects_are_pushed_and_a_bad_name_is_refused(world):
    world.project("libft"), world.project("nm")
    libft, nm = world.local("libft"), world.local("nm")
    for repo in (libft, nm):
        (repo / "x.txt").write_text("x")
        git("add", "-A", cwd=repo)
        git("commit", "-q", "-m", "x", cwd=repo)
    code, out = world.run("push", "nm")
    assert code == 0 and "push nm" in out and "libft" not in out
    assert git("rev-parse", "main", cwd=world.remote("libft")) != git("rev-parse", "HEAD", cwd=libft)
    for bad in ("../libft", "a/b/c", "a/..", ".hidden", "/abs", "a/", ""):
        code, out = world.run("push", bad)
        assert code == 1 and "is not a project name" in out, bad
    code, out = world.run("push", "missing")
    assert code == 1 and "no project 'missing'" in out


def test_a_push_is_never_forced_and_a_failure_does_not_stop_the_others(world):
    world.project("libft"), world.project("nm")
    libft, nm = world.local("libft"), world.local("nm")
    world.commit("libft", "elsewhere")                                                    # GitHub moved on without this clone
    for repo in (libft, nm):
        (repo / "mine.txt").write_text("mine")
        git("add", "-A", cwd=repo)
        git("commit", "-q", "-m", "mine", cwd=repo)
    on_github = git("rev-parse", "main", cwd=world.remote("libft"))
    code, out = world.run("push")
    assert code == 1 and "fail libft: not pushed" in out and "never forced" in out and "push nm: 1 commit(s)" in out
    assert git("rev-parse", "main", cwd=world.remote("libft")) == on_github                  # untouched


def test_a_new_branch_is_pushed_with_its_upstream_and_a_detached_head_or_no_origin_is_skipped(world):
    world.project("libft"), world.project("nm")
    libft, nm = world.local("libft"), world.local("nm")
    git("checkout", "-q", "-b", "feature", cwd=libft)
    (libft / "f.txt").write_text("f")
    git("add", "-A", cwd=libft)
    git("commit", "-q", "-m", "f", cwd=libft)
    git("checkout", "-q", "--detach", cwd=nm)
    git("init", "-q", "-b", "main", str(world.projects / "alone"), cwd=world.base)
    code, out = world.run("push")
    assert code == 0, out
    assert "push libft: 1 commit(s) of feature" in out and "skip nm: not on a branch" in out and "skip alone: no origin remote" in out
    assert git("rev-parse", "feature", cwd=world.remote("libft")) == git("rev-parse", "HEAD", cwd=libft)
    assert git("rev-parse", "--abbrev-ref", "@{u}", cwd=libft) == "origin/feature"


def test_the_repositories_of_a_group_are_pushed_all_together_or_one_by_one(world):
    world.project("cpp00"), world.project("cpp01")
    group = world.projects / "cpp-modules"
    group.mkdir()
    for name in ("cpp00", "cpp01"):
        repo = group / name
        git("clone", "-q", str(world.remote(name)), str(repo), cwd=world.base)
        (repo / "x.txt").write_text("x")
        git("add", "-A", cwd=repo)
        git("commit", "-q", "-m", "x", cwd=repo)
    code, out = world.run("push", "cpp-modules/cpp01")
    assert code == 0 and "push cpp-modules/cpp01: 1 commit(s) of main" in out and "cpp00" not in out
    code, out = world.run("push")
    assert code == 0 and "push cpp-modules/cpp00: 1 commit(s) of main" in out and "ok   cpp-modules/cpp01: nothing to push" in out
    assert git("rev-parse", "main", cwd=world.remote("cpp00")) == git("rev-parse", "HEAD", cwd=group / "cpp00")
    code, out = world.run("push", "cpp-modules")
    assert code == 0 and "ok   cpp-modules/cpp00" in out and "ok   cpp-modules/cpp01" in out


def test_a_dry_run_of_push_pushes_nothing(world):
    world.project("libft")
    libft = world.local("libft")
    (libft / "x.txt").write_text("x")
    git("add", "-A", cwd=libft)
    git("commit", "-q", "-m", "x", cwd=libft)
    on_github = git("rev-parse", "main", cwd=world.remote("libft"))
    code, out = world.run("push", CURSUS_DRY_RUN="1")
    assert code == 0 and "dry  libft: would push 1 commit(s) of main" in out and git("rev-parse", "main", cwd=world.remote("libft")) == on_github


# ---------------------------------------------------------------- save (make update: commit what is not committed, then push)


def messy(repo: Path, **files):
    """Uncommitted work in `repo`: the files given (name=text) are written, new or not."""
    for name, text in files.items():
        (repo / f"{name}.txt").write_text(text)


def test_saving_commits_what_is_not_committed_and_pushes_it_and_a_second_time_does_nothing(world):
    world.project("libft"), world.project("nm")
    libft, nm = world.local("libft"), world.local("nm")
    messy(libft, first="changed", brand_new="new")
    code, out = world.run("save")
    assert code == 0, out
    assert "commit libft: 2 file(s):" in out and "brand_new.txt" in out and "first.txt" in out
    assert "commit nm" not in out and "cursus: committed 1 project(s)" in out and "push libft: 1 commit(s) of main" in out
    assert git("log", "-1", "--format=%s", cwd=world.remote("libft")) == "Update"
    assert git("rev-parse", "main", cwd=world.remote("libft")) == git("rev-parse", "HEAD", cwd=libft)
    assert git("status", "--porcelain", cwd=libft) == ""
    code, out = world.run("save")
    assert code == 0 and "commit libft" not in out and "cursus: committed" not in out and "ok   libft: nothing to push" in out and "ok   nm: nothing to push" in out


def test_the_message_comes_from_cursus_message_and_may_hold_any_characters(world):
    world.project("libft")
    libft = world.local("libft")
    messy(libft, a="a")
    message = "it's a \"test\" $HOME `x`"
    code, out = world.run("save", CURSUS_MESSAGE=message)
    assert code == 0, out
    assert git("log", "-1", "--format=%s", cwd=world.remote("libft")) == message
    messy(libft, a="b")
    assert world.run("save", CURSUS_MESSAGE="")[0] == 0                                  # empty: the default again
    assert git("log", "-1", "--format=%s", cwd=world.remote("libft")) == "Update"


def test_only_the_named_projects_are_committed_and_pushed_and_a_bad_name_is_refused(world):
    world.project("libft"), world.project("nm")
    libft, nm = world.local("libft"), world.local("nm")
    messy(libft, x="x")
    messy(nm, x="x")
    code, out = world.run("save", "nm")
    assert code == 0 and "commit nm" in out and "libft" not in out
    assert git("status", "--porcelain", cwd=libft) == "?? x.txt"                           # not touched
    code, out = world.run("save", "../libft")
    assert code == 1 and "is not a project name" in out
    assert world.run("save", "missing")[0] == 1


def test_what_git_ignores_is_not_committed_and_the_files_are_listed_with_a_short_list_for_many(world):
    world.project("libft")
    libft = world.local("libft")
    (libft / ".gitignore").write_text("*.o\nbuild/\n")
    (libft / "a.o").write_text("object")
    (libft / "build").mkdir()
    (libft / "build" / "big.bin").write_text("binary")
    for i in range(8):
        messy(libft, **{f"f{i}": "x"})
    code, out = world.run("save")
    assert code == 0, out
    assert "commit libft: 9 file(s):" in out and "... and 4 more" in out
    committed = git("ls-tree", "-r", "--name-only", "main", cwd=world.remote("libft")).split()
    assert "a.o" not in committed and "build/big.bin" not in committed and ".gitignore" in committed and "f7.txt" in committed


def test_a_dry_run_of_save_says_what_it_would_commit_and_commits_and_pushes_nothing(world):
    world.project("libft")
    libft = world.local("libft")
    messy(libft, a="a")
    before = git("rev-parse", "HEAD", cwd=libft)
    code, out = world.run("save", CURSUS_DRY_RUN="1")
    assert code == 0 and "dry  libft: would commit 1 file(s): a.txt" in out and "cursus: committed" not in out
    assert git("rev-parse", "HEAD", cwd=libft) == before and git("status", "--porcelain", cwd=libft) == "?? a.txt"
    assert git("rev-parse", "main", cwd=world.remote("libft")) == before


def test_a_project_that_cannot_be_pushed_is_not_committed_and_says_why_but_only_when_it_has_changes(world):
    world.project("libft"), world.project("nm"), world.project("quiet")
    libft, nm, quiet = world.local("libft"), world.local("nm"), world.local("quiet")
    git("checkout", "-q", "--detach", cwd=libft)
    git("remote", "remove", "origin", cwd=nm)
    git("checkout", "-q", "--detach", cwd=quiet)                                          # detached too, but nothing to commit
    messy(libft, a="a")
    messy(nm, a="a")
    code, out = world.run("save")
    assert code == 0, out
    assert "skip libft: 1 uncommitted file(s), but not on a branch (detached HEAD): not committed" in out
    assert "skip nm: 1 uncommitted file(s), but no origin remote to push to: not committed" in out
    assert "skip quiet: not on a branch" in out and "uncommitted" not in out.split("skip quiet")[1].splitlines()[0]
    assert git("status", "--porcelain", cwd=libft) == "?? a.txt"                          # left exactly as it was


def test_a_commit_that_fails_is_reported_and_the_others_are_still_committed_and_pushed(world):
    world.project("libft"), world.project("nm")
    libft, nm = world.local("libft"), world.local("nm")
    hook = libft / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\necho nope >&2\nexit 1\n")
    hook.chmod(hook.stat().st_mode | stat.S_IXUSR)
    messy(libft, a="a")
    messy(nm, a="a")
    code, out = world.run("save")
    assert code == 1 and "fail libft: not committed:" in out and "the changes stay staged" in out
    assert "commit nm: 1 file(s)" in out and "push nm: 1 commit(s)" in out and "1 project(s) could not be saved" in out
    assert git("rev-parse", "main", cwd=world.remote("nm")) == git("rev-parse", "HEAD", cwd=nm)


def test_the_repositories_of_a_group_are_saved_with_it_or_one_by_one(world):
    world.project("cpp00"), world.project("cpp01")
    group = world.projects / "cpp-modules"
    group.mkdir()
    for name in ("cpp00", "cpp01"):
        git("clone", "-q", str(world.remote(name)), str(group / name), cwd=world.base)
        messy(group / name, x="x")
    code, out = world.run("save", "cpp-modules/cpp01")
    assert code == 0 and "commit cpp-modules/cpp01" in out and "cpp00" not in out
    code, out = world.run("save", "cpp-modules")
    assert code == 0 and "commit cpp-modules/cpp00" in out and "cpp-modules/cpp01: nothing to push" in out


def submodule_world(world):
    """`push_swap` with `libft` as a submodule, both cloned into the projects folder (the submodule checked out, detached, as git leaves it)."""
    world.project("push_swap"), world.project("libft")
    with_submodule(world, "push_swap", "libft")
    parent = world.local("push_swap")
    git("submodule", "update", "--init", cwd=parent)
    return parent, parent / "libft"


def test_a_submodule_with_changes_of_its_own_is_committed_and_pushed_first_and_the_project_records_it(world):
    parent, sub = submodule_world(world)                                                  # (git leaves a submodule on a detached HEAD)
    messy(sub, wip="work in progress in libft")
    messy(parent, mine="mine")
    code, out = world.run("save")
    assert code == 0, out
    assert "commit push_swap/libft: 1 file(s): wip.txt" in out and "push push_swap/libft: to main" in out
    assert "commit push_swap: 2 file(s): libft mine.txt" in out and "note" not in out
    assert out.index("commit push_swap/libft") < out.index("commit push_swap:")           # the submodule first: the project records its new commit
    assert git("rev-parse", "main", cwd=world.remote("libft")) == git("rev-parse", "HEAD", cwd=sub)
    assert git("rev-parse", "HEAD:libft", cwd=world.remote("push_swap")) == git("rev-parse", "HEAD", cwd=sub)
    assert git("status", "--porcelain", cwd=parent) == ""
    code, out = world.run("save")
    assert code == 0 and "commit " not in out and "push push_swap/libft" not in out      # nothing is done twice


def test_a_submodule_that_is_on_a_branch_is_pushed_with_it(world):
    parent, sub = submodule_world(world)
    git("checkout", "-q", "main", cwd=sub)
    messy(sub, wip="x")
    code, out = world.run("save")
    assert code == 0 and "push push_swap/libft: to main" in out, out
    assert git("rev-parse", "main", cwd=world.remote("libft")) == git("rev-parse", "HEAD", cwd=sub)


def test_a_detached_submodule_is_pushed_to_the_branch_gitmodules_says_it_follows(world):
    world.project("push_swap"), world.project("libft")
    git("branch", "dev", "main", cwd=world.remote("libft"))
    with_submodule(world, "push_swap", "libft")
    work = world.base / "work" / "push_swap"
    git("config", "-f", ".gitmodules", "submodule.libft.branch", "dev", cwd=work)
    git("add", ".gitmodules", cwd=work)
    git("commit", "-q", "-m", "follow dev", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)
    parent = world.local("push_swap")
    git("submodule", "update", "--init", cwd=parent)
    sub = parent / "libft"
    main_before = git("rev-parse", "main", cwd=world.remote("libft"))
    messy(sub, wip="x")
    code, out = world.run("save")
    assert code == 0 and "push push_swap/libft: to dev" in out, out
    assert git("rev-parse", "dev", cwd=world.remote("libft")) == git("rev-parse", "HEAD", cwd=sub)
    assert git("rev-parse", "main", cwd=world.remote("libft")) == main_before             # the other branch is not touched


def test_a_copy_that_is_behind_whose_changes_github_already_has_is_moved_to_the_newest_commit_not_committed_again(world):
    """The same repository saved from another project (ft_ssl_md5 inside ft_ssl_des, and ft_ssl_md5 itself): a second commit of the same work would be refused."""
    parent, sub = submodule_world(world)
    newer = world.commit("libft", "newer")                                                 # GitHub moved on...
    messy(sub, newer="newer")                                                              # ...with exactly the file this copy has uncommitted
    code, out = world.run("save")
    assert code == 0, out
    assert "move push_swap/libft: GitHub already has these 1 change(s): moved to" in out and "commit push_swap/libft" not in out
    assert git("rev-parse", "HEAD", cwd=sub) == newer and git("status", "--porcelain", cwd=sub) == ""
    assert git("rev-parse", "main", cwd=world.remote("libft")) == newer                    # nothing new was pushed to it
    assert "commit push_swap: 1 file(s): libft" in out
    assert git("rev-parse", "HEAD:libft", cwd=world.remote("push_swap")) == newer


def test_a_mode_change_that_github_already_has_counts_too(world):
    parent, sub = submodule_world(world)
    work = world.base / "work" / "libft"
    git("update-index", "--chmod=+x", "first.txt", cwd=work)
    git("commit", "-q", "-m", "make it executable", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)
    newer = git("rev-parse", "HEAD", cwd=work)
    (sub / "first.txt").chmod(0o755)
    code, out = world.run("save")
    assert code == 0 and "move push_swap/libft: GitHub already has these 1 change(s)" in out, out
    assert git("rev-parse", "HEAD", cwd=sub) == newer


def test_a_copy_that_is_behind_carries_its_own_changes_to_the_newest_commit_and_they_are_pushed(world):
    parent, sub = submodule_world(world)
    world.commit("libft", "newer")                                                         # GitHub moved on, with a file this copy does not have
    newer = git("rev-parse", "main", cwd=world.remote("libft"))
    messy(sub, mine="my own work")
    code, out = world.run("save")
    assert code == 0, out
    assert "move push_swap/libft: was behind main: moved to" in out and "commit push_swap/libft: 1 file(s): mine.txt" in out
    assert git("rev-parse", "HEAD~1", cwd=sub) == newer and (sub / "newer.txt").exists()   # on top of the newest commit
    assert git("rev-parse", "main", cwd=world.remote("libft")) == git("rev-parse", "HEAD", cwd=sub)
    assert git("rev-parse", "HEAD:libft", cwd=world.remote("push_swap")) == git("rev-parse", "HEAD", cwd=sub)


def test_a_copy_whose_changes_do_not_apply_to_the_newest_commit_is_left_exactly_as_it_is(world):
    parent, sub = submodule_world(world)
    recorded = git("rev-parse", "HEAD", cwd=sub)
    work = world.base / "work" / "libft"
    (work / "first.txt").write_text("theirs")                                              # the newest commit changes the very file...
    git("commit", "-qam", "theirs", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)
    (sub / "first.txt").write_text("mine")                                                 # ...that this copy changed too, differently
    code, out = world.run("save")
    assert code == 1 and "fail push_swap/libft: is behind main and its changes do not apply to the newest commit" in out, out
    assert git("rev-parse", "HEAD", cwd=sub) == recorded and (sub / "first.txt").read_text() == "mine"
    assert git("stash", "list", cwd=sub) == ""                                             # nothing was left stashed


def test_a_chain_of_submodules_is_saved_from_the_innermost_out(world):
    for name in ("leaf", "mid", "app"):
        world.project(name)
    with_submodule(world, "mid", "leaf")
    with_submodule(world, "app", "mid")
    app = world.local("app")
    git("submodule", "update", "--init", "--recursive", cwd=app)
    leaf = app / "mid" / "leaf"
    messy(leaf, wip="x")
    code, out = world.run("save")
    assert code == 0, out
    assert out.index("commit app/mid/leaf") < out.index("commit app/mid:") < out.index("commit app:")
    assert out.index("push app/mid/leaf") < out.index("push app/mid:") < out.index("push app:")
    assert git("rev-parse", "main", cwd=world.remote("leaf")) == git("rev-parse", "HEAD", cwd=leaf)
    assert git("rev-parse", "HEAD:leaf", cwd=world.remote("mid")) == git("rev-parse", "HEAD", cwd=leaf)
    assert git("rev-parse", "HEAD:mid", cwd=world.remote("app")) == git("rev-parse", "HEAD", cwd=app / "mid")


def test_a_dry_run_touches_no_submodule_but_says_what_it_would_do(world):
    parent, sub = submodule_world(world)
    messy(sub, wip="x")
    world.commit("libft", "newer")
    head, tip = git("rev-parse", "HEAD", cwd=sub), git("rev-parse", "main", cwd=world.remote("libft"))
    code, out = world.run("save", CURSUS_DRY_RUN="1")
    assert code == 0 and "dry  push_swap/libft: is behind main: would carry its 1 change(s)" in out, out
    assert git("rev-parse", "HEAD", cwd=sub) == head and git("status", "--porcelain", cwd=sub) == "?? wip.txt"
    assert git("rev-parse", "main", cwd=world.remote("libft")) == tip


def test_a_submodule_moved_to_a_commit_github_has_is_recorded_by_the_project(world):
    parent, sub = submodule_world(world)
    newer = world.commit("libft", "newer")                                                 # on GitHub, not yet in the project
    git("fetch", "-q", "origin", cwd=sub)
    git("checkout", "-q", newer, cwd=sub)
    code, out = world.run("save")
    assert code == 0, out
    assert "commit push_swap: 1 file(s): libft" in out and "skip" not in out
    assert git("rev-parse", "HEAD:libft", cwd=world.remote("push_swap")) == newer


def test_a_commit_made_by_hand_in_a_submodule_is_pushed_and_then_recorded_by_the_project(world):
    parent, sub = submodule_world(world)
    git("commit", "-q", "--allow-empty", "-m", "only here", cwd=sub)
    made = git("rev-parse", "HEAD", cwd=sub)
    code, out = world.run("save")
    assert code == 0, out
    assert "push push_swap/libft: to main" in out and "skip" not in out
    assert git("rev-parse", "main", cwd=world.remote("libft")) == made                    # GitHub has it now...
    assert git("rev-parse", "HEAD:libft", cwd=world.remote("push_swap")) == made          # ...so the project can record it


def test_a_submodule_whose_commit_cannot_be_pushed_is_never_recorded_because_nobody_could_clone_it(world):
    parent, sub = submodule_world(world)
    recorded = git("rev-parse", "HEAD:libft", cwd=parent)
    git("commit", "-q", "--allow-empty", "-m", "only here", cwd=sub)
    git("remote", "set-url", "origin", str(world.base / "nowhere.git"), cwd=sub)           # GitHub cannot be reached from this copy
    messy(parent, mine="mine")
    code, out = world.run("save")
    assert code == 1, out
    assert "skip push_swap/libft: is at" in out and "a commit GitHub does not have" in out and "commit push_swap: 1 file(s): mine.txt" in out
    assert git("rev-parse", "HEAD:libft", cwd=world.remote("push_swap")) == recorded      # the pointer did not move


def clone_into(world, repo, name, where):
    git("clone", "-q", str(world.remote(name)), str(repo / where), cwd=world.base)       # cloned by hand, never `submodule add`ed
    return repo / where


def test_a_git_repository_that_git_does_not_know_becomes_a_submodule_not_an_embedded_repository(world):
    world.project("cpp00"), world.project("cpp_utils")
    repo = world.local("cpp00")
    clone_into(world, repo, "cpp_utils", "eval_helper/cpp_utils")
    code, out = world.run("save")
    assert code == 0, out
    assert "add  cpp00: eval_helper/cpp_utils as a submodule" in out and "commit cpp00: 2 file(s): .gitmodules eval_helper/cpp_utils" in out
    on_github = git("ls-tree", "-r", "main", cwd=world.remote("cpp00"))
    assert "160000 commit " in on_github and "eval_helper/cpp_utils" in on_github
    assert git("config", "-f", ".gitmodules", "submodule.eval_helper/cpp_utils.url", cwd=repo) == str(world.remote("cpp_utils"))
    code, out = world.run("save")
    assert code == 0 and "add " not in out and "commit cpp00" not in out                # done once


def test_a_git_repository_that_cannot_be_recorded_is_left_out_and_says_why(world):
    world.project("cpp00"), world.project("cpp_utils")
    repo = world.local("cpp00")
    nowhere = clone_into(world, repo, "cpp_utils", "eval_helper/no_origin")
    git("remote", "remove", "origin", cwd=nowhere)
    ahead = clone_into(world, repo, "cpp_utils", "eval_helper/ahead")
    git("commit", "-q", "--allow-empty", "-m", "only here", cwd=ahead)
    messy(repo, mine="mine")
    code, out = world.run("save")
    assert code == 0, out
    assert "skip cpp00/eval_helper/no_origin: is a git repository that git does not know, and it has no origin" in out
    assert "skip cpp00/eval_helper/ahead: is a git repository that git does not know, at a commit GitHub does not have" in out
    assert "commit cpp00: 1 file(s): mine.txt" in out
    assert git("ls-tree", "-r", "--name-only", "main", cwd=world.remote("cpp00")).split() == ["first.txt", "mine.txt"]


def test_a_dry_run_does_not_add_the_submodule_but_says_it_would(world):
    world.project("cpp00"), world.project("cpp_utils")
    repo = world.local("cpp00")
    clone_into(world, repo, "cpp_utils", "eval_helper/cpp_utils")
    code, out = world.run("save", CURSUS_DRY_RUN="1")
    assert code == 0 and "dry  cpp00: would add eval_helper/cpp_utils as a submodule" in out, out
    assert not (repo / ".gitmodules").exists() and "?? eval_helper/" in git("status", "--porcelain", cwd=repo)


def test_a_project_that_is_behind_whose_changes_github_already_has_is_moved_not_committed_again(world):
    """libft pushed from inside push_swap, then libft itself: the second copy of the same work must not be committed."""
    world.project("libft")
    libft = world.local("libft")
    world.commit("libft", "newer")                                                         # GitHub moved on...
    newer = git("rev-parse", "main", cwd=world.remote("libft"))
    messy(libft, newer="newer")                                                            # ...with the file this copy has uncommitted
    code, out = world.run("save")
    assert code == 0, out
    assert "move libft: GitHub already has these 1 change(s): moved to" in out and "commit libft" not in out
    assert git("rev-parse", "HEAD", cwd=libft) == newer and git("status", "--porcelain", cwd=libft) == ""
    assert git("rev-parse", "main", cwd=world.remote("libft")) == newer


def test_a_project_that_is_behind_with_other_changes_is_rebased_on_what_github_has_and_pushed(world):
    world.project("libft")
    libft = world.local("libft")
    world.commit("libft", "newer")
    messy(libft, mine="mine")
    code, out = world.run("save")
    assert code == 0, out
    assert "commit libft: 1 file(s): mine.txt" in out and "push libft: 1 commit(s) of main (after catching up with GitHub)" in out
    assert git("rev-parse", "main", cwd=world.remote("libft")) == git("rev-parse", "HEAD", cwd=libft)
    assert (libft / "newer.txt").exists() and (libft / "mine.txt").exists()                 # both are there, nothing was forced


def test_a_project_whose_commit_conflicts_with_what_github_has_keeps_it_and_the_push_is_refused(world):
    world.project("libft")
    libft = world.local("libft")
    work = world.base / "work" / "libft"
    (work / "first.txt").write_text("theirs")
    git("commit", "-qam", "theirs", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)
    on_github = git("rev-parse", "main", cwd=world.remote("libft"))
    (libft / "first.txt").write_text("mine")
    code, out = world.run("save")
    assert code == 1 and "commit libft: 1 file(s): first.txt" in out and "fail libft: not pushed" in out and "never forced" in out
    assert git("rev-parse", "main", cwd=world.remote("libft")) == on_github
    assert git("status", "--porcelain", cwd=libft) == "" and git("log", "-1", "--format=%s", cwd=libft) == "Update"      # the commit is kept, no rebase left half done


def test_a_commit_that_is_the_same_work_as_what_github_has_is_dropped_not_pushed(world):
    """What the first `make update` left behind: the commit made here, and the same work pushed from another copy."""
    world.project("libft")
    libft = world.local("libft")
    messy(libft, extra="the same work")
    git("add", "-A", cwd=libft)
    git("commit", "-q", "-m", "Update", cwd=libft)                                         # committed here, not pushed...
    work = world.base / "work" / "libft"
    (work / "extra.txt").write_text("the same work")
    git("add", "-A", cwd=work)
    git("commit", "-q", "-m", "from elsewhere", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)                                           # ...and the same work on GitHub, from elsewhere
    on_github = git("rev-parse", "main", cwd=world.remote("libft"))
    code, out = world.run("save")
    assert code == 0 and "move libft: GitHub already has this work" in out and "fail" not in out, out
    assert git("rev-parse", "HEAD", cwd=libft) == on_github


def test_a_nested_copy_on_a_branch_whose_commit_is_the_same_work_as_github_follows_github(world):
    parent, sub = submodule_world(world)
    git("checkout", "-q", "main", cwd=sub)
    messy(sub, extra="the same work")
    git("add", "-A", cwd=sub)
    git("commit", "-q", "-m", "Update", cwd=sub)
    work = world.base / "work" / "libft"
    (work / "extra.txt").write_text("the same work")
    git("add", "-A", cwd=work)
    git("commit", "-q", "-m", "from elsewhere", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)
    code, out = world.run("save")
    assert code == 0 and "fail" not in out, out
    assert git("rev-parse", "HEAD", cwd=sub) == git("rev-parse", "main", cwd=world.remote("libft"))
    assert git("rev-parse", "HEAD:libft", cwd=world.remote("push_swap")) == git("rev-parse", "HEAD", cwd=sub)


def test_a_submodule_of_yours_that_is_behind_is_moved_to_its_newest_commit_and_the_project_records_it(world):
    parent, sub = submodule_world(world)
    newer = world.commit("libft", "newer")
    code, out = world.run("save")
    assert code == 0, out
    assert "up   push_swap/libft:" in out and "commit push_swap: 1 file(s): libft" in out
    assert git("rev-parse", "HEAD", cwd=sub) == newer and git("rev-parse", "HEAD:libft", cwd=world.remote("push_swap")) == newer
    code, out = world.run("save")
    assert code == 0 and "up   " not in out and "commit " not in out                       # at the latest: nothing to do


def test_a_submodule_of_somebody_else_stays_at_the_commit_the_project_was_built_with(world):
    world.project("push_swap")
    third = world.base / "thirdparty"
    third.mkdir()
    git("init", "-q", "--bare", "-b", "main", str(third / "raylib.git"), cwd=world.base)
    seed = world.base / "work" / "raylib"
    git("init", "-q", "-b", "main", str(seed), cwd=world.base)
    git("remote", "add", "origin", str(third / "raylib.git"), cwd=seed)
    (seed / "a.txt").write_text("a")
    git("add", "-A", cwd=seed)
    git("commit", "-q", "-m", "a", cwd=seed)
    git("push", "-q", "origin", "main", cwd=seed)
    pinned = git("rev-parse", "HEAD", cwd=seed)
    work = world.base / "work" / "push_swap"
    git("submodule", "add", "-q", str(third / "raylib.git"), "raylib", cwd=work)
    git("commit", "-q", "-m", "add raylib", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)
    parent = world.local("push_swap")
    git("submodule", "update", "--init", cwd=parent)
    (seed / "b.txt").write_text("b")                                                       # upstream moves on
    git("add", "-A", cwd=seed)
    git("commit", "-q", "-m", "b", cwd=seed)
    git("push", "-q", "origin", "main", cwd=seed)
    code, out = world.run("save")
    assert code == 0 and "up   " not in out and "raylib" not in out, out
    assert git("rev-parse", "HEAD", cwd=parent / "raylib") == pinned


def test_a_dry_run_says_which_submodule_would_move_and_moves_none(world):
    parent, sub = submodule_world(world)
    world.commit("libft", "newer")
    head = git("rev-parse", "HEAD", cwd=sub)
    code, out = world.run("save", CURSUS_DRY_RUN="1")
    assert code == 0 and "dry  push_swap/libft: would move to the newest commit" in out
    assert git("rev-parse", "HEAD", cwd=sub) == head


def test_the_owner_of_an_address():
    import subprocess as sp
    function = re.search(r"^owner_of\(\) \{.*?^\}", SCRIPT.read_text(), re.S | re.M).group(0)
    for url, owner in (("git@github.com:Rodolfo9898/libft.git", "Rodolfo9898"), ("https://github.com/Rodolfo9898/libft", "Rodolfo9898"),
                       ("https://github.com/raysan5/raylib.git", "raysan5"), ("/tmp/x/remotes/libft.git", "remotes")):
        done = sp.run(["sh", "-c", function + '\nowner_of "$1"', "sh", url], capture_output=True, text=True)
        assert done.stdout == owner, (url, done.stdout, done.stderr)


@pytest.mark.parametrize("parent_name, first", [("app", "libft"), ("push_swap", "libft")])      # (the library is saved first, whatever the alphabet says)
def test_the_same_repository_nested_in_a_project_and_on_its_own_is_pushed_once_and_the_other_follows(world, parent_name, first):
    """The project that others embed is saved first (even when its name sorts after theirs): it is committed and pushed, and the copy inside the other finds that commit on GitHub and moves to it."""
    world.project("libft"), world.project(parent_name)
    with_submodule(world, parent_name, "libft")
    parent = world.local(parent_name)
    git("submodule", "update", "--init", cwd=parent)
    alone = world.local("libft")                                                           # the same repository, as a project of its own
    messy(parent / "libft", extra="the same work")
    messy(alone, extra="the same work")
    code, out = world.run("save")
    assert code == 0, out
    second = "libft" if first != "libft" else f"{parent_name}/libft"
    assert f"commit {first}: 1 file(s): extra.txt" in out and f"move {second}: GitHub already has these 1 change(s)" in out
    assert f"commit {second}" not in out and "fail" not in out
    assert out.index(f"commit {first}") < out.index(f"move {second}")
    assert git("rev-parse", "main", cwd=world.remote("libft")) == git("rev-parse", "HEAD", cwd=alone) == git("rev-parse", "HEAD", cwd=parent / "libft")
    assert git("rev-parse", "HEAD:libft", cwd=world.remote(parent_name)) == git("rev-parse", "HEAD", cwd=alone)       # the project records it too


def test_new_build_output_is_never_committed_and_is_named_but_a_tracked_object_still_is(world):
    """ft_ssl_rsa had no .gitignore: its objects/ went into a commit and to GitHub."""
    world.project("libft")
    libft = world.local("libft")
    (libft / "given.o").write_text("provided by the subject")
    git("add", "given.o", cwd=libft)
    git("commit", "-q", "-m", "a given object", cwd=libft)
    git("push", "-q", "origin", "main", cwd=libft)
    for name in ("objects/a.o", "objects/b.d", "build/mandatory/c", "test_out/log.txt", "gui_out/shot.png", "libft.a"):
        (libft / name).parent.mkdir(parents=True, exist_ok=True)
        (libft / name).write_text("built")
    (libft / "given.o").write_text("provided by the subject, newer")                       # a tracked one changes: it is committed
    messy(libft, real="a real change")
    code, out = world.run("save")
    assert code == 0, out
    assert "skip libft: 6 new build file(s) not committed" in out and "add them to .gitignore" in out
    assert "commit libft: 2 file(s)" in out and "real.txt" in out and "given.o" in out
    on_github = git("ls-tree", "-r", "--name-only", "main", cwd=world.remote("libft")).split()
    assert on_github == ["first.txt", "given.o", "real.txt"]
    assert (libft / "objects" / "a.o").exists()                                             # left where it was


def test_a_project_with_a_gitignore_for_its_build_output_gets_no_warning(world):
    world.project("libft")
    libft = world.local("libft")
    messy(libft)
    (libft / ".gitignore").write_text("objects/\n*.o\n")
    (libft / "objects").mkdir()
    (libft / "objects" / "a.o").write_text("built")
    code, out = world.run("save")
    assert code == 0 and "new build file(s)" not in out and "commit libft: 1 file(s): .gitignore" in out


def test_a_project_that_others_embed_is_saved_before_them_whatever_the_alphabet_says(world):
    """ft_ssl_des came before ft_ssl_md5: its copy of md5 held a change GitHub did not have yet, and could not be saved."""
    for name in ("alpha_app", "mid", "zlib"):
        world.project(name)
    with_submodule(world, "mid", "zlib")
    with_submodule(world, "alpha_app", "mid")
    app = world.local("alpha_app")
    git("submodule", "update", "--init", "--recursive", cwd=app)
    mid, zlib = world.local("mid"), world.local("zlib")                                    # the libraries, as projects of their own
    git("submodule", "update", "--init", cwd=mid)                                          # (mid has its zlib checked out, as ft_ssl_md5 has its libft)
    for repo in (zlib, mid / "zlib", app / "mid" / "zlib"):
        messy(repo, work="the same work in every copy of zlib")
    code, out = world.run("save")
    assert code == 0 and "fail" not in out, out
    assert out.index("commit zlib") < out.index("move mid/zlib") < out.index("commit mid:") < out.index("commit alpha_app")      # the library first, then who embeds it
    assert "move alpha_app/mid/zlib" in out                                                  # and the copy inside the app follows it
    assert git("rev-parse", "main", cwd=world.remote("zlib")) == git("rev-parse", "HEAD", cwd=zlib)
    assert git("rev-parse", "HEAD:zlib", cwd=world.remote("mid")) == git("rev-parse", "HEAD", cwd=zlib)
    assert git("rev-parse", "HEAD:mid", cwd=world.remote("alpha_app")) == git("rev-parse", "HEAD", cwd=mid)


def run_make_update(world, *args, **env):
    done = subprocess.run(["make", "update", *args], cwd=ROOT, capture_output=True, text=True, timeout=180,
                          env={**ENV, "CURSUS_URL": str(world.cursus), "PROJECTS_DIR": str(world.projects), "TMPDIR": str(world.base / "tmp"), **env})
    return done.returncode, done.stdout + done.stderr


@pytest.mark.skipif(shutil.which("make") is None, reason="needs make")
def test_make_update_commits_pushes_and_records_the_new_commit_in_42cursus(world):
    world.project("libft"), world.project("nm")
    world.build("common-core/libft", "common-core/nm")
    libft, nm = world.local("libft"), world.local("nm")
    messy(libft, a="a")
    messy(nm, a="a")
    before = world.position("common-core/nm")
    code, out = run_make_update(world, "ONLY=libft", "MSG=fix the norm")
    assert code == 0, out
    assert git("log", "-1", "--format=%s", cwd=world.remote("libft")) == "fix the norm"
    assert world.position("common-core/libft") == git("rev-parse", "HEAD", cwd=libft)     # 42Cursus records it
    assert world.position("common-core/nm") == before and git("status", "--porcelain", cwd=nm) == "?? a.txt"     # nm was not named: untouched
    assert out.index("commit libft") < out.index("push libft") < out.index("up   common-core/libft")
    assert world.leftovers() == []


@pytest.mark.skipif(shutil.which("make") is None, reason="needs make")
def test_make_update_stops_before_42cursus_when_a_commit_fails_and_a_dry_run_does_nothing(world):
    world.project("libft")
    world.build("common-core/libft")
    libft = world.local("libft")
    messy(libft, a="a")
    commits, position = world.commits(), world.position("common-core/libft")
    code, out = run_make_update(world, "CURSUS_DRY_RUN=1")
    assert code == 0 and "dry  libft: would commit 1 file(s): a.txt" in out and "dry run, nothing pushed" not in out.split("would commit")[0]
    assert git("rev-parse", "main", cwd=world.remote("libft")) == position and world.commits() == commits
    hook = libft / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(hook.stat().st_mode | stat.S_IXUSR)
    code, out = run_make_update(world)
    assert code != 0 and "fail libft: not committed" in out and "cursus: no projects" not in out and "common-core/libft" not in out
    assert world.commits() == commits and world.position("common-core/libft") == position


# ---------------------------------------------------------------- refresh


def test_refreshing_pulls_the_new_commits_of_every_project_and_leaves_your_uncommitted_work_alone(world):
    world.project("libft"), world.project("nm")
    libft, nm = world.local("libft"), world.local("nm")
    (nm / "wip.txt").write_text("not committed")
    world.commit("libft", "two"), world.commit("libft", "three")
    newest = world.commit("nm", "two")
    code, out = world.run("refresh")
    assert code == 0, out
    assert "pull libft: 2 commit(s) of main" in out and "pull nm: 1 commit(s) of main (uncommitted changes stay as they are)" in out
    assert "cursus: pulled 2 project(s)" in out
    assert git("rev-parse", "HEAD", cwd=nm) == newest and (nm / "two.txt").exists() and (nm / "wip.txt").read_text() == "not committed"
    assert git("rev-parse", "HEAD", cwd=libft) == git("rev-parse", "main", cwd=world.remote("libft"))
    code, out = world.run("refresh")
    assert code == 0 and "ok   libft: already up to date" in out and "pulled" not in out
    assert git("log", "--merges", "--oneline", cwd=libft) == "", "a pull is a fast-forward, never a merge commit"


def test_only_the_named_projects_are_refreshed_and_a_bad_name_is_refused(world):
    world.project("libft"), world.project("nm")
    libft, nm = world.local("libft"), world.local("nm")
    world.commit("libft", "two"), world.commit("nm", "two")
    before = git("rev-parse", "HEAD", cwd=libft)
    code, out = world.run("refresh", "nm")
    assert code == 0 and "pull nm" in out and "libft" not in out and git("rev-parse", "HEAD", cwd=libft) == before
    for bad in ("../libft", "a/b/c", ".hidden", "/abs", ""):
        code, out = world.run("refresh", bad)
        assert code == 1 and "is not a project name" in out, bad
    code, out = world.run("refresh", "missing")
    assert code == 1 and "no project 'missing'" in out


def test_the_repositories_of_a_group_are_refreshed_with_it_or_one_by_one(world):
    world.project("cpp00"), world.project("cpp01")
    group = world.projects / "cpp-modules"
    group.mkdir()
    for name in ("cpp00", "cpp01"):
        git("clone", "-q", str(world.remote(name)), str(group / name), cwd=world.base)
        world.commit(name, "two")
    code, out = world.run("refresh", "cpp-modules/cpp01")
    assert code == 0 and "pull cpp-modules/cpp01: 1 commit(s)" in out and "cpp00" not in out
    code, out = world.run("refresh", "cpp-modules")
    assert code == 0 and "pull cpp-modules/cpp00: 1 commit(s)" in out and "ok   cpp-modules/cpp01: already up to date" in out
    for name in ("cpp00", "cpp01"):
        assert git("rev-parse", "HEAD", cwd=group / name) == git("rev-parse", "main", cwd=world.remote(name))


def test_a_branch_that_has_diverged_or_is_in_the_way_of_your_changes_is_reported_and_nothing_is_changed(world):
    world.project("libft"), world.project("nm"), world.project("push_swap")
    libft, nm, ps = world.local("libft"), world.local("nm"), world.local("push_swap")
    (libft / "mine.txt").write_text("mine")                                                # a commit GitHub does not have
    git("add", "-A", cwd=libft)
    git("commit", "-q", "-m", "mine", cwd=libft)
    world.commit("libft", "theirs")
    (nm / "two.txt").write_text("my own two")                                              # uncommitted, and the new commit adds the same file
    world.commit("nm", "two")
    world.commit("push_swap", "two")
    mine, edited = git("rev-parse", "HEAD", cwd=libft), git("rev-parse", "HEAD", cwd=nm)
    code, out = world.run("refresh")
    assert code == 1, out
    assert "fail libft: main has diverged (1 commit(s) here, 1 new on GitHub)" in out and "fail nm: not pulled" in out and "nothing was changed" in out
    assert "pull push_swap: 1 commit(s)" in out and "2 project(s) could not be refreshed" in out, "the others are still pulled"
    assert git("rev-parse", "HEAD", cwd=libft) == mine and git("rev-parse", "HEAD", cwd=nm) == edited
    assert (nm / "two.txt").read_text() == "my own two"


def test_work_not_pushed_yet_is_mentioned_and_a_detached_head_or_no_upstream_or_no_origin_is_skipped(world):
    world.project("libft"), world.project("nm"), world.project("push_swap")
    libft, nm, ps = world.local("libft"), world.local("nm"), world.local("push_swap")
    (libft / "x.txt").write_text("x")
    git("add", "-A", cwd=libft)
    git("commit", "-q", "-m", "x", cwd=libft)
    git("checkout", "-q", "--detach", cwd=nm)
    git("checkout", "-q", "-b", "feature", cwd=ps)
    git("init", "-q", "-b", "main", str(world.projects / "alone"), cwd=world.base)
    code, out = world.run("refresh")
    assert code == 0, out
    assert "ok   libft: up to date, with 1 commit(s) not pushed yet" in out and "skip nm: not on a branch" in out
    assert "skip push_swap: feature has no upstream branch" in out and "skip alone: no origin remote" in out


def test_a_project_that_cannot_be_fetched_is_reported_and_does_not_stop_the_others(world):
    world.project("libft"), world.project("nm")
    world.local("libft"), world.local("nm")
    world.commit("nm", "two")
    shutil.rmtree(world.remote("libft"))                                                   # its GitHub is gone
    code, out = world.run("refresh")
    assert code == 1 and "fail libft: could not fetch" in out and "pull nm: 1 commit(s)" in out


def test_a_dry_run_of_refresh_changes_nothing_in_the_projects(world):
    world.project("libft")
    libft = world.local("libft")
    world.commit("libft", "two")
    before = git("rev-parse", "HEAD", cwd=libft)
    code, out = world.run("refresh", CURSUS_DRY_RUN="1")
    assert code == 0 and "dry  libft: would pull 1 commit(s) of main" in out and git("rev-parse", "HEAD", cwd=libft) == before
    assert not (libft / "two.txt").exists()
    code, out = world.run("refresh")
    assert code == 0 and "pull libft: 1 commit(s)" in out


# ---------------------------------------------------------------- refresh: the projects' own submodules


def with_submodule(world, parent: str, sub: str) -> str:
    """`parent` (on its 'GitHub') has `sub` as a submodule, recorded at sub's newest commit, which is returned."""
    work = world.base / "work" / parent
    git("submodule", "add", "-q", str(world.remote(sub)), sub, cwd=work)
    git("commit", "-q", "-m", f"add {sub}", cwd=work)
    git("push", "-q", "-u", "origin", "main", cwd=work)
    return git("rev-parse", "HEAD", cwd=work / sub)


def bump(world, parent: str, sub: str, message: str) -> str:
    """`sub` gets a new commit on its 'GitHub' and `parent` records it (a commit on the parent's 'GitHub'); the new commit is returned."""
    newest = world.commit(sub, message)
    work = world.base / "work" / parent
    git("pull", "-q", "origin", "main", cwd=work / sub)
    git("add", sub, cwd=work)
    git("commit", "-q", "-m", f"bump {sub}", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)
    return newest


def test_the_submodules_of_a_project_follow_it_one_never_cloned_is_cloned_and_a_moved_one_is_checked_out(world):
    world.project("libft"), world.project("push_swap")
    first = with_submodule(world, "push_swap", "libft")
    ps = world.local("push_swap")                                                          # (cloned without its submodules: libft/ is empty)
    assert not (ps / "libft" / "first.txt").exists()
    code, out = world.run("refresh")
    assert code == 0, out
    assert "ok   push_swap: already up to date" in out and f"sub  push_swap/libft: moved to {first[:7]}" in out
    assert "cursus: moved 1 submodule(s) of the projects" in out and git("rev-parse", "HEAD", cwd=ps / "libft") == first
    code, out = world.run("refresh")
    assert code == 0 and "sub  " not in out, "a submodule that is where the project records it is left alone"
    newest = bump(world, "push_swap", "libft", "second")
    code, out = world.run("refresh")
    assert code == 0, out
    assert "pull push_swap: 1 commit(s) of main" in out and f"sub  push_swap/libft: moved to {newest[:7]}" in out
    assert git("rev-parse", "HEAD", cwd=ps / "libft") == newest and (ps / "libft" / "second.txt").exists()


def test_a_submodule_on_a_branch_stays_on_it_and_one_with_commits_of_its_own_is_left_alone(world):
    world.project("libft"), world.project("push_swap"), world.project("nm")
    with_submodule(world, "push_swap", "libft"), with_submodule(world, "nm", "libft")
    ps, nm = world.local("push_swap"), world.local("nm")
    assert world.run("refresh")[0] == 0
    git("checkout", "-q", "-B", "main", cwd=ps / "libft")                                    # on its branch, not detached
    (nm / "libft" / "mine.txt").write_text("mine")                                           # a commit of its own
    git("add", "-A", cwd=nm / "libft")
    git("commit", "-q", "-m", "mine", cwd=nm / "libft")
    mine = git("rev-parse", "HEAD", cwd=nm / "libft")
    newest = bump(world, "push_swap", "libft", "second")
    work = world.base / "work" / "nm"
    git("pull", "-q", "origin", "main", cwd=work / "libft")
    git("add", "libft", cwd=work)
    git("commit", "-q", "-m", "bump libft", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)
    code, out = world.run("refresh")
    assert code == 0, out
    assert f"sub  push_swap/libft: moved to {newest[:7]}" in out and git("symbolic-ref", "--short", "HEAD", cwd=ps / "libft") == "main"
    assert git("rev-parse", "main", cwd=ps / "libft") == newest
    assert "skip nm/libft: is at a commit the project does not record" in out and git("rev-parse", "HEAD", cwd=nm / "libft") == mine


def test_a_submodule_with_changes_in_the_way_is_reported_and_the_others_still_move(world):
    world.project("libft"), world.project("nm"), world.project("push_swap")
    with_submodule(world, "nm", "libft"), with_submodule(world, "push_swap", "libft")
    nm, ps = world.local("nm"), world.local("push_swap")
    assert world.run("refresh")[0] == 0
    git("checkout", "-q", "-B", "main", cwd=nm / "libft")
    (nm / "libft" / "second.txt").write_text("my own second")                              # untracked, and the new commit adds that file
    newest = bump(world, "nm", "libft", "second")
    work = world.base / "work" / "push_swap"
    git("pull", "-q", "origin", "main", cwd=work / "libft")
    git("add", "libft", cwd=work)
    git("commit", "-q", "-m", "bump libft", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)
    before = git("rev-parse", "HEAD", cwd=nm / "libft")
    code, out = world.run("refresh")
    assert code == 1 and "fail nm/libft: not moved" in out and "1 submodule(s) could not be moved" in out, out
    assert git("rev-parse", "HEAD", cwd=nm / "libft") == before and (nm / "libft" / "second.txt").read_text() == "my own second"
    assert f"sub  push_swap/libft: moved to {newest[:7]}" in out and git("rev-parse", "HEAD", cwd=ps / "libft") == newest


def test_a_dry_run_moves_no_submodule(world):
    world.project("libft"), world.project("push_swap")
    first = with_submodule(world, "push_swap", "libft")
    ps = world.local("push_swap")
    code, out = world.run("refresh", CURSUS_DRY_RUN="1")
    assert code == 0 and f"dry  push_swap/libft: would move to {first[:7]}" in out and "sub  " not in out, out
    assert not (ps / "libft" / "first.txt").exists()
    assert world.run("refresh")[0] == 0 and git("rev-parse", "HEAD", cwd=ps / "libft") == first
    bump(world, "push_swap", "libft", "second")
    world.run("refresh", CURSUS_DRY_RUN="1")
    assert git("rev-parse", "HEAD", cwd=ps / "libft") == first

# ---------------------------------------------------------------- init


def fake_gh(world, *, logged_in=True):
    """A `gh` that creates the bare repository instead of GitHub, and records how it was called."""
    bin_dir = world.base / "bin"
    bin_dir.mkdir()
    log = world.base / "gh.log"
    gh = bin_dir / "gh"
    gh.write_text(f"""#!/bin/sh
echo "$@" >> {log}
case "$1 $2" in
    "auth status") exit {0 if logged_in else 1} ;;
    "repo view") exit 1 ;;
    "repo create") git init -q --bare -b main "{world.cursus}" ;;
esac
""")
    gh.chmod(0o755)
    return {"PATH": f"{bin_dir}:{ENV['PATH']}"}, log


def test_init_creates_the_github_repo_when_it_is_missing_and_gives_it_a_first_commit(world):
    env, log = fake_gh(world)
    code, out = world.run("init", **env)
    assert code == 0, out
    assert "repo create Rodolfo9898/42Cursus --private --description" in log.read_text()
    assert git("log", "--format=%s", cwd=world.cursus) == "Initial commit" and "common-core/" in git("show", "HEAD:README.md", cwd=world.cursus)
    assert "git clone --recurse-submodules git@github.com:Rodolfo9898/42Cursus.git" in git("show", "HEAD:README.md", cwd=world.cursus)
    assert world.leftovers() == [] and "is ready (private)" in out
    code, out = world.run("init", **env)                                                  # safe to run again
    assert code == 0 and "is ready on GitHub" in out and log.read_text().count("repo create") == 1


def test_init_fills_a_repo_that_exists_but_is_empty_without_creating_another(world):
    git("init", "-q", "--bare", "-b", "main", str(world.cursus), cwd=world.base)
    env, log = fake_gh(world)
    code, out = world.run("init", **env)
    assert code == 0 and "exists on GitHub but is empty" in out and not log.exists()
    assert git("log", "--format=%s", cwd=world.cursus) == "Initial commit"


def test_init_needs_the_github_cli_to_be_logged_in_and_checks_the_visibility(world):
    env, log = fake_gh(world, logged_in=False)
    code, out = world.run("init", **env)
    assert code == 1 and "not logged in" in out and "repo create" not in log.read_text()
    code, out = world.run("init", CURSUS_VISIBILITY="secret")
    assert code == 1 and "CURSUS_VISIBILITY must be private or public" in out


def test_a_dry_run_of_init_creates_nothing(world):
    env, log = fake_gh(world)
    code, out = world.run("init", CURSUS_DRY_RUN="1", **env)
    assert code == 0 and "would create Rodolfo9898/42Cursus" in out and not world.cursus.exists() and not log.exists()


# ---------------------------------------------------------------- make


def test_the_make_targets_and_the_usage_line_exist():
    makefile = (ROOT / "Makefile").read_text()
    for target, command in (("cursus-update", "update"), ("cursus-push", "push $(ONLY)"), ("cursus-refresh", "refresh $(ONLY)"),
                            ("refresh", "refresh $(ONLY)"), ("cursus-sort", "sort $(MAP)"), ("cursus", "init")):
        assert f"\n{target}:\n\t@sh scripts/cursus/cursus.sh {command}\n" in makefile, target
        assert target in makefile.split(".PHONY:")[1].split()
    done = subprocess.run(["sh", str(SCRIPT), "nonsense"], capture_output=True, text=True)
    assert done.returncode == 2 and "| update | push [name ...] | refresh [name ...] | save [name ...]" in done.stderr
    assert "\nupdate: export CURSUS_MESSAGE = $(MSG)\nupdate:\n\t@sh scripts/cursus/cursus.sh save $(ONLY)\n\t@sh scripts/cursus/cursus.sh update\n" in makefile
    assert "update" in makefile.split(".PHONY:")[1].split()
