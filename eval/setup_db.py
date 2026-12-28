import os

import psycopg
from dotenv import load_dotenv
from psycopg.conninfo import make_conninfo

load_dotenv()

EVAL_DB = "anvil_eval"


def use_eval_db():
    """Points this process at the test database. The live one isn't touched."""
    os.environ["DATABASE_URL"] = make_conninfo(os.environ["DATABASE_URL"], dbname=EVAL_DB)


if __name__ == "__main__":
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (EVAL_DB,)).fetchone():
            conn.execute(f"CREATE DATABASE {EVAL_DB}")

    use_eval_db()
    from registry.db import init_db, get_connection

    init_db()
    with get_connection() as conn:
        row = conn.execute("SELECT current_database() AS db, COUNT(*) AS n FROM tools").fetchone()
    print(f"Database: {row['db']}, tools: {row['n']}")