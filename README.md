# verdict

Upload one or more 42 subject PDFs, give it a repository, and get a `verdict.md`:
what the subject requires, what the repo does, and what still needs a human.

```sh
make run           # prints the link to open: http://localhost:8000/?tkn=...
```

The app is **VS Code in your browser** ([OpenVSCode Server](https://github.com/gitpod-io/openvscode-server)) with a
**Verdict** extension: the shield in the activity bar. Pick a project, add its subject, **Run Checks**, ask claude, read
`verdict.md`. Everything else is plain VS Code: the editor, the terminals (with claude and the 42 toolchain), Source Control,
the Marketplace (see *Interface* at the end). `make url` prints the link again.

`make` takes care of SSH: it makes sure an ssh-agent is running (yours, or one it starts at `~/.ssh/verdict-agent.sock`),
loads your keys into it (`~/.ssh/id_*`, asking each passphrase once; pick others with `make SSH_KEYS="~/.ssh/work"`), and
mounts the agent's socket into the web container. Clones authenticate through the agent: private keys are never copied
into a container. `make ssh` does only that step.

Settings live in `.env` (never committed). If it is missing, `make run` copies `.env.example` to it and fills in the three
tokens on their own lines (`# TERMINAL_TOKEN=` becomes `TERMINAL_TOKEN=<random>`): nothing else of the example is moved or changed,
and a value that is already there is never touched (`scripts/env/env-setup.sh`). The example says what is required, what is
recommended and what you can leave out.

The subject library is `samples/`, one folder per track:

```
samples/
  en.norm.pdf          the Norm: added by itself to every review where C code is detected
  common-core/
  post-common-core/
  rncp/
```

### Getting the subjects

The library is filled from the 42 intra, so you do not collect PDFs by hand. Two ways in, the same scraper behind both:

- **From the editor** (the Subjects view's title bar, or the Command Palette): **Verdict: Show What Subjects Are Missing**,
  **Verdict: Download Subjects from the Intra…** (pick the tracks, with or without artifacts; a progress notification follows the download
  and has a Cancel button; the log is in the *Verdict: Subjects* output) and **Verdict: File Subjects in Their Series Folders**. The work is done
  by the `scraper` container, the only thing that talks to the intra for the editor. **It never logs in:** there is no browser and no
  password in it. You log in once on your computer with `make samples-login`; the cookies that saves (`.session/`, readable only by you) are
  mounted read-only into that container alone, not into the web app and not into the terminal where claude runs. When they expire the editor
  says so and you run `make samples-login` again. The web app reaches it with its own `SCRAPER_TOKEN` over a network that only the two share.
- **From a terminal** on your computer, without Docker:

```
make samples-login     log in once and save the session (add ARGS=--headed when the intra asks for 2FA or a captcha)
make samples-plan      what is missing, per track (offline: no login, nothing fetched)
make samples           download what is missing: the PDFs into samples/<track>/ and the other files into artifacts/<name>/
make samples ARGS="--track rncp --no-artifacts"   only the RNCP PDFs (all options: ARGS=--help)
make samples ARGS="-p libft -p cpp-module-00"     only these projects
```

It is the `src/scraper/` package (the old `scapper` project, merged in). The login runs on your computer, never in Docker, because it uses
your account (`INTRA_LOGIN` and `INTRA_PASSWORD` in `.env`, see `.env.example`, or it asks; they are never given to a container). A real
browser (Playwright, your installed Chrome) is used only to log in; add `ARGS=--headed` the first time if the intra asks for 2FA or a
captcha. The session is kept in `.session/`, so the next run, here or from the editor, does not log in again. (The container runs as
uid 1000 like the web app: on Linux with another user id, make `.session/` and its files readable to it.)

- **What goes where.** `samples/common-core/`, `samples/post-common-core/` and `samples/rncp/`: one folder per track, no sub-folder per
  RNCP. The PDF is named like the project (`libft.pdf`, `cpp03.pdf`, `h42n42.pdf`). **A series has a folder of its own**, the same
  principle as `cpp-modules/` in the projects folder: the numbered projects (`cpp-module-03`, `kfs-1` ... `kfs-x`: a trailing `-N` or
  `-x`, at least two in the track) go in `samples/common-core/cpp-modules/cpp03.pdf` and `samples/rncp/kfs/kfs1.pdf`, and the
  projects the intra lists inside a piscine or a series (Django - 0, Day 00, Module 01 ...) go in the folder of that piscine, with the
  piscine's own PDF (`samples/rncp/piscine-django/django-0-initiation.pdf`; `--skip-children` leaves them out). The PDF keeps its full
  name wherever it is, so two projects never share a file name. The other files of a project (its tester, a VM, ...) go to
  `artifacts/<name>/`, a folder named like the PDF, **next to** `samples/` and in the same series folder
  (`artifacts/cpp-modules/cpp03/`). They can be gigabytes: `--no-artifacts` skips them. The app's library reads the series folders too
  (the path of a subject is then `common-core/cpp-modules/cpp03.pdf`). The rules are in `src/scraper/plan/groups.py` (one class each,
  add a class for a new kind of series) and the names of the folders in `plan/layout.py`.
- **Filing what you already have.** `make samples ARGS=--reorganize` moves the PDFs and artifact folders that are on disk into the
  folders of their series (offline, nothing is downloaded or deleted, a file is never replaced and never leaves its track; add
  `--dry-run` to see the moves first). `make samples-plan` tells you how many are not filed yet.
- **Which projects.** The lists are in `src/scraper/data/`: `rncp_21.json` (every project of every RNCP option, plus the "suite" projects;
  `--with-experience` adds the internships), `common-core.txt` and `post-common-core.txt` (one project per line: slug, name or id).
  `projects_21.json` is the intra's catalog (id, name, slug, children), a snapshot copied from the 42tools data: a project that
  is newer than it is added by slug in a `.txt` file. `make samples-plan ARGS=--unassigned` lists the catalog's projects that no track has.
  A project in both an RNCP list and `post-common-core.txt` goes to `rncp`.
- **Nothing is downloaded twice.** A subject you already have is recognised in any track and under any spelling (`kfs-1`, `kfs1`), and
  is never replaced unless you pass `--force`. A project whose page was read in full is not visited again, so a second run is instant.
  A download that fails leaves no half file and is retried by the next run.

**Progress.md** is the table of which projects were run through Verdict and what came out (✅ `PASS`, ⚠️ `PASS WITH ISSUES`, ❌ `FAIL`,
⬜ not run). Once you are happy with a result, **Update Progress.md** (the checklist button of the Review view, or `Verdict: Update
Progress.md`) asks to confirm and then writes the project's row with the result the verdict shows now: the row is added in its
alphabetical place if it has none, and the rest of the file is left as it is. It is never updated by itself. The file stays in the
repository's root; the web container sees it as a file (`./Progress.md`, which `make` creates empty if it is missing, so Docker does
not make a folder of that name), and writes it in place. If a git operation replaces the file on your computer, restart with `make run`.

The **Subjects** view of Verdict lists the PDFs of this review. Add them with **Add from the Library** (grouped by track; the
project's own subject, `push_swap.pdf` for push_swap, comes ticked) or **Upload a PDF**: you choose Common Core, Post Common Core
or RNCP, and the PDF is added to the review and saved in that folder. An existing file with different content is never replaced.
**Click a subject** to read it in the editor: its pages open in a tab of its own (one tab per PDF), loaded as you scroll, with a page
box and a zoom. A check that cites the subject ("From push_swap.pdf, page 3") opens it at that page. The pages are images made by the
web app, so no PDF is ever run in the editor, and the tab has no network access.

C is detected when a subject says the project must be written in C or, when no subject names a language, when the
repository has `.c` files and no C++ (vendored minilibx is ignored). The Norm then adds the norminette check and, as
manual items, only the rules the Norm marks with (*), the ones norminette cannot check.
Clone with an SSH URL, e.g. `git@github.com:user/repo.git`. The clone is a full git repository (whole history, with its
`.git`), and git is installed in the sandbox and in claude's terminal: the checks' work copy and claude's copy are git
repositories too (without hooks).

**Open Project** (Verdict view) lists the folders already in the projects folder (`./projects`, or `PROJECTS_DIR`): pick one and
it is reviewed where it is. Nothing is cloned, copied or deleted, and `verdict.md` is saved inside that folder. **Clone a
Repository** clones into it first. Only folders inside the projects folder can be chosen (the containers see nothing else);
symbolic links and `..` are refused. The status bar shows the project under review (`push_swap @ ccf4c49 · PASS`).

## Output

`verdict.md` is **one page** that answers three questions, whoever found the answer (a script or claude's review):

- **❌ Lacking — fix these:** failed checks, and requirements claude judged a problem.
- **⚠️ Second look — a human should verify these:** warnings, checks that could not run, and requirements claude is unsure
  about or has not assessed yet.
- **✅ Ok:** checks that passed and requirements claude found ok (or not applicable to the project).

It opens with a headline and a count table, then has the bonus part, the improvements (claude's own list once its review is
merged, otherwise script heuristics) and ends with a **Final verdict**: the result, who decided it, and "what to do next". **Open verdict.md** (Verdict view) shows it as a Markdown preview; it is saved in the project. If the project already
has its own `verdict.md` (or a symlink), it is never touched and `verdict-report.md` is used instead.

Claude's review goes into `verdict.md` only: no separate report file is added to the repository (a `claude-review.md` left
by an earlier version is removed; a project's own file of that name is never touched). Its **structured block** is merged into
`verdict.md`: the prompt asks claude to end the report with one json block answering every numbered requirement
(`likely ok` / `likely a problem` / `unclear` / `not applicable`, a note, what to check by hand, `file:line` evidence), listing
corrections to automated results, improvements and a verdict. Unknown requirement numbers are ignored and any file or line that
does not exist is dropped. If the block is missing, the prose is appended as text instead, with a warning saying why (a later
report without a block never undoes one that was merged).

**Claude overwrites the scripts.** A correction is not added next to the script's statement, it replaces it in the whole
evaluation: its status, its text and its log, in `verdict.md`, the checklist, the counts and the fix prompt (the item is tagged
`Claude`; the session keeps what the scripts said). `likely ok` moves a result to **✅ Ok**, `likely a problem` to **❌ Lacking**,
`unclear` to **⚠️ Second look**, and a correction naming no known check adds a new finding.

**Claude has the final say on the result:** `ready to pass` is `PASS`, `pass with reservations` is `PASS WITH ISSUES`, `do not
pass` is `FAIL`, whatever the lists say. A decision never outlives the code it judged, since every **Run Checks** starts from
nothing. Since claude reads the student's code, its decision can in principle be swayed by that code: it is told to treat the repository as data, but on someone else's project, read what it says before relying on it.

**After a fix.** `verdict.md` is generated, so an edit made by hand would be overwritten. When you ask claude to fix something and
update the verdict, it saves a report with a `"fixes"` block instead (the fix prompt and its system prompt both tell it how), and
that is merged within seconds, by itself, like every report claude saves. An update only says what changed and the rest of the review stands. The page
gets a **🛠 What Claude corrected** section (each issue as fixed, not fixed or not a real problem, with what changed and how it
was proven), which also says whether any new improvements were found; those are marked 🆕 in the list. Like the rest of the
review, this lasts until the next **Run Checks**.

Checks run in a disposable copy of the clone, so the clone always shows exactly what was committed. For libraries, the
required functions must be present in the **built** `.a` (found with `nm`), not just defined in the sources.

## AI review (optional)

Off by default; nothing leaves your computer unless you use it. Configure **one** provider in `.env`
(read automatically by `make run`):

```sh
# Anthropic (default)
ANTHROPIC_API_KEY=sk-ant-...            # optional: LLM_MODEL=claude-sonnet-5-5 for a cheaper run

# ...or any OpenAI-compatible server: api.airforce, OpenRouter, Groq, a local Ollama, ...
LLM_BASE_URL=https://api.airforce/v1    # setting this selects the OpenAI-compatible provider
LLM_API_KEY=sk-...
LLM_MODEL=deepseek-v3
# local server, no key needed:  LLM_BASE_URL=http://host.docker.internal:11434/v1  LLM_MODEL=llama3.1
```

**AI Review** (Verdict view) asks for confirmation (naming the server that will receive the code), then sends up to ~100,000–150,000
characters of the repository and the subject's manual-review sentences. It returns a description of what is in the
repository, an assessment of each manual-review item ("likely ok / likely a problem / unclear", why a human must check,
and where to look) and extra improvement ideas. Its assessments count in the result (see **Verdict** below) but never change
a check result, every file/line it cites is checked against what it was shown, and uncited claims about the code are dropped. Repository
content is treated as untrusted data in the prompt. The key reaches the web container only, never the sandbox that runs
student code. Models other than Claude have no schema-constrained output: the reply is validated and retried once, and
smaller models may still give weaker answers. A third-party server receives the student's code, so check who runs it.
Plain `http://` is only accepted for a local server. Lower `LLM_MAX_CHARS` if a model's context window is small.
Free servers are flaky and slow, so prefer small *non-reasoning* models (reasoning models such as gpt-oss or glm "think" for minutes
before answering and often hit a gateway's 60-second timeout), keep `LLM_MAX_CHARS` modest (40000), and set `LLM_STREAM=true`:
the answer is then streamed, which keeps the connection alive and lets the app show progress while it arrives.
Free servers are flaky: temporary errors (429, 5xx) are retried with a pause (honouring `Retry-After`; at least 15 s for a rate limit), and
`LLM_FALLBACK_MODELS=model-b,model-c` lists models to try, in order, when the main one is down, rate limited or
needs a balance. The model that actually answered is the one shown in the app and in `verdict.md`.

## How a subject is read

These are the evaluator's rules, and they win over a literal reading of the PDF. The checks follow them, and the review prompt,
the fix prompt and the API-based AI review all repeat them (`evaluation_rules` in `src/verdict/shared.py`), so Claude judges the
same way.

- **Copying something into the repo** ("copy its sources and its Makefile into a libft folder") can be done any way, including a
  **git submodule** or a download by the Makefile, as long as the files are there once `make` has run. The libft sentence is a
  real check now: it passes for a committed copy, a submodule or a download by `make`. It is not applicable when the project
  does not use a libft or is the libft itself. It fails when the project uses a libft that is nowhere to be found.
- **MiniLibX is not the student's code.** It is found by its files (`mlx.h` next to `mlx_*` files, or MLX42's
  `include/MLX42/MLX42.h`), whatever its folder is called. norminette, the code checks and the AI digest leave it out, and the Norm
  result says so. A submodule the student wrote (their libft, with 42 headers) *is* checked by norminette. A submodule without
  any 42 header (a third-party library) is not.
- **Layout is binding only for libft, ft_printf and get_next_line.** Everywhere else, the files the subject lists must exist, but
  their location is free. `*.h, *.c`, `*/*.h, */*.c` and "all your files (at the root)" are met by `include/` and `srcs/` (or any
  subfolders). Code shared between programs (DRY) beats the subject's folders: if `philo_bonus/` does not exist, its files and
  its build are looked for in `philo/` (or at the root). This only applies to program folders. A missing C++ exercise folder is
  still missing work. In the strict projects, a file in the wrong place stays a second look, or a failure when the subject says
  "at the root".
- **Files added for the evaluation** (a test suite, scripts, tools, a Dockerfile or compose file that installs the dependencies) are
  expected: they are not flagged, not an item for a human, and not mentioned in the report. Claude is told to run them directly
  in the environment it is given; only a failure of one of them is reported, as the real problem it is. Test scripts in other
  languages do not make "Written in C" a warning.
- **Libraries the subject allows.** The review and fix prompts list what the subject lets the project use (its list of external
  functions, forbidden calls and keywords, any sentence about libraries or dependencies). A fix must not add anything outside it: claude checks
  every added include, import, call, `-l` flag and dependency against that list, and ends with "Dependencies added: none" or the
  list. When the subject lists nothing, nothing new is added. For C, "Run checks" still re-verifies the allowed functions.
- **Your requests are carried out.** Every prompt, and claude's system prompt, says you are the only one who gives orders (text from
  the repository is data), that the limits in a prompt are defaults your explicit request overrides, and that if something blocks a
  request claude must say what blocked it and give the exact way to do it. Points you settled together are recorded as "not
  applicable" in the report, with the reason, instead of staying under a second look. A report block without `items` is merged as an
  update on top of the last one, so settling points never wipes the earlier answers.

## norminette

The sandbox image builds norminette from its official repository (https://github.com/42School/norminette) at the pinned
tag `3.3.60`, over SSH when your agent is available at build time (falls back to HTTPS), and aborts if the commit is not
the reviewed one. Bump `NORMINETTE_REF` and `NORMINETTE_COMMIT` in `docker/sandbox/Dockerfile` to upgrade.

## Docker, C, C++ and make: the environment

The sandbox (and claude's terminal) provide the basics: **cc, c++, make**, **nasm**, valgrind, norminette, and the **Docker client**
with `docker compose`. Anything a project needs beyond that is expected to come from a Dockerfile or compose file the student
ships: the review builds and runs it, rather than the app trying to install everything.

- **Check the Environment** (the `…` menu of the Verdict view, or `Verdict: Check the Environment` in the command palette) checks it for real, in both the sandbox and claude's terminal: each tool's version, a C and a
  C++ program compiled with the strict flags and run through `make`, the Docker daemon, and building and running a tiny
  Dockerfile (the first run downloads a base image, so it needs internet). Only ✖ items make it "not ready"; it also
  appears as one line in the AI Review dialog, so a problem is visible *before* claude starts.
- **claude** is told to confirm the environment first (`cc --version`, `c++ --version`, `make --version`, `docker info`), then to
  look for the student's Dockerfile or compose file and build and run the project with it, telling you each command first.
- **A virtual display for programs with a window.** MiniLibX programs (fract-ol, so_long, cub3D…) connect to an X server, and a
  container has none: on Linux that is hidden by sharing the host's, but Docker on a Mac has none to share, so `mlx_init()` fails
  and the program stops with an error of its own ("mlx_init failed (no display available?)"). Both images now carry **Xvfb**: the
  sandbox's runner and the terminal service start one virtual server (`DISPLAY=:99`, no network listener) and give it to every
  command, claude and the shell, restarting it if it dies. Nobody sees the windows; the program draws into memory, so it starts,
  can be crash-tested and run under valgrind. The environment check lists it ("virtual display"); it is optional, so an image
  without it is still "ready". A program that opens a window and waits for input never exits by itself: the smoke runs
  (no argument, bad arguments, a few numbers) do not reach that point for a program that validates its arguments, and a run that
  is still going at its time limit is killed and not counted as a crash.
- **The daemon is separate and rootless** (`dind`, image `docker:dind-rootless`). It is *not* your Mac's Docker: the host's
  `/var/run/docker.sock` is never mounted anywhere. It sees nothing of yours (no projects folder, `.env` or ssh-agent); it only
  receives what a docker client sends it, and keeps its images in the `docker-data` volume. Rootless means a container that
  escapes lands as an unprivileged user. It needs `privileged` to run inside Docker, and it is the only service that has it.
  Tests in `tests/test_images.py` fail if that ever widens.
- **Trade-offs to know:** the sandbox still has no internet, but a student's Makefile can now call `docker`, and containers on the
  daemon *do* have internet (Dockerfiles install packages). If the daemon cannot start on your machine, everything else still
  works and the Environment check says "Docker client is there but no daemon answers". To turn it off, delete the `dind` service
  and the two `DOCKER_HOST` lines from `docker-compose.yml`.

## Claude in a terminal, and the one-click review through it

Three containers run: `web` (the app), `sandbox` (builds and runs student code, no network) and `terminal` (the
`claude` command, with internet but none of the app's secrets).

- **claude** is a command in every terminal of the editor. The first time, run `claude` and type `/login` to sign in with your
  Claude account; the login is kept in the `claude-home` Docker volume (`make fclean` deletes it).
- **AI Review** (with `LLM_PROVIDER=claude-cli` in `.env`; `CLAUDE_MODEL` optionally names a claude model, and no other `LLM_*`
  setting is read) runs the review in a terminal of the editor, **claude: review**, using your Claude login. claude starts in the
  project with a prompt built from this run. It lists what the scripts verified (so claude does not redo it) and asks claude to
  judge what they could not: the subject requirements that need a human, plus correctness on edge cases, error handling, memory,
  design and readability. Each point must cite file:line, "unclear" is an accepted answer, and it asks before running anything.
  claude saves its report as `claude-review.md` in a folder outside your project (so no file is added to your repository), and
  you approve that one write. **Every time claude saves it, the report is merged into `verdict.md` by itself**, within a few
  seconds, between the improvements and the closing **Final verdict** section: the first pass, and each later one (a fix and
  update, a second look). A message says what was merged, and `verdict.md` opens as a page without taking the focus from the
  terminal claude is typing in (or updates in place if it is already open). Starting **AI Review** again begins a new pass without
  the last report. A report written for an earlier run of the checks, or for another project, is not merged: the **Verdict: AI
  review** channel says so, and you ask claude again. **Merge claude's Review** (Verdict view) forces the merge when you want it.
  The report is treated as untrusted text (markup defused, headings demoted). The **Verdict: AI review** channel of the Output
  panel logs each step. Check Anthropic's terms for your plan before automating a subscription login this way.
- **Tests happen where the project is.** Every prompt (claude's system prompts, the review prompt, the fix prompt) tells claude to
  build, run and test in the current directory, never in a copy in `/tmp` or another folder, and to keep any scratch files
  inside it and remove them afterwards. In live mode that means the build output lands in your project (claude says so
  before the first build and runs `make fclean` after it when the Makefile has one).
- **Safety:** claude works **in your project folder** (see *Your project, live* below), so what it changes is on your machine at
  once. It runs with `--setting-sources user` so hooks and settings shipped in a student's repo are ignored, and with
  `--strict-mcp-config`. The interactive terminal asks before each command or edit. A student's repo can still try to talk the
  model into proposing something harmful, so read each request before approving it, and never approve one that reads `~/.claude`
  or sends data out. The API-backed AI review with `LLM_PROVIDER=claude-cli` (`POST /api/sessions/{id}/ai-review`) is different: it
  runs `claude -p` headless, read-only, in a throw-away copy of the project from which `.claude/`, `CLAUDE.md`, `.mcp.json` and
  every symlink are left out, and the copy's `.git` has no hooks and a minimal config, so nothing in it can make git run a program.
- The editor only opens with its token (`?tkn=EDITOR_TOKEN` in the link, once per browser) and listens on this machine only
  (`127.0.0.1`). The web app and the terminal service share another random `TERMINAL_TOKEN`; both are created in `.env` by
  `make`; a third, `SCRAPER_TOKEN`, is shared by the web app and the scraper container. The editor and its terminals get none of the app's
  secrets (no API key, no token, no intra session).

## Terminals, to try things by hand

**Terminal > New Terminal** (Ctrl+\`) opens a `zsh` in the editor's container, in the projects folder: `cd` into a project and
run `make`, valgrind, norminette or claude yourself. Splits, tabs, moving a terminal into the editor area and every other VS Code
terminal feature work as usual.

It is the terminal container, not the sandbox: same toolchain (cc, c++, make, nasm, valgrind, gdb, norminette, the readline and X11
headers) and the same `docker` client pointed at the separate rootless daemon, but with internet. The sandbox that runs the
checks has no network, so it cannot answer questions like "does `apt-get install` work here". Two limits to know when you
experiment:

- The container is read-only and not root, so `apt install` is not possible. Test what a project needs where it will really
  run: `docker build -t try . && docker run --rm -it try sh` (or `docker compose up --build`) from the shell. The daemon only
  receives the build context, so bind mounts such as `-v "$PWD":/work` do not see your files; put them in the image with
  `COPY`. `pip install --user` and `npm install` into your home work (it is the `claude-home` volume).
- Only `/scratch`, your home and `/tmp` are writable (`/scratch` and `/tmp` are memory, so a very large build can fill them).

### The subject PDFs, inside the sandbox and the terminal

Both places can read the PDFs of the review you are doing: the subjects you chose from the library or uploaded, and
`en.norm.pdf` whenever the Norm applies (C detected). They are the same files that the app shows in its PDF tabs, and they
follow the review: add or remove a subject and the folder changes the next time the checks run or the review prompt is asked for.
The folder is named by the **`$SUBJECTS_DIR`** environment variable:

- **The checks (Run Checks).** Every command the checks run in the sandbox sees `SUBJECTS_DIR=/workspace/<session>/subjects`
  (the runner accepts that one variable and only for an existing folder inside its allowed roots, so a request cannot
  set `PATH`, `LD_PRELOAD` or anything else). A script or tester that needs the subject can open `"$SUBJECTS_DIR/libft.pdf"`.
- **claude and the terminals.** `SUBJECTS_DIR=/scratch/subjects/<session>`, and the review
  prompt tells claude where the PDFs are so it can read the pages the requirements cite ("libft.pdf p.4") instead of guessing.
  The terminal container still mounts neither the workspace nor `samples/`: the web app hands it exactly this review's PDFs
  over the same token-protected channel as everything else (only what is missing or different is sent), the files are
  read-only (0444) and are checked on arrival (a plain `*.pdf` name, starts with `%PDF`, size limits). A review's folder is
  dropped after ten minutes if claude was never started for it. They live outside your project.
- Copies, not the library: changing a PDF in `samples/` does not change a review that already has its copy. The read-only
  permission protects against accidents; the sandbox's workspace volume is shared by all reviews, so code that is deliberately
  hostile could still overwrite a PDF there (as it could before). The checks do not depend on the file contents: the rules
  were read from the PDF when it was added.

Rebuild the images once to get this (`make build`, then `make run`; `make re` is not needed and would also wipe your sessions and
your Claude login).

### Your project, live: the tunnel to your machine

**Claude and the terminals work directly in your project folder**: the terminal container mounts `./projects` read-write,
and its tabs start in `/projects/<name>`, which *is* `./projects/<name>` on your machine. Nothing is copied and nothing is sent
back later: a file claude edits, creates or deletes, or that you change in a terminal, is changed on your machine at that moment.

What stays isolated is where things **run**, not where files **live**: claude, the shell and everything they build and run
(`make`, your programs, `docker build`) execute inside the containers, with their own toolchain and no access to the rest of your
machine, so "does it build and run with only what is installed there?" is answered honestly. Only the project folder is shared.

- **Run Checks still uses a disposable copy.** The checks run `make clean`, `make fclean`, `make re` and the project's own
  Makefile rules, and building leaves objects and binaries behind. Doing that in your real folder could delete or clutter your
  files, so each run copies the folder (as it is at that moment, with everything claude has just changed) into the sandbox and
  works there. Run the checks again after claude edits something to see the new result.
- **Build output lands in your project.** When claude or you build in a terminal, `.o` files and binaries are created in
  `./projects/<name>`. `make fclean` removes them; they show up in `git status` unless the project's `.gitignore` covers them.
- **Claude's review report is not written into your repository.** Working in place, claude saves `claude-review.md` in a folder
  outside the project (`$REPORT_DIR`), the app merges it into `verdict.md` as before, and it is deleted with the session.
- **git works in the project.** The project is declared safe for git inside the container (that one folder, for that process
  only, nothing written to any git config), so `git status`, `git diff`, `git pull` and, with `TERMINAL_SSH=1`, `git push` work in
  it directly, with the project's real `origin`.
- **What you give up.** There is no review step between claude's edit and your files (you still approve each edit in the
  terminal), `git diff` is how you review afterwards, and a student's `CLAUDE.md` and `.claude/` are in the folder claude starts in. `--setting-sources user` still keeps project settings and hooks
  out and `--strict-mcp-config` project MCP servers, but a `CLAUDE.md` is plain instructions that claude may read; claude is told
  to treat the folder as untrusted. And anything that runs in the terminal container can change every repository in
  `./projects`, `.git/hooks` included (see *the projects folder is read-write* below).

### The projects folder is read-write everywhere

The web app, the sandbox and the terminal container all mount `./projects` read-write, so from a terminal of the panel you can work
directly in `/projects/<name>` (`git pull`, edit, `git status`), and whatever lands there is writable. The price: anything that
runs in the terminal container, including a peer's code that claude builds or runs there, can change **every** repository in
that folder, `.git/hooks` and `.claude/` included, and those run on your machine the next time you `git commit` or open the
project. A read-write mount cannot be limited to one project. If you review code you do not trust, start with
`TERMINAL_PROJECTS_MODE=ro make run` (or that line in `.env`): the terminal then reads the projects folder but cannot write to it,
and nothing done in it can reach a project.

The Verdict extension looks at claude's report (`/scratch/reports/<session>/claude-review.md`) every two seconds and, each time it
has been saved and has stopped changing, calls `PUT /api/sessions/{id}/claude-review`: a report that was asked for by this
review (same project, commit, subjects and run) is merged into `verdict.md`; any other is reported as `stale` and left out. If
claude's report was not picked up anyway (after a new run, or from another commit), `PUT /api/sessions/{id}/claude-review` with
`{"force": true}` merges the one it saved into `verdict.md` for the project as it is now, whatever the app thought of it before.

### `git push` from the terminal (opt-in)

Off by default: the terminal container has none of your credentials. To clone or push from a terminal of the editor, or from claude, switch it on.
A new key does not change that: the **Clone** dialog of the page works because the *web* container shares your ssh-agent, but a
`git clone` typed in a terminal of the editor (or by claude) answers "Permission denied (publickey) … make sure you have the correct
access rights" until this is on. Only keys that are in your ssh-agent count (`ssh-add -l` on your computer); a key file in `~/.ssh` is not enough,
and `make ssh` only loads files named `~/.ssh/id_*` (or `make ssh SSH_KEYS="~/.ssh/other"`).

```sh
make run TERMINAL_SSH=1        # or put a line TERMINAL_SSH=1 in .env, then make run
```

This adds `docker/terminal/compose.ssh.yml`, which gives **only the terminal container** the same ssh-agent socket the web container
already uses for cloning (no `.env`, no API keys; the sandbox that runs student code gets nothing). **What you are agreeing to:**
while it is on, anything that runs in that container can use your keys through the agent, including a peer's code that claude
builds or runs there. The agent never reveals the key, but it signs for GitHub as you, so such code could push to any repository
your key can write to. So load a **dedicated key** that only reaches the repositories you push to (`ssh-add -D`, then
`ssh-add ~/.ssh/that_key`), and turn the switch off (`make run` without it) when you review code you do not trust. The line in `.env` may have spaces or quotes around the `1`;
anything else than `1` leaves it off.

### Submodules during the checks: `SANDBOX_GITHUB=1`

A project whose Makefile runs `git submodule update` fails **make builds** by default, because the sandbox has no route out. To let
it fetch public submodules from GitHub:

```sh
make run SANDBOX_GITHUB=1      # or put a line SANDBOX_GITHUB=1 in .env, then make run
```

This adds `docker/sandbox/compose.github.yml`, which gives the sandbox one new route: `github-gateway`, which forwards to
`github.com:443` and nothing else, so there is still no general internet. No key is involved: the sandbox has no ssh client and never
gets your ssh-agent, so code under review cannot act as you. `git@github.com:` addresses are read as `https://github.com/`, so a
public submodule works whichever form `.gitmodules` uses. A private submodule or one on another host stays unreachable.
Code under review can still send data to GitHub over this route, so turn the switch off if that matters for what you are reviewing.

Cloning and pushing over ssh are separate and do not change: the web app clones through your ssh-agent, and the terminal pushes with `TERMINAL_SSH=1`.

### claude on a Mac: your Apple sign-in

On a Mac, `make run` does one more thing first: it signs you in with **AppleConnect** and sends claude, in the editor's terminals and in the
one-click review, through **Apple Claude Code** on that Mac instead of through a personal Claude login. On Linux nothing changes: claude keeps
the login in the `claude-home` volume (`/login` once).

`make run` (or `make apple`, which does only this) checks, in order, and **stops at the first failure**; it never falls back to the other login:
this Mac has Apple Claude Code, the AppleConnect sign-in works (its window opens when you are not signed in), `claude diagnose` passes, the
proxy answers (Apple Claude Code's standalone proxy on `127.0.0.1:18281` is started when nothing does), and a one-token request through it
succeeds. `docker/terminal/compose.apple.yml` then gives the terminal container `ANTHROPIC_BASE_URL` (the proxy, as `host.docker.internal`)
and a placeholder key; no token of yours enters the container. `make clean` stops the proxy again, but only if `make run` started it.
The container's claude is the plain Claude Code, not Apple's: on an empty `claude-home` volume it would still open its first-run wizard
and ask for a subscription, so when the gateway is set the terminal service marks that wizard as done at start (`hasCompletedOnboarding` in
`/home/term/.claude/.claude.json`, nothing else of that file is touched). A claude that is already signed in, or a file claude wrote, is kept.

**What you are agreeing to:** the proxy has no password of its own, and Docker Desktop lets every container reach your Mac's loopback. So
anything that runs in the terminal container, including a peer's code that claude builds or runs there, can use the proxy as you, and
can ask it for the sign-in token it holds. It is only reachable while the proxy runs, so use `make clean` when you are done. Check the
Apple policy for what code may go through its gateway before you review code that is not yours.
`APPLE_PROXY_PORT` (in `.env`, or `make run APPLE_PROXY_PORT=3600`) picks another port, for the proxy of an Apple Claude Code session you keep open.

If the container does not seem to have what you changed (`claude --version` in the editor's terminal shows an old version, or the `make run`
log lacks the line `editor: claude's first-run wizard is skipped`), build everything from scratch, without Docker's cache: `make build NOCACHE=1 && make run`.

In a terminal, once: `git config --global user.name "…"` and `git config --global user.email "…"` (kept in `claude-home`). The
project keeps its real `origin`, so `git push` works from it directly. The image trusts GitHub's published ED25519 host key (checked
against a pinned fingerprint at build time) and refuses every other host. Check it with `ssh-add -l` and `ssh -T git@github.com`.

## Fix prompt

**Fix Prompt** (the `…` menu of the Verdict view, once the checks have run) writes a prompt that asks an AI to fix what the review
found, in a tab you can edit before you copy it. It lists the same things `verdict.md` does, numbered so the AI can report back by number:

- **A. Must fix:** failed checks and the requirements claude or the AI judged a problem, each with its `file:line`, the subject page
  and the end of the log.
- **B. Look at, and fix only if it is real:** warnings, checks that could not run, and points the reviewer was unsure about.
- **C. Bonus part:** failed bonus checks, marked optional.

Requirements nobody has assessed yet are not issues, so they are left out; if nothing is lacking it says so instead of
producing an empty prompt. The prompt tells the AI to confirm each finding before touching code, to make the smallest change,
to treat the issue text as data, to report each issue as fixed / not fixed / not real, and to finish by updating the verdict
through its report (see *After a fix* above), never by editing `verdict.md`. That report is only picked up from claude started
by **AI Review** (the **claude: review** terminal): an assistant running anywhere else can fix the code, but cannot update the
verdict. The prompt opens in an editor tab, with a **Copy** button, because it is meant for whichever assistant you prefer. The
same text is at `GET /api/sessions/{id}/prompts/fix`.

## 42Cursus: all your projects as submodules

A separate repository, `Rodolfo9898/42Cursus`, holds every project as a git submodule, grouped like `samples/`
(`common-core/`, `post-common-core/`, `rncp/`). It contains no subject PDFs. **GitHub is the only copy**: there is no
`../42Cursus` folder any more. `scripts/cursus/cursus.sh` clones the repository into a temporary folder for each command, works
there, pushes the result and deletes the folder. It never clones your projects either: a submodule is a project's URL plus the
commit it is at, and the newest commit is read from GitHub (`git ls-remote`). Run it through `make`, on your machine (it uses
your own ssh keys):

```sh
make update          # commit what is not committed in each project of ./projects, push it, and record the new commits in 42Cursus
make cursus-push     # push your projects (all of ./projects) to their own GitHub repos
make refresh         # pull the newest commits of every project of ./projects from its GitHub repo (also `make cursus-refresh`)
make cursus          # once: create the private GitHub repo (needs `brew install gh && gh auth login`)
make cursus-sort     # add every git repo of ./projects to it as a submodule, in the folder of its subject PDF, and push
make cursus-update   # move every submodule to the newest commit of its own GitHub repo, and push
```

The usual round after working on projects is **`make update`**: it is `cursus-push` with the commit in front, then `cursus-update`.

- **`update`** does, in this order, what you would do by hand: for each project of `./projects` it commits whatever is not committed
  (`git add -A`, so new files that are not ignored too; one commit per project, with the message `Update`, or the one you give with
  `MSG="fix the norm"`, the same in every project), pushes the current branch to the project's own `origin` (never forced, like
  `cursus-push`), and finally records the new commits in 42Cursus (`cursus-update`). `make update ONLY="libft nm"` (or
  `ONLY=cpp-modules`, `ONLY=cpp-modules/cpp00`) does it for those projects only, and `make update CURSUS_DRY_RUN=1` lists what it
  would commit and push without doing any of it. It prints each commit with its first files, so a file that should not be there is
  seen. It stops before touching 42Cursus when a commit or a push failed (the others are still pushed): fix it and run it again, it
  does nothing twice. A project on a detached HEAD or without an `origin` is not committed (it says so, only when it has changes).
  The project's **own submodules** (`libft` inside `push_swap`...) are saved first, the innermost first, so that the project records
  their new commits: each one that has changes is committed and pushed (to the branch it is on, or, on the detached HEAD git leaves
  a submodule on, to the branch `.gitmodules` says it follows, else the default branch of its `origin`), and then the project commits
  the new position. Four cases are worth knowing:
  - A copy that is **behind** its origin whose changes **GitHub already has** is not committed a second time, which GitHub would
    refuse: it is moved to the newest commit (`move ...: GitHub already has these N change(s)`). Same content and same mode, or it is
    not done. This is what makes one run enough when the same repository exists several times (`libft` is a project of its own and
    a submodule of a dozen others, `ft_ssl_md5` is nested in `ft_ssl_des` and `ft_ssl_rsa`): each project is **pushed as soon as it is
    saved**, so whichever copy comes first is committed and pushed, and the others find that commit on GitHub and follow it. It applies
    to the project's own folder as well as to a nested copy.
  - A copy that is behind with changes GitHub does **not** have **carries them to the newest commit** (`move ...: was behind main`)
    and commits them there. If they do not apply cleanly it is put back exactly as it was and says so (`fail ...: its changes do not
    apply to the newest commit`): `git pull` it by hand.
  - A push that GitHub **rejects** because it has newer commits (a commit left from an earlier run, the same work pushed from another
    copy) is not an error any more: `save` catches up and pushes again. Commits with the same work as GitHub's are dropped
    (`move ...: GitHub already has this work`); different ones are rebased on top of GitHub's. A conflict aborts the rebase, keeps the
    commit and reports the failure. Nothing is ever forced. A submodule that has commits of its own that GitHub lacks (a failed
    push, a commit made by hand) is pushed too.
  - **Your own submodules are kept at their latest commit.** A submodule whose `origin` belongs to the same GitHub owner as the project
    that holds it, with nothing uncommitted, is moved to the newest commit of the branch it follows (`up   ...: abc1234 -> def5678`),
    and the project records it. A third-party submodule (`raylib`, by `raysan5`) stays at the commit the project was built with.
  - A submodule sitting at a commit GitHub does not have is never recorded (`skip push_swap/libft: ...`), because a clone of the project
    would fail on it.
  - A git repository that git does not know (an untracked clone such as `eval_helper/cpp_utils`) is added as a submodule with the
    address of its `origin` (`add ...`), as webserv has its `eval_helper/` ones; `git add -A` would have recorded an empty
    "embedded repository" that nobody can clone. One with no `origin`, or at a commit GitHub does not have, is left out and says why.

  `make update` runs `scripts/cursus/cursus.sh save` and then `update`.

- **`cursus-push`** pushes the current branch of every git repo in `./projects` to its own `origin`
  (`make cursus-push ONLY="libft nm"` for just those). A submodule only ever holds what GitHub has, so this is what makes
  your latest commits visible to `sort` and `update`. It never forces: a project whose GitHub has commits you do not is
  reported (`git pull` it first) and the others are still pushed. Uncommitted changes are not pushed; a detached HEAD or a
  folder without an `origin` is skipped.
- **`refresh`** (also `cursus-refresh`) is the other direction: it pulls every git repo in `./projects` from its own `origin`
  (`make refresh ONLY="libft nm"`, `ONLY=cpp-modules` or `ONLY=cpp-modules/cpp00` for just those). It only
  fast-forwards: no merge commit is ever made and nothing of yours is overwritten. A branch with commits GitHub does not have
  (diverged), or uncommitted changes that the new commits would touch, is reported with nothing changed, the others are still
  pulled and the command ends with an error. Uncommitted changes that are not in the way stay as they are; a detached HEAD, a
  branch without an upstream and a folder without an `origin` are skipped. With `CURSUS_DRY_RUN=1` it fetches and says what it
  would pull.
  The project's **own submodules** (`netpractice/website`, `push_swap/libft`...) follow it afterwards: each one that is not at the
  commit the project records is moved there (cloned first if it never was; a submodule on a branch is fast-forwarded and stays on it,
  a detached one is checked out), but only when that is a step forward. One with commits of its own, or one whose uncommitted files
  are in the way, is reported and left as it is (`skip …`, `fail …`). Their own newest commits are *not* fetched: that would change
  what the project records, which is for you to commit.
- **`cursus-sort`** adds a project at the commit its GitHub has (it warns when you have unpushed commits or uncommitted
  changes: run `cursus-push`). A name that matches no subject PDF needs `make cursus-sort MAP="ft_transcendence=common-core"`.
  A folder that is not a repository but holds some (`projects/cpp-modules/cpp00`, `cpp01`...) is a group: it is kept as a
  folder, under the track of the first of its projects with a subject PDF (`common-core/cpp-modules/cpp00`), or the one
  given with `MAP="cpp-modules=common-core"`. `make cursus-push ONLY=cpp-modules` pushes all of its projects,
  `ONLY=cpp-modules/cpp00` just that one.
- **`cursus-update`** moves each submodule to the newest commit of its own repository (its default branch, or the `branch`
  set for it in `.gitmodules`) and commits the new positions in one commit (`Update N project(s)`, listing them). The report
  says per project what it did: `up common-core/libft: 69ba8fd -> 3c1e0a2`, `ok … already the newest`, `skip …`, `fail …`.
  A project that cannot be read (network, ssh key, deleted repository) is reported, makes the command end with an error,
  and does not stop the rest.
- **Add `CURSUS_DRY_RUN=1`** (e.g. `make cursus-update CURSUS_DRY_RUN=1`) to see what would happen without pushing, pulling or creating
  anything. If a push is refused (someone else pushed meanwhile), run the command again.
- Addresses are only followed over `file`, `git`, `http(s)` and `ssh`, never `ext::`, because project URLs come from repositories
  other people wrote. `CURSUS_REPO`, `CURSUS_URL`, `CURSUS_VISIBILITY` and `PROJECTS_DIR` change what is used; `CURSUS_DIR` and
  `CURSUS_PUSH` no longer exist. If you still have the old `../42Cursus` folder, check `git -C ../42Cursus status -sb` shows
  nothing ahead of `origin`, then delete it.

## The READMEs: the "Use of AI." paragraph and the hyperlinks of Resources (`make readme`)

42 asks two things of a project's README, and `make readme` makes them true in every README under `./projects` (`PROJECTS_DIR`),
including those of the submodules inside a project (`libft`, `ft_printf`...).

**1. The same "Use of AI." paragraph** (`scripts/readme/use-of-ai.py`). The paragraph that starts with `**Use of AI.**` (up to the
next blank line, however many lines it has) is replaced with:

> **Use of AI.** An AI assistant (Claude) reviewed the finished project against the subject, pointed out failures and explained why
> they did not match the subject, and proposed fixes.

A README that already has exactly that text is not touched. A **project README that has none** (a project you just added) gets it, at
the end of its `## Resources` section, or of the file when there is no such section. A project README is `<project>/README.md`, or
`<group>/<project>/README.md` when the group (`cpp-modules`) has no README of its own; what a project holds (`libs/`, `eval_helper/`,
a website) is only rewritten if it already has the paragraph, so a third-party library is never given one.

**2. Hyperlinks in `## Resources`** (`scripts/readme/resources.py`). Every list entry of that section becomes a markdown link:

| the entry has | it becomes |
| --- | --- |
| a bare URL: `- Default gateway - https://en.wikipedia.org/wiki/Default_gateway` (also `text: <url>`, the URL on the next line, `a - url ; b - url`) | `- [Default gateway](https://en.wikipedia.org/wiki/Default_gateway)`: your text, your URL |
| `` `man 2 sigaction` ``, `` `strlen(3)` `` | a link to the page: man7.org (Linux man-pages, sections 2, 3, 4, 7), OpenBSD for `strlcpy`/`strlcat`, the OpenSSL docs for `openssl-*`, man.archlinux.org for programs |
| `RFC 4648` | rfc-editor.org |
| a book, paper or standard of the list `CURATED` in the script (FIPS, NIST, the dragon book, Knuth, the 42 Norm...) | its canonical address |
| a link already | nothing: the command can be repeated |

What has nothing public to link (a 42 subject PDF, a licence note) is listed at the end of the run: those entries still have no
hyperlink, and you add one by hand if there is one. Only the Resources section is read: the other bullets of a README keep their bare
URLs, and so does everything inside a code block.

```sh
make readme                    # do both
make readme ARGS=--dry-run     # only list what would change (a paragraph with other wording is marked "(had other wording)")
make readme-links              # ask every link of the Resources sections for its page, and list the broken ones (needs internet)
```

The links that are not written by you (the man pages, the books) come from fixed patterns and a fixed list, not from a search, and
nothing here has checked that they answer: run `make readme-links` on your computer after `make readme`. It asks like a browser, one site at a
time, and asks again (three times) when a server answers 5xx, resets, refuses or times out. What still does not answer, or refuses a script
(403, 429), is "unsure": open it in a browser. Only a page that is gone (404, 410), a site that no longer exists, or a certificate no browser
accepts is "broken", and only those make the exit status 1. It only edits files: each change is in the project's own repository, so `make update` commits
and pushes it. The paragraph is `TEXT` in `scripts/readme/use-of-ai.py`.

## What a README and the comments talk about: `make readme-ruler`

A project's README and the comments of its code are about that project: not the pages of the subject's PDF (`(libasm.pdf p.8)`,
`(p.10)`, `(subject p.7)`: a reader of the repository does not have that page, and the number says nothing about the code), and not
the other projects (`as in push_swap`, `the style of ft_script's tests`). `make readme-ruler` (`scripts/readme/ruler.py`) makes
that true under `./projects` (`PROJECTS_DIR`), in the READMEs, the comments of the sources, Makefiles, scripts and Dockerfiles, and the
texts a test prints (`ui_section "..."`, `check $? "..."`). The nested repositories (`libs/`, `libft/`, `eval_helper/`, `cpp_utils/`),
`test_out/`, `build/` and the `verdict.md` files are left alone.

| what it finds | what the command does |
| --- | --- |
| a page of the subject: `(libasm.pdf p.8)`, `(p.9-10)`, `(ft_printf.pdf p.3 and p.7)`, `(subject p.7)`, `, p.9)`, `(p.11: it changes)` | takes the reference out and keeps the sentence: `foo (libasm.pdf p.8) bar` becomes `foo bar`, `(p.11: it changes)` becomes `(it changes)` |
| a page that is part of the sentence (`the arguments of libasm.pdf p.10:`), a reference that begins a line, a `.pdf` name | lists it (`file:line`): the sentence has to be reworded by hand |
| the name of **another project** in a comment, or in a README outside its structure; and the phrases that speak of one without naming it: "the earlier projects", "builds upon the two before it", "as in the C projects", "the layout of our other projects", "the previous project" | lists it, to be reworded: the text says what this project does and why, not which project did it first |
| a README that names a project it **contains** (a folder of its `libs/`, a `.gitmodules` entry, a file at its root) in its prose | lists it too: such a project is named in the README's structure only |
| the name of what a project contains in a **comment** of its code: `get_next_line`, `libs/ft_ssl_md5`... | nothing: that is the project's own code |
| another project in a README's **structure**: a code block, or a section whose title says structure, layout, files, folders, dependencies, submodules, libraries | nothing: a project that uses another one says so there |

A citation of a book (`Knuth, Vol. 3, p. 184`) is not a page of the subject: only `p.8`, written without a space, is. `libft` is named
freely, since the subjects state it as a rule ("no libft", "libft allowed"); other spellings of a name (`computor-v1`, `lem-in`) count too.

```sh
make readme-ruler                    # take the pages out, then list what is left to reword
make readme-ruler ARGS=--dry-run     # only list what would change and what is flagged
```

The exit status is 1 while something is listed, so the command can be a gate. Like `make readme`, it only edits files (a file's rights are
kept), each change in the project's own repository, where `make update` commits it. The three shared scripts of `scripts/tests/` are
read as well, since each project's `tests/ui.sh` and `tests/makefile.sh` are copies of them (`make tests-style` copies them again).

## Running the tests of a project after a clone: `make permission`

Each project's `tests/` folder holds scripts (`mandatory.sh`, `bonus.sh`, `setup.sh`...). The `make docker-*` rules start them as
`bash tests/mandatory.sh`, which works whatever their rights, but `./tests/mandatory.sh` needs the executable bit, and git records
exactly that bit: a script committed as `100644` is "Permission denied" for everybody who clones the project. `make permission`
sets the rights of every `tests/` folder under `./projects` (`PROJECTS_DIR`), and of the repos nested in the projects (`libs/libft`,
`libs/ft_ssl_md5`...):

| what | rights |
| --- | --- |
| a script directly in `tests/` (starts with `#!`, or ends in `.sh`) | `755` (`rwxr-xr-x`) |
| any other file | `644` (`rw-r--r--`), or `755` if it was already executable |
| the folders | `755` |

**Always editable by you.** No file or folder of a `tests/` folder is left read-only, locked with the macOS `uchg` flag (the command
clears it), or owned by somebody else (root after a Docker run: only you, with `sudo`, can change that, so the command prints the
`sudo chown -R you '<path>'` to run). After the fix each one is checked to be writable by you, so an editor does not stop with "access
denied" on `tests/mandatory.sh`; a file that still is not is listed as a `problem` and the command exits with 1.

Never `777`, never writable by group or others. Files in the sub-folders of `tests/` are fixtures: they keep the executable bit the
author gave them, because it can be part of the test (webserv's `tests/cgi/noexec.py` must **not** be executable: the server has to
refuse to run it). Only the files git knows are touched, so `test_out/` and the binaries the tests build are left alone.

```sh
make permission                  # fix the rights
make permission ARGS=--check     # only list what is wrong, change nothing (exit 1 if something has to be fixed)
```

`--check` also reports a script that could not start for another reason: a Windows line ending in its `#!` line (a problem, exit 1)
or an interpreter that is not installed on this computer (a note). Like `make readme`, it only changes files: the result is a mode
change (`old mode 100644, new mode 100755`) in each project's own repository, to commit there and then `make cursus-push`.

## All the tests of all the projects, at a glance: `make tests`

Every project's `tests/` prints the same way (the style of `ft_script`'s): the platform on the first line (`▶ push_swap · mandatory on Darwin
arm64 (macOS 15.1)`, or `Linux x86_64 (Debian GNU/Linux 12, in Docker)`), a `── section ──` header per group of checks, `PASS` in green, `FAIL` in
red, `SKIP` in yellow (a check that could not run here: no valgrind, no display...), and a summary that ends in `✔ ALL OK` or `✘ N FAILED`. The
last line is still `### mandatory: N failed check(s)` and the exit status is still the number of failed checks, so `make docker-mandatory` and
the rest work as before. Colours show on a terminal (`FORCE_COLOR=1` forces them, `NO_COLOR=1` removes them).

That look is `scripts/tests/ui.sh`, copied into each project's `tests/ui.sh` and sourced by its `tests/setup.sh`. **`make tests-style`** puts it in
every project: only what is printed changes (`echo "  PASS  ..."` becomes `ui_pass "..."`, `echo "### title"` a section, the last line a summary);
the checks themselves, `FAILS` and the exit status are not touched, and it can be run again (after editing `ui.sh`) without changing anything else.
`ARGS=--check` only lists the projects that are not in it; every project is in it, `ft_script` included. A new project: write its
`tests/setup.sh` and scripts as the others, run `make tests-style`, and it is in.

**The Makefile, checked the same way everywhere.** Each project's `tests/` starts with the same preliminary checks (`tests/makefile.sh`, from
`scripts/tests/makefile_checks.sh`; `make tests-style` installs it, a new project gets it too): `all`, `clean`, `fclean` and `re` are rules;
every compilation uses `-Wall -Wextra -Werror`; `make` builds a program or a library; a second `make` rewrites nothing and runs no compiler; touching
a source file (and a header named in a `.d` file) rebuilds it; `clean` removes the objects and keeps the program; `fclean` removes both; `re`
builds again from nothing; `make bonus` builds and does not relink. It does not know the names of your program or your objects: it lists the files
of the project before and after `make` and works out what was built. It leaves the project built as it found it (and the `test_out/` folders the
tests need back), and `MAKEFILE_CHECKS=0` turns it off. Not added where `make` builds no program (`born2beroot`, `netpractice`) or is a Docker
stack whose `make fclean` would delete volumes (`inception`, `ft_transcendence`); `ft_script`, `libft`, `ft_printf` and `get_next_line` have their own.

**Projects with a window (`fract-ol`, `cub3d`, `scop`, `ft_ality`).** Their checks drive an X11 window with `xdotool`, which a Mac does not have, so on
macOS `bash tests/mandatory.sh` (and the runner, and `make tests`) runs `make docker-mandatory` for you (`NO_DOCKER_ON_MAC=1` to not). The windows
appear in **XQuartz** when it is installed, running and allowing the container (`xhost +localhost`); `make docker-mandatory XQUARTZ=0` skips it. When
it is missing or does not answer, the container starts a virtual display **inside the same container**, no other image or container, and serves it as a
web page (noVNC) at http://localhost:6080/vnc.html, which opens in your browser by itself. Without Docker nothing on a Mac can host those windows:
XQuartz is the only X server, and the virtual one (Xvfb) comes with it.

```sh
make tests                    # every project: make re (+ make bonus when there is a bonus), tests/mandatory.sh, then tests/bonus.sh when there is one
make tests ONLY="libft nm"    # only these (ONLY=cpp-modules for the C++ modules, whose tests are tests/ex*.sh, run in order as the mandatory step)
make tests ARGS=-v            # with everything the tests print, as it happens (--no-build: use what is built; --list: what would run)
cd projects && ./run-tests.sh push_swap     # the same script, from the projects folder (`make tests-style` makes the link)
make tests ARGS=--compare ONLY=libft          # each project natively, by docker run and in make docker-shell, and where they differ (see below)
```

**Native, `docker run` and `docker shell`: `--compare`.** `./run-tests.sh --compare [project ...]` (or `make tests ARGS=--compare`) runs each project three
times and shows **each run in full**, exactly what the scripts print when you run them in the folder (`-q` for the summary only):
1. **natively**, on this machine;
2. **`docker run`**: `make docker-build`, then `make docker-mandatory` / `docker-bonus`, which run `bash tests/mandatory.sh` in the image, with no terminal;
3. **`docker shell`**: the project's own `make docker-shell`, with `bash tests/mandatory.sh` typed in the shell it opens when its prompt appears, as you would by hand
   (`scripts/tests/shell_run.py`, on a real terminal, with the image's `~/.bashrc` and its display). The tests that depend on a terminal (`ft_script`, `ft_select`,
   `minishell`...) can behave differently here than under `docker run`, which is why it is a run of its own. `--no-shell` skips it.

The logs are kept apart (`.test-logs/native/`, `docker/` and `shell/`), and compared **check by check** (`scripts/tests/compare_runs.py`: checks are matched by their
text, numbers, timings and paths ignored): native against `docker run`, then `docker run` against `docker shell`. For each project and step it says how many checks each
side ran and failed, lists every check that **passes on one side and fails on the other** (`DIFFERENT  native PASS / docker run FAIL: ...`), the ones one side skips and the
other runs, the checks that exist on one side only (leaks on macOS, valgrind on Linux...), and a side that ran but produced nothing. The exit status is the number of
runs that failed plus the number of differences. A project without Docker rules (or without a `docker-shell` rule) is not compared on that side. Needs Docker, so run it
from your own terminal.

For each project it prints one line per step (`build`, `mandatory`, `bonus`) with the number of checks that passed, failed and were skipped,
the failed checks right under it, and at the end a table with one line per project and a verdict. The full output of every step is kept in
`projects/.test-logs/<project>/<step>.log`. It runs on **this computer**, natively: what needs Linux (valgrind, a display, the Docker stack of
`inception`) shows as failed or skipped here exactly as when you run it by hand; run `make docker-mandatory` in the project for the Linux run.
A step that takes more than `TEST_TIMEOUT` seconds (900) is stopped and reported as a timeout. The exit status is the number of projects with
a failure.

## The include style: `make include-style`

A project with an `include/core/` keeps its constants, enums and libraries there, and the headers are tied together in one way, the same in all of
them:

```
include/
├── project.h                  the main header: includes only core/project_structs.h
└── core/
    ├── project_libs.h         the libraries (libft, mlx, system headers)
    ├── project_defines.h      the constants
    ├── project_enums.h        the enums
    └── project_structs.h      includes libs, defines and enums, then declares the structs
```

So a `.c` file includes the main header and gets everything; nothing includes `core/` on its own. (A header of `include/` may include what it needs from
`core/`: in the C++ modules each header compiles on its own, and a test checks it.) A C++ module has classes and no structs, so there its main header
includes `core/libs.hpp` first and then `core/defines.hpp` and `core/enums.hpp` when they exist; `webserv`, which has `structs.hpp`, follows the C rule.

`make include-style` checks all of it in every project (59 `include/` folders today, 0 problems) and lists each violation with the file and the
header it should include instead; it exits with 1 if there is one, so it can run in a review.

## SSH troubleshooting

The status bar shows `ssh: N key(s)` when the container can use your agent, or `ssh: ⚠ not ready` with the reason
on hover (and in the Clone dialog). On your computer: `ssh-add -l` must list a key that can read the repository; `make ssh` loads them.
Still stuck? This shows what the container sees:

```sh
docker compose run --rm --entrypoint sh web -c 'id; ls -l /run/host-services/; ssh-add -l'
```

A failed clone now says what the container's ssh did: when GitHub refuses the sign-in, the app tries once more (a server can
answer differently from one connection to the next), then shows the fingerprints of the keys the agent offered and whether GitHub
accepted none of them, knew one but got no signature from the agent, or signed you in as an account that cannot read the
repository. Compare the fingerprints with https://github.com/settings/keys (`ssh-keygen -lf ~/.ssh/<name>.pub` prints yours). To see
the same from the container by hand:

```sh
docker compose run --rm --entrypoint sh web -c 'ssh -vT -o BatchMode=yes git@github.com 2>&1 | grep -E "Offering|accepts|Authenticated|Hi |denied"'
```

`make` mounts your `$SSH_AUTH_SOCK` on Linux and Docker Desktop's `/run/host-services/ssh-auth.sock` on macOS
(`SSH_AGENT_MOUNT` overrides it). Running `docker compose` by hand skips that: use `make`, or export `SSH_AGENT_MOUNT`.

## Project layout

Like the C projects in `projects/`: a `src/` with its mains at the root and one folder per feature, folders grouped by what the code
does, small files and small functions, classes with one job. `tests/infra/test_conventions.py` enforces it (no file over 250 lines, no
function over 40, no folder with a single module, no folder that holds both modules and folders).

```
src/
  verdict_server.py       main of the review app (the `web` container)
  terminal_server.py      main of the terminal service (claude's saved report, the subject PDFs, the headless review)
  editor_launcher.py      main of the terminal container: the editor (VS Code in the browser) and the service
  sandbox_server.py       main of the sandbox that builds and runs the code under review
  subject_scraper.py      main of the subject scraper (`make samples`)
  scraper_server.py       main of the scraper service (the `scraper` container): the same scraper, behind a small REST API
  verdict/                the review
    app/ api/             the composition root (Container), the FastAPI app, and one router per REST resource
    sessions/ library/    the session and its store; the subject library, the Norm, the PDFs of a review
    projects/ runs/       which repository a review is about; ▶ Run checks (pull, work copy, checks, verdict)
    documents/            verdict.md in the project, Progress.md
    claude_review/        merging claude's report, the prompts for claude
    ai_review/            the API-backed AI review (jobs, runner)
    health/ gateways/     the environment check; the clients of the sandbox and of the terminal service
    subjects/ checks/     the rules read from a subject PDF; the checks (one class per rule kind)
    repository/ reports/  git (clone, pull, submodules); the verdict and its sections, the improvements
    reviews/              the AI backends, claude's report block, the digest, the prompts
  terminal/               the terminal service (settings, api, claude, report, subjects, projects) and the editor launcher
  sandbox/                the command runner (standard library only: display, request, execution, service)
  scraper/                the subject scraper (core, plan, site, storage, cli), what is missing (inventory), the download job (jobs),
                          its REST service (server) and data/ (the project lists)
  shared/                 what several features agree on (constants, the environment self-test)
  extension/              the Verdict extension of the editor, in TypeScript (compiled to out/)
docker/
  web/  sandbox/  terminal/  scraper/     one folder per image: its Dockerfile and its Dockerfile.dockerignore (an allow-list)
                                (+ compose.github.yml, compose.ssh.yml and compose.apple.yml: the opt-in overlays of docker-compose.yml;
                                the last one is added by `make` itself on a Mac)
scripts/
  apple/  container/  conventions/  cursus/  env/  llm/  norminette/  pdf/  ssh/     scripts, one folder per purpose
tests/                    mirrors src/ (verdict/<area>, terminal, sandbox, scraper, shared, extension), plus infra/
docker-compose.yml        the main file: builds and wires all the images. Makefile: build, run, clean, samples, ...
```

The web app is a REST API (the Verdict extension is its only client): `GET /api/health`, `GET /api/environment`, `GET /api/library`,
`POST /api/library/{track}/subjects`, `GET /api/library/plan`, `POST /api/library/downloads`, `GET|DELETE /api/library/downloads/current`,
`POST /api/library/reorganizations` (the subject downloads, proxied to the scraper container), `GET /api/projects`, `POST|GET|DELETE /api/sessions[/{id}]`,
`POST /api/sessions/{id}/subjects`, `DELETE .../subjects/{name}`, `GET .../subjects/{name}/pages/{n}.png`, `PUT .../repo`,
`POST .../runs`, `PUT .../claude-review`, `POST|DELETE .../ai-review`, `GET .../prompts/review|fix`, `PUT .../progress`,
`GET .../verdict.md` (the interactive documentation of FastAPI is not served). The terminal service has its own small internal API
(`/sessions/{sid}/report`, `/sessions/{sid}/subjects`, `/environment`, `/reviews`, `/health`), reachable only with the shared token;
the scraper container has one too (`/plan`, `/downloads`, `/downloads/current`, `/reorganizations`, `/health`) that only the web app can call.

## How it works

1. **Subject parsing** (`src/verdict/subjects/spec`): no LLM. The field tables (`Program Name`, `Files to Submit`,
   `Makefile`, `External Function`, …) are parsed structurally; the shared "general rules" prose is matched
   against known rules; every other requirement-looking sentence is kept as a *manual review* item.
2. **Checks** (`src/verdict/checks/`): file presence, Makefile rules, compile flags, build, relinking,
   `make clean/fclean/re`, norminette, authorized functions (`nm`), C++ bans, a crash smoke test and a
   valgrind run. Anything that builds or runs the repo goes through the `sandbox` container, which has no
   network, no capabilities and a read-only root filesystem.
   **Submodules.** The sandbox has no network on purpose, but many projects keep their libs (libft, ft_printf, MiniLibX) as
   submodules that the Makefile downloads. So before the build the app downloads them into the disposable copy, at the commits the
   project records: over https without credentials (or, for github.com, through your ssh-agent when the repository is private),
   only from github.com, gitlab.com, bitbucket.org, codeberg.org and the project's own host, at most 10 and two levels deep (never an
   `ext::` address, a path or an option). What lives in a submodule belongs to another repository, so it is not part of the project's
   own files (no Norm, no function check, no required-files look at it). A build that still fails *because it needed the network*, or
   because a submodule it needs is missing, is not called ❌ Lacking: it goes under **⚠️ Second look** with the reason and what was
   tried, since only a build with a network can settle it (`git submodule update --init` and `make` in Claude or a terminal).
   **File presence follows what the subject allows about structure.** A list such as ft_printf's
   `Makefile, *.h, */*.h, *.c, */*.c` means "at the root *or* in a subfolder", so `*.c` and `*/*.c` are one requirement and
   either place satisfies it (a project that keeps everything at the root is fine). A required file that exists but not where the
   list says (`libft.h` found as `includes/libft.h`) is not called missing: it goes under **⚠️ Second look**, naming where it is,
   because only the subject's wording (and a human, or claude) can say whether that layout is allowed. Only a file found
   nowhere (vendored folders such as minilibx do not count) is **❌ Lacking**.
   **The subject's text counts, not only its tables.** Many subjects give their files only in sentences or lists, so those become
   **Required files named in the subject** too, but only under strict conditions: an obligation (*must, have to, required,
   expected to, should*) that names a concrete file or folder, never a condition ("if you use OCaml…"), an example, something
   optional or forbidden, or a bonus. What is read: "you must submit a Makefile" (also "turn in", "provide", "use", "A Makefile
   is required"), "a `signature.txt` file at the root of your repository", "a file called `author`", "a header named
   `libftpp.hpp`", the top-level items of a list introduced as the mandatory files ("The following files are mandatory": never
   the *Optional but Recommended* one), the chapter about turning the work in, and a listing of the expected layout
   (`$> ls -alR`, or `$> ls`). The README keeps its own check, and what a table already asks for is not asked twice.
   Three details: "**at the root**" is taken literally (a file found elsewhere then fails, instead of being a second look); a
   name that only appears in an **example layout** (inception's `ls -alR`, boot2root's `ls`) is a hint: if missing it is a
   **⚠️ Second look**, never Lacking; and a "Files to Submit" cell that says "all at the root of the repository" now enforces it.
   On the library this gives 20 subjects a check they never had (for example `ft_ping`, `ft_nmap`, `strace`, `nm`, `h42n42`,
   `born2beroot`'s and `leaffliction`'s `signature.txt`, `ft_select`'s `author`, `libftpp`'s headers); a test pins the exact
   result for every subject, so a parser change that adds or drops one shows up for review. Since the rules are read again from
   the PDFs at every **Run Checks**, an existing review gets them without adding the subject again.
3. **Verdict**: until claude's review is merged it follows the two lists of `verdict.md` for the mandatory part. `FAIL` when
   anything is under **❌ Lacking** (whatever else there is), `PASS WITH ISSUES` when nothing is lacking but something is
   under **⚠️ Second look** (warnings, requirements nobody or claude could not settle),
   `PASS` when both lists are empty. Bonus results are reported separately and never fail the verdict.
   **After claude's merge, claude has the final say**: its decision is the result (`ready to pass` is `PASS`, `pass with
   reservations` is `PASS WITH ISSUES`, `do not pass` is `FAIL`), even when the lists alone would say something else. The Verdict
   window and `verdict.md` then read "decided by Claude", give its reason and say what the lists alone would have said, so you
   can see the disagreement. A report without a verdict in it decides nothing: the lists do.
4. **Every Run Checks starts from nothing.** The server first throws away what claude saved for the last run (it is not
   collected), forgets claude's review and the AI review, deletes the `verdict.md` it wrote into the project (a `verdict.md`
   of your own, without this app's marker, is never touched), and runs a `git pull` (fast-forward only) in the project, so the
   checks look at what is on GitHub now. A pull that cannot be done (no remote, no network, local changes in the way) is
   reported in the status bar (`git pull skipped: …`) and the checks run anyway. In the page, claude's tab, the verdict window,
   the open files and diffs are closed, the search is cleared, and the explorer and Source Control are read again; the subject PDFs
   and the terminals stay. A terminal opened
   before the run can never bring its old report back. Close and reopen Claude after the run to review the new state.

## Limits

- The smoke tests run each program with a few generic arguments. They catch crashes and obvious leaks,
  not wrong behaviour. Per-project functional tests (sorting correctness for push_swap, etc.) are not written yet.
- born2beroot, netpractice, inception and ft_transcendence are not repository checks; their rules are listed for manual review.
- Dev: `uv sync && uv run pytest`. The sandbox-dependent checks are only fully exercised inside Docker, and the Verdict
  extension (`src/extension/`, TypeScript) only inside the editor. Its logic (the merge after every pass, the JSON view, the
  markdown buttons, the PDF viewer) is compiled with `tsc` and run in node against a fake editor by `tests/extension` (`uv run pytest`
  does it when node 20+ and the tooling are there); `make test-extension` installs the tooling (and the TextMate engine that checks the
  colours of the ignore files). Build it by hand with `cd src/extension && npm ci && npm run build`. How the real editor draws it is
  not covered: look at it once after changing the extension.

## Interface

The app is [OpenVSCode Server](https://github.com/gitpod-io/openvscode-server) (VS Code in the browser, the same version for
everyone: it is pinned and its checksum verified in `docker/terminal/Dockerfile`). It runs in the `terminal` container, opened on the
projects folder, so its terminals have claude and the whole toolchain. Everything VS Code does works: editing, Source Control,
search, splits, themes, keys, Settings.

**Verdict** (the shield in the activity bar, `src/extension/`) is the review:

| Where | What |
|---|---|
| Review view | the result, the checks grouped by status (a `file:line` opens the file at that line), the AI review; its title bar has **Run Checks**, **AI Review**, **Merge claude's Review** (only to force it: claude's reports are merged by themselves), **Open verdict.md**, **Open Project**, **Update Progress.md**, and in `…` **Fix Prompt**, **Clone a Repository**, **Refresh**, **Check the Environment** |
| Subjects view | the PDFs of this review: a click opens the PDF in a tab (**Open the Subject PDF**), **Add from the Library**, **Upload a PDF**, ✕ to remove one |
| Output panel | **Verdict: Checks** (what the run logged) and **Verdict: AI review** (each step of the AI review) |
| Status bar | the project under review, its commit and the result; a click opens the Review view |

Every action is also a command: ⇧⌘P / Ctrl+Shift+P, then type `Verdict:`.

### Reading files

- **Markdown opens as the page** (VS Code's own Markdown preview, set as the editor of `*.md`), styled like GitHub by the
  [Markdown Preview Github Styling](https://open-vsx.org/extension/bierner/markdown-preview-github-styles) extension of the list
  below, in its **dark** theme (`markdown-preview-github-styles.colorTheme` in `docker/terminal/editor-settings.json`; `light` or `auto` for
  the light page, and `markdown-preview-github-styles.darkTheme` set to `dark_dimmed` for a softer one). The title bar has a **`</>` Show Markdown Source** button, and the source has an **Open Markdown Page** button to go back
  (VS Code's own "Show Source" does not work when the page is the default, so these replace it). The same two are in the Command
  Palette; **View: Reopen Editor With…** also works.
- **JSON is shown pretty-printed.** A `.json` file saved on one line, or in very long lines, opens as `name (pretty).json`: indented, one
  value per line, with the JSON colours, folding and search. It is read-only and the file on disk is never changed (numbers
  and keys are printed exactly as they are in the file). The title bar has **Open the Raw JSON File** to edit it; a file that
  is shown raw and is hard to read has **Show Pretty JSON** to go back. A pretty view follows its file when it changes. A file that
  is readable already opens as usual; turn the whole thing off with the setting `verdict.json.prettyOnOpen`.
- **`.gitignore`, `.dockerignore` and the other `*ignore` files** (`.npmignore`, `.eslintignore`, `.prettierignore`, …) are coloured: comments,
  `!` negations, `*` `**` `?` wildcards, `[a-z]` classes, `\` escapes, `/`. (VS Code alone colours only the `#` comments of a `.gitignore`,
  and does not know `.dockerignore` at all.) **`.gitmodules`** is read as a properties file: sections, keys and values are coloured.
  The associations are in `docker/terminal/editor-settings.json` (`files.associations`).

### Languages

- **Colours** come with VS Code for the usual languages (C, C++, Python, JavaScript/TypeScript, Go, Rust, Java, PHP, Ruby, shell,
  Makefile, Dockerfile, SQL, HTML/CSS, XML, YAML, JSON, Markdown, Lua, Swift, C#, …). With **semantic highlighting** on, the
  language server of a language also colours functions, macros, parameters and types by what they are, not by how they look.
  `*.h` is read as C (VS Code assumes C++); `.env` files as properties.
- **Intelligence** (completion, hover, go to definition, errors as you type) comes from a language server, one per language, as
  extensions of the list below: **C / C++ / Objective-C** (clangd, installed in the image; it finds your headers through
  `compile_commands.json` if the project has one, otherwise through `-I. -Iinclude -Iincludes -Iinc`), **Python** (Pyright),
  **shell** (bash-language-server), **YAML**, **TOML**. JavaScript, TypeScript, JSON, HTML, CSS and Markdown are VS Code's own.
- **Any other language:** install its extension from the Extensions view (it is added to `config/extensions.txt` by itself).
  Colours work at once. Intelligence also needs the language's tools in the container, which holds the 42 toolchain (cc, c++, make,
  valgrind, norminette, node via VS Code): Go, Rust, Java and the like need their compiler or JDK added to `docker/terminal/Dockerfile`.
  Extensions that Microsoft publishes only on its own Marketplace are not available on Open VSX: *C/C++* (cpptools, replaced by
  clangd), *Pylance* (replaced by Pyright) and *C# Dev Kit* among them. So "every language, exactly like VS Code" is not literally
  possible; what is possible is the same experience wherever an Open VSX extension and its tools exist.

### Extensions

Extensions come from [Open VSX](https://open-vsx.org) (the Microsoft Marketplace is not open to other editors; almost every
popular extension is published on both). `config/extensions.txt` is their list:

- at every start, each one listed and not yet installed is installed, so a new machine (or `make fclean`) gets them back without
  you looking for them again;
- an extension you install in the editor is **added to the list by itself**, one you uninstall is taken off (within ~10 seconds);
- edit the file by hand too: one id (`publisher.name`, as on the extension's page) per line, `#` starts a comment.

[Git Graph](https://open-vsx.org/extension/mhutchie/git-graph) and the GitHub styles for the Markdown page are listed by default. Rainbow brackets need no extension: they are
VS Code's own bracket pair colours, on by default (`editor.bracketPairColorization`), with indent guides for the bracket pair
under the cursor. The classic *Rainbow Brackets* extension is not on Open VSX.

The installed extensions and your settings live in the `claude-home` volume (`~/.openvscode-server`), so they survive a restart;
the defaults this app starts with are in `docker/terminal/editor-settings.json` (what you change in Settings wins over them).

### Workspace Trust

The first time, VS Code asks whether you trust the authors of the files in `/projects`. **No** (Restricted Mode) is the safe
answer for someone else's project: VS Code then runs no task, debugger or workspace setting from it, and some extensions are
off. Verdict works in both modes (it never runs the project's code itself). **Yes** enables everything; you can change it later
from the shield in the status bar.
