#!/bin/sh
# Maintains the 42Cursus repo: one submodule per project, grouped by track like samples/ (common-core, post-common-core, rncp).
# GitHub is the only copy. Nothing of 42Cursus is kept on this machine: each command clones it from GitHub into a temporary folder,
# works there, pushes the result and deletes the folder. The projects are never cloned either: a submodule is a project's URL plus
# the commit it is at, and the newest commit of a project is read from GitHub (git ls-remote).
#   init                    create the GitHub repo (and its first commit) if it does not exist yet; safe to run again
#   sort [name=track ...]   add every git repo of the projects folder as a submodule under its track's folder, then push; a
#                           folder that only holds git repos (cpp-modules/cpp00 ...) keeps that folder: common-core/cpp-modules/cpp00
#   update                  move every submodule to the newest commit of its own repository, then push
#   push [name ...]         push the projects (all of the projects folder, or the ones named) to their own GitHub repos
#   refresh [name ...]      pull the projects (all of the projects folder, or the ones named) from their own GitHub repos, and move
#                           their own submodules to the commit each project records
#   save [name ...]         commit what is not committed in the projects (all, or the ones named; one commit each, message in
#                           CURSUS_MESSAGE, "Update" by default), then push them as `push` does. The repositories nested in a project
#                           (libft inside push_swap, ...) are committed and pushed first, the innermost first, so that the project
#                           records their new commits. `make update` is save + update.
# The track comes from the subject PDFs in samples/: a project named like a PDF (libft -> libft.pdf) goes in that PDF's
# folder. A project with any other name needs name=track (e.g. ft_transcendence=common-core).
# A submodule holds what a project's GitHub repo has, not your local folder: run `push` first so that `sort` and `update` see your
# latest work.
# Settings (environment): CURSUS_REPO (Rodolfo9898/42Cursus), CURSUS_URL (git@github.com:<CURSUS_REPO>.git), CURSUS_VISIBILITY
# (private or public), PROJECTS_DIR (./projects), CURSUS_MESSAGE (the commit message of save), CURSUS_DRY_RUN (1: do everything except
# committing, pushing, pulling and creating).
root=$(cd "$(dirname "$0")/../.." && pwd)     # (scripts/cursus/cursus.sh: the repository is two folders up)
cd "$root" || exit 1
repo=${CURSUS_REPO:-Rodolfo9898/42Cursus}
cursus_url=${CURSUS_URL:-git@github.com:$repo.git}
visibility=${CURSUS_VISIBILITY:-private}
projects=${PROJECTS_DIR:-./projects}
tracks="common-core post-common-core rncp"
overrides=
# The URLs come from repositories other people wrote: no `ext::` (it runs a command) and nothing else exotic.
export GIT_ALLOW_PROTOCOL=${GIT_ALLOW_PROTOCOL:-file:git:http:https:ssh}
dry=0
[ "${CURSUS_DRY_RUN:-}" = 1 ] && dry=1

tmp=
cleanup() { if [ -n "$tmp" ]; then rm -rf "$tmp"; fi; }
trap cleanup EXIT
trap 'exit 130' INT TERM

die() { echo "cursus: $*" >&2; exit 1; }

# "Ft_Printf", "ft-printf" and "ft_printf.pdf" all compare equal.
key() { printf '%s' "$1" | tr 'A-Z' 'a-z' | tr -cd 'a-z0-9'; }

# Prints the track of project $1: an explicit name=track first, then the folder of the subject PDF with that name.
track_of() {
    k=$(key "$1")
    for o in $overrides; do
        [ "$(key "${o%%=*}")" = "$k" ] && { echo "${o#*=}"; return 0; }
    done
    for t in $tracks; do
        for pdf in samples/$t/* samples/$t/*/*; do      # (a PDF is at the top of its track, or in the folder of its series)
            [ -f "$pdf" ] || continue
            [ "$(key "$(basename "$pdf" .pdf)")" = "$k" ] && { echo "$t"; return 0; }
        done
    done
    return 1
}

# Prints the commit at the tip of the repository at URL $1 (its default branch, or branch $2), read from GitHub without cloning it.
newest() {
    case $1 in -*) return 1 ;; esac
    if [ -n "$2" ]; then ref="refs/heads/$2"; else ref=HEAD; fi
    git ls-remote "$1" "$ref" 2>/dev/null | cut -f1 | head -n 1
}

# Clones 42Cursus from GitHub into a temporary folder ($work). Its projects are not checked out: they are not needed.
clone_cursus() {
    command -v git >/dev/null || die "git is not installed"
    if ! out=$(git ls-remote "$cursus_url" HEAD 2>&1); then
        die "cannot reach $cursus_url: $(printf '%s' "$out" | tail -n 1) (does it exist? run: make cursus; is your ssh key loaded?)"
    fi
    [ -n "$out" ] || die "$repo has no commits yet: run: make cursus"
    tmp=$(mktemp -d "${TMPDIR:-/tmp}/cursus.XXXXXX") || exit 1
    work=$tmp/42Cursus
    git clone -q "$cursus_url" "$work" || die "could not clone $cursus_url"
}

# Pushes what was committed in $work to GitHub.
publish() {
    if [ "$dry" -eq 1 ]; then
        echo "cursus: dry run, nothing pushed ($1)"
        return 0
    fi
    git -C "$work" push -q origin HEAD || die "could not push to $repo (did something else push meanwhile? run it again; or the ssh key?)"
    echo "cursus: pushed to $repo ($1)"
}

# Prints setting $2 (url, branch) of the submodule that lives at path $1, from the .gitmodules of $work.
module_setting() {
    git -C "$work" config -f .gitmodules --name-only --get-regexp '^submodule\..*\.path$' 2>/dev/null | while IFS= read -r setting; do
        [ "$(git -C "$work" config -f .gitmodules --get "$setting")" = "$1" ] || continue
        name=${setting#submodule.}
        git -C "$work" config -f .gitmodules --get "submodule.${name%.path}.$2"
        break
    done
}

init() {
    command -v git >/dev/null || die "git is not installed"
    case $visibility in private|public) ;; *) die "CURSUS_VISIBILITY must be private or public" ;; esac
    if out=$(git ls-remote "$cursus_url" HEAD 2>/dev/null); then
        if [ -n "$out" ]; then
            echo "cursus: $repo is ready on GitHub"
            return 0
        fi
        echo "cursus: $repo exists on GitHub but is empty, adding its first commit"
    else
        if [ "$dry" -eq 1 ]; then
            echo "cursus: dry run, would create $repo ($visibility) on GitHub"
            return 0
        fi
        command -v gh >/dev/null || die "the GitHub CLI is needed to create $repo: brew install gh && gh auth login"
        gh auth status >/dev/null 2>&1 || die "the GitHub CLI is not logged in: gh auth login"
        if gh repo view "$repo" >/dev/null 2>&1; then
            die "$repo exists but $cursus_url cannot be read (is your ssh key loaded?)"
        fi
        gh repo create "$repo" "--$visibility" --description "My 42 projects, as submodules" || exit 1
    fi

    tmp=$(mktemp -d "${TMPDIR:-/tmp}/cursus.XXXXXX") || exit 1
    work=$tmp/42Cursus
    git init -q -b main "$work" || exit 1
    cat > "$work/README.md" <<EOF
# $(basename "$repo")

My 42 projects, one submodule each, grouped by track:

- \`common-core/\`
- \`post-common-core/\`
- \`rncp/\`

Clone everything with \`git clone --recurse-submodules git@github.com:$repo.git\`.
EOF
    git -C "$work" add README.md && git -C "$work" commit -q -m "Initial commit" || die "could not commit (git config user.name and user.email?)"
    git -C "$work" remote add origin "$cursus_url" || exit 1
    if [ "$dry" -eq 1 ]; then
        echo "cursus: dry run, nothing pushed (first commit)"
        return 0
    fi
    git -C "$work" push -q -u origin main || die "could not push the first commit to $repo"
    echo "cursus: $repo is ready ($visibility)"
}

# A group is a folder of the projects folder that is not a git repository itself but holds some (e.g. cpp-modules/ with cpp00/,
# cpp01/...). Prints the git repositories directly inside folder $1, one name per line.
group_members() {
    for c in "$1"/*/; do
        [ -e "$c/.git" ] && basename "$c"
    done
}

# Prints the track of group $1 (folder $2): an explicit name=track for the group first, then the track of the first of its
# repositories that has one (cpp-modules -> cpp00 -> common-core). Every repository of the group goes in that track.
group_track() {
    k=$(key "$1")
    for o in $overrides; do
        [ "$(key "${o%%=*}")" = "$k" ] && { echo "${o#*=}"; return 0; }
    done
    for m in $(group_members "$2"); do
        track_of "$m" && return 0
    done
    track_of "$1"
}

# Adds the repository at folder $1, shown as $2, as the submodule at path $3 of $work. Counts in added, failed and names.
add_one() {
    repo_dir=$1 label=$2 dest=$3
    url=$(git -C "$repo_dir" remote get-url origin 2>/dev/null) || { echo "skip $label: no origin remote, a submodule needs a URL"; return 0; }
    if [ -n "$(git -C "$work" ls-files -s -- ":(literal)$dest")" ]; then
        echo "ok   $label: already in ${dest%/*}/"; return 0
    fi

    # The submodule is the commit GitHub has, so local work that was not pushed is not in it.
    ahead=$(git -C "$repo_dir" rev-list --count '@{u}..HEAD' 2>/dev/null)
    if [ "${ahead:-0}" -gt 0 ] || [ -n "$(git -C "$repo_dir" status --porcelain 2>/dev/null)" ]; then
        echo "warn $label: unpushed commits or uncommitted changes; the submodule will only have what GitHub has (make cursus-push)"
    fi
    sha=$(newest "$url")
    if [ -z "$sha" ]; then
        echo "fail $label: could not read $url (network, the ssh key, or the repository has no commits)" >&2
        failed=$((failed + 1)); return 0
    fi
    git -C "$work" config -f .gitmodules "submodule.$dest.path" "$dest" &&
        git -C "$work" config -f .gitmodules "submodule.$dest.url" "$url" &&
        git -C "$work" update-index --add --cacheinfo 160000 "$sha" "$dest" || { echo "fail $label: could not add it" >&2; failed=$((failed + 1)); return 0; }
    echo "add  $label -> ${dest%/*}/ ($(printf '%.7s' "$sha"))"
    added=$((added + 1))
    names="$names
$dest"
}

sort_projects() {
    [ -d "$projects" ] || die "no projects folder at $projects"
    clone_cursus
    added=0
    failed=0
    names=
    for p in "$projects"/*/; do
        [ -d "$p" ] || continue
        p=${p%/}
        name=$(basename "$p")
        if [ -e "$p/.git" ]; then
            git -C "$p" remote get-url origin >/dev/null 2>&1 || { echo "skip $name: no origin remote, a submodule needs a URL"; continue; }
            track=$(track_of "$name") || { echo "skip $name: no subject PDF with this name; run again with $name=<track>"; continue; }
            add_one "$p" "$name" "$track/$name"
            continue
        fi
        members=$(group_members "$p")
        [ -n "$members" ] || { echo "skip $name: not a git repository"; continue; }
        track=$(group_track "$name" "$p") || { echo "skip $name/: none of its projects has a subject PDF; run again with $name=<track>"; continue; }
        for m in $members; do
            add_one "$p/$m" "$name/$m" "$track/$name/$m"
        done
    done
    if [ "$added" -gt 0 ]; then
        git -C "$work" add .gitmodules || exit 1
        git -C "$work" commit -q -m "Add $added project(s)" -m "${names#?}" || die "could not commit (git config user.name and user.email?)"
        publish "$added project(s) added"
    else
        echo "cursus: nothing to add"
    fi
    [ "$failed" -eq 0 ] || die "$failed project(s) could not be added, see above"
}

# Moves every project (submodule) of 42Cursus to the newest commit of its own repository, then commits and pushes the new positions.
update_projects() {
    clone_cursus
    listing=$tmp/gitlinks
    # (the projects are the gitlinks of the index: unlike .gitmodules this keeps a folder name with a space in one piece)
    git -C "$work" -c core.quotepath=off ls-files -s 2>/dev/null | grep '^160000 ' | cut -f2- > "$listing"
    if [ ! -s "$listing" ]; then
        echo "cursus: no projects in $repo yet: run: make cursus-sort"
        return 0
    fi
    set --
    failed=0
    skipped=0
    kept=0
    while IFS= read -r path; do
        old=$(git -C "$work" rev-parse -q --verify "HEAD:$path" 2>/dev/null)
        url=$(module_setting "$path" url)
        [ -n "$url" ] || { echo "skip $path: .gitmodules has no URL for it"; skipped=$((skipped + 1)); continue; }
        new=$(newest "$url" "$(module_setting "$path" branch)")
        if [ -z "$new" ]; then
            echo "fail $path: could not read the newest commit of its origin (network, or the ssh key?)" >&2
            failed=$((failed + 1)); continue
        fi
        if [ "$new" = "$old" ]; then
            kept=$((kept + 1)); echo "ok   $path: already the newest ($(printf '%.7s' "$new"))"
        elif git -C "$work" update-index --cacheinfo 160000 "$new" "$path"; then
            echo "up   $path: $(printf '%.7s' "$old") -> $(printf '%.7s' "$new")"
            set -- "$@" "$path"
        else
            echo "fail $path: could not record the new commit" >&2; failed=$((failed + 1))
        fi
    done < "$listing"
    if [ $# -gt 0 ]; then
        git -C "$work" commit -q -m "Update $# project(s)" -m "$(printf '%s\n' "$@")" || die "could not commit (git config user.name and user.email?)"
        echo "cursus: committed the new position of $# project(s)"
        publish "$# project(s) updated"
    else
        echo "cursus: nothing to update"
    fi
    [ "$skipped" -eq 0 ] || echo "cursus: $skipped project(s) skipped, see above"
    [ "$failed" -eq 0 ] || die "$failed project(s) could not be updated, see above"
}

# Prints the projects the arguments name, one per line: every folder of the projects folder when there are none, a group (a folder of repositories, e.g. cpp-modules) standing
# for each of its repositories (cpp-modules/cpp00 ...). A name given can be a project, a group, or group/project.
select_projects() {
    [ -d "$projects" ] || die "no projects folder at $projects"
    if [ $# -eq 0 ]; then
        for p in "$projects"/*/; do [ -d "$p" ] && set -- "$@" "$(basename "$p")"; done
    else
        for n in "$@"; do
            case $n in */*/* | .* | */.* | /* | */ | "") die "'$n' is not a project name (the name of a folder in $projects)" ;; esac
            [ -d "$projects/$n" ] || die "no project '$n' in $projects"
        done
    fi
    for n in "$@"; do
        members=
        [ -e "$projects/$n/.git" ] || members=$(group_members "$projects/$n")
        if [ -n "$members" ]; then
            for m in $members; do printf '%s/%s\n' "$n" "$m"; done
        else
            printf '%s\n' "$n"
        fi
    done
}

tab=$(printf '\t')

# Prints the repositories nested in the repository at $1 (its submodules, theirs...), one per line as "<folder of the one that holds it><TAB>
# <path>", the deepest first: a nested repository is saved before the one that holds it, which then records its new commit.
nested_repos() {
    nr_level=$1
    nr_all=
    while [ -n "$nr_level" ]; do
        nr_next=
        while IFS= read -r nr_dir; do
            [ -n "$nr_dir" ] || continue
            nr_subs=$(git -C "$nr_dir" ls-files --stage 2>/dev/null | awk -F'\t' '$1 ~ /^160000 / { print $2 }')
            while IFS= read -r nr_sub; do
                [ -n "$nr_sub" ] && [ -e "$nr_dir/$nr_sub/.git" ] || continue
                nr_next="$nr_next$nr_dir/$nr_sub
"
                nr_all="$nr_dir$tab$nr_sub
$nr_all"
            done <<EOF
$nr_subs
EOF
        done <<EOF
$nr_level
EOF
        nr_level=$nr_next
    done
    printf '%s' "$nr_all"
}

# Prints the branch of its origin that the repository nested at path $2 of the repository $1 follows: the `branch` set for it in the
# .gitmodules of $1, else the default branch of its origin (main or master when that is not known). Prints nothing when it cannot tell.
follow_branch() {
    fb=$(git -C "$1" config -f .gitmodules --name-only --get-regexp '^submodule\..*\.path$' 2>/dev/null | while IFS= read -r setting; do
        [ "$(git -C "$1" config -f .gitmodules --get "$setting")" = "$2" ] || continue
        name=${setting#submodule.}
        git -C "$1" config -f .gitmodules --get "submodule.${name%.path}.branch"
        break
    done)
    [ "$fb" != . ] || fb=
    if [ -z "$fb" ]; then
        fb=$(git -C "$1/$2" symbolic-ref -q --short refs/remotes/origin/HEAD 2>/dev/null)
        fb=${fb#origin/}
    fi
    if [ -z "$fb" ]; then
        for b in main master; do
            if git -C "$1/$2" rev-parse -q --verify "refs/remotes/origin/$b" >/dev/null 2>&1; then fb=$b; break; fi
        done
    fi
    printf '%s' "$fb"
}

# Succeeds when every change listed in $3 (the lines of `git status --porcelain` of the repository at $1) is already what commit $2 has:
# the same content and the same mode, a file that is gone in both. Then the commit holds the work, and the changes are not needed.
already_upstream() {
    au_index=$tmp/index
    rm -f "$au_index"
    GIT_INDEX_FILE=$au_index git -C "$1" read-tree "$2" 2>/dev/null || return 1
    au_ok=0
    while IFS= read -r au_line; do
        [ -n "$au_line" ] || continue
        au_file=${au_line#???}
        case $au_file in *' -> '* | \"*) au_ok=1; break ;; esac           # (renames and quoted names: not worth guessing)
        case $au_line in '??'*) git -C "$1" cat-file -e "$2:$au_file" 2>/dev/null || { au_ok=1; break; } ;; esac
        GIT_INDEX_FILE=$au_index git -C "$1" diff --quiet -- "$au_file" || { au_ok=1; break; }
    done <<EOF
$3
EOF
    rm -f "$au_index"
    return $au_ok
}

# Registers as submodules the git repositories inside repository $1 (shown as $2) that git does not know: an untracked clone such as
# eval_helper/cpp_utils. `git add -A` would record it as an empty "embedded repository", which nobody can clone; `git submodule add`
# records it with its address (the one of its origin), like the helpers webserv has in eval_helper.
register_embedded() {
    re_failed=0
    re_list=$(git -C "$1" status --porcelain --untracked-files=all 2>/dev/null | sed -n 's|^?? \(.*\)/$|\1|p')
    while IFS= read -r re_sub; do
        [ -n "$re_sub" ] && [ -e "$1/$re_sub/.git" ] || continue
        re_url=$(git -C "$1/$re_sub" remote get-url origin 2>/dev/null)
        if [ -z "$re_url" ]; then
            echo "skip $2/$re_sub: is a git repository that git does not know, and it has no origin to record: not committed" >&2
            continue
        fi
        if [ -z "$(git -C "$1/$re_sub" branch -r --contains HEAD 2>/dev/null)" ]; then
            echo "skip $2/$re_sub: is a git repository that git does not know, at a commit GitHub does not have: push it from there first" >&2
            continue
        fi
        if [ "$dry" -eq 1 ]; then
            echo "dry  $2: would add $re_sub as a submodule ($re_url)"
        elif re_out=$(git -C "$1" submodule add -q "$re_url" "$re_sub" 2>&1 </dev/null); then
            echo "add  $2: $re_sub as a submodule ($re_url)"
        else
            echo "fail $2: could not add $re_sub as a submodule: $(printf '%s' "$re_out" | tail -n 1)" >&2
            re_failed=1
        fi
    done <<EOF
$re_list
EOF
    return $re_failed
}

# Brings the repository at $1 onto commit $2, which GitHub has and it has not (the same repository was pushed from another project):
# when its work is the same as that commit's (same tree) it just moves there; otherwise its own commits are rebased on it. A conflict
# leaves it exactly as it was (the rebase is aborted) and returns 1. Never forces anything.
catch_up() {
    if [ "$(git -C "$1" rev-parse 'HEAD^{tree}' 2>/dev/null)" = "$(git -C "$1" rev-parse "$2^{tree}" 2>/dev/null)" ]; then
        git -C "$1" reset -q --hard "$2" </dev/null 2>/dev/null
    else
        git -C "$1" rebase -q "$2" </dev/null >/dev/null 2>&1 || { git -C "$1" rebase --abort >/dev/null 2>&1; return 1; }
    fi
}

# Succeeds when the output $1 of a push says GitHub has commits the repository has not.
rejected() {
    case $1 in *"fetch first"* | *"non-fast-forward"* | *"Updates were rejected"* | *"rejected"*) return 0 ;; esac
    return 1
}

# Prints the owner of the GitHub address $1 (git@github.com:Rodolfo9898/libft.git, https://github.com/Rodolfo9898/libft -> Rodolfo9898).
owner_of() {
    ow_url=${1%/}
    ow_url=${ow_url%.git}
    ow_url=${ow_url%[/:]*}
    printf '%s' "${ow_url##*[/:]}"
}

# Pushes the commit a repository nested in a project is at ($1: its folder, $2: its name as shown, $3 and $4: the repository that holds
# it and its path there): the branch it is on, or, on a detached HEAD (how git leaves a submodule), the branch it follows. Never forced.
publish_nested() {
    if pn_branch=$(git -C "$1" symbolic-ref -q --short HEAD); then
        pn_where=$pn_branch
        if git -C "$1" rev-parse -q --verify '@{u}' >/dev/null 2>&1; then pn_args="push"; else pn_args="push -u origin $pn_branch"; fi
    else
        pn_where=$(follow_branch "$3" "$4")
        [ -n "$pn_where" ] || { echo "fail $2: not pushed: it is on no branch and I cannot tell which branch of its origin it follows" >&2; return 1; }
        pn_args="push origin HEAD:refs/heads/$pn_where"
    fi
    pn_note=
    pn_out=$(git -C "$1" $pn_args 2>&1 </dev/null) || {
        # GitHub has commits this copy has not (the same repository, pushed from another project): catch up with them, and push again
        if rejected "$pn_out" && git -C "$1" fetch -q origin 2>/dev/null </dev/null; then
            pn_up=refs/remotes/origin/$pn_where
            if catch_up "$1" "$pn_up"; then
                pn_note=" (after catching up with GitHub)"
                pn_out=$(git -C "$1" $pn_args 2>&1 </dev/null) && pn_out=
            fi
        fi
        [ -z "$pn_out" ] || pn_out="ERR$pn_out"
    }
    case $pn_out in
        ERR*) echo "fail $2: not pushed: $(printf '%s' "${pn_out#ERR}" | tail -n 1) (never forced; it could not be rebased on what GitHub has)" >&2; return 1 ;;
        *) echo "push $2: to $pn_where$pn_note" ;;
    esac
}

# Pushes the commits a repository nested in a project has made that GitHub does not have yet (a push that failed before, or a commit made by
# hand); on a detached HEAD only when no branch of its origin holds the commit. $1: its folder, $2: shown as, $3 and $4: holder and path.
publish_pending() {
    git -C "$1" remote get-url origin >/dev/null 2>&1 || return 0
    if git -C "$1" symbolic-ref -q HEAD >/dev/null 2>&1; then
        pp_ref=$(git -C "$1" rev-parse -q --verify '@{u}' 2>/dev/null)
    else
        [ -z "$(git -C "$1" branch -r --contains HEAD 2>/dev/null)" ] || return 0
        pp_branch=$(follow_branch "$3" "$4")
        pp_ref=
        [ -z "$pp_branch" ] || pp_ref=$(git -C "$1" rev-parse -q --verify "refs/remotes/origin/$pp_branch" 2>/dev/null)
    fi
    [ -n "$pp_ref" ] || return 0
    [ "$(git -C "$1" rev-list --count "$pp_ref..HEAD" 2>/dev/null)" -gt 0 ] 2>/dev/null || return 0
    if [ "$dry" -eq 1 ]; then
        echo "dry  $2: would push the commit(s) GitHub does not have"
        return 0
    fi
    publish_nested "$1" "$2" "$3" "$4"
}

# Commits what is not committed yet in the repository at $1 (shown as $2): everything `git add -A` sees, so new files that are not ignored
# too, in one commit with the message $message. $3 is 1 for a repository nested in a project ($4 and $5: the repository that holds it and its
# path there), which may be on a detached HEAD and is pushed here (a project itself is pushed by push_projects). A repository nested in it
# with changes of its own was saved before; one at a commit GitHub does not have is not recorded (nobody could clone the project), nor is a
# git repository that git does not know. A nested copy that is behind its origin, whose changes are all in the origin's newest commit
# already (the same repository, saved from another project), is moved to that commit instead. Returns 1 when something failed.
commit_repo() {
    cr_dir=$1; cr_label=$2; cr_nested=$3; cr_parent=$4; cr_path=$5
    [ -e "$cr_dir/.git" ] || return 0                       # (push says it: skip ... not a git repository)
    skips=
    subs=$(git -C "$cr_dir" ls-files --stage | awk -F'\t' '$1 ~ /^160000 / { print $2 }')
    while IFS= read -r sub; do
        [ -n "$sub" ] && [ -e "$cr_dir/$sub/.git" ] || continue
        if [ -n "$(git -C "$cr_dir/$sub" status --porcelain 2>/dev/null)" ]; then
            echo "note $cr_label/$sub: has uncommitted changes of its own, not committed here (they belong to its own project)"
        fi
        here=$(git -C "$cr_dir/$sub" rev-parse -q --verify HEAD 2>/dev/null)
        [ -n "$here" ] && [ "$here" != "$(git -C "$cr_dir" rev-parse -q --verify "HEAD:$sub" 2>/dev/null)" ] || continue
        if [ -z "$(git -C "$cr_dir/$sub" branch -r --contains "$here" 2>/dev/null)" ]; then
            echo "skip $cr_label/$sub: is at $(printf '%.7s' "$here"), a commit GitHub does not have: push it from there first, or $cr_label could not be cloned" >&2
            skips="$skips $sub"
        fi
    done <<EOF
$subs
EOF
    set -- .
    for sub in $skips; do set -- "$@" ":(exclude,literal)$sub"; done
    embedded=$(git -C "$cr_dir" status --porcelain --untracked-files=all -- "$@" 2>/dev/null | sed -n 's|^?? \(.*\)/$|\1|p')
    while IFS= read -r sub; do
        [ -n "$sub" ] && [ -e "$cr_dir/$sub/.git" ] || continue
        set -- "$@" ":(exclude,literal)$sub"                # (register_embedded said why, if it could not add it)
    done <<EOF
$embedded
EOF
    # New files that look like build output (objects/, build/, test_out/, gui_out/, *.o *.d *.a) are not committed, and are named: a project without a
    # .gitignore for them would push its compiled files (a tracked file of that kind, like a given brt0.o, is not concerned).
    built=$(git -C "$cr_dir" status --porcelain --untracked-files=all --ignore-submodules=dirty -- "$@" 2>/dev/null \
        | sed -n -E 's/^\?\? ([^"]*)$/\1/p' | grep -E '(^|/)(objects|objects_bonus|build|test_out|gui_out)/|\.(o|d|a)$')
    if [ -n "$built" ]; then
        built_count=$(printf '%s\n' "$built" | wc -l | tr -d ' ')
        echo "skip $cr_label: $built_count new build file(s) not committed ($(printf '%s\n' "$built" | head -n 2 | tr '\n' ' ')...): add them to .gitignore" >&2
        while IFS= read -r sub; do
            [ -z "$sub" ] || set -- "$@" ":(exclude,literal)$sub"
        done <<EOF
$built
EOF
    fi
    changes=$(git -C "$cr_dir" status --porcelain --untracked-files=all --ignore-submodules=dirty -- "$@" 2>/dev/null)
    if [ -z "$changes" ]; then
        [ "$cr_nested" -eq 0 ] || publish_pending "$cr_dir" "$cr_label" "$cr_parent" "$cr_path"
        return $?
    fi
    count=$(printf '%s\n' "$changes" | wc -l | tr -d ' ')
    shown=$(printf '%s\n' "$changes" | cut -c4- | head -n 5 | tr '\n' ' ')
    [ "$count" -le 5 ] || shown="$shown... and $((count - 5)) more"
    git -C "$cr_dir" remote get-url origin >/dev/null 2>&1 || { echo "skip $cr_label: $count uncommitted file(s), but no origin remote to push to: not committed"; return 0; }
    if [ "$cr_nested" -eq 0 ]; then
        git -C "$cr_dir" symbolic-ref -q HEAD >/dev/null 2>&1 || { echo "skip $cr_label: $count uncommitted file(s), but not on a branch (detached HEAD): not committed"; return 0; }
        # The same repository saved from another project (libft inside push_swap) was pushed first: if this project is behind it and its
        # changes are all in that commit already, committing them again would make a second commit that GitHub refuses. Move to it instead.
        if git -C "$cr_dir" fetch -q origin 2>/dev/null </dev/null; then
            cr_up=$(git -C "$cr_dir" rev-parse -q --verify '@{u}' 2>/dev/null)
            if [ -n "$cr_up" ] && [ "$(git -C "$cr_dir" rev-parse HEAD)" != "$cr_up" ] && git -C "$cr_dir" merge-base --is-ancestor HEAD "$cr_up" 2>/dev/null \
                && already_upstream "$cr_dir" "$cr_up" "$changes"; then
                if [ "$dry" -eq 1 ]; then
                    echo "dry  $cr_label: GitHub already has these $count change(s): would move to $(printf '%.7s' "$cr_up") instead of committing"
                else
                    git -C "$cr_dir" reset -q --hard "$cr_up" 2>/dev/null </dev/null || { echo "fail $cr_label: could not move to $(printf '%.7s' "$cr_up")" >&2; return 1; }
                    echo "move $cr_label: GitHub already has these $count change(s): moved to $(printf '%.7s' "$cr_up") instead of committing"
                fi
                return 0
            fi
        fi
    else
        git -C "$cr_dir" fetch -q origin 2>/dev/null </dev/null || { echo "fail $cr_label: could not fetch its origin (network, or the ssh key?): not committed" >&2; return 1; }
        if ! git -C "$cr_dir" symbolic-ref -q HEAD >/dev/null 2>&1; then              # a detached HEAD: it must be at what its branch has
            cr_branch=$(follow_branch "$cr_parent" "$cr_path")
            cr_tip=
            [ -z "$cr_branch" ] || cr_tip=$(git -C "$cr_dir" rev-parse -q --verify "refs/remotes/origin/$cr_branch" 2>/dev/null)
            [ -n "$cr_tip" ] || { echo "fail $cr_label: is on no branch and I cannot tell which branch of its origin it follows (set \`branch\` for it in .gitmodules): not committed" >&2; return 1; }
            if [ "$(git -C "$cr_dir" rev-parse HEAD)" != "$cr_tip" ]; then
                if git -C "$cr_dir" merge-base --is-ancestor HEAD "$cr_tip" 2>/dev/null && already_upstream "$cr_dir" "$cr_tip" "$changes"; then
                    if [ "$dry" -eq 1 ]; then
                        echo "dry  $cr_label: GitHub already has these $count change(s): would move to $(printf '%.7s' "$cr_tip") instead of committing"
                    else
                        git -C "$cr_dir" checkout -q -f --detach "$cr_tip" 2>/dev/null </dev/null || { echo "fail $cr_label: could not move to $(printf '%.7s' "$cr_tip")" >&2; return 1; }
                        echo "move $cr_label: GitHub already has these $count change(s): moved to $(printf '%.7s' "$cr_tip") instead of committing"
                    fi
                    return 0
                fi
                if git -C "$cr_dir" merge-base --is-ancestor HEAD "$cr_tip" 2>/dev/null; then
                    # behind, with changes of its own: put them on the newest commit (they stay if that cannot be done cleanly)
                    if [ "$dry" -eq 1 ]; then
                        echo "dry  $cr_label: is behind $cr_branch: would carry its $count change(s) to $(printf '%.7s' "$cr_tip") and commit them"
                    else
                        cr_orig=$(git -C "$cr_dir" rev-parse HEAD)
                        if git -C "$cr_dir" stash push -u -q </dev/null >/dev/null 2>&1 && git -C "$cr_dir" checkout -q --detach "$cr_tip" </dev/null 2>/dev/null \
                            && git -C "$cr_dir" stash pop -q </dev/null >/dev/null 2>&1; then
                            echo "move $cr_label: was behind $cr_branch: moved to $(printf '%.7s' "$cr_tip") with its changes"
                            changes=$(git -C "$cr_dir" status --porcelain --untracked-files=all --ignore-submodules=dirty -- "$@" 2>/dev/null)
                            [ -n "$changes" ] || return 0                                  # (the newest commit had them already: nothing is left to commit)
                            count=$(printf '%s\n' "$changes" | wc -l | tr -d ' ')
                            shown=$(printf '%s\n' "$changes" | cut -c4- | head -n 5 | tr '\n' ' ')
                        else
                            git -C "$cr_dir" reset -q --hard </dev/null >/dev/null 2>&1
                            git -C "$cr_dir" checkout -q -f --detach "$cr_orig" </dev/null >/dev/null 2>&1
                            git -C "$cr_dir" stash pop -q </dev/null >/dev/null 2>&1
                            echo "fail $cr_label: is behind $cr_branch and its changes do not apply to the newest commit: update this copy by hand (git pull in it); nothing was changed" >&2
                            return 1
                        fi
                    fi
                else
                    echo "fail $cr_label: is at a commit that is not on $cr_branch of its origin: nothing was changed" >&2
                    return 1
                fi
            fi
        fi
    fi
    if [ "$dry" -eq 1 ]; then
        echo "dry  $cr_label: would commit $count file(s): $shown"
        return 0
    fi
    git -C "$cr_dir" add -A -- "$@" || { echo "fail $cr_label: could not stage the changes" >&2; return 1; }
    if out=$(git -C "$cr_dir" commit -q -m "$message" 2>&1); then
        echo "commit $cr_label: $count file(s): $shown"
        [ "$cr_nested" -eq 1 ] || committed=$((committed + 1))
    else
        echo "fail $cr_label: not committed: $(printf '%s' "$out" | tail -n 1) (the changes stay staged)" >&2
        return 1
    fi
    [ "$cr_nested" -eq 0 ] || publish_nested "$cr_dir" "$cr_label" "$cr_parent" "$cr_path"
}

# Moves the repository nested at $1 (shown as $2, held by $3 at path $4) to the newest commit of the branch it follows, when it is yours (the
# same GitHub owner as the repository that holds it: a third-party library such as raylib stays at the commit the project was built
# with), has nothing uncommitted, and the newest commit is ahead of it. The holder then records the new commit.
follow_latest() {
    fl_dir=$1; fl_label=$2; fl_parent=$3; fl_path=$4
    [ -z "$(git -C "$fl_dir" status --porcelain 2>/dev/null)" ] || return 0
    fl_mine=$(git -C "$fl_dir" remote get-url origin 2>/dev/null)
    fl_hold=$(git -C "$fl_parent" remote get-url origin 2>/dev/null)
    [ -n "$fl_mine" ] && [ -n "$fl_hold" ] && [ "$(owner_of "$fl_mine")" = "$(owner_of "$fl_hold")" ] || return 0
    git -C "$fl_dir" fetch -q origin 2>/dev/null </dev/null || { echo "note $fl_label: could not fetch its origin, not checked for a newer commit"; return 0; }
    if git -C "$fl_dir" symbolic-ref -q HEAD >/dev/null 2>&1; then
        fl_tip=$(git -C "$fl_dir" rev-parse -q --verify '@{u}' 2>/dev/null)
    else
        fl_branch=$(follow_branch "$fl_parent" "$fl_path")
        fl_tip=
        [ -z "$fl_branch" ] || fl_tip=$(git -C "$fl_dir" rev-parse -q --verify "refs/remotes/origin/$fl_branch" 2>/dev/null)
    fi
    fl_head=$(git -C "$fl_dir" rev-parse HEAD)
    [ -n "$fl_tip" ] && [ "$fl_head" != "$fl_tip" ] && git -C "$fl_dir" merge-base --is-ancestor HEAD "$fl_tip" 2>/dev/null || return 0
    if [ "$dry" -eq 1 ]; then
        echo "dry  $fl_label: would move to the newest commit: $(printf '%.7s' "$fl_head") -> $(printf '%.7s' "$fl_tip")"
    elif git -C "$fl_dir" symbolic-ref -q HEAD >/dev/null 2>&1 && git -C "$fl_dir" merge -q --ff-only "$fl_tip" </dev/null >/dev/null 2>&1 \
        || { ! git -C "$fl_dir" symbolic-ref -q HEAD >/dev/null 2>&1 && git -C "$fl_dir" checkout -q --detach "$fl_tip" </dev/null 2>/dev/null; }; then
        echo "up   $fl_label: $(printf '%.7s' "$fl_head") -> $(printf '%.7s' "$fl_tip")"
    else
        echo "fail $fl_label: could not move to the newest commit $(printf '%.7s' "$fl_tip")" >&2
        return 1
    fi
}

# Prints the names (the last part of the address of their origin: libft, ft_ssl_md5...) of every repository nested in the project at $1, at any depth.
nested_names() {
    nn_list=$(nested_repos "$1")
    while IFS="$tab" read -r nn_parent nn_path; do
        [ -n "$nn_parent" ] || continue
        nn_url=$(git -C "$nn_parent/$nn_path" remote get-url origin 2>/dev/null)
        nn_url=${nn_url%/}
        nn_url=${nn_url%.git}
        [ -z "$nn_url" ] || printf '%s\n' "${nn_url##*[/:]}"
    done <<EOF
$nn_list
EOF
}

# Saves project $1 (its folder, shown as $2): the git repositories it holds that git does not know become submodules, then every
# repository nested in it is committed and pushed, the deepest first, and last the project itself is committed (it records the new
# commits of the ones nested in it; push_projects pushes it). Returns 1 when something failed.
save_tree() {
    st_dir=$1; st_name=$2; st_failed=0
    register_embedded "$st_dir" "$st_name" || st_failed=1
    st_nested=$(nested_repos "$st_dir")
    while IFS="$tab" read -r st_parent st_path; do
        [ -n "$st_parent" ] || continue
        st_full=$st_parent/$st_path
        register_embedded "$st_full" "$st_name/${st_full#"$st_dir"/}" || st_failed=1
    done <<EOF
$st_nested
EOF
    st_nested=$(nested_repos "$st_dir")                     # (again: what was just added is nested too)
    while IFS="$tab" read -r st_parent st_path; do
        [ -n "$st_parent" ] || continue
        st_full=$st_parent/$st_path
        commit_repo "$st_full" "$st_name/${st_full#"$st_dir"/}" 1 "$st_parent" "$st_path" || st_failed=1
        follow_latest "$st_full" "$st_name/${st_full#"$st_dir"/}" "$st_parent" "$st_path" || st_failed=1
    done <<EOF
$st_nested
EOF
    commit_repo "$st_dir" "$st_name" 0 || st_failed=1
    return $st_failed
}

# Commits what is not committed in the projects (all of the projects folder, or the ones named), one commit each, with the message in
# CURSUS_MESSAGE ("Update"), and in the repositories nested in them (see save_tree). Pushes each project right after it when push_after is set (save).
commit_projects() {
    command -v git >/dev/null || die "git is not installed"
    list=$(select_projects "$@") || exit 1
    set --
    while IFS= read -r n; do
        [ -z "$n" ] || set -- "$@" "$n"
    done <<EOF
$list
EOF
    message=${CURSUS_MESSAGE:-Update}
    [ -n "$tmp" ] || tmp=$(mktemp -d "${TMPDIR:-/tmp}/cursus.XXXXXX") || exit 1
    # A project that other projects embed (libft, ft_ssl_md5...) goes before them: they then find its new commit on GitHub, and follow it,
    # instead of holding a change GitHub does not have yet. The more projects embed it (at any depth), the earlier it is saved; a project that
    # embeds another always has fewer of them than it has, so this is a valid order. Ties stay alphabetical.
    : >"$tmp/ranks"
    for name in "$@"; do
        if [ -e "$projects/$name/.git" ]; then nested_names "$projects/$name" | sort -u >"$tmp/nested.$(printf '%s' "$name" | tr '/' '_')"
        else : >"$tmp/nested.$(printf '%s' "$name" | tr '/' '_')"; fi
    done
    for name in "$@"; do
        rank=0
        for other in "$@"; do
            [ "$other" != "$name" ] || continue
            ! grep -qxF -- "${name##*/}" "$tmp/nested.$(printf '%s' "$other" | tr '/' '_')" || rank=$((rank + 1))
        done
        printf '%s %s\n' "$rank" "$name" >>"$tmp/ranks"
    done
    ordered=$(sort -k1,1nr -k2,2 "$tmp/ranks" | cut -d' ' -f2)
    set --
    while IFS= read -r n; do
        [ -z "$n" ] || set -- "$@" "$n"
    done <<EOF
$ordered
EOF
    committed=0
    cfailed=0
    for name in "$@"; do
        if [ -e "$projects/$name/.git" ]; then              # (otherwise push_one says it: skip ... not a git repository)
            save_tree "$projects/$name" "$name" || cfailed=$((cfailed + 1))
        fi
        # save pushes each project as soon as it is saved: the same repository nested in a later project, or a project of its own, then
        # finds the new commit on GitHub and follows it, instead of making a second commit of the same work that GitHub would refuse.
        [ -z "${push_after:-}" ] || push_one "$name"
    done
    [ "$committed" -eq 0 ] || echo "cursus: committed $committed project(s)"
    [ "$cfailed" -eq 0 ] || { echo "cursus: $cfailed project(s) could not be saved, see above" >&2; return 1; }
}

# Pushes project $1 to its own GitHub repo (the current branch; never a force push). Counts in pushed and failed.
push_one() {
    name=$1
    p=$projects/$name
    [ -e "$p/.git" ] || { echo "skip $name: not a git repository"; return 0; }
    git -C "$p" remote get-url origin >/dev/null 2>&1 || { echo "skip $name: no origin remote to push to"; return 0; }
    branch=$(git -C "$p" symbolic-ref -q --short HEAD) || { echo "skip $name: not on a branch (detached HEAD)"; return 0; }
    if git -C "$p" rev-parse -q --verify '@{u}' >/dev/null 2>&1; then
        count=$(git -C "$p" rev-list --count '@{u}..HEAD' 2>/dev/null)
        how="push"
    else
        count=$(git -C "$p" rev-list --count HEAD --not --remotes=origin 2>/dev/null)     # a branch GitHub has not seen yet
        how="push -u origin $branch"
    fi
    dirty=
    [ -z "$(git -C "$p" status --porcelain 2>/dev/null)" ] || dirty=" (uncommitted changes are not pushed)"
    if [ "${count:-0}" -eq 0 ]; then
        echo "ok   $name: nothing to push$dirty"; return 0
    fi
    if [ "$dry" -eq 1 ]; then
        echo "dry  $name: would push ${count:-0} commit(s) of $branch$dirty"; return 0
    fi
    out=$(git -C "$p" $how 2>&1 </dev/null) && ok=1 || ok=
    if [ -z "$ok" ] && [ -n "${push_after:-}" ] && rejected "$out" && git -C "$p" fetch -q origin 2>/dev/null </dev/null \
        && cu_up=$(git -C "$p" rev-parse -q --verify '@{u}' 2>/dev/null) && catch_up "$p" "$cu_up"; then
        # (save only) GitHub has commits this project has not, the same repository pushed from another project: catch up, push again
        count=$(git -C "$p" rev-list --count '@{u}..HEAD' 2>/dev/null)
        if [ "${count:-0}" -eq 0 ]; then
            echo "move $name: GitHub already has this work: moved to $(printf '%.7s' "$cu_up") instead of pushing$dirty"
            return 0
        fi
        out=$(git -C "$p" $how 2>&1 </dev/null) && ok=1 && dirty="$dirty (after catching up with GitHub)"
    fi
    if [ -n "$ok" ]; then
        echo "push $name: ${count:-0} commit(s) of $branch$dirty"
        pushed=$((pushed + 1))
    else
        echo "fail $name: not pushed: $(printf '%s' "$out" | tail -n 1) (never forced; git pull first if GitHub has commits you do not)" >&2
        failed=$((failed + 1))
    fi
}

# Pushes the projects to their own GitHub repos (the current branch of each; never a force push), so that sort and update, which
# read GitHub, see them. Uncommitted changes are not pushed (they are not commits).
push_projects() {
    command -v git >/dev/null || die "git is not installed"
    list=$(select_projects "$@") || exit 1
    set --
    while IFS= read -r n; do
        [ -z "$n" ] || set -- "$@" "$n"
    done <<EOF
$list
EOF
    pushed=0
    failed=0
    for name in "$@"; do
        push_one "$name"
    done
    [ "$pushed" -eq 0 ] || echo "cursus: pushed $pushed project(s); run: make cursus-update   to record their new commits in $repo"
    [ "$failed" -eq 0 ] || die "$failed project(s) could not be pushed, see above"
}

# A project's own submodules (libft inside push_swap, ...) follow what the project records. They are moved to the recorded commit, but
# only when that is a step forward (the commit they are at is an ancestor of it) or they were never cloned: a submodule with commits
# of its own, or one with changes in the way, is reported and left as it is. One on a branch stays on it (fast-forwarded); a detached
# one (the usual state of a submodule) is checked out. $1: the project's folder, $2: its name as shown. Counts in subs and failed.
sync_submodules() {
    [ -f "$1/.gitmodules" ] || return 0
    paths=$(git -C "$1" ls-files --stage | awk -F'\t' '$1 ~ /^160000 / { print $2 }')
    while IFS= read -r sub; do
        [ -n "$sub" ] || continue
        label=$2/$sub
        recorded=$(git -C "$1" rev-parse -q --verify "HEAD:$sub") || continue
        here=
        [ ! -e "$1/$sub/.git" ] || here=$(git -C "$1/$sub" rev-parse -q --verify HEAD 2>/dev/null)     # (empty: never cloned)
        [ "$here" != "$recorded" ] || continue
        if [ -n "$here" ]; then
            git -C "$1/$sub" cat-file -e "$recorded^{commit}" 2>/dev/null || git -C "$1/$sub" fetch -q 2>/dev/null </dev/null
            if ! git -C "$1/$sub" cat-file -e "$recorded^{commit}" 2>/dev/null; then
                echo "skip $label: does not have the commit the project records yet (could not fetch it)"; continue
            fi
            if ! git -C "$1/$sub" merge-base --is-ancestor "$here" "$recorded" 2>/dev/null; then
                echo "skip $label: is at a commit the project does not record (commits of its own, or ahead of it): left as it is"; continue
            fi
        fi
        if [ "$dry" -eq 1 ]; then
            echo "dry  $label: would move to $(printf '%s' "$recorded" | cut -c1-7)"; continue
        fi
        if [ -n "$here" ] && git -C "$1/$sub" symbolic-ref -q HEAD >/dev/null; then
            out=$(git -C "$1/$sub" merge --ff-only -q "$recorded" 2>&1 </dev/null) || {
                echo "fail $label: not moved: $(printf '%s' "$out" | head -n 1) (nothing was changed)" >&2
                sfailed=$((sfailed + 1)); continue
            }
        fi
        if out=$(git -C "$1" submodule update --init --recursive -- "$sub" 2>&1 </dev/null); then
            echo "sub  $label: moved to $(printf '%s' "$recorded" | cut -c1-7)"
            subs=$((subs + 1))
        else
            echo "fail $label: not moved: $(printf '%s' "$out" | head -n 1) (network, or the ssh key?)" >&2
            sfailed=$((sfailed + 1))
        fi
    done <<EOF
$paths
EOF
}

# Brings the projects up to date with their GitHub repos: the new commits of the current branch of each (the projects folder's, or the
# ones named) are fast-forwarded in. Nothing is merged and nothing of yours is overwritten: a project whose branch has commits GitHub
# does not, or whose uncommitted changes the new commits would touch, is reported and the others are still pulled. Then the project's
# own submodules follow it (sync_submodules).
refresh_projects() {
    command -v git >/dev/null || die "git is not installed"
    list=$(select_projects "$@") || exit 1
    set --
    while IFS= read -r n; do
        [ -z "$n" ] || set -- "$@" "$n"
    done <<EOF
$list
EOF
    pulled=0
    failed=0
    subs=0
    sfailed=0
    for name in "$@"; do
        p=$projects/$name
        [ -e "$p/.git" ] || { echo "skip $name: not a git repository"; continue; }
        git -C "$p" remote get-url origin >/dev/null 2>&1 || { echo "skip $name: no origin remote to pull from"; continue; }
        branch=$(git -C "$p" symbolic-ref -q --short HEAD) || { echo "skip $name: not on a branch (detached HEAD)"; continue; }
        git -C "$p" rev-parse -q --verify '@{u}' >/dev/null 2>&1 || { echo "skip $name: $branch has no upstream branch to pull"; continue; }
        if ! out=$(git -C "$p" fetch -q 2>&1); then
            echo "fail $name: could not fetch: $(printf '%s' "$out" | head -n 1) (network, or the ssh key?)" >&2
            failed=$((failed + 1)); continue
        fi
        count=$(git -C "$p" rev-list --count 'HEAD..@{u}' 2>/dev/null)
        ahead=$(git -C "$p" rev-list --count '@{u}..HEAD' 2>/dev/null)
        dirty=
        [ -z "$(git -C "$p" status --porcelain 2>/dev/null)" ] || dirty=" (uncommitted changes stay as they are)"
        if [ "${count:-0}" -eq 0 ]; then
            if [ "${ahead:-0}" -gt 0 ]; then
                echo "ok   $name: up to date, with $ahead commit(s) not pushed yet$dirty"
            else
                echo "ok   $name: already up to date$dirty"
            fi
            sync_submodules "$p" "$name"
            continue
        fi
        if [ "${ahead:-0}" -gt 0 ]; then
            echo "fail $name: $branch has diverged ($ahead commit(s) here, $count new on GitHub): merge or rebase it by hand" >&2
            failed=$((failed + 1)); continue
        fi
        if [ "$dry" -eq 1 ]; then
            echo "dry  $name: would pull $count commit(s) of $branch$dirty"; continue
        fi
        if out=$(git -C "$p" merge --ff-only -q '@{u}' 2>&1); then
            echo "pull $name: $count commit(s) of $branch$dirty"
            pulled=$((pulled + 1))
            sync_submodules "$p" "$name"
        else
            echo "fail $name: not pulled: $(printf '%s' "$out" | head -n 1) (nothing was changed)" >&2
            failed=$((failed + 1))
        fi
    done
    [ "$pulled" -eq 0 ] || echo "cursus: pulled $pulled project(s)"
    [ "$subs" -eq 0 ] || echo "cursus: moved $subs submodule(s) of the projects"
    [ "$sfailed" -eq 0 ] || echo "cursus: $sfailed submodule(s) could not be moved, see above" >&2
    [ "$failed" -eq 0 ] || die "$failed project(s) could not be refreshed, see above"
    [ "$sfailed" -eq 0 ] || exit 1
}

cmd=${1:-}
[ $# -gt 0 ] && shift
case $cmd in
    init) init ;;
    update) update_projects ;;
    push) push_projects "$@" ;;
    refresh) refresh_projects "$@" ;;
    save)
        push_after=1
        pushed=0
        failed=0
        commit_projects "$@" || save_failed=1                   # (a project that could not be committed does not stop the others being pushed)
        [ "$pushed" -eq 0 ] || echo "cursus: pushed $pushed project(s); run: make cursus-update   to record their new commits in $repo"
        [ "$failed" -eq 0 ] || die "$failed project(s) could not be pushed, see above"
        [ -z "${save_failed:-}" ] || exit 1 ;;
    sort)
        for o in "$@"; do
            case $o in *=*) ;; *) die "expected name=track, got '$o'" ;; esac
            case " $tracks " in *" ${o#*=} "*) ;; *) die "unknown track '${o#*=}' (use: $tracks)" ;; esac
        done
        overrides="$*"
        sort_projects ;;
    *) echo "usage: cursus.sh init | sort [name=track ...] | update | push [name ...] | refresh [name ...] | save [name ...]" >&2; exit 2 ;;
esac
