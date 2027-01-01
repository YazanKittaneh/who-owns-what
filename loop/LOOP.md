# The loop: Who Owns What Chicago

Agents build this repo in rounds with the `build-loop` skill. This file holds the
product's facts. Changing it is leashed: open a PR, Yazan merges.

**This repository is public, and so is everything in this folder.** Write no host
names, addresses of machines, people's details or live record contents here.

| | |
|---|---|
| Charter | `loop/CHARTER.md` (caps the scope) |
| Slug | `wow-chicago` |
| Branch | `master`. The loop pushes only its notes there: `loop/intents/`, `loop/tickets/`, `loop/suggestions.md`, `loop/score.log`, `loop/mined.log`, and `loop/mode` when it says `stopped`. That deploys nothing. Everything else under `loop/` is a PR |
| Product changes | Merging anything else to `master` deploys production. So **every product PR is leashed (line 4), and only Yazan merges, one at a time, on GitHub.** This replaces the skill's "merge all": here no agent runs a merge, whatever the digest or its answer says. The digest lists the PRs, their reviewed heads and the order to merge them in |
| Reverts | **This replaces the skill's own rule.** The loop never reverts on `master`, even when the score drops after a merge: that would be a release nobody approved. It opens the revert as a PR, says what broke, and asks at once. Yazan merges it |
| Starts when | Yazan merges a PR that turns it on. That PR sets the charter's status line to exactly `**Status:** agreed`, with its open questions 1 and 2 answered, and `loop/mode` to a running mode. It is opened only after PR #5 is released and production has data. The same goes for turning it on again, or faster: always a PR. Stopping is one push |
| Preflight | `sh loop/preflight.sh`, the first thing a round or `start` runs, from a checkout at the tip of `master`. `stopped`: end at once |
| Modes | `loop/mode` holds `nightly`, `continuous` or `stopped` |
| Perspectives | off. Changing it is a PR |
| Rounds | At most two lanes: one machine runs every check, one job at a time |
| Install | `yarn --cwd client install --frozen-lockfile`, `pip install -r requirements-dev.txt` |
| Checks | CI on the PR. It is the only place the whole set runs; a builder runs what its ticket touches |
| Before every push | `pytest tests/test_tracked_files.py`. The repository is public: after a push it is too late |
| Before a push to `master` | `git diff --name-only origin/master...HEAD \| grep -vE '^loop/(intents/\|tickets/\|suggestions\.md$\|score\.log$\|mined\.log$\|mode$)'` prints nothing. Anything it prints belongs in a PR |
| Score | The `score` job in CI prints it. Locally: `python loop/score.py --junit core.xml sql.xml --smoke <file>` |
| Preview | None yet (charter, open question 4). Until there is one, a landed intent is shown with the screenshots CI keeps from the browser checks |
| Data | Invented rows only. No lane gets a copy of the production database or its files |

## Jobs (the score's cases)

Each job is something a visitor or the owner of the site can rely on. Its cases are
in `loop/jobs.json`, each by the exact name its check reports. A job passes when
every case ran once and passed. `held` marks the jobs that pass: one that stops
passing fails CI, and so does one that starts passing without being marked. A PR
that takes a held job or case off the list fails too: that is Yazan's call.

A job that is not built yet names the test file it will have and the fewest cases
(`planned:`). The PR that completes the job replaces that with the exact names.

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
