---
status: ready
job: 9
stage: 2
priority: 7
source: finding
filed: 2027-01-01
ask:
tickets: []
---

# A link sent in a message shows the building

**Outcome:** pasting a property link into a message shows the address and a one-line summary instead of a generic card.

## Why

1. The app sends the same empty page for every address, so messaging apps see no title or summary (#30).
2. Titles are only added in the browser (`client/src/components/Page.tsx`), which link previews do not run.

## Literal check

1. Requesting a property link without running scripts returns that building's title and summary. Check: browser check `a shared link shows the building`.
2. The summary holds the address and counts, and never an owner's name or address. Check: `tests/test_link_preview.py`.
3. An unknown property link returns the ordinary page. Check: same file.
4. Job 9 passes on `master`. Check: the score, after the release that contains it.

**Where he sees it:** A property link pasted into a message.

**Not in it:** Search engines (intent 010).
