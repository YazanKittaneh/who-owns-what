# Charter: Who Owns What Chicago

**Status:** proposed on 2027-01-01. Nothing is built from it until Yazan agrees.

**What it is for.** Anyone can type a Chicago address and see who owns the
building, what else that owner has, and how those buildings are kept, from public
records they can check for themselves.

**Who it is for:** Yazan's own use, designed around what tenants and neighbors need.
The owner-finding tools (Find owners, saved lists, exports) keep working but get no
new features.

**What makes it good**

- **Right before rich.** A number that cannot be trusted is not shown.
- **Every claim names its source and its date.**
- **It says so when it is broken.** An outage never looks like "no results".
- **It works on a phone, and without a mouse.**

**Not in it**

- Phone numbers, emails or skip-trace data on any public page.
- Contacting anyone.
- Scoring or ranking people. Public judgments about buildings come from the city,
  in the city's words.
- Paid data or paid services.
- Other cities.

**Decided by Yazan on 2027-01-01**

1. The site is for Yazan's own use, and it is designed for tenants and neighbors.
2. The owner's mailing address, from the assessor's public record, stays on the
   property page, in the API's answers and in the CSV download, for people and for
   companies.

**Open, for Yazan**

3. Should search engines be able to list property pages? Today nothing invites them.
   `robots.txt` lets them open those pages but not `/api/`, where the details come from.
4. Where does a preview run? It needs a place of its own, with invented data.
