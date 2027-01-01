#!/usr/bin/env python3
"""Print how many of the loop's jobs pass, from results the checks already wrote.

    python loop/score.py --junit core.xml sql.xml --smoke smoke-results.txt

Catches: a case that failed, was skipped, or was deleted or renamed (jobs.json
says which cases there must be, and how many); results that were never written;
a held job that stopped passing; and a job that passes but is not marked held.
The last three make this exit 1.
Does not catch: a case whose assertions were weakened. Review does.
"""
import argparse
import json
import sys
from pathlib import Path
from xml.etree import ElementTree

# "pytest:test_file::test_name[param]" or "smoke:full name" -> passed
Results = dict[str, bool]


def read_junit(path: Path) -> Results:
    results: Results = {}
    for case in ElementTree.parse(path).iter("testcase"):
        modules = [p for p in case.get("classname", "").split(".") if "test_" in p]
        if not modules:
            continue  # a file that could not be collected: its cases are missing
        name = f"pytest:{modules[0]}::{case.get('name')}"
        bad = any(case.find(t) is not None for t in ("failure", "error", "skipped"))
        results[name] = results.get(name, True) and not bad  # the worst one counts
    return results


def read_smoke(path: Path) -> Results:
    results: Results = {}
    for line in path.read_text().splitlines():
        if line.startswith(("ok    ", "FAIL  ")):
            name = f"smoke:{line[6:].strip()}"
            results[name] = results.get(name, True) and line.startswith("ok ")
    return results


def belongs(name: str, case: str) -> bool:
    """A browser check by its full name; a test file, or a test, with its cases."""
    if case.startswith("smoke:"):
        return name == case
    return name == case or name.startswith((f"{case}::", f"{case}["))


def why_failing(results: Results, case: str, expected: int) -> str | None:
    found = [passed for name, passed in results.items() if belongs(name, case)]
    if not found:
        return f"not built or not run: {case}"
    if not all(found):
        return f"{found.count(False)} failing: {case}"
    if len(found) < expected:
        return f"only {len(found)} of {expected} cases ran: {case}"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--junit", nargs="+", type=Path, default=[])
    parser.add_argument("--smoke", nargs="+", type=Path, default=[])
    args = parser.parse_args()

    results: Results = {}
    problems: list[str] = []
    for paths, read in ((args.junit, read_junit), (args.smoke, read_smoke)):
        for path in paths:
            if not path.is_file():
                problems.append(f"No results in {path}: that check did not finish.")
                continue
            for name, ok in read(path).items():
                results[name] = results.get(name, True) and ok
    jobs = json.loads((Path(__file__).parent / "jobs.json").read_text())
    passed = 0
    for number, job in jobs.items():
        reasons = [r for c in job["cases"] if (r := why_failing(results, *c))]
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
