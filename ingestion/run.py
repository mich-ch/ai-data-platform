"""Ingestion entry point: run one configured source end to end.

    python -m ingestion.run hcp_crm
    python -m ingestion.run hco_file
"""
import argparse
import logging
import uuid
from pathlib import Path

import yaml

from ingestion.connectors import file, rest_api
from ingestion.raw_writer import write_batch
from ingestion.snowflake_conn import get_connection

CONNECTORS = {"rest_api": rest_api.extract, "file": file.extract}  # type name -> extract function
SOURCES_FILE = Path(__file__).resolve().parent / "sources.yaml"
log = logging.getLogger("ingestion")


def last_watermark(cur, source: str) -> str | None:
    """Highest watermark of the last successful run for this source, or None (first run)."""
    cur.execute("SELECT MAX(watermark_to) FROM ACADEMY_DB.RAW.INGEST_LOG "
                "WHERE source = %s AND status = 'SUCCESS'", (source,))
    return cur.fetchone()[0]


def run(source: str) -> None:
    cfg = yaml.safe_load(SOURCES_FILE.read_text(encoding="utf-8"))["sources"][source]
    batch_id = uuid.uuid4().hex
    incremental = cfg.get("load_mode") == "incremental"

    with get_connection() as conn:
        cur = conn.cursor()
        since = last_watermark(cur, source) if incremental else None
        cur.execute("INSERT INTO ACADEMY_DB.RAW.INGEST_LOG (batch_id, source, target_table, status, watermark_from) "
                    "VALUES (%s, %s, %s, 'STARTED', %s)", (batch_id, source, cfg["target_table"], since))
        try:
            records = list(CONNECTORS[cfg["type"]](cfg, since))
            log.info("%s: extracted %d records (since=%s)", source, len(records), since)
            wm_field = cfg.get("watermark_field")
            new_wm = max((r[wm_field] for r in records), default=since) if wm_field else None
            loaded = write_batch(conn, source, cfg["target_table"], batch_id, records) if records else 0
            cur.execute("UPDATE ACADEMY_DB.RAW.INGEST_LOG SET status = 'SUCCESS', rows_extracted = %s, "
                        "rows_loaded = %s, watermark_to = %s, finished_at = CURRENT_TIMESTAMP() WHERE batch_id = %s",
                        (len(records), loaded, new_wm, batch_id))
            log.info("%s: batch %s loaded %d rows into RAW.%s", source, batch_id, loaded, cfg["target_table"])
        except Exception as exc:
            cur.execute("UPDATE ACADEMY_DB.RAW.INGEST_LOG SET status = 'FAILED', error_message = %s, "
                        "finished_at = CURRENT_TIMESTAMP() WHERE batch_id = %s", (str(exc)[:1000], batch_id))
            log.error("%s: batch %s FAILED: %s", source, batch_id, exc)
            raise


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Run one ingestion source.")
    parser.add_argument("source", help="Source name from ingestion/sources.yaml")
    run(parser.parse_args().source)
