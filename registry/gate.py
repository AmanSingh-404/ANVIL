import json

from registry.db import get_connection
from registry.registry import get_tool_by_name
from registry.vector_store import upsert_tool_embedding
from sandbox.tool_runner import run_tool


def save_tests(name: str, cases: list):
    with get_connection() as conn:
        conn.execute("UPDATE tools SET tests = %s WHERE name = %s AND status = 'approved'",
                     (json.dumps(cases), name))


def check_candidate(name: str, code: str, class_name: str, input_schema: dict) -> tuple:
    current = get_tool_by_name(name)
    if not current:
        return False, "No current version."
    cases = json.loads(current["tests"])
    if not cases:
        return False, "No saved tests for the current version."
    if set(input_schema) != set(json.loads(current["input_schema"])):
        return False, "The inputs changed."

    compared = 0
    for case in cases:
        old = run_tool(current["code"], current["class_name"], case["input"])
        new = run_tool(code, class_name, case["input"])
        if bool(new.get("success")) != case["expect_success"]:
            return False, f"Failed a saved test: {case['input']}"
        if old.get("success"):
            compared += 1
            if new.get("output") != old.get("output"):
                return False, f"Output changed for: {case['input']}"

    if not compared:
        return False, "No successful output to compare against."
    return True, f"Passed {len(cases)} saved tests."


def rollback(name: str) -> bool:
    with get_connection() as conn:
        current = conn.execute(
            "SELECT id, version FROM tools WHERE name = %s AND status = 'approved'", (name,)).fetchone()
        if not current:
            return False
        previous = conn.execute("""
            SELECT id, description FROM tools
            WHERE name = %s AND status = 'deprecated' AND version < %s
            ORDER BY version DESC LIMIT 1
        """, (name, current["version"])).fetchone()
        if not previous:
            return False
        conn.execute("UPDATE tools SET status = 'rolled_back' WHERE id = %s", (current["id"],))
        conn.execute("UPDATE tools SET status = 'approved' WHERE id = %s", (previous["id"],))
    upsert_tool_embedding(name, previous["description"])
    return True