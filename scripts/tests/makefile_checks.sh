#!/bin/bash
# The preliminary checks of a project's Makefile, the same in every project (the ones ft_script's tests do, without its names): what `make` builds, what
# `clean` and `fclean` remove, that `re` rebuilds, that nothing is relinked, and the flags. Sourced by tests/setup.sh; a project's tests/mandatory.sh (the first
# exercise of a C++ module) calls `makefile_checks` once, before its own checks. Needs ui.sh and the project's check(); it finds the project folder by itself.
#
# It does not know the name of the program: it lists the files of the project (but .git, test_out and tests) after `make fclean`, after `make`, and compares.
# What is new and an executable, a library (.a .so .dylib) or a link to one is the PRODUCT; the rest, intermediates (.o .d, a build/ folder...). So it works for
# a C program, a C++ module, a library, and what a Rust or Haskell Makefile builds. At the end the project is built again as it was found (make, and make bonus
# when the Makefile has that rule). MAKEFILE_CHECKS=0 turns it off (a slow project). A file the Makefile brings in that is not built from the project's
# sources (the attachment of a subject) goes in tests/makefile.ignore, one name per line, and is left out of these checks. Edit scripts/tests/makefile_checks.sh, not the copies.

MF_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)     # the project: the folder above tests/

mf_mtime() { if [ "$(uname -s)" = Darwin ]; then stat -f %m "$1"; else stat -c %Y "$1"; fi; }

mf_snapshot() { # every file and link of the project but .git, test_out and tests, sorted
	(cd "$MF_ROOT" && find . \( -path ./.git -o -path ./test_out -o -path ./tests -o -name .git -o -name node_modules \) -prune -o \( -type f -o -type l \) -print | sort)
}

mf_is_product() { # $1 = path: a program, a library, or a link to one
	case $1 in
	*/target/* | */build/* | */dist* | */.stack-work/* | */.cabal/*) return 1 ;;
	*.a | *.so | *.so.* | *.dylib) return 0 ;;
	*.o | *.d | *.hi | *.dyn_o | *.dyn_hi) return 1 ;;
	esac
	[ -L "$MF_ROOT/$1" ] && return 0
	[ -x "$MF_ROOT/$1" ]
}

mf_primary() { # $1 = the commands of `make -n` from nothing, $2 = the products: the ones the Makefile links (-o name, ar rcs name); all when none is named
	local named f out=""
	named=$(printf '%s\n' "$1" | grep -oE -- ' -o [^ ]+|(^|[ ;&])ar [a-zA-Z]+ [^ ]+' | awk '{print $NF}' | grep -vE '\.(o|d)$' | sed 's|.*/||')
	for f in $2; do printf '%s\n' "$named" | grep -qxF -- "${f##*/}" && out="$out $f"; done
	printf '%s' "${out:-$2}"
}

mf_keep_dirs() { (cd "$MF_ROOT/test_out" 2>/dev/null && find . -type d) ; }   # the folders the tests' setup made: a fclean may remove them

mf_restore_dirs() { # $1 = the list from mf_keep_dirs
	local d
	mkdir -p "$MF_ROOT/test_out"
	for d in $1; do mkdir -p "$MF_ROOT/test_out/$d"; done
}

mf_ignored() { # $1 = path: a file the project's tests/makefile.ignore names (one name or glob per line, # for comments), given and not built from its sources
	local pattern
	[ -f "$MF_ROOT/tests/makefile.ignore" ] || return 1
	while IFS= read -r pattern; do
		pattern=${pattern%%#*}
		pattern=$(printf '%s' "$pattern" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')
		[ -n "$pattern" ] || continue
		case ${1#./} in $pattern | */$pattern) return 0 ;; esac
	done <"$MF_ROOT/tests/makefile.ignore"
	return 1
}

mf_rule() { (cd "$MF_ROOT" && make -n "$1" >/dev/null 2>&1); }

mf_stamp() { # "path mtime" for each product of $1 (a list of paths)
	local f
	for f in $1; do [ -e "$MF_ROOT/$f" ] && printf '%s %s\n' "$f" "$(mf_mtime "$MF_ROOT/$f")"; done
}

makefile_checks() {
	if [ "${MAKEFILE_CHECKS:-1}" = 0 ]; then
		ui_skip "the Makefile checks are turned off (MAKEFILE_CHECKS=0)"
		return 0
	fi
	local log before after new products="" objects="" f has_bonus=0 stamp1 stamp2 rule left src hdr cmds compiles bad primary
	kept=$(mf_keep_dirs)
	log=$(mktemp "${TMPDIR:-/tmp}/makefile-checks.XXXXXX")     # (not in test_out/: a clean or fclean removes it)
	cd "$MF_ROOT" || return 1
	ui_section "Makefile rules"
	for rule in all clean fclean re; do
		mf_rule "$rule"
		check $? "make $rule is a rule of the Makefile"
	done
	mf_rule bonus && has_bonus=1

	make fclean >>"$log" 2>&1
	before=$(mf_snapshot)
	cmds=$(make -n 2>&1)
	compiles=$(printf '%s\n' "$cmds" | grep -E '(^|[ /])(cc|gcc|g\+\+|c\+\+|clang|clang\+\+) .* -c ')
	if [ -n "$compiles" ]; then
		bad=$(printf '%s\n' "$compiles" | awk '!/-Wall/ || !/-Wextra/ || !/-Werror/' | head -1)
		check $([ -z "$bad" ]; echo $?) "every compilation uses -Wall -Wextra -Werror${bad:+ (not: $(printf '%s' "$bad" | cut -c1-90))}"
	fi

	make >>"$log" 2>&1
	check $? "make builds the project (log: $log)"
	after=$(mf_snapshot)
	new=$(comm -13 <(printf '%s\n' "$before") <(printf '%s\n' "$after"))
	for f in $new; do
		mf_ignored "$f" && continue
		if mf_is_product "$f"; then products="$products $f"; else objects="$objects $f"; fi
	done
	if [ -z "$products" ]; then
		ui_skip "make builds no program or library here: clean, fclean and relink are not checked"
		make >>"$log" 2>&1
		return 0
	fi
	primary=$(mf_primary "$cmds" "$products")
	check 0 "make produces: $(printf '%s ' $products | sed 's|\./||g')"

	# no relink: a second make touches nothing and has nothing to run
	stamp1=$(mf_stamp "$products")
	sleep 1
	make >>"$log" 2>&1
	stamp2=$(mf_stamp "$products")
	check $([ "$stamp1" = "$stamp2" ]; echo $?) "make again does not relink: the program is not rewritten"
	check $(! make -n 2>&1 | grep -qE '(^|[ /])(cc|gcc|g\+\+|c\+\+|clang|clang\+\+|ar|ranlib|cargo|ghc|go) '; echo $?) "make again has nothing to build (make -n runs no compiler)"

	# a changed source, or a changed header, rebuilds what depends on it
	# a source the default build compiles (named in its compile commands), and a header it depends on (named in a .d file)
	src=$(printf '%s\n' "$compiles" | grep -oE '[^ ]+\.(c|cpp)( |$)' | grep -vE '^\.?/?(tests|libs|eval_helper|cpp_utils)/' | head -1 | tr -d ' ')
	hdr=""
	for f in $objects; do
		case $f in *.d) hdr=$(grep -hoE '[^ ]*include/[^ ]+\.(h|hpp)' "$MF_ROOT/$f" 2>/dev/null | grep -vE '/(core|classes|libs)/' | head -1); [ -z "$hdr" ] || break ;; esac
	done
	for f in "$src" "$hdr"; do
		[ -n "$f" ] && [ -f "$MF_ROOT/$f" ] || continue
		stamp1=$(mf_stamp "$products")
		sleep 1
		touch "$MF_ROOT/$f"
		make >>"$log" 2>&1
		stamp2=$(mf_stamp "$products")
		check $([ "$stamp1" != "$stamp2" ]; echo $?) "touching $f rebuilds the program"
	done

	# clean: the intermediates go, the program stays
	make clean >>"$log" 2>&1
	left=""
	for f in $objects; do case $f in *.o) [ -e "$f" ] && left="$left $f" ;; esac; done
	check $([ -z "$left" ]; echo $?) "make clean removes the object files${left:+ (still there:$(printf '%s ' $left | cut -c1-80))}"
	left=""
	for f in $primary; do [ -e "$f" ] || left="$left $f"; done
	check $([ -z "$left" ]; echo $?) "make clean keeps the program${left:+ (gone:$left)}"

	# fclean: everything make built goes
	make fclean >>"$log" 2>&1
	left=""
	for f in $products; do [ -e "$f" ] && left="$left $f"; done
	check $([ -z "$left" ]; echo $?) "make fclean removes the program${left:+ (still there:$left)}"
	left=""
	for f in $objects; do case $f in *.o) [ -e "$f" ] && left="$left $f" ;; esac; done
	check $([ -z "$left" ]; echo $?) "make fclean removes the object files${left:+ (still there:$(printf '%s ' $left | cut -c1-80))}"

	# re: it builds again from nothing
	make re >>"$log" 2>&1
	left=""
	for f in $products; do [ -e "$f" ] || left="$left $f"; done
	check $([ -z "$left" ]; echo $?) "make re builds the program again${left:+ (missing:$left)}"

	# the bonus rule: it builds, and it does not relink either
	if [ "$has_bonus" -eq 1 ]; then
		before=$(mf_snapshot)
		make bonus >>"$log" 2>&1
		check $? "make bonus builds"
		new=$(comm -13 <(printf '%s\n' "$before") <(mf_snapshot))
		stamp1=$(mf_stamp "$(for f in $new; do mf_is_product "$f" && echo "$f"; done)")
		sleep 1
		make bonus >>"$log" 2>&1
		stamp2=$(mf_stamp "$(for f in $new; do mf_is_product "$f" && echo "$f"; done)")
		check $([ "$stamp1" = "$stamp2" ]; echo $?) "make bonus again does not relink"
	fi

	# the project is left built as the runner (make re, make bonus) found it; the log is kept only when something went wrong
	make >>"$log" 2>&1
	[ "$has_bonus" -eq 0 ] || make bonus >>"$log" 2>&1
	mf_restore_dirs "$kept"                           # (a fclean removes test_out/, which the tests' setup created before)
	return 0
}
