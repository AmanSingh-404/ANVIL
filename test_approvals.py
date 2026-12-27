import os, tempfile

os.environ["ANVIL_DATA_DIR"] = tempfile.mkdtemp()
os.environ["ANVIL_APPROVAL_TIMEOUT"] = "1"

from registry.db import init_db
from registry.migrate_add_risk_tier import migrate as risk
from registry.migrate_add_approval_tracking import migrate as tracking
from registry import registry as r
from core.approval import request_approval_web

init_db(); risk(); tracking()

r.add_tool("t", "d", {}, "code", "C")
r.increment_approval_count("t")
r.mark_auto_approved("t")
r.add_new_version("t", "d", {}, "new code", "C", "side_effecting")
tool = r.get_tool_by_name("t")
print("new version:", tool["version"], tool["approval_count"], tool["auto_approved"])
print("unanswered approved?", request_approval_web("s1")("t", {}, "d"))