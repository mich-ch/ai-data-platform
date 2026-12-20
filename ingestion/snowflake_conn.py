"""Single place to open Snowflake connections for pipeline code."""
import os
from pathlib import Path

import snowflake.connector
from dotenv import load_dotenv

load_dotenv()  # reads .env from the project root into environment variables


def get_connection(role: str | None = None, warehouse: str | None = None):
    """Connect as the service user using key-pair (JWT) authentication."""
    key_path = Path(os.environ["SNOWFLAKE_PRIVATE_KEY_PATH"]).expanduser()
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        authenticator="SNOWFLAKE_JWT",
        private_key_file=str(key_path),
        role=role or os.environ.get("SNOWFLAKE_ROLE"),
        warehouse=warehouse or os.environ.get("SNOWFLAKE_WAREHOUSE"),
        database=os.environ.get("SNOWFLAKE_DATABASE"),
    )