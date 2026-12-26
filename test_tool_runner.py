from sandbox.tool_runner import run_tool

code = '''
class UpperTool(Tool):
    name = "upper"
    description = "Uppercases text."
    input_schema = {"text": {"type": "string"}}

    def run(self, **kwargs):
        return {"success": True, "output": kwargs["text"].upper()}
'''

print(run_tool(code, "UpperTool", {"text": "anvil"}))
print(run_tool(code, "UpperTool", {}))