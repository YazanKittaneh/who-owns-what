import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

LOOP = Path(__file__).resolve().parents[1] / "loop"
CASE = '<testcase classname="tests.test_x.TestX" name="{name}">{outcome}</testcase>'
JOBS: dict[str, dict] = {
    "1": {
        "name": "Held",
        "held": True,
        "cases": [
            "pytest:tests.test_x.TestX::a",
            "pytest:tests.test_x.TestX::b[1]",
            "smoke:owner page",
        ],
    },
    "2": {"name": "Planned", "held": False, "cases": ["smoke:new page"]},
}


@pytest.fixture
def score(tmp_path):
    shutil.copy(LOOP / "score.py", tmp_path)
    (tmp_path / "jobs.json").write_text(json.dumps(JOBS))

    def run(cases=(("a", ""), ("b[1]", "")), smoke="ok    owner page\n", extra=()):
        xml = "".join(
            CASE.format(name=name, outcome=outcome) for name, outcome in cases
        )
        (tmp_path / "core.xml").write_text(f"<testsuites>{xml}</testsuites>")
        if smoke is not None:
            (tmp_path / "smoke.txt").write_text(smoke)
        command = [sys.executable, "score.py", "--junit", "core.xml"]
        command += ["--smoke", "smoke.txt" if smoke is not None else "missing.txt"]
        command += extra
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
        {"cases": (("a", ""), ("another", ""))},
        {"cases": (("a", "<error/>"), ("a", ""), ("b[1]", ""))},
        {"cases": (("a", ""), ("a", ""), ("b[1]", ""))},
        {"smoke": "FAIL  owner page\n"},
        {"smoke": "ok    owner page tells an outage apart\n"},
        {"smoke": "ok    owner page\nok    owner page\n"},
        {"smoke": None},
    ],
)
def test_failed_skipped_removed_or_renamed_cases_fail_the_job(score, broken):
    result = score(**broken)
    assert "FAIL   1. Held" in result.stdout, result.stderr
    assert result.returncode == 1


@pytest.mark.parametrize(
    "change, answer",
    [
        ({}, 0),
        ({"held": False}, 1),
        ({"cases": JOBS["1"]["cases"][1:]}, 1),
        ({"cases": [*JOBS["1"]["cases"], "smoke:home page"]}, 0),
    ],
)
def test_a_change_cannot_take_held_work_off_the_list(score, tmp_path, change, answer):
    jobs = {**JOBS, "1": {**JOBS["1"], **change}}
    (tmp_path / "jobs.json").write_text(json.dumps(jobs))
    (tmp_path / "base.json").write_text(json.dumps(JOBS))
    result = score(
        smoke="ok    owner page\nok    home page\n", extra=["--base", "base.json"]
    )
    if answer:
        assert "no longer held" in result.stdout or "lost a case" in result.stdout
    assert result.returncode == answer


def test_dropping_a_whole_held_job_is_noticed(score, tmp_path):
    (tmp_path / "jobs.json").write_text(json.dumps({"2": JOBS["2"]}))
    (tmp_path / "base.json").write_text(json.dumps(JOBS))
    result = score(extra=["--base", "base.json"])
    assert "Job 1 is no longer held." in result.stdout
    assert result.returncode == 1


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


def test_every_held_browser_check_exists_and_planned_work_is_not_held():
    source = (LOOP.parent / "client" / "smoke" / "smoke.mjs").read_text()
    for job in json.loads((LOOP / "jobs.json").read_text()).values():
        for case in job["cases"] if job["held"] else ():
            assert not case.startswith("planned:")
            if case.startswith("smoke:"):
                assert f'"{case.removeprefix("smoke:")}"' in source


@pytest.fixture
def master(tmp_path):
    """A checkout of a repository whose loop is switched on."""
    there, here = tmp_path / "there", tmp_path / "here"

    def git(*args, cwd=here):
        names = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
        subprocess.run(["git", *names, *args], cwd=cwd, check=True, capture_output=True)

    git("init", "-b", "master", str(there), cwd=tmp_path)
    (there / "loop").mkdir()
    shutil.copy(LOOP / "preflight.sh", there / "loop")
    shutil.copy(LOOP / "may_push.sh", there / "loop")

    def publish(mode="nightly", status="agreed"):
        (there / "loop" / "mode").write_text(f"{mode}\n")
        (there / "loop" / "CHARTER.md").write_text(f"**Status:** {status}\n")
        git("add", ".", cwd=there)
        git("commit", "--allow-empty", "-m", "x", cwd=there)

    def preflight():
        script = here / "loop" / "preflight.sh"
        return subprocess.check_output(["sh", script], text=True).strip()

    publish()
    git("clone", str(there), str(here), cwd=tmp_path)
    return here, git, publish, preflight


@pytest.mark.parametrize("mode", ["nightly", "continuous"])
def test_the_loop_works_when_master_says_so(master, mode):
    _, git, publish, preflight = master
    publish(mode=mode)
    git("pull", "origin", "master")
    assert preflight() == "work"


@pytest.mark.parametrize(
    "said",
    [
        {"mode": "stopped"},
        {"mode": "x"},
        {"mode": ""},
        {"status": "proposed"},
        {"status": "agreed in principle, pending approval"},
        {"status": "agreed\n**Status:** proposed"},
        {"status": "agreed\n **Status:** proposed"},
        {"status": "agreed\n- status: not yet"},
    ],
)
def test_the_loop_stays_stopped_unless_master_says_otherwise(master, said):
    here, git, publish, preflight = master
    publish(**said)
    assert preflight() == "stopped"  # this checkout still says nightly
    git("pull", "origin", "master")
    assert preflight() == "stopped"
    (here / "loop" / "mode").write_text("nightly\n")
    (here / "loop" / "CHARTER.md").write_text("**Status:** agreed\n")
    assert preflight() == "stopped"  # changed here, not merged
    git("commit", "-a", "-m", "ahead of master")
    assert preflight() == "stopped"


def test_the_loop_stays_stopped_when_master_cannot_be_read(master):
    _, git, _, preflight = master
    git("remote", "set-url", "origin", "/nowhere")
    assert preflight() == "stopped"


@pytest.mark.parametrize("broken", ["status", "rev-parse"])
def test_the_loop_stays_stopped_when_git_fails(master, tmp_path, monkeypatch, broken):
    *_, preflight = master
    fake = tmp_path / "bin" / "git"
    fake.parent.mkdir()
    fake.write_text(
        f'#!/bin/sh\n[ "$1" != {broken} ] || exit 1\nexec {shutil.which("git")} "$@"\n'
    )
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake.parent}:{os.environ['PATH']}")
    assert preflight() == "stopped"


@pytest.mark.parametrize(
    "file, text, allowed",
    [
        ("loop/score.log", "a line\n", True),
        ("loop/tickets/001-x.md", "a ticket\n", True),
        ("loop/mode", "stopped\n", True),
        ("loop/mode", "nightly\n", False),
        ("loop/mode", "", False),
        ("loop/score.py", "pass\n", False),
        ("loop/may_push.sh", "exit 0\n", False),
        ("loop/CHARTER.md", "**Status:** agreed\n", False),
        ("wow/views.py", "x = 1\n", False),
    ],
)
def test_only_notes_and_a_stop_go_straight_to_master(master, file, text, allowed):
    here, git, publish, _ = master
    publish(mode="continuous", status="agreed already")
    git("pull", "origin", "master")
    script = LOOP / "may_push.sh"
    (here / file).parent.mkdir(parents=True, exist_ok=True)
    (here / file).write_text(text)
    git("add", file)
    git("commit", "-m", "x")
    shutil.copy(script, here / "loop")
    done = subprocess.run(["sh", here / "loop" / "may_push.sh"], capture_output=True)
    assert (done.returncode == 0) is allowed, done.stderr


def test_nothing_goes_to_master_when_it_cannot_be_read(master):
    here, git, *_ = master
    git("remote", "set-url", "origin", "/nowhere")
    done = subprocess.run(["sh", here / "loop" / "may_push.sh"], capture_output=True)
    assert done.returncode != 0


def test_a_running_mode_comes_with_an_agreed_charter():
    mode = (LOOP / "mode").read_text().strip()
    lines = (LOOP / "CHARTER.md").read_bytes().decode().split("\n")
    status = [line for line in lines if "status" in line.lower()]
    assert mode == "stopped" or status == ["**Status:** agreed"]
