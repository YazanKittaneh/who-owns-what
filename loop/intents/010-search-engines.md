---
status: ready
waiting: owner
job: 16
stage: 2
priority: 10
source: finding
filed: 2027-01-01
ask:
tickets: []
---

# Decide whether search engines list property pages

**Outcome:** what a person finds when they search for an address, or an owner, is what Yazan chose.

## Why

1. Nothing tells search engines which pages exist, and `client/public/robots.txt` does not stop them from listing property or owner pages (#27).
2. Listing them would make owners' names searchable, which is a different thing from looking up a building here.

## Literal check

1. The chosen rule for property pages and for owner pages is what `robots.txt` and the pages themselves say. Check: `tests/test_indexing_rule.py`, one case for each, written once the rule is chosen.
2. Job 16 passes on `master`. Check: the score, after the release that contains it.

**Where he sees it:** Search results.

**Not in it:** Everything until Yazan decides.

**Leashed: what is public about people (line 1).**

**Open question (his):** Should search engines list property pages? And owner pages? Recommended: neither for now. The site is for Yazan's own use, and its pages show owners' mailing addresses (charter, decisions 1 and 2).
