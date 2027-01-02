"""A licence download is kept only together with the city's own count of its rows."""
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "fetch_business_licenses.sh"
CURL = """#!/bin/sh
for last; do :; done
case "$last" in
*count*) printf '%s' "$ANSWER"; exit "$ANSWER_EXIT" ;;
esac
while [ "$1" != -o ]; do shift; done
echo new > "$2"
exit "$EXPORT_EXIT"
"""


@pytest.fixture
def fetch(tmp_path):
    (tmp_path / "corporate").mkdir()
    (tmp_path / "corporate" / "chicago_business_licenses.csv").write_text("old\n")
    (tmp_path / "curl").write_text(CURL)
    (tmp_path / "curl").chmod(0o755)

    def run(answer, answer_exit=0, export_exit=0):
        settings = {
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "ANSWER": answer,
            "ANSWER_EXIT": str(answer_exit),
            "EXPORT_EXIT": str(export_exit),
        }
        done = subprocess.run(
            ["sh", SCRIPT, tmp_path], env=settings, capture_output=True
        )
        files = (tmp_path / "corporate").glob("chicago_business_licenses.*")
        return done.returncode, {file.suffix: file.read_text() for file in files}

    return run


def test_the_file_arrives_with_its_count(fetch):
    code, files = fetch('"count"\n"1215217"\n')
    assert code == 0
    assert files == {".csv": "new\n", ".rows": "1215217\n"}


@pytest.mark.parametrize(
    "answer, exit_code",
    [
        ('"count"\n"1', 18),  # the connection broke
        ('"count"\n"1215217"\n', 22),
        ('"count"\n"1', 0),  # cut off, yet no error
        ('"total"\n"1215217"\n', 0),
        ("", 0),
        ('"count"\n', 0),
        ('"count"\n"0"\n', 0),
        ('"count"\n"12 34"\n', 0),
        ('"count"\n"12\r34"\n', 0),
        ('"count"\n"12"\n"34"\n', 0),
        ("<html>\n404\n</html>\n", 0),
    ],
    ids=[
        "broken",
        "refused",
        "open",
        "heading",
        "empty",
        "none",
        "zero",
        "gap",
        "return",
        "two",
        "page",
    ],
)
def test_without_a_clear_count_nothing_changes(fetch, answer, exit_code):
    code, files = fetch(answer, answer_exit=exit_code)
    assert code != 0
    assert files == {".csv": "old\n"}


def test_a_failed_download_keeps_the_old_file(fetch):
    code, files = fetch('"count"\n"1215217"\n', export_exit=18)
    assert code != 0
    assert files[".csv"] == "old\n" and ".rows" not in files
