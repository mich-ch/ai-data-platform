"""First loader: one local file (JSON or CSV) -> a RAW table, with load metadata."""
import argparse
import csv
import json
import re
import sys
import tempfile
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make 'ingestion' importable
from ingestion.snowflake_conn import get_connection  # noqa: E402

STAGE = "ACADEMY_DB.RAW.LANDING"
FILE_FORMAT = "ACADEMY_DB.RAW.JSON_FF"
SAFE_NAME = re.compile(r"^[A-Za-z0-9_]+$")  # letters, digits, underscore only


def read_records(path: Path) -> list[dict]:
    """Read a source file into a list of records (dicts), without changing any values."""
    suffix = path.suffix.lower()
    if suffix == ".json":
        with path.open(encoding="utf-8") as f:
            return json.load(f)
    if suffix == ".csv":
        with path.open(encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    raise ValueError(f"Unsupported file type: {suffix}")


def write_ndjson(records: list[dict], folder: str) -> Path:
    """Write records as newline-delimited JSON: one object per line."""
    out = Path(folder) / "batch.json"
    with out.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return out


def load(source: str, file_path: str, table: str) -> None:
    for name in (source, table):
        if not SAFE_NAME.match(name):
            raise ValueError(f"Unsafe name: {name!r}")

    records = read_records(Path(file_path))
    batch_id = uuid.uuid4().hex
    target = f"@{STAGE}/{source}/{batch_id}/"
    print(f"Read {len(records)} records from {file_path}; batch {batch_id}")

    with tempfile.TemporaryDirectory() as tmp, get_connection() as conn:
        batch_file = write_ndjson(records, tmp)
        cur = conn.cursor()

        # 1) Upload the batch file to the landing stage (compressed, encrypted)
        cur.execute(f"PUT 'file://{batch_file.as_posix()}' {target} AUTO_COMPRESS=TRUE")

        # 2) Bulk-load it into RAW, adding load metadata
        cur.execute(f"""
            COPY INTO ACADEMY_DB.RAW.{table} (payload, _source, _file_name, _batch_id)
            FROM (
                SELECT $1, '{source}', METADATA$FILENAME, '{batch_id}'
                FROM {target}
            )
            FILE_FORMAT = (FORMAT_NAME = '{FILE_FORMAT}')
            ON_ERROR = 'ABORT_STATEMENT'
        """)
        for row in cur.fetchall():
            print("COPY result:", row[:4])  # file, status, rows_parsed, rows_loaded


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load one file into a RAW table.")
    parser.add_argument("--source", required=True, help="Source name, e.g. hcp_crm")
    parser.add_argument("--file", required=True, help="Path to a .json or .csv file")
    parser.add_argument("--table", required=True, help="RAW table name, e.g. HCP_PROFILES")
    args = parser.parse_args()
    load(args.source, args.file, args.table)