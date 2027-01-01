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

# The first page opens quickly

**Outcome:** a first visit shows the map with its buildings, and the search box, without a long wait.

## Why

1. The whole-city map, which every first visit asks for, took 7 seconds to answer with a full-size invented city (`wow/sql/address_overview_map.sql`, rehearsal of 2027-01-01). It sorts every parcel to show 600.
2. The app ships map and chart libraries that nothing uses (#21).
3. It is built with tools that are no longer maintained, and its unit tests cannot start (#20).

## Literal check

1. The whole-city map request answers in under 1 second on a full-size invented city. Check: the timing is in the ticket, before and after, from the same machine.
2. Before changing anything, the ticket records the compressed size of everything the home page downloads, measured by a browser check.
3. That size is at least 30% smaller, and the check fails above the new size. Check: browser check `first visit stays within its size budget`.
4. The unit tests run in CI. Check: CI.
5. Job 14 passes on `master`. Check: the score, after the release that contains it.

**Where he sees it:** The home page.

**Not in it:** Redesigning pages.
