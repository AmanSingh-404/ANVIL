from eval.setup_db import use_eval_db

use_eval_db()

import forge.tool_forge as tf
from registry.db import init_db, get_connection
from registry import registry as r
from registry.gate import save_tests

NAME = "zz_reforge_test"
SCHEMA = {"text": {"type": "string"}}


def code(expression):
    return f'''
class T(Tool):
    name = "{NAME}"
    description = "uppercases text"
    input_schema = {{"text": {{"type": "string"}}}}
    risk_tier = "read_only"

    def run(self, **kwargs):
        return {{"success": True, "output": {expression}}}
'''


init_db()
try:
    r.add_tool(NAME, "uppercases text", SCHEMA, code('kwargs["text"].upper()'), "T")
    save_tests(NAME, [{"input": {"text": "abc"}, "expect_success": True}])
    for label, expression in [("bad", 'kwargs["text"]'), ("good", 'str.upper(kwargs["text"])')]:
        tf.forge_tool = lambda *a, **k: {"success": True, "generated_code": code(expression), "class_name": "T"}
        result = tf.reforge_tool(NAME)
        print(label, result["success"], result.get("error", ""), "version:", r.get_tool_by_name(NAME)["version"])
finally:
    with get_connection() as conn:
        conn.execute("DELETE FROM tools WHERE name = %s", (NAME,))
        conn.execute("DELETE FROM embeddings WHERE kind = 'tool' AND id = %s", (NAME,))