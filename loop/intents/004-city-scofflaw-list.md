---
status: ready
job: 5
stage: 1
priority: 4
source: charter
filed: 2027-01-01
ask:
tickets: []
---

# A building on the city's scofflaw list says so

**Outcome:** a property page shows when the city lists that building as a building code scofflaw, in the city's words, with the list's date and a link to it.

## Why

1. The city publishes the Building Code Scofflaw List as open data (dataset `crg5-4zyp`, updated 2026-10-01) and nothing in the code uses it.
2. It is the city's own judgment, so the site does not have to make one. `docs/audit/2026-07-19/README.md` names it first among new sources.

## Literal check

1. Before building, the ticket records which of the city's two published views (`crg5-4zyp`, or its `Current Records` view) is the official current list, from the city's own description. Check: the quote is in the ticket.
2. The loader never requests or stores the list's owner-name column. Check: `tests/test_scofflaw.py`.
3. An address on the list marks its building, and a different building on the same street is not marked. Check: same file, on invented addresses.
4. A listed address that matches no parcel is counted in the load report, never guessed. Check: same file.
5. The property page shows the city's wording, the list's date and a link, and shows nothing for other buildings. Check: browser check `property page shows the city's scofflaw listing`.
6. Job 5 passes on `master`. Check: the score, after the release that contains it.

**Where he sees it:** The property page, above the counts.

**Not in it:** Ranking owners. Showing a defendant's name.

**Leashed: a new data source (line 2).**
