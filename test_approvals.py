import os
import uuid

os.environ["ANVIL_APPROVAL_TIMEOUT"] = "1"

from registry.db import init_db, get_connection
from registry import registry as r
from core.approval import request_approval_web

name = f"zz_test_{uuid.uuid4().hex}"
init_db()

try:
    r.add_tool(name, "d", {}, "code", "C")
    r.increment_approval_count(name)
    r.mark_auto_approved(name)
    r.add_new_version(name, "d", {}, "new code", "C", "side_effecting")
    tool = r.get_tool_by_name(name)
    print("new version:", tool["version"], tool["approval_count"], tool["auto_approved"])
    print("unanswered approved?", request_approval_web("s1")(name, {}, "d"))
finally:
    with get_connection() as conn:
        conn.execute("DELETE FROM tools WHERE name = %s", (name,))