import os

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

load_dotenv()


def get_connection():
    # prepare_threshold=None keeps Neon's pooled connections happy
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, prepare_threshold=None)


def init_db():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tools (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                input_schema TEXT NOT NULL,
                code TEXT NOT NULL,
                class_name TEXT NOT NULL,
                version INTEGER NOT NULL DEFAULT 1,
                status TEXT NOT NULL DEFAULT 'approved',
                source TEXT NOT NULL DEFAULT 'forged',
                risk_tier TEXT NOT NULL DEFAULT 'side_effecting',
                success_count INTEGER NOT NULL DEFAULT 0,
                failure_count INTEGER NOT NULL DEFAULT 0,
                approval_count INTEGER NOT NULL DEFAULT 0,
                auto_approved INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS')
            )
        """)
        conn.execute("ALTER TABLE tools ADD COLUMN IF NOT EXISTS tests TEXT NOT NULL DEFAULT '[]'")