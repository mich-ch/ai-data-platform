"""Writes a batch of records into a RAW table: NDJSON file -> PUT to stage -> COPY INTO."""
import json
import re
import tempfile
from pathlib import Path

STAGE = "ACADEMY_DB.RAW.LANDING"
FILE_FORMAT = "ACADEMY_DB.RAW.JSON_FF"
SAFE_NAME = re.compile(r"^[A-Za-z0-9_]+$")


def write_batch(conn, source: str, table: str, batch_id: str, records: list[dict]) -> int:
    """Load records into ACADEMY_DB.RAW.<table>. Returns the number of rows loaded."""
    for name in (source, table, batch_id):
        if not SAFE_NAME.match(name):
            raise ValueError(f"Unsafe name: {name!r}")
    target = f"@{STAGE}/{source}/{batch_id}/"
    with tempfile.TemporaryDirectory() as tmp:
        batch_file = Path(tmp) / "batch.json"
        with batch_file.open("w", encoding="utf-8") as f:
            for record in records:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        cur = conn.cursor()
        cur.execute(f"PUT 'file://{batch_file.as_posix()}' {target} AUTO_COMPRESS=TRUE")
        cur.execute(f"""
            COPY INTO ACADEMY_DB.RAW.{table} (payload, _source, _file_name, _batch_id)
            FROM (SELECT $1, '{source}', METADATA$FILENAME, '{batch_id}' FROM {target})
            FILE_FORMAT = (FORMAT_NAME = '{FILE_FORMAT}')
            ON_ERROR = 'ABORT_STATEMENT'
        """)
        return sum(row[3] for row in cur.fetchall())  # rows_loaded per file
