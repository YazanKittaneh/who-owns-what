# The loop: Who Owns What Chicago

Agents build this repo in rounds with the `build-loop` skill. This file holds the
product's facts. Changing it is leashed: open a PR, Yazan merges.

**This repository is public, and so is everything in this folder.** Write no host
names, addresses of machines, people's details or live record contents here.

| | |
|---|---|
| Charter | `loop/CHARTER.md` (caps the scope) |
| Slug | `wow-chicago` |
| Branch | `master`, for bookkeeping under `loop/` only. That deploys nothing |
| Product changes | Merging anything else to `master` deploys production. So **every product PR is leashed (line 4)**: the conductor never merges one, and Yazan's "merge all" is a production release |
| Reverts | **This replaces the skill's own rule.** The loop never reverts on `master` by itself, even when the score drops after a "merge all": that would be a second release nobody approved. It opens the revert as a PR, says what broke, and asks at once |
| Starts when | PR #5 is released, production has data, Yazan has answered the charter's open questions 1 and 2, and he says "start the loop". Until then `loop/mode` stays `stopped` |
| Preflight | `sh loop/preflight.sh`, the first thing a round runs. `stopped`: the round ends at once |
| Modes | `loop/mode` holds `nightly`, `continuous` or `stopped` |
| Perspectives | off |
| Rounds | At most two lanes: one machine runs every check, one job at a time |
| Install | `yarn --cwd client install --frozen-lockfile`, `pip install -r requirements-dev.txt` |
| Checks | CI on the PR. It is the only place the whole set runs; a builder runs what its ticket touches |
| Before every push | `pytest tests/test_tracked_files.py`. The repository is public: after a push it is too late |
| Before a push to `master` | `git diff --name-only origin/master...HEAD \| grep -v '^loop/'` prints nothing. Anything it prints belongs in a PR |
| Score | The `score` job in CI prints it. Locally: `python loop/score.py --junit <files> --smoke <file>` |
| Preview | None yet (charter, open question 4). Until there is one, a landed intent is shown with the screenshots CI keeps from the browser checks |
| Data | Invented rows only. No lane gets a copy of the production database or its files |

## Jobs (the score's cases)

Each job is something a visitor or the owner of the site can rely on. Its cases are
in `loop/jobs.json`: a full browser-check name, or a test file (or test) with the
number of cases it must have. A job passes when every case ran and passed. `held`
marks the jobs that pass: one that stops passing fails CI, and so does one that
starts passing without being marked, so the PR that completes a job marks it.

| # | Job | Passes when |
|---|---|---|
| 1 | Look up | an address finds its building, and the page shows it |
| 2 | True counts | violations, 311 requests and permits are counted once per building, everywhere |
| 3 | Same owner | buildings that share an owner are grouped, and unrelated ones are not |
| 4 | How fresh | every number on a property page says when its source was last updated |
| 5 | The city's verdict | a building on the city's Building Code Scofflaw List says so, with the list's date |
| 6 | No contact details | no public response holds a phone number, email or skip-trace record, and no export or dump is tracked here |
| 7 | Safe refresh | a bad download never replaces good data, and missing data is reported |
| 8 | Explains itself | the method page describes Chicago's sources and how grouping works |
| 9 | Worth sharing | a link to a building shows its address and a summary in a message |
| 10 | For everyone | the map's buildings can be reached by keyboard and on a small phone |
| 11 | Honest when broken | an outage is never shown as "no results" |
| 12 | Nobody left out | every Chicago parcel in the source is found here with its owner |
| 13 | Who to call | a property page names its ward and links to the ward office |
| 14 | Light | a first visit sends much less than it does today |
| 15 | Keeps itself current | data refreshes on schedule, and a failed refresh changes nothing a visitor sees |
| 16 | Found as he chose | search engines can list exactly the pages Yazan allowed |

## Stages

Reach each bar before starting the next.

1. **Trustworthy.** Jobs 1 to 8, 11, 12 and 15.
2. **Easy to reach.** Jobs 9, 10, 13, 14 and 16.
3. **Driven by use.** New intents come from the sources below.

## Sources (read-only)

| Source | What to look for |
|---|---|
| Open GitHub issues on this repo | gaps already described |
| Chicago and Cook County open data portals | dataset descriptions, schema changes and update dates; never rows about a person |
| The browser checks and the preview | what is confusing, slow or missing |
| `docs/`, `TODO.md` | promised work |

## The leash

These stay open PRs for Yazan. A leashed ticket names its line.

1. **Who sees what:** sign-in, tokens, contact details, or what a public page or
   response shows about a person, including letting search engines list pages and
   publishing records in bulk.
2. **Real data:** anything that loads, changes or deletes it, or a new data source.
3. **Sending:** anything that goes to a person.
4. **Shipping:** every product change and every revert, because its merge deploys; and `deploy-*.yml`, Dockerfiles, compose files,
   runners, repository settings, and the scripts that touch production.
5. **Cost:** a paid service or a new account.
6. **The rules:** loosening a check, a score case, this file or the charter.
