---
status: ready
job: 4
stage: 1
priority: 1
source: charter
filed: 2027-01-01
ask:
tickets: []
---

# Every number says how fresh it is

**Outcome:** next to each count on a property page, a visitor sees which public source it came from, how recent that source's records are, and when they were loaded here.

## Why

1. Code: the loader records when each dataset was loaded (`data_load_audit`), but no property endpoint returns it and the property page never mentions a date.
2. A file loaded today can still hold months-old records, so a load date alone would mislead.

## Literal check

1. For parcels, owners, permits, violations and 311, the building response gives the source's name, the date of its newest record, and the date it was loaded. Check: new API test.
2. A source that was never loaded is shown as not loaded, never as zero. Check: new API test.
3. The property page shows all three beside each group of numbers, in English and Spanish. Check: browser check `property page dates every source`.
4. Job 4 passes on `master`. Check: the score, after the release that contains it.

**Where he sees it:** The property page, under the counts table.

**Not in it:** Changing how often data is refreshed.
