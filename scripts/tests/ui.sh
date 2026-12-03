#!/bin/bash
# The look of the tests, the same in every project (the style of ft_script's tests): the platform, a header per section, PASS in green,
# FAIL in red, SKIP in yellow, and a summary with a clear verdict. Sourced by tests/setup.sh, which a project's tests/mandatory.sh and
# tests/bonus.sh (or the tests/exNN.sh of a C++ module) source in turn; it prints the platform line once, when it is sourced.
#
#   ui_pass "text"            a check that passed        ui_section "title"    a header
#   ui_fail "text"            a check that failed        ui_summary part fails [text]   the summary; the script then exits with `fails`
#   ui_skip "text"            a check that could not run
#
# It only prints: counting the failures and the exit status stay with the project's own check() (FAILS), as they always were.
# Colours: on a terminal, or when FORCE_COLOR=1 (the runner sets it); never when NO_COLOR is set.
# This file is copied into every project's tests/ folder by `make tests-style` (scripts/tests/restyle.py): edit scripts/tests/ui.sh, not the copies.

[ -z "${UI_LOADED:-}" ] || return 0 2>/dev/null || exit 0
UI_LOADED=1
UI_PASSED=0
UI_SKIPPED=0

if [ -z "${NO_COLOR:-}" ] && { [ -t 1 ] || [ "${FORCE_COLOR:-}" = 1 ]; }; then
	UI_GRN=$'\033[0;32m' UI_RED=$'\033[0;31m' UI_YEL=$'\033[1;33m' UI_CYN=$'\033[0;36m' UI_WHT=$'\033[1;37m' UI_DIM=$'\033[2m' UI_NC=$'\033[0m'
else
	UI_GRN= UI_RED= UI_YEL= UI_CYN= UI_WHT= UI_DIM= UI_NC=
fi

ui_platform() { # "Darwin arm64 (macOS 15.1)", "Linux x86_64 (Debian GNU/Linux 12, in Docker)"
	local os arch detail=
	os=$(uname -s)
	arch=$(uname -m)
	if [ "$os" = Darwin ]; then
		detail="macOS $(sw_vers -productVersion 2>/dev/null)"
	elif [ -r /etc/os-release ]; then
		detail=$(. /etc/os-release 2>/dev/null && printf '%s' "${PRETTY_NAME:-}")
	fi
	[ ! -e /.dockerenv ] || detail="${detail:+$detail, }in Docker"
	printf '%s %s%s' "$os" "$arch" "${detail:+ ($detail)}"
}

UI_PROJECT=$(basename "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)")
UI_PART=$(basename "${0:-tests}" .sh)
UI_PLATFORM=$(ui_platform)

# norminette with a time limit (NORMINETTE_TIMEOUT seconds, 30 by default): on some files it never answers (dr-quine's Grace.c), and one hung check
# must not stall a whole run. A timeout is a failure of that check, with a line saying so. Defined only when norminette is installed, so that
# `command -v norminette` keeps telling the truth.
if NORMINETTE_BIN=$(type -P norminette 2>/dev/null) && [ -n "$NORMINETTE_BIN" ]; then
	norminette() {
		local status
		perl -e 'alarm shift; exec @ARGV' "${NORMINETTE_TIMEOUT:-30}" "$NORMINETTE_BIN" "$@"
		status=$?
		[ "$status" -ne 142 ] || echo "norminette did not answer within ${NORMINETTE_TIMEOUT:-30} s on: $*" >&2
		return "$status"
	}
fi

ui_pass() { printf '  %sPASS%s  %s\n' "$UI_GRN" "$UI_NC" "$1"; UI_PASSED=$((UI_PASSED + 1)); }
ui_fail() { printf '  %sFAIL%s  %s\n' "$UI_RED" "$UI_NC" "$1"; }
ui_skip() { printf '  %sSKIP%s  %s\n' "$UI_YEL" "$UI_NC" "$1"; UI_SKIPPED=$((UI_SKIPPED + 1)); }
ui_section() { printf '\n%s── %s ──%s\n' "$UI_CYN" "$1" "$UI_NC"; }

# ui_summary part fails [text]: the verdict. The last line stays the plain "### part: N failed check(s)" the tests always ended with.
ui_summary() {
	local part=$1 fails=$2 text=${3:-}
	printf '\n%s── Summary: %s · %s · %s ──%s\n' "$UI_CYN" "$UI_PROJECT" "$part" "$UI_PLATFORM" "$UI_NC"
	printf '  %sPassed:%s %d   %sFailed:%s %d   %sSkipped:%s %d%s\n' "$UI_GRN" "$UI_NC" "$UI_PASSED" "$UI_RED" "$UI_NC" "$fails" \
		"$UI_YEL" "$UI_NC" "$UI_SKIPPED" "${text:+   $UI_DIM($text)$UI_NC}"
	if [ "$fails" -eq 0 ]; then
		printf '  %s✔ ALL OK%s  %s %s\n' "$UI_GRN" "$UI_NC" "$UI_PROJECT" "$part"
	else
		printf '  %s✘ %d FAILED%s  %s %s\n' "$UI_RED" "$fails" "$UI_NC" "$UI_PROJECT" "$part"
	fi
	printf '%s### %s: %d failed check(s)%s\n' "$UI_DIM" "$part" "$fails" "$UI_NC"
}

printf '%s▶ %s · %s%s on %s%s%s%s\n' "$UI_WHT" "$UI_PROJECT" "$UI_PART" "$UI_NC" "$UI_CYN" "$UI_PLATFORM" "$UI_NC" ""
