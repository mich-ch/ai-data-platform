"""Ingestion entry point: run one configured source end to end.

    python -m ingestion.run hcp_crm
    python -m ingestion.run hco_file
"""
import argparse
import logging
import argparse
import logging
import os
import uuid
from pathlib import Path

import yaml

# Our own files: the two connectors, the RAW writer and the Snowflake login
from ingestion.connectors import file, rest_api
from ingestion.raw_writer import write_batch
from ingestion.snowflake_conn import get_connection

# Phone book of connectors: the 'type' in sources.yaml -> the function to call
CONNECTORS = {"rest_api": rest_api.extract, "file": file.extract}  # type name -> extract function
# Full path of sources.yaml, which sits in the same folder as this file
SOURCES_FILE = Path(__file__).resolve().parent / "sources.yaml"
# Prints the progress messages you see in the terminal
log = logging.getLogger("ingestion")


def last_watermark(cur, source: str) -> str | None:
    """Highest watermark of the last successful run for this source, or None (first run)."""
    # Ask the log for the newest bookmark, counting only successful runs of this source
    cur.execute("SELECT MAX(watermark_to) FROM ACADEMY_DB.RAW.INGEST_LOG "
                "WHERE source = %s AND status = 'SUCCESS'", (source,))
    # The answer is one row with one value: the bookmark (None on the first run)
    return cur.fetchone()[0]


def run(source: str) -> None:
    # 1) Read sources.yaml and keep only the settings of this source
    cfg = yaml.safe_load(SOURCES_FILE.read_text(encoding="utf-8"))["sources"][source]
    # 2) Create a unique id for this run; it is saved on every row and in the log
    batch_id = uuid.uuid4().hex
    # True = load only what changed; False = load everything
    incremental = cfg.get("load_mode") == "incremental"

    # 3) Log in to Snowflake; the connection closes by itself at the end, even after an error
    with get_connection() as conn:
        # The cursor sends SQL to Snowflake and reads the answers
        cur = conn.cursor()
        # 4) Find the bookmark: where the last successful run stopped (None = take everything)
        since = last_watermark(cur, source) if incremental else None
        # 5) Write a STARTED row in the log before doing any work
        #    pipeline_run_id = the id of the whole pipeline run (Airflow sets it; "manual" when you run by hand)
        pipeline_run_id = os.environ.get("PIPELINE_RUN_ID", "manual")
        cur.execute("INSERT INTO ACADEMY_DB.RAW.INGEST_LOG (batch_id, source, target_table, status, watermark_from, "
                    "pipeline_run_id) VALUES (%s, %s, %s, 'STARTED', %s, %s)",
                    (batch_id, source, cfg["target_table"], since, pipeline_run_id))
        try:
            # 6) EXTRACT: pick the connector by its type, call it, and collect all the records in a list
            records = list(CONNECTORS[cfg["type"]](cfg, since))
            log.info("%s: extracted %d records (since=%s)", source, len(records), since)
            # 7) Work out the new bookmark: the newest updated_at in this batch
            wm_field = cfg.get("watermark_field")
            new_wm = max((r[wm_field] for r in records), default=since) if wm_field else None
            # 8) LOAD: hand the open connection and the records to raw_writer.py (skipped if there are none)
            loaded = write_batch(conn, source, cfg["target_table"], batch_id, records) if records else 0
            # 9) All good: mark the run SUCCESS and save the row counts and the new bookmark
            cur.execute("UPDATE ACADEMY_DB.RAW.INGEST_LOG SET status = 'SUCCESS', rows_extracted = %s, "
                        "rows_loaded = %s, watermark_to = %s, finished_at = CURRENT_TIMESTAMP() WHERE batch_id = %s",
                        (len(records), loaded, new_wm, batch_id))
            log.info("%s: batch %s loaded %d rows into RAW.%s", source, batch_id, loaded, cfg["target_table"])
        # If anything in the try block failed, we land here
        except Exception as exc:
            # Mark the run FAILED and save the error text; the bookmark does not move
            cur.execute("UPDATE ACADEMY_DB.RAW.INGEST_LOG SET status = 'FAILED', error_message = %s, "
                        "finished_at = CURRENT_TIMESTAMP() WHERE batch_id = %s", (str(exc)[:1000], batch_id))
            log.error("%s: batch %s FAILED: %s", source, batch_id, exc)
            # Pass the error on, so the terminal (and later Airflow) knows the run failed
            raise


# Runs only when you start this file yourself: python -m ingestion.run hcp_crm
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # Read the source name you typed after the command
    parser = argparse.ArgumentParser(description="Run one ingestion source.")
    parser.add_argument("source", help="Source name from ingestion/sources.yaml")
    # Start the pipeline for that source
    run(parser.parse_args().source)