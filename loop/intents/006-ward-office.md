---
status: ready
job: 13
stage: 2
priority: 6
source: charter
filed: 2027-01-01
ask:
tickets: []
---

# A property page names its ward and links to the ward office

**Outcome:** after seeing a building's record, a visitor knows which ward office to take it to.

## Why

1. The ward is already loaded for every parcel and returned by the API (`ward` in `sql/search_function_pin.sql`), but the property page does not show it.
2. The city publishes ward offices as open data.

## Literal check

1. The property page shows the ward number and a link to the city's page for that ward's office. Check: browser check `property page names the ward and its office`.
2. A parcel with no ward shows neither. Check: same browser check.
3. Job 13 passes on `master`. Check: the score, after the release that contains it.

**Where he sees it:** The property page.

**Not in it:** Naming the alderperson. Writing or sending a complaint for the visitor.
