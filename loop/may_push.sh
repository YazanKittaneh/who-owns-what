#!/bin/sh
# Run before every direct push to `master` (loop/LOOP.md). Passes only when the push
# holds nothing but the loop's notes. The mode may only be pushed to say "stopped":
# turning the loop on is a PR that Yazan merges.
set -eu
cd "$(dirname "$0")/.."
GIT_TERMINAL_PROMPT=0 git fetch -q origin master
master=$(git rev-parse FETCH_HEAD)
files=$(git diff --name-only --no-renames "$master" HEAD)
other=$(printf '%s\n' "$files" |
    grep -vE '^(loop/(intents/|tickets/|suggestions\.md$|score\.log$|mined\.log$|mode$)|$)' || true)
if [ -n "$other" ]; then
    printf 'These belong in a PR:\n%s\n' "$other" >&2
    exit 1
fi
case "$files" in
*loop/mode*)
    [ "$(git show HEAD:loop/mode)" = stopped ] || {
        echo 'Only "stopped" may be pushed to loop/mode.' >&2
        exit 1
    }
    ;;
esac
