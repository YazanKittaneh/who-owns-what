---
status: ready
job: 14
stage: 2
priority: 9
source: finding
filed: 2027-01-01
ask:
tickets: []
---

# The first page loads quickly on a phone

**Outcome:** a first visit on a phone shows the map and search box sooner.

## Why

1. The app ships map and chart libraries that nothing uses (#21).
2. It is built with tools that are no longer maintained, and its unit tests cannot start (#20).

## Literal check

1. Before changing anything, the ticket records the compressed size of everything the home page downloads, measured by a browser check.
2. That size is at least 30% smaller, and the check fails above the new size. Check: browser check `first visit stays within its size budget`.
3. The unit tests run in CI. Check: CI.
4. Job 14 passes on `master`. Check: the score, after the release that contains it.

**Where he sees it:** The home page.

**Not in it:** Redesigning pages.
