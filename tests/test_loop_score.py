import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

LOOP = Path(__file__).resolve().parents[1] / "loop"
CASE = '<testcase classname="tests.test_x.TestX" name="{name}">{outcome}</testcase>'
JOBS = {
    "1": {
        "name": "Held",
        "held": True,
        "cases": [["pytest:test_x", 2], ["smoke:owner page", 1]],
    },
    "2": {"name": "Planned", "held": False, "cases": [["smoke:new page", 1]]},
}


@pytest.fixture
def score(tmp_path):
    shutil.copy(LOOP / "score.py", tmp_path)
    (tmp_path / "jobs.json").write_text(json.dumps(JOBS))

    def run(cases=(("a", ""), ("b[1]", "")), smoke="ok    owner page\n"):
        xml = "".join(
            CASE.format(name=name, outcome=outcome) for name, outcome in cases
        )
        (tmp_path / "core.xml").write_text(f"<testsuites>{xml}</testsuites>")
        if smoke is not None:
            (tmp_path / "smoke.txt").write_text(smoke)
        command = [sys.executable, "score.py", "--junit", "core.xml"]
        command += ["--smoke", "smoke.txt" if smoke is not None else "missing.txt"]
        return subprocess.run(command, cwd=tmp_path, capture_output=True, text=True)

    return run


def test_a_job_passes_when_all_its_cases_ran_and_passed(score):
    result = score()
    assert "pass   1. Held" in result.stdout
    assert "not built or not run: smoke:new page" in result.stdout
    assert "jobs passed: 1/2" in result.stdout
    assert result.returncode == 0


@pytest.mark.parametrize(
    "broken",
    [
        {"cases": (("a", "<failure/>"), ("b[1]", ""))},
        {"cases": (("a", "<skipped/>"), ("b[1]", ""))},
        {"cases": (("a", ""),)},
        {"cases": (("a", "<error/>"), ("a", ""), ("b[1]", ""))},
        {"smoke": "FAIL  owner page\n"},
        {"smoke": "ok    owner page tells an outage apart\n"},
        {"smoke": None},
    ],
)
def test_failed_skipped_removed_or_renamed_cases_fail_the_job(score, broken):
    result = score(**broken)
    assert "FAIL   1. Held" in result.stdout, result.stderr
    assert result.returncode == 1


def test_the_same_case_in_two_files_counts_as_its_worst_result(score, tmp_path):
    score()
    failed = CASE.format(name="a", outcome="<failure/>")
    (tmp_path / "other.xml").write_text(f"<testsuites>{failed}</testsuites>")
    for order in (["other.xml", "core.xml"], ["core.xml", "other.xml"]):
        command = [
            sys.executable,
            "score.py",
            "--junit",
            *order,
            "--smoke",
            "smoke.txt",
        ]
        result = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True)
        assert "FAIL   1. Held" in result.stdout


def test_a_missing_results_file_fails_even_when_every_job_passes(score, tmp_path):
    score()
    command = [sys.executable, "score.py", "--junit", "core.xml", "gone.xml"]
    command += ["--smoke", "smoke.txt"]
    result = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True)
    assert "pass   1. Held" in result.stdout
    assert result.returncode == 1


def test_a_job_that_starts_passing_must_be_marked(score):
    result = score(smoke="ok    owner page\nok    new page\n")
    assert 'set "held"' in result.stdout
    assert result.returncode == 1


def test_every_scored_browser_check_that_is_held_exists():
    source = (LOOP.parent / "client" / "smoke" / "smoke.mjs").read_text()
    for job in json.loads((LOOP / "jobs.json").read_text()).values():
        for case, _ in job["cases"]:
            if job["held"] and case.startswith("smoke:"):
                assert f'"{case.removeprefix("smoke:")}"' in source


def test_the_loop_is_stopped_unless_its_mode_says_otherwise(tmp_path):
    shutil.copy(LOOP / "preflight.sh", tmp_path)
    expected = {
        None: "stopped",
        "stopped": "stopped",
        "x": "stopped",
        "nightly": "work",
    }
    for mode, answer in expected.items():
        if mode:
            (tmp_path / "mode").write_text(f"{mode}\n")
        output = subprocess.check_output(["sh", tmp_path / "preflight.sh"], text=True)
        assert output.strip() == answer
