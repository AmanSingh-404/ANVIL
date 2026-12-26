import json
import uuid

from sandbox.executor import run_in_sandbox


def run_tool(code: str, class_name: str, arguments: dict) -> dict:
    if not class_name.isidentifier():
        return {"success": False, "error": "Invalid tool class name."}

    marker = f"RESULT-{uuid.uuid4().hex}:"
    script = f'''
import json
from core.tool_base import Tool

{code}

result = {class_name}().run(**json.loads({json.dumps(arguments)!r}))
print("\\n{marker}" + json.dumps(result, default=str))
'''
    run = run_in_sandbox(script, timeout=10)

    for line in reversed(run["stdout"].splitlines()):
        if line.startswith(marker):
            try:
                result = json.loads(line[len(marker):])
            except json.JSONDecodeError:
                break
            if isinstance(result, dict):
                return result
            break

    return {"success": False, "error": f"Forged tool failed: {run['stderr'][-500:]}"}