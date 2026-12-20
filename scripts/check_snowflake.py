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