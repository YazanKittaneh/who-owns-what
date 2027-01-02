---
status: ready
job: 10
stage: 2
priority: 8
source: finding
filed: 2027-01-01
ask:
tickets: []
---

# The map works without a mouse and on a small phone

**Outcome:** someone using a keyboard, a screen reader or a small phone can reach the same buildings as anyone else.

## Why

1. Buildings on the map are shapes that take no keyboard focus and have no name (`client/src/components/OverviewMap.tsx`, #26).
2. Every finished drag asks for up to 1,200 parcels, and an older request keeps running after a newer one starts (#24).

## Literal check

1. A list beside the map names the buildings in view; each can be reached and opened with the keyboard, and has an accessible name. Check: browser check `map buildings can be reached by keyboard`.
2. Three quick drags cancel the first two requests. Check: same browser check.
3. The home, property and owner pages fit a 360-pixel screen with no sideways scrolling. Check: browser check `pages fit a small phone`.
4. Job 10 passes on `master`. Check: the score, after the release that contains it.

**Where he sees it:** The home page.

**Not in it:** A new map library.
