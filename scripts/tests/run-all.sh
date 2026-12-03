#!/bin/bash
# Runs the tests of every project, one after the other, and tells at a glance what passed and what did not.
#
# For each project: `make re`, and `make bonus` when it has a bonus; then tests/mandatory.sh (a C++ module: its tests/ex*.sh), and
# then tests/bonus.sh when there is one. On this computer, natively: a project whose tests need Linux says so by failing, the
# same as when you run them by hand. Every step's full output is kept in .test-logs/<project>/<step>.log (next to this script's
# projects), and the failed checks are shown right after the step; the table at the end has one line per project.
#
#   ./run-tests.sh                       every project
#   ./run-tests.sh libft push_swap       only these (`cpp-modules` or `cpp03` for the C++ modules)
#   ./run-tests.sh -v ft_ls              everything the tests print, as it happens
#   ./run-tests.sh --no-build ft_ls      without make re / make bonus: use what is built
#   ./run-tests.sh --list                what would be run
#   ./run-tests.sh --docker libft        on Linux instead: each project's own `make docker-build`, then `make docker-mandatory`
#                                        (`docker-test` for the C++ modules...) and `make docker-bonus`, in the project's Docker image
#   ./run-tests.sh --compare libft       three runs of the same tests, for each project: here (natively); `make docker-mandatory` / `docker-bonus`
#                                        (docker run, no terminal); and `make docker-shell` with `bash tests/mandatory.sh` typed in it, as by hand
#                                        (a real terminal, the image's ~/.bashrc: scripts/tests/shell_run.py); then a check-by-check comparison that
#                                        says where they differ (scripts/tests/compare_runs.py). --no-shell: only the first two
#                                        (each run is shown in full, as if you ran ./tests/mandatory.sh in the folder: -q for the summary only)
#   ./run-tests.sh --tsv results.tsv     also write one line per step (project, step, status, passed, failed, skipped), to compare two runs
#
# Exit status: the number of projects with a failure (at most 255). TEST_TIMEOUT (900) is the seconds a step may take.
# Lives in the repository as scripts/tests/run-all.sh; `make tests` runs it, and projects/run-tests.sh is a link to it.

set -u
HERE=$(cd "$(dirname "$0")" && pwd)                        # (where it is started from: projects/ for the link)
SELF=$0
while [ -L "$SELF" ]; do                                   # the real script, where its helpers (compare_runs.py) are
	target=$(readlink "$SELF")
	case $target in /*) SELF=$target ;; *) SELF=$(dirname "$SELF")/$target ;; esac
done
SCRIPTS_DIR=$(cd "$(dirname "$SELF")" && pwd)
if [ -n "${PROJECTS_DIR:-}" ]; then
	ROOT=$(cd "$PROJECTS_DIR" && pwd) || exit 2
elif [ "$(basename "$HERE")" = projects ]; then
	ROOT=$HERE
else
	ROOT=$(cd "$HERE/../../projects" 2>/dev/null && pwd) || { echo "no projects folder: set PROJECTS_DIR" >&2; exit 2; }
fi
LOGS=${TEST_LOGS:-$ROOT/.test-logs}
TIMEOUT=${TEST_TIMEOUT:-900}
VERBOSE=0
QUIET=0
BUILD=1
LIST=0
DOCKER=0
SHELLMODE=0
WITH_SHELL=1
COMPARE=0
TSV=
ONLY=()

while [ $# -gt 0 ]; do
	case $1 in
	-v | --verbose) VERBOSE=1 ;;
	--no-build) BUILD=0 ;;
	--list) LIST=1 ;;
	--docker) DOCKER=1 ;;
	--compare) COMPARE=1; VERBOSE=1 ;;
	-q | --quiet) QUIET=1 ;;
	--no-shell) WITH_SHELL=0 ;;
	--tsv) shift; TSV=${1:-} ;;
	-h | --help) sed -n '2,/^# Lives in/p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
	-*) echo "unknown option $1 (see --help)" >&2; exit 2 ;;
	*) ONLY+=("${1%/}") ;;
	esac
	shift
done

[ $QUIET -eq 0 ] || VERBOSE=0

if [ -z "${NO_COLOR:-}" ] && { [ -t 1 ] || [ "${FORCE_COLOR:-}" = 1 ]; }; then
	GRN=$'\033[0;32m' RED=$'\033[0;31m' YEL=$'\033[1;33m' CYN=$'\033[0;36m' WHT=$'\033[1;37m' DIM=$'\033[2m' NC=$'\033[0m'
	export FORCE_COLOR=1
else
	GRN= RED= YEL= CYN= WHT= DIM= NC=
fi

platform() {
	local os detail=
	[ $DOCKER -eq 0 ] || { printf 'Linux (Docker, debian)'; return; }
	os="$(uname -s) $(uname -m)"
	if [ "$(uname -s)" = Darwin ]; then detail="macOS $(sw_vers -productVersion 2>/dev/null)"
	elif [ -r /etc/os-release ]; then detail=$(. /etc/os-release 2>/dev/null && printf '%s' "${PRETTY_NAME:-}"); fi
	[ ! -e /.dockerenv ] || detail="${detail:+$detail, }in Docker"
	printf '%s%s' "$os" "${detail:+ ($detail)}"
}

strip() { sed -E $'s/\x1b\\[[0-9;]*m//g'; }
with_timeout() { perl -e 'alarm shift; exec @ARGV' "$TIMEOUT" "$@"; }

# The projects: every folder of ROOT that has a .git or a Makefile; a folder that has neither but holds some (cpp-modules) stands for them.
projects() {
	local d m
	for d in "$ROOT"/*/; do
		d=${d%/}
		if [ -e "$d/.git" ] || [ -f "$d/Makefile" ]; then
			basename "$d"
		else
			for m in "$d"/*/; do
				m=${m%/}
				{ [ -e "$m/.git" ] || [ -f "$m/Makefile" ]; } && echo "$(basename "$d")/$(basename "$m")"
			done
		fi
	done
}

wanted() { # $1 = project path
	local n
	[ ${#ONLY[@]} -gt 0 ] || return 0
	for n in "${ONLY[@]}"; do
		case $1 in "$n" | "$n"/* | */"$n") return 0 ;; esac
	done
	return 1
}

# run_step dir log script...: runs the scripts in dir (each as `bash script`), all output to log (and the screen with -v).
# Sets STEP_RC (0 = every script exited 0), STEP_PASS, STEP_FAIL, STEP_SKIP, STEP_SECS.
run_step() {
	local dir=$1 log=$2 script rc
	shift 2
	: >"$log"
	STEP_RC=0
	SECONDS=0
	for script in "$@"; do
		local cmd=(bash "$script")
		case $script in
		make:*) cmd=(make "${script#make:}") ;;
		shell:*) cmd=(python3 -I "$SCRIPTS_DIR/shell_run.py" "${script#shell:}") ;;       # make docker-shell, then the script typed in it
		esac
		if [ $VERBOSE -eq 1 ]; then
			(cd "$dir" && with_timeout "${cmd[@]}") 2>&1 | tee -a "$log"
			rc=${PIPESTATUS[0]}
		else
			(cd "$dir" && with_timeout "${cmd[@]}") >>"$log" 2>&1
			rc=$?
		fi
		[ "$rc" -eq 0 ] || STEP_RC=$rc
	done
	STEP_SECS=$SECONDS
	STEP_PASS=$(strip <"$log" | grep -cE '^ +PASS ')
	STEP_FAIL=$(strip <"$log" | grep -cE '^ +FAIL ')
	STEP_SKIP=$(strip <"$log" | grep -cE '^ +SKIP ')
}

# What a step looked like, for the line after it and the cell of the table.
verdict() { # sets V_TEXT (plain) and V_COLOR
	if [ "$STEP_RC" -eq 142 ]; then V_TEXT="✘ timeout (${TIMEOUT}s)"; V_COLOR=$RED
	elif [ "$STEP_RC" -ne 0 ] || [ "$STEP_FAIL" -gt 0 ]; then
		V_TEXT="✘ $((STEP_FAIL > 0 ? STEP_FAIL : 1)) failed"; V_COLOR=$RED
	else V_TEXT="✔ $STEP_PASS ok"; V_COLOR=$GRN; fi
	[ "$STEP_SKIP" -eq 0 ] || V_TEXT="$V_TEXT, $STEP_SKIP skipped"
}

record() { # project step: one line of the --tsv file
	[ -z "$TSV" ] || printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$STEP_RC" "$STEP_PASS" "$STEP_FAIL" "$STEP_SKIP" >>"$TSV"
}

show_step() { # $1 = name
	verdict
	printf '  %-10s %s%s%s %s(%d passed, %d failed, %d skipped, %ds)%s\n' "$1" "$V_COLOR" "$V_TEXT" "$NC" "$DIM" "$STEP_PASS" "$STEP_FAIL" "$STEP_SKIP" "$STEP_SECS" "$NC"
	[ $VERBOSE -eq 1 ] && return 0
	if [ "$STEP_FAIL" -gt 0 ]; then
		strip <"$2" | grep -E '^ +FAIL ' | head -12 | sed "s/^ *FAIL */      ${RED}✘${NC} /"
		[ "$STEP_FAIL" -le 12 ] || printf '      %s... and %d more: %s%s\n' "$DIM" $((STEP_FAIL - 12)) "$2" "$NC"
	elif [ "$STEP_RC" -ne 0 ]; then
		strip <"$2" | tail -n 5 | sed "s/^/      ${RED}|${NC} /"
	fi
}

CELLS=()
BAD=0
OKS=0
NONE=0

cell() { # text color: padded to 22 columns (the colour codes must not count)
	printf '%s%-22s%s' "$2" "$1" "$NC"
}

add_row() { # project build mandatory bonus   (each "text|color")
	local row="" f
	printf -v row "%-${ROW_W:-24}s" "$1${ROW_TAG:-}"
	for f in "$2" "$3" "$4"; do row="$row $(cell "${f%|*}" "${f#*|}")"; done
	CELLS+=("$row")
}

run_project() {
	local rel=$1 dir=$ROOT/$1 log="$LOGS/$1" mand=() bonus=() has_bonus=0 build_cell mand_cell bonus_cell failed=0 f
	printf '\n%s▶ %s%s\n' "$WHT" "$rel" "$NC"
	if [ ! -d "$dir/tests" ]; then
		printf '  %sno tests/ folder%s\n' "$YEL" "$NC"
		add_row "$rel" "—|$DIM" "no tests|$YEL" "—|$DIM"
		NONE=$((NONE + 1))
		return
	fi
	mkdir -p "$log"
	if [ -f "$dir/tests/mandatory.sh" ]; then mand=(tests/mandatory.sh)
	else for f in "$dir"/tests/ex*.sh "$dir"/tests/brain.sh; do [ -f "$f" ] && mand+=("tests/$(basename "$f")"); done; fi
	[ -f "$dir/tests/bonus.sh" ] && bonus=(tests/bonus.sh)
	if [ ${#bonus[@]} -gt 0 ] || grep -qE '^bonus:' "$dir"/Makefile "$dir"/mk/*.mk 2>/dev/null; then has_bonus=1; fi
	build_cell="—|$DIM"
	if [ $DOCKER -eq 1 ]; then
		# on Linux: the project's own docker rules (the image builds the project and holds the tests)
		local rules; rules=$(grep -hoE '^docker-[a-z0-9_-]+:' "$dir"/Makefile "$dir"/mk/*.mk 2>/dev/null | tr -d ':')
		if ! printf '%s\n' "$rules" | grep -qx docker-build; then
			printf '  %sno docker-build rule: not run on Linux%s\n' "$YEL" "$NC"
			add_row "$rel" "no Docker|$YEL" "—|$DIM" "—|$DIM"
			NONE=$((NONE + 1))
			return
		fi
		mand=(); bonus=()
		if printf '%s\n' "$rules" | grep -qx docker-mandatory; then mand=(make:docker-mandatory)
		elif printf '%s\n' "$rules" | grep -qx docker-test; then mand=(make:docker-test); fi
		[ -z "${mand[0]:-}" ] || [ ! -f "$dir/tests/bonus.sh" ] || ! printf '%s\n' "$rules" | grep -qx docker-bonus || bonus=(make:docker-bonus)
		if [ $SHELLMODE -eq 1 ]; then
			if ! printf '%s\n' "$rules" | grep -qx docker-shell; then
				printf '  %sno docker-shell rule: not run in the Docker shell%s\n' "$YEL" "$NC"
				add_row "$rel" "no shell|$YEL" "—|$DIM" "—|$DIM"
				NONE=$((NONE + 1))
				return
			fi
			mand=(); bonus=()
			if [ -f "$dir/tests/mandatory.sh" ]; then mand=(shell:tests/mandatory.sh)
			else for f in "$dir"/tests/ex*.sh "$dir"/tests/brain.sh; do [ -f "$f" ] && mand+=("shell:tests/$(basename "$f")"); done; fi
			[ ! -f "$dir/tests/bonus.sh" ] || bonus=(shell:tests/bonus.sh)
		fi
		(cd "$dir" && with_timeout make docker-build) >"$log/build.log" 2>&1
		if [ $? -eq 0 ]; then
			printf '  %-10s %s✔ make docker-build%s%s\n' build "$GRN" "$NC" "$([ $SHELLMODE -eq 1 ] && printf ', then bash tests/... typed in make docker-shell')"
			build_cell="✔|$GRN"
		else
			printf '  %-10s %s✘ the image did not build%s %s(%s)%s\n' build "$RED" "$NC" "$DIM" "$log/build.log" "$NC"
			tail -n 6 "$log/build.log" | strip | sed "s/^/      ${RED}|${NC} /"
			add_row "$rel" "✘ build failed|$RED" "not run|$YEL" "not run|$YEL"
			BAD=$((BAD + 1))
			return
		fi
	elif [ $BUILD -eq 1 ] && [ -f "$dir/Makefile" ] && compose_file=$(find "$dir" -maxdepth 2 \( -name 'docker-compose*.y*ml' -o -name 'compose*.y*ml' \) -not -path '*/libs/*' -not -path '*/.git/*' 2>/dev/null | head -1) && [ -n "$compose_file" ]; then
		# a Docker Compose stack (inception, ft_transcendence): its `make re` runs `docker compose down -v`, which deletes the data of the
		# containers (volumes) and the images. The tests of such a project do not need it built here: it is not run.
		printf '  %-10s %sskipped: %s is a Docker Compose stack, and its make re would delete its volumes and images%s\n' build "$YEL" "$(basename "$compose_file")" "$NC"
		build_cell="skipped|$YEL"
	elif [ $BUILD -eq 1 ] && [ -f "$dir/Makefile" ]; then
		(cd "$dir" && with_timeout make re && { [ $has_bonus -eq 0 ] || with_timeout make bonus; }) >"$log/build.log" 2>&1
		if [ $? -eq 0 ]; then
			printf '  %-10s %s✔ make re%s%s%s\n' build "$GRN" "$([ $has_bonus -eq 1 ] && echo ' && make bonus')" "$NC" ""
			build_cell="✔|$GRN"
		else
			printf '  %-10s %s✘ the build failed%s %s(%s)%s\n' build "$RED" "$NC" "$DIM" "$log/build.log" "$NC"
			tail -n 6 "$log/build.log" | strip | sed "s/^/      ${RED}|${NC} /"
			add_row "$rel" "✘ build failed|$RED" "not run|$YEL" "not run|$YEL"
			BAD=$((BAD + 1))
			return
		fi
	fi
	mand_cell="—|$DIM"
	if [ ${#mand[@]} -gt 0 ]; then
		run_step "$dir" "$log/mandatory.log" "${mand[@]}"
		show_step mandatory "$log/mandatory.log"
		record "$rel" mandatory
		verdict
		mand_cell="$V_TEXT|$V_COLOR"
		{ [ "$STEP_RC" -ne 0 ] || [ "$STEP_FAIL" -gt 0 ]; } && failed=1
	else
		printf '  %s%-10s no tests/mandatory.sh%s\n' "$YEL" mandatory "$NC"
		mand_cell="none|$YEL"
	fi
	bonus_cell="—|$DIM"
	if [ ${#bonus[@]} -gt 0 ]; then
		# (tests/mandatory.sh runs make fclean: the bonus program has to be built again)
		[ $BUILD -eq 0 ] || [ $DOCKER -eq 1 ] || [ "${build_cell%|*}" = skipped ] || (cd "$dir" && with_timeout make bonus) >>"$log/build.log" 2>&1
		run_step "$dir" "$log/bonus.log" "${bonus[@]}"
		show_step bonus "$log/bonus.log"
		record "$rel" bonus
		verdict
		bonus_cell="$V_TEXT|$V_COLOR"
		{ [ "$STEP_RC" -ne 0 ] || [ "$STEP_FAIL" -gt 0 ]; } && failed=1
	fi
	add_row "$rel" "$build_cell" "$mand_cell" "$bonus_cell"
	if [ $failed -eq 1 ]; then BAD=$((BAD + 1)); else OKS=$((OKS + 1)); fi
}

LIST_ALL=$(projects | sort)
if [ $LIST -eq 1 ]; then
	for p in $LIST_ALL; do wanted "$p" && echo "$p"; done
	exit 0
fi

if [ $COMPARE -eq 1 ]; then
	COMPARE_LOGS=$LOGS
	ROW_W=38
	printf '%s▶ Tests of %s: natively on %s%s%s, by docker run (Linux)%s\n' "$WHT" "$ROOT" "$CYN" "$(uname -s) $(uname -m)" "$WHT" "$NC"
	[ $WITH_SHELL -eq 0 ] || printf '%s  and typed in make docker-shell, as by hand (a real terminal)%s\n' "$WHT" "$NC"
	DONE=()
	for p in $LIST_ALL; do
		wanted "$p" || continue
		DOCKER=0; SHELLMODE=0; LOGS=$COMPARE_LOGS/native; ROW_TAG=" [native]"; run_project "$p"
		DOCKER=1; SHELLMODE=0; LOGS=$COMPARE_LOGS/docker; ROW_TAG=" [docker run]"; run_project "$p"
		if [ $WITH_SHELL -eq 1 ]; then
			DOCKER=1; SHELLMODE=1; LOGS=$COMPARE_LOGS/shell; ROW_TAG=" [docker shell]"; run_project "$p"
			for f in "$COMPARE_LOGS/shell/$p"/*.log; do [ -f "$f" ] && tr -d '\r' <"$f" >"$f.tmp" && mv "$f.tmp" "$f"; done   # (a terminal ends its lines in \r\n)
		fi
		DONE+=("$p")
	done
	LOGS=$COMPARE_LOGS
	printf '\n%s══ Results · native and Docker ══%s\n' "$CYN" "$NC"
	printf "%s%-${ROW_W}s %-22s %-22s %-22s%s\n" "$WHT" project build mandatory bonus "$NC"
	for row in "${CELLS[@]:-}"; do [ -z "$row" ] || printf '%s\n' "$row"; done
	DIFFS=0
	if [ ${#DONE[@]} -gt 0 ]; then
		if [ -f "$SCRIPTS_DIR/compare_runs.py" ]; then
			python3 -I "$SCRIPTS_DIR/compare_runs.py" "native=$COMPARE_LOGS/native" "docker run=$COMPARE_LOGS/docker" "${DONE[@]}" || DIFFS=$?
			if [ $WITH_SHELL -eq 1 ]; then
				python3 -I "$SCRIPTS_DIR/compare_runs.py" "docker run=$COMPARE_LOGS/docker" "docker shell=$COMPARE_LOGS/shell" "${DONE[@]}" || DIFFS=$((DIFFS + $?))
			fi
		else
			printf '%s✘ cannot compare: %s/compare_runs.py is missing%s\n' "$RED" "$SCRIPTS_DIR" "$NC" >&2
			DIFFS=0
			COMPARE_BROKEN=1
		fi
	fi
	printf '\n'
	if [ -n "${COMPARE_BROKEN:-}" ]; then
		printf '%s✘ the comparison could not run (see above): the two runs above are not compared.%s\n' "$RED" "$NC"
		BAD=$((BAD + 1))
	elif [ $BAD -eq 0 ] && [ $DIFFS -eq 0 ]; then
		printf '%s✔ ALL OK%s  native, docker run and docker shell agree, %d run(s) passed.  %sLogs: %s{native,docker,shell}%s\n' "$GRN" "$NC" "$OKS" "$DIM" "$LOGS/" "$NC"
	else
		printf '%s✘%s %d run(s) failed, %d difference(s) between the runs.  %sLogs: %s{native,docker,shell}%s\n' "$RED" "$NC" "$BAD" "$DIFFS" "$DIM" "$LOGS/" "$NC"
	fi
	BAD=$((BAD + DIFFS))
	[ $BAD -le 255 ] || BAD=255
	exit $BAD
fi

printf '%s▶ Tests of %s on %s%s%s\n' "$WHT" "$ROOT" "$CYN" "$(platform)" "$NC"
for p in $LIST_ALL; do
	wanted "$p" || continue
	run_project "$p"
done

printf '\n%s══ Results · %s ══%s\n' "$CYN" "$(platform)" "$NC"
printf '%s%-24s %-22s %-22s %-22s%s\n' "$WHT" project build mandatory bonus "$NC"
for row in "${CELLS[@]:-}"; do [ -z "$row" ] || printf '%s\n' "$row"; done
printf '\n'
if [ $BAD -eq 0 ]; then
	printf '%s✔ ALL OK%s  %d project(s) passed, %d without tests.  %sLogs: %s%s\n' "$GRN" "$NC" "$OKS" "$NONE" "$DIM" "$LOGS" "$NC"
else
	printf '%s✘ %d project(s) FAILED%s, %d passed, %d without tests.  %sLogs: %s%s\n' "$RED" "$BAD" "$NC" "$OKS" "$NONE" "$DIM" "$LOGS" "$NC"
fi
[ $BAD -le 255 ] || BAD=255
exit $BAD
