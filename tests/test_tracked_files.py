"""This repository is public: files about real people must never be tracked in it.

Looks at file names only. Run it before every push; after one it is too late.
"""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPORTS_AND_DUMPS = (
    ".xlsx .xls .ods .numbers .dump .bak .sqlite .sqlite3 .db .parquet"
    " .zip .gz .tgz .7z .tar .bz2"
).split()
ENVIRONMENT_EXAMPLES = {".env.sample", "client/.env.local.sample"}


def tracked_files() -> list[str]:
    output = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    return [name for name in output.decode().split("\0") if name]


def test_no_spreadsheets_archives_or_database_dumps_are_tracked():
    found = [n for n in tracked_files() if Path(n).suffix.lower() in EXPORTS_AND_DUMPS]
    assert found == []


def test_the_data_folder_holds_only_notes():
    found = [
        n for n in tracked_files() if n.startswith("data/") and Path(n).suffix != ".md"
    ]
    assert found == []


def test_only_the_known_environment_examples_are_tracked():
    found = {n for n in tracked_files() if Path(n).name.startswith(".env")}
    assert found <= ENVIRONMENT_EXAMPLES
