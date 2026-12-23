"""Writes a batch of records into a RAW table: NDJSON file -> PUT to stage -> COPY INTO."""
import json
import re
import tempfile
from pathlib import Path

# The loading dock inside Snowflake where files wait (created in infra/05)
STAGE = "ACADEMY_DB.RAW.LANDING"
# Tells Snowflake how to read our files: one JSON record per line
FILE_FORMAT = "ACADEMY_DB.RAW.JSON_FF"
# Names may contain only letters, digits and underscores
SAFE_NAME = re.compile(r"^[A-Za-z0-9_]+$")


def write_batch(conn, source: str, table: str, batch_id: str, records: list[dict]) -> int:
    """Load records into ACADEMY_DB.RAW.<table>. Returns the number of rows loaded."""
    # 1) Safety check: these names go straight into SQL, so refuse anything unusual (SQL injection)
    for name in (source, table, batch_id):
        if not SAFE_NAME.match(name):
            raise ValueError(f"Unsafe name: {name!r}")
    # 2) Each batch gets its own folder on the stage: source/batch_id
    target = f"@{STAGE}/{source}/{batch_id}/"
    # 3) Make a temporary folder on the laptop; it is deleted by itself at the end
    with tempfile.TemporaryDirectory() as tmp:
        batch_file = Path(tmp) / "batch.json"
        # 4) Write the records to batch.json, one JSON record per line
        with batch_file.open("w", encoding="utf-8") as f:
            for record in records:
                # ensure_ascii=False keeps letters such as é and ü readable
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        # 5) Use the connection that run.py already opened (no login happens in this file)
        cur = conn.cursor()
        # 6) PUT: upload the file from the laptop to the stage, compressed
        cur.execute(f"PUT 'file://{batch_file.as_posix()}' {target} AUTO_COMPRESS=TRUE")
        # 7) COPY INTO: turn each line of the file into one row of the RAW table
        # $1 is the whole JSON record; the other columns say which source, file and batch it came from
        # ABORT_STATEMENT means: if one record is broken, load nothing
        cur.execute(f"""
            COPY INTO ACADEMY_DB.RAW.{table} (payload, _source, _file_name, _batch_id)
            FROM (SELECT $1, '{source}', METADATA$FILENAME, '{batch_id}' FROM {target})
            FILE_FORMAT = (FORMAT_NAME = '{FILE_FORMAT}')
            ON_ERROR = 'ABORT_STATEMENT'
        """)
        # 8) Return how many rows were loaded, so run.py can write it in the log
        return sum(row[3] for row in cur.fetchall())  # rows_loaded per file
