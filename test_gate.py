from eval.setup_db import use_eval_db

use_eval_db()

from registry.db import init_db, get_connection
from registry import registry as r
from registry.gate import save_tests, check_candidate, rollback

NAME = "zz_gate_test"
SCHEMA = {"text": {"type": "string"}}


def code(expression):
    return f'''
class T(Tool):
    def run(self, **kwargs):
        return {{"success": True, "output": {expression}}}
'''


init_db()
try:
    r.add_tool(NAME, "uppercases text", SCHEMA, code('kwargs["text"].upper()'), "T")
    save_tests(NAME, [{"input": {"text": "abc"}, "expect_success": True}])
    good = code('str.upper(kwargs["text"])')
    print("good:", check_candidate(NAME, good, "T", SCHEMA))
    print("bad:", check_candidate(NAME, code('kwargs["text"]'), "T", SCHEMA))
    r.add_new_version(NAME, "uppercases text", SCHEMA, good, "T", "read_only")
    print("after promote:", r.get_tool_by_name(NAME)["version"])
    print("rollback:", rollback(NAME), r.get_tool_by_name(NAME)["version"])
finally:
    with get_connection() as conn:
        conn.execute("DELETE FROM tools WHERE name = %s", (NAME,))
        conn.execute("DELETE FROM embeddings WHERE kind = 'tool' AND id = %s", (NAME,))