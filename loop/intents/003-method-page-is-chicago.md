---
status: ready
job: 8
stage: 1
priority: 3
source: finding
filed: 2027-01-01
ask:
tickets: []
---

# The method page describes Chicago

**Outcome:** someone who doubts a number can read where it comes from and how buildings are grouped, without finding New York in it.

## Why

1. `client/src/data/how-it-works.en.json` names HPD, New York or NYC 15 times, and so does the Spanish version (#28).
2. Grouping now works differently: normalized names and mailing addresses, with exclusions for registered agents (`portfoliograph/chicago.py`).

## Literal check

1. The page names parcels, owners, permits, violations and 311 as sources, each with a link to the public dataset. Check: browser check `method page describes Chicago`.
2. It says that buildings are grouped by owner name and mailing address, and that this can be wrong. Check: same browser check.
3. It names no New York agency or dataset, in either language. Check: same browser check.
4. Job 8 passes on `master`. Check: the score, after the release that contains it.

**Where he sees it:** How it works.

**Not in it:** Rewriting the other static pages.

**Open question (his):** Which address should mistakes be reported to?
