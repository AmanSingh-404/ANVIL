import json
from registry.db import get_connection

FAILURE_RATE_THRESHOLD = 0.5  # if 50%+ of calls fail
MIN_CALLS_BEFORE_CHECK = 3    # don't judge a tool on 1-2 calls, too noisy


def add_tool(name: str, description: str, input_schema: dict, code: str,
             class_name: str, source: str = "forged", risk_tier: str = "side_effecting") -> int:
    with get_connection() as conn:
        row = conn.execute("""
            INSERT INTO tools (name, description, input_schema, code, class_name, source, risk_tier)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id
        """, (name, description, json.dumps(input_schema), code, class_name, source, risk_tier)).fetchone()
    return row["id"]


def get_tool_by_name(name: str) -> dict:
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM tools WHERE name = %s AND status = 'approved' ORDER BY version DESC LIMIT 1",
            (name,)
        ).fetchone()


def list_tools(status: str = "approved") -> list:
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM tools WHERE status = %s ORDER BY name, version DESC",
            (status,)
        ).fetchall()


def deprecate_tool(name: str):
    with get_connection() as conn:
        conn.execute("UPDATE tools SET status = 'deprecated' WHERE name = %s", (name,))


def record_tool_outcome(name: str, succeeded: bool):
    column = "success_count" if succeeded else "failure_count"
    with get_connection() as conn:
        conn.execute(
            f"UPDATE tools SET {column} = {column} + 1 WHERE name = %s AND status = 'approved'",
            (name,)
        )


def increment_approval_count(name: str) -> int:
    with get_connection() as conn:
        row = conn.execute("""
            UPDATE tools SET approval_count = approval_count + 1
            WHERE name = %s AND status = 'approved'
            RETURNING approval_count
        """, (name,)).fetchone()
    return row["approval_count"] if row else 0


def mark_auto_approved(name: str):
    with get_connection() as conn:
        conn.execute("UPDATE tools SET auto_approved = 1 WHERE name = %s AND status = 'approved'", (name,))


def needs_reforge(name: str) -> bool:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT success_count, failure_count FROM tools WHERE name = %s AND status = 'approved'",
            (name,)
        ).fetchone()

    if not row:
        return False

    total = row["success_count"] + row["failure_count"]
    if total < MIN_CALLS_BEFORE_CHECK:
        return False

    return row["failure_count"] / total >= FAILURE_RATE_THRESHOLD


def add_new_version(name: str, description: str, input_schema: dict, code: str,
                    class_name: str, risk_tier: str, source: str = "forged") -> int:
    """
    Deprecates the current approved version of `name` and inserts a new one
    with an incremented version number. Old versions are kept, never deleted.
    """
    with get_connection() as conn:
        old = conn.execute(
            "SELECT version FROM tools WHERE name = %s AND status = 'approved'", (name,)
        ).fetchone()
        new_version = (old["version"] + 1) if old else 1

        conn.execute("UPDATE tools SET status = 'deprecated' WHERE name = %s AND status = 'approved'", (name,))

        row = conn.execute("""
            INSERT INTO tools (name, description, input_schema, code, class_name, source, risk_tier, version)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
        """, (name, description, json.dumps(input_schema), code, class_name, source, risk_tier, new_version)).fetchone()
    return row["id"]