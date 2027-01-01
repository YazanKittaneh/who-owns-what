#!/bin/sh
# First thing a round runs (loop/LOOP.md). Prints "work" or "stopped".
# What counts is `master` on GitHub, read now: not this checkout, which may be old
# or hold changes nobody merged. Anything unclear, such as no answer, means stopped.
stopped() { echo stopped; exit 0; }
cd "$(dirname "$0")/.." || stopped
GIT_TERMINAL_PROMPT=0 git fetch -q origin master 2>/dev/null || stopped
[ "$(git rev-parse HEAD)" = "$(git rev-parse FETCH_HEAD)" ] || stopped
[ -z "$(git status --porcelain -- loop)" ] || stopped
grep -q '^\*\*Status:\*\* agreed' loop/CHARTER.md || stopped
case "$(cat loop/mode 2>/dev/null)" in
nightly | continuous) echo work ;;
*) stopped ;;
esac
