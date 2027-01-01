#!/bin/sh
# First thing a round runs (loop/LOOP.md). Prints "stopped" or "work".
# Anything but a running mode, including a missing file, means stopped.
case "$(cat "$(dirname "$0")/mode" 2>/dev/null)" in
nightly | continuous) echo work ;;
*) echo stopped ;;
esac
