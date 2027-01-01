#!/bin/sh
# First thing a round runs (loop/LOOP.md). Prints "work" or "stopped".
# What counts is `master` on GitHub, read now: not this checkout, which may be old
# or hold changes nobody merged. Anything unclear, such as no answer, means stopped.
stopped() { echo stopped; exit 0; }
cd "$(dirname "$0")/.." || stopped
GIT_TERMINAL_PROMPT=0 git fetch -q origin master 2>/dev/null || stopped
here=$(git rev-parse HEAD) || stopped
master=$(git rev-parse FETCH_HEAD) || stopped
changes=$(git status --porcelain -- loop) || stopped
[ "$here" = "$master" ] && [ -z "$changes" ] || stopped
# The only line that speaks of a status, however it is written.
[ "$(grep -i 'status' loop/CHARTER.md)" = '**Status:** agreed' ] || stopped
case "$(cat loop/mode 2>/dev/null)" in
nightly | continuous) echo work ;;
*) stopped ;;
esac
