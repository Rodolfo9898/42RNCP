COMPOSE = docker compose

# The system make runs on. Only here so that a test, or you, can say `make HOST_OS=Linux`.
HOST_OS ?= $(shell uname -s)

# TERMINAL_SSH=1 (on the command line, or a line TERMINAL_SSH=1 in .env) gives claude's terminal and the shell tab your
# ssh-agent so `git push` works there. Off by default: while it is on, anything running in that container, including a
# project's code that claude builds, can use your keys. See docker/terminal/compose.ssh.yml.
# (spaces, tabs, quotes and a Windows line ending around the 1 are ignored: "TERMINAL_SSH=1 " must not silently mean off)
TERMINAL_SSH ?= $(shell grep -m1 '^TERMINAL_SSH=' .env 2>/dev/null | cut -d= -f2- | tr -d ' \t\r"')
ifeq ($(strip $(TERMINAL_SSH)),1)
COMPOSE_FILES += -f docker/terminal/compose.ssh.yml
endif

# SANDBOX_GITHUB=1 (same two places) gives the sandbox a route to github.com:443 only, so a project's public submodules can be fetched
# during the checks. No key and no ssh-agent are involved. Off by default. See docker/sandbox/compose.github.yml.
SANDBOX_GITHUB ?= $(shell grep -m1 '^SANDBOX_GITHUB=' .env 2>/dev/null | cut -d= -f2- | tr -d ' \t\r"')
ifeq ($(strip $(SANDBOX_GITHUB)),1)
COMPOSE_FILES += -f docker/sandbox/compose.github.yml
endif

# On a Mac, claude in the editor's terminals and the one-click review goes through Apple Claude Code on this Mac (your AppleConnect
# sign-in), not through a personal Claude login. `make run` first checks that you are signed in (scripts/apple/apple-setup.sh, which opens
# the sign-in when needed) and stops if anything fails: there is no quiet fallback. Anywhere else (Linux) nothing changes and claude keeps
# its own login. APPLE_PROXY_PORT (same two places as the switches above) picks the proxy's port, 18281 by default. See docker/terminal/compose.apple.yml.
APPLE_PROXY_PORT ?= $(shell grep -m1 '^APPLE_PROXY_PORT=' .env 2>/dev/null | cut -d= -f2- | tr -d ' \t\r"')
export APPLE_PROXY_PORT
ifeq ($(HOST_OS),Darwin)
APPLE := apple
COMPOSE_FILES += -f docker/terminal/compose.apple.yml
endif

ifneq ($(strip $(COMPOSE_FILES)),)
COMPOSE = docker compose -f docker-compose.yml $(COMPOSE_FILES)
endif

# Host folder that holds the cloned projects (mounted at /projects in the containers).
PROJECTS_DIR ?= ./projects
export PROJECTS_DIR

# SSH: clones use your ssh-agent. `make` makes sure one is running with your keys (~/.ssh/id_*, or SSH_KEYS=...)
# loaded, and mounts its socket into the web container. The private keys themselves never enter a container.
ifeq ($(HOST_OS),Darwin)
# Docker Desktop forwards the macOS agent into its VM at a fixed path.
AGENT_SOCK := $(SSH_AUTH_SOCK)
SSH_AGENT_MOUNT ?= /run/host-services/ssh-auth.sock
else ifneq ($(SSH_AUTH_SOCK),)
AGENT_SOCK := $(SSH_AUTH_SOCK)
SSH_AGENT_MOUNT ?= $(AGENT_SOCK)
else
# No agent in this shell: make starts one at this path and reuses it on later runs.
AGENT_SOCK := $(HOME)/.ssh/verdict-agent.sock
OWN_AGENT := 1
SSH_AGENT_MOUNT ?= $(AGENT_SOCK)
endif
export SSH_AGENT_MOUNT
SSH_KEYS ?=

all: build

# norminette is cloned from GitHub over SSH through the same agent (falls back to HTTPS).
# `make build NOCACHE=1` (or `make run NOCACHE=1`) builds every image from scratch, without Docker's layer cache: for when an image does not
# seem to have what you changed (the claude version in docker/terminal/Dockerfile, the Python of src/). It downloads everything again.
BUILD_FLAGS = $(if $(NOCACHE),--no-cache)

build: token ssh pubkeys progress scraper-dirs
	$(if $(wildcard $(AGENT_SOCK)),SSH_AUTH_SOCK=$(AGENT_SOCK) $(COMPOSE) build $(BUILD_FLAGS) --ssh default,$(COMPOSE) build $(BUILD_FLAGS))

run: $(APPLE) build token
	@mkdir -p $(PROJECTS_DIR)
	@$(MAKE) --no-print-directory url
	$(COMPOSE) up

clean: token
	$(COMPOSE) down --remove-orphans
	$(if $(APPLE),@sh scripts/apple/apple-stop.sh)

fclean: token
	$(COMPOSE) down --remove-orphans --volumes --rmi local
	$(if $(APPLE),@sh scripts/apple/apple-stop.sh)

re: fclean build

# The web app and the terminal container share a random token, the editor has its own (the ?tkn= of its link), and the web app and the
# scraper container have a third; all live in .env (never committed). A missing .env is a copy of .env.example with those filled in, on their own lines (scripts/env/env-setup.sh).
token:
	@sh scripts/env/env-setup.sh .env .env.example

# Progress.md is mounted into the web container as a file (`Verdict: Update Progress.md` writes the project's row). It has to exist
# before compose starts, or Docker makes a folder of that name. An empty one is fine: the first update writes the table.
progress:
	@[ -e Progress.md ] || : > Progress.md

# The folders the scraper container mounts (samples/, artifacts/, and .session/, where `make samples-login` saves your intra session, read-only
# for the container). They have to exist before compose starts, or Docker makes root-owned ones. .session holds cookies: only you can read it.
scraper-dirs:
	@mkdir -p samples artifacts .session && chmod 700 .session

# Mac only (the `run` target asks for it there): signs you in with AppleConnect and checks the Apple route end to end.
# Run it by hand to test the sign-in without starting anything else: `make apple`.
apple:
	@sh scripts/apple/apple-setup.sh

# The link to the editor, with its token.
url: token
	@echo "Open http://localhost:$${EDITOR_PORT:-8000}/?tkn=$$(grep -m1 '^EDITOR_TOKEN=' .env | cut -d= -f2-)"

# Starts the agent if needed and loads your keys into it (asks for each key's passphrase once).
ssh:
	@VERDICT_OWN_AGENT=$(OWN_AGENT) sh scripts/ssh/ssh-setup.sh "$(AGENT_SOCK)" $(SSH_KEYS)

# Your PUBLIC keys for claude's terminal and the shell tab: ~/.ssh/*.pub, and nothing else, are copied into .ssh-pub/, which the
# terminal container sees read-only as ~/.ssh. The private keys never leave your ~/.ssh. Refreshed on every build.
pubkeys:
	@rm -rf .ssh-pub && mkdir -p .ssh-pub && chmod 755 .ssh-pub
	@for k in $(HOME)/.ssh/*.pub; do [ -f "$$k" ] && cp "$$k" .ssh-pub/ && chmod 644 ".ssh-pub/$${k##*/}"; done; true

# Lists the models offered by the server in .env (LLM_BASE_URL / LLM_API_KEY). The key is never printed.
models:
	@base="$${LLM_BASE_URL:-$$(grep -m1 '^LLM_BASE_URL=' .env 2>/dev/null | cut -d= -f2-)}"; \
	key="$${LLM_API_KEY:-$$(grep -m1 '^LLM_API_KEY=' .env 2>/dev/null | cut -d= -f2-)}"; \
	[ -n "$$base" ] || { echo "Set LLM_BASE_URL in .env first."; exit 1; }; \
	curl -fsS -m 30 "$$base/models" $${key:+-H "Authorization: Bearer $$key"} | python3 scripts/llm/models.py

# 42Cursus: the repo with every project as a submodule, grouped by track (see scripts/cursus/cursus.sh). GitHub is the only copy: each
# command clones it into a temporary folder, works there, pushes the result and deletes the folder. Add CURSUS_DRY_RUN=1 to any
# of them to do everything except pushing and creating.
#   make cursus-push                 push your projects (all of ./projects) to their own GitHub repos, so the rest sees them
#   make cursus-push ONLY="libft nm" ...or only these
#   make refresh                     pull the newest commits of every project of ./projects from its GitHub repo (fast-forward only), then
#                                    move the project's own submodules (libft inside push_swap, ...) to the commit the project records
#   make refresh ONLY="libft"        ...or only these (`make cursus-refresh` is the same command)
#   make cursus                      create the private GitHub repo (once)
#   make cursus-sort                 add what is in the projects folder to it as submodules, and push
#                                    (a folder of repos, e.g. cpp-modules/, stays a folder: common-core/cpp-modules/cpp00)
#   make cursus-sort MAP="ft_transcendence=common-core"   for a project that has no subject PDF with its name
#   make cursus-update               move every submodule to the newest commit of its own GitHub repo, and push
cursus:
	@sh scripts/cursus/cursus.sh init

cursus-sort:
	@sh scripts/cursus/cursus.sh sort $(MAP)

cursus-update:
	@sh scripts/cursus/cursus.sh update

cursus-push:
	@sh scripts/cursus/cursus.sh push $(ONLY)

cursus-refresh:
	@sh scripts/cursus/cursus.sh refresh $(ONLY)

refresh:
	@sh scripts/cursus/cursus.sh refresh $(ONLY)

# Publishes your work on the projects in one go: commits what is not committed in each project of ./projects (git add -A, so new files that are
# not ignored too; one commit each), pushes it to the project's own GitHub repo (never forced), then records the new commits in 42Cursus
# (`cursus-update`). It stops before 42Cursus if a commit or a push failed. A project's own submodules (libft inside push_swap) that have
# changes are committed and pushed first, the innermost first, so that the project records their new commits; one at a commit GitHub does not
# have is never recorded, and a git repository that git does not know (eval_helper/cpp_utils) is added as a submodule.
#   make update                      every project that has something to commit or push
#   make update ONLY="libft nm"      ...or only these (`ONLY=cpp-modules` or `ONLY=cpp-modules/cpp00` for those of a group)
#   make update MSG="fix the norm"   the commit message ("Update" by default; the same one in every project)
#   make update CURSUS_DRY_RUN=1     list what would be committed, pushed and recorded, and do none of it
update: export CURSUS_MESSAGE = $(MSG)
update:
	@sh scripts/cursus/cursus.sh save $(ONLY)
	@sh scripts/cursus/cursus.sh update

# Subjects: fills samples/ (the PDFs, one folder per track, series in sub-folders) and artifacts/ (the other files of a project) from the
# 42 intra, using the lists in src/scraper/data. Two ways, one scraper:
#  - From the editor: `Verdict: Download Subjects from the Intra` (and `Show What Subjects Are Missing`). The `scraper` container does the work.
#    It never logs in: it uses the session that `make samples-login` saves on THIS computer (.session/, mounted read-only into it alone).
#  - From this terminal: `make samples`. Same thing, without Docker.
# Both need your intra login, which no container ever gets (INTRA_LOGIN and INTRA_PASSWORD in .env, or it asks for them).
#   make samples-login                        log in once (a browser opens when you add ARGS=--headed: 2FA, captcha); repeat when it expires
#   make samples-plan                         what is missing, per track (offline: nothing is fetched, no login)
#   make samples                              download what is missing: the PDFs and the artifacts
#   make samples ARGS="--track rncp --no-artifacts"      ...only the RNCP PDFs (more options: ARGS=--help)
#   make samples ARGS="-p libft -p cpp-module-00"        ...only these projects
SCRAPE_VENV ?= .scraper-venv

$(SCRAPE_VENV)/.ready: src/scraper/requirements.txt
	python3 -m venv $(SCRAPE_VENV)
	$(SCRAPE_VENV)/bin/pip install -q -r src/scraper/requirements.txt
	@touch $@

samples-login: $(SCRAPE_VENV)/.ready scraper-dirs
	@$(SCRAPE_VENV)/bin/python src/subject_scraper.py --login $(ARGS)

samples-plan: $(SCRAPE_VENV)/.ready
	@$(SCRAPE_VENV)/bin/python src/subject_scraper.py --dry-run $(ARGS)

samples: $(SCRAPE_VENV)/.ready
	@$(SCRAPE_VENV)/bin/python src/subject_scraper.py $(ARGS)

# The Verdict extension (src/extension) is TypeScript. Its tests (tests/extension) are TypeScript too: tests/extension/test_extension.py
# compiles both with the extension's own compiler and runs them in node with a fake editor (skipped, with the reason, when node 20+ or
# the compiler is missing). This installs, once and next to each, the compiler and typings (src/extension) and the TextMate engine that
# checks the colours of the ignore files (tests/extension). To build the extension by hand: cd src/extension && npm install && npm run build
test-extension:
	@cd src/extension && npm install --no-audit --no-fund --silent
	@cd tests/extension && npm install --no-audit --no-fund --silent
	@uv run pytest tests/extension/test_extension.py -q

# Gives every README under ./projects (the projects' own, and those of their libft / ft_printf / ... submodules) what 42 asks of it:
#  - the same "Use of AI." paragraph (scripts/readme/use-of-ai.py): the one that starts with `**Use of AI.**`, up to the next blank line,
#    becomes the sentence in that file, and a project README that has none (a project you just added) gets it at the end of its Resources;
#  - hyperlinks in the `## Resources` section (scripts/readme/resources.py): `text - https://...` becomes `[text](https://...)`, and what has no
#    URL gets the one that can be derived (man pages, RFCs) or a known one (books, papers); what cannot be linked is listed.
# It only rewrites files, in each project's own repo: commit them there (`make update` does) as for any other change.
#   make readme                      do it
#   make readme ARGS=--dry-run       only list the READMEs that would change (those with other wording are marked)
#   make readme-links                ask every link of the Resources sections for its page (needs internet; broken ones are listed)
readme:
	@python3 -I scripts/readme/use-of-ai.py $(PROJECTS_DIR) $(ARGS)
	@python3 -I scripts/readme/resources.py $(PROJECTS_DIR) $(ARGS)

readme-links:
	@python3 -I scripts/readme/resources.py $(PROJECTS_DIR) --check-links

# What the READMEs and the comments of a project talk about: that project. Not the pages of the subject's PDF, not the other projects
# (scripts/readme/ruler.py). The command takes the page references out of the READMEs, the comments, the Makefiles, the scripts and the
# tests of every project (`foo (libasm.pdf p.8) bar` -> `foo bar`), and lists what it cannot reword by itself: a page that is part of a
# sentence, and the mention of another project outside a README's structure (a project may name its own libraries: libft, ft_printf,
# get_next_line, the submodules of libs/, and the files at its root). Exit 1 while something is listed.
#   make readme-ruler                do it, then list the rest
#   make readme-ruler ARGS=--dry-run only list what would change and what is flagged
readme-ruler:
	@python3 -I scripts/readme/ruler.py $(PROJECTS_DIR) $(ARGS)

# The tests of the projects, all of them, with the same look (the platform, a header per section, PASS green, FAIL red, SKIP yellow, a verdict):
#   make tests                       for every project of ./projects: make re (and make bonus when there is a bonus), tests/mandatory.sh, then
#                                    tests/bonus.sh when there is one; one verdict line per step and a table at the end (scripts/tests/run-all.sh).
#                                    The same script is projects/run-tests.sh, to run from that folder: `cd projects && ./run-tests.sh libft push_swap`
#   make tests ONLY="libft nm"       ...only these (`ONLY=cpp-modules` for the C++ modules)
#   make tests ARGS=-v               ...with everything the tests print, as it happens (--no-build: without make re; --list: what would run)
#   make tests-style                 gives every project's tests that look (scripts/tests/ui.sh copied to its tests/ and used by its scripts): only what
#                                    is printed changes, not the checks. Run it again after changing scripts/tests/ui.sh; `ARGS=--check` only lists.
tests:
	@PROJECTS_DIR=$(PROJECTS_DIR) bash scripts/tests/run-all.sh $(ARGS) $(ONLY)

tests-style:
	@python3 -I scripts/tests/restyle.py $(PROJECTS_DIR) $(ARGS)
	@[ -d $(PROJECTS_DIR) ] && ln -sf $(CURDIR)/scripts/tests/run-all.sh $(PROJECTS_DIR)/run-tests.sh; true

# The include style of the projects: in a project with an include/core/, core/*structs.h includes the defines, enums and libs, the main header
# at the root of include/ includes only core/*structs.h, and a source file includes the main header, never core/ (a C++ module, which has no
# structs, has its main header include libs, then defines and enums). Lists every violation; exit 1 if there is one.
include-style:
	@python3 -I scripts/tests/include-style.py $(PROJECTS_DIR)

# The access rights of the tests of every project under ./projects (and of the repos nested in them: libs/libft, ...), so that whoever
# clones a repository can run them: `./tests/mandatory.sh`, not only `bash tests/mandatory.sh`. The scripts directly in a tests/ folder
# become 755, the rest 644 (never 777; a fixture that is meant not to be executable, like webserv's tests/cgi/noexec.py, stays so).
# Git records the executable bit: the change is a mode change in each project's own repo, to commit there (and `make cursus-push`).
#   make permission                  fix them
#   make permission ARGS=--check     only list what is wrong, change nothing (exit 1 if something has to be fixed)
permission:
	@python3 -I scripts/permission/tests-permission.py $(PROJECTS_DIR) $(ARGS)

.PHONY: all build run clean fclean re models token url apple ssh pubkeys progress scraper-dirs samples samples-login samples-plan cursus cursus-sort cursus-update cursus-push cursus-refresh refresh update readme readme-links readme-ruler tests tests-style include-style permission test-extension
