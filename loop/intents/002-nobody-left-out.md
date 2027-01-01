---
status: ready
job: 12
stage: 1
priority: 2
source: finding
filed: 2027-01-01
ask:
tickets: []
---

# Every Chicago parcel can be found with its owner

**Outcome:** looking up a real Chicago address no longer comes back without an owner because two filters disagreed.

## Why

1. `scripts/fetch_chi_data.py` picks parcels by `cook_municipality_name` but owners by `prop_address_city_name`, so a parcel whose owner row has a blank city is loaded without its owner (#15).
2. Downloads are paged by offset, which can skip or repeat rows when the source changes mid-download (#16).

## Literal check

1. Owners are selected by the parcels that were fetched, not by a second city filter. Check: `tests/test_complete_download.py`, with an owner whose city is blank.
2. A row added, and a row removed, just before a page boundary during a download cause no other row to be skipped or repeated. Check: two cases in the same file.
3. A download that ends with fewer rows than it listed is refused. Check: a case in the same file.
4. Each load reports the share of parcels that have an owner.
5. Job 12 passes on `master`. Check: the score, after the release that contains it.

**Where he sees it:** Search, and the load report.

**Not in it:** Loading older years of owners.

**Leashed: it changes which real data is loaded (line 2).**
