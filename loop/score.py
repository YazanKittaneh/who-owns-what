#!/usr/bin/env python3
"""Print how many of the loop's jobs pass, from results the checks already wrote.

    python loop/score.py --junit core.xml sql.xml --smoke smoke-results.txt \\
        [--base jobs.json as it is on the branch this merges into]

Catches: a case in jobs.json that failed, was skipped, removed, renamed or
replaced, or that ran under a name something else also used; results that were
never written; a held job that stopped passing; a job that passes but is not
marked held; and, with --base, a held job or case that this change takes off the
list. All but planned work makes this exit 1.
Does not catch: a case whose assertions were weakened. Review does.
"""
import argparse
import json
import sys
from pathlib import Path
from xml.etree import ElementTree

# "pytest:tests.test_file.TestClass::test_name[param]" or "smoke:full name", with
# whether it passed, once for every time it ran
Results = dict[str, list[bool]]
Jobs = dict[str, dict]


def read_junit(path: Path, results: Results) -> None:
    for case in ElementTree.parse(path).iter("testcase"):
        name = f"pytest:{case.get('classname')}::{case.get('name')}"
        bad = any(case.find(t) is not None for t in ("failure", "error", "skipped"))
        results.setdefault(name, []).append(not bad)


def read_smoke(path: Path, results: Results) -> None:
    for line in path.read_text().splitlines():
        if line.startswith(("ok    ", "FAIL  ")):
            name = f"smoke:{line[6:].strip()}"
            results.setdefault(name, []).append(line.startswith("ok "))


def why_failing(results: Results, case: str) -> str | None:
    ran = results.get(case, [])
    if not ran:
        return f"not built or not run: {case}"
    if len(ran) > 1:
        return f"ran {len(ran)} times under one name: {case}"
    return None if ran[0] else f"failing: {case}"


def taken_off(base: Jobs, jobs: Jobs) -> list[str]:
    """What the branch this merges into holds, and this change no longer does."""
    problems = []
    for number, job in base.items():
        if not job["held"]:
            continue
        now = jobs.get(number, {"held": False, "cases": []})
        if not now["held"]:
            problems.append(f"Job {number} is no longer held.")
        for case in job["cases"]:
            if case not in now["cases"]:
                problems.append(
                    f"Job {number} lost a case, which is Yazan's call: {case}"
                )
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--junit", nargs="+", type=Path, default=[])
    parser.add_argument("--smoke", nargs="+", type=Path, default=[])
    parser.add_argument("--base", type=Path)
    args = parser.parse_args()

    jobs: Jobs = json.loads((Path(__file__).parent / "jobs.json").read_text())
    results: Results = {}
    problems: list[str] = []
    for paths, read in ((args.junit, read_junit), (args.smoke, read_smoke)):
        for path in paths:
            if path.is_file():
                read(path, results)
            else:
                problems.append(f"No results in {path}: that check did not finish.")
    if args.base:
        problems += taken_off(json.loads(args.base.read_text()), jobs)
    passed = 0
    for number, job in jobs.items():
        reasons = [r for case in job["cases"] if (r := why_failing(results, case))]
        if not job["cases"]:
            reasons = ["has no cases"]
        passed += not reasons
        if reasons and job["held"]:
            problems.append(f"Job {number} used to pass and no longer does.")
        if not reasons and not job["held"]:
            problems.append(f'Job {number} passes now: set "held" in loop/jobs.json.')
        print(f"{'pass' if not reasons else 'FAIL'}  {number:>2}. {job['name']}")
        for reason in reasons:
            print(f"          {reason}")
    print(f"jobs passed: {passed}/{len(jobs)}")
    print("\n".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
