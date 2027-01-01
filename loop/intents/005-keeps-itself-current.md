---
status: ready
job: 15
stage: 1
priority: 5
source: finding
filed: 2027-01-01
ask:
tickets: []
---

# The data refreshes itself and says when it did not

**Outcome:** the site stays current without anyone remembering to run a script.

## Why

1. `scripts/weekly_refresh_prod.sh` exists, but nothing in this repository schedules it.
2. Each table is swapped in on its own and the derived tables are rebuilt in place, so a refresh that fails halfway leaves a mix (`dbtool.py`).

## Literal check

1. Before building, the ticket records whether a schedule or a backup already exists outside this repository. Check: Yazan's answer is in the ticket.
2. When any step fails, visitors keep seeing the complete previous data. Check: `tests/test_scheduled_refresh.py`, failing after the first table.
3. A refresh more than 10 days old, or a failed one, is reported by `/api/health/data/`. Check: two cases in the same file.
4. A backup made before a refresh can be restored, and the restored site answers. Check: a case in the same file, on invented data.
5. The schedule is in this repository and runs the refresh command that the other cases test. Check: a case in the same file.
6. Job 15 passes on `master`. Check: the score, after the release that contains it.

**Where he sees it:** The dates on the property page.

**Not in it:** Sending alerts.

**Leashed: real data and production scripts (lines 2 and 4).**
