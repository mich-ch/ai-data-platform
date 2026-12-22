"""Run the Snowflake checks for a given fast-track day and print the results."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make 'ingestion' importable
from ingestion.snowflake_conn import get_connection  # noqa: E402

CHECKS = {
    2: [
        ("Session context",
         "SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE(), CURRENT_REGION(), CURRENT_VERSION()"),
        ("Schemas visible to LOADER_ROLE", "SHOW SCHEMAS IN DATABASE ACADEMY_DB"),
        ("Grants to LOADER_ROLE", "SHOW GRANTS TO ROLE LOADER_ROLE"),
    ],
        3: [
        ("Rows per RAW table and batch",
         "SELECT 'HCP_PROFILES' AS tbl, _source, _batch_id, COUNT(*) AS rows_loaded, MAX(_loaded_at) AS loaded_at "
         "FROM ACADEMY_DB.RAW.HCP_PROFILES GROUP BY 1, 2, 3 "
         "UNION ALL SELECT 'HCO_PROFILES', _source, _batch_id, COUNT(*), MAX(_loaded_at) "
         "FROM ACADEMY_DB.RAW.HCO_PROFILES GROUP BY 1, 2, 3"),
        ("Sample HCP payloads",
         "SELECT payload:hcp_id::string, payload:name.last::string, "
         "payload:specialties[0].description::string, payload:address.country::string "
         "FROM ACADEMY_DB.RAW.HCP_PROFILES LIMIT 5"),
        ("Files in the landing stage", "LIST @ACADEMY_DB.RAW.LANDING"),
    ],

        4: [
        ("Ingestion runs",
         "SELECT source, status, rows_extracted, rows_loaded, watermark_from, watermark_to, "
         "started_at, LEFT(error_message, 80) AS error FROM ACADEMY_DB.RAW.INGEST_LOG ORDER BY started_at"),
        ("Rows per RAW table and source",
         "SELECT 'HCP_PROFILES' AS tbl, _source, COUNT(*) AS rows_total, COUNT(DISTINCT _batch_id) AS batches "
         "FROM ACADEMY_DB.RAW.HCP_PROFILES GROUP BY 1, 2 "
         "UNION ALL SELECT 'HCO_PROFILES', _source, COUNT(*), COUNT(DISTINCT _batch_id) "
         "FROM ACADEMY_DB.RAW.HCO_PROFILES GROUP BY 1, 2"),
    ],
}


def run(day: int) -> None:
    checks = CHECKS.get(day)
    if not checks:
        print(f"No Snowflake checks defined for day {day}.")
        return
    with get_connection() as conn:
        cur = conn.cursor()
        for title, sql in checks:
            print(f"\n--- {title} ---\n{sql}")
            try:
                cur.execute(sql)
                print(" | ".join(col[0] for col in cur.description))
                for row in cur.fetchall():
                    print(" | ".join(str(v) for v in row))
            except Exception as exc:  # report and continue with the next check
                print(f"ERROR: {exc}")


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else 0)