"""Supplemental CSV files: check one completely, then swap its rows in."""
import csv
import os
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Iterator

from csv_limits import set_max_csv_field_size_limit

set_max_csv_field_size_limit()


@dataclass(frozen=True)
class CsvDataset:
    name: str
    table: str
    csv_relpath: str
    sql_create_file: str
    columns: list[tuple[str, str, str]]  # (name in the file, name in the table, type)
    # Rows the source listed when the file was downloaded (data/*/README.md). Fewer
    # means the download stopped early. A newer download brings its own count, in a
    # .rows file beside it, which can only raise the bar: a wrong, small answer does
    # not let a cut-off file in. WOW_ALLOW_SHRINK=1 loads a smaller file anyway.
    source_rows: int = 1


def may_shrink() -> bool:
    return os.environ.get("WOW_ALLOW_SHRINK") == "1"


@contextmanager
def checked_copy(data_dir: Path, spec: CsvDataset) -> Iterator[tuple[IO[str], int]]:
    """Yield a copy that holds only the table's columns, and its number of rows.

    Raises ValueError or csv.Error for a file that is damaged or incomplete.
    """
    csv_path = data_dir / spec.csv_relpath
    with csv_path.open(
        newline="", encoding="utf-8-sig", errors="replace"
    ) as source, tempfile.NamedTemporaryFile(
        mode="w+", newline="", encoding="utf-8"
    ) as copy:
        reader = csv.DictReader(source, strict=True)
        header = list(reader.fieldnames or [])
        missing = [name for name, _, _ in spec.columns if name not in header]
        if missing or len(set(header)) != len(header):
            raise ValueError(f"{csv_path} has missing {missing} or repeated columns.")
        writer = csv.writer(copy)
        writer.writerow(dest for _, dest, _ in spec.columns)
        rows = 0
        for row in reader:
            rows += 1
            if None in row or None in row.values():
                raise ValueError(
                    f"{csv_path} line {reader.line_num} has the wrong number of columns."
                )
            writer.writerow(row[name].strip() for name, _, _ in spec.columns)
        count = csv_path.with_suffix(".rows")
        listed = spec.source_rows
        if count.exists():
            listed = max(listed, int(count.read_text()))
        if rows < (1 if may_shrink() else listed):
            raise ValueError(f"{csv_path} has {rows} rows; the source listed {listed}.")
        copy.seek(0)
        yield copy, rows


def replace_rows(conn, data_dir: Path, spec: CsvDataset) -> int:
    """The table keeps its rows unless the whole file is good, and no smaller."""
    with checked_copy(data_dir, spec) as (copy, rows), conn:
        with conn.cursor() as cursor:
            cursor.execute(f"LOCK TABLE {spec.table} IN SHARE ROW EXCLUSIVE MODE")
            cursor.execute(f"SELECT count(*) FROM {spec.table}")
            current = cursor.fetchone()[0]
            if rows < current and not may_shrink():
                raise ValueError(f"{spec.table} has {current} rows, the file {rows}.")
            cursor.execute(f"TRUNCATE {spec.table}")
            cursor.copy_expert(
                f"COPY {spec.table} ({','.join(dest for _, dest, _ in spec.columns)})"
                " FROM STDIN WITH CSV HEADER",
                copy,
            )
    return rows
