"""Upload the policy PDFs (ai/docs/*.pdf) to the Snowflake stage ACADEMY_DB.AI.POLICY_DOCS.

    python -m ai.upload_policies

Runs as the dbt robot user (SVC_TRANSFORM / TRANSFORMER_ROLE), which owns the AI objects.
"""
import os
from pathlib import Path

from ingestion.snowflake_conn import get_connection

# 1) Where the PDFs are on the laptop, and the stage they go to (created in ai/02_knowledge_base.sql)
DOCS = Path(__file__).resolve().parent / "docs"
STAGE = "@ACADEMY_DB.AI.POLICY_DOCS"


def main() -> None:
    pdfs = sorted(DOCS.glob("*.pdf"))
    if not pdfs:
        raise SystemExit("No PDFs in ai/docs. Run: python -m ai.make_policy_pdfs")
    # 2) Log in as SVC_TRANSFORM, on the AI warehouse
    with get_connection(role="TRANSFORMER_ROLE", warehouse="AI_WH",
                        user=os.environ["SNOWFLAKE_TRANSFORM_USER"],
                        key_path=os.environ["SNOWFLAKE_TRANSFORM_KEY_PATH"]) as conn:
        cur = conn.cursor()
        for pdf in pdfs:
            # 3) PUT = upload. AUTO_COMPRESS=FALSE keeps it a real .pdf (not .pdf.gz), which AI_PARSE_DOCUMENT needs.
            #    OVERWRITE=TRUE replaces an older version of the same file.
            cur.execute(f"PUT 'file://{pdf.as_posix()}' {STAGE} AUTO_COMPRESS=FALSE OVERWRITE=TRUE")
            print(f"Uploaded {pdf.name}: {cur.fetchone()[6]}")   # 7th column = status (UPLOADED / SKIPPED)
        # 4) Update the stage's file list (directory table), so DIRECTORY(@stage) sees the new files
        cur.execute(f"ALTER STAGE {STAGE[1:]} REFRESH")
        # 5) Show what is on the stage now
        cur.execute(f"LIST {STAGE}")
        for name, size, *_ in cur.fetchall():
            print(f"  on stage: {name} ({size} bytes)")


if __name__ == "__main__":
    main()