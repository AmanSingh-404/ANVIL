import os
import json
from groq import Groq
from dotenv import load_dotenv
import re
import ast
from sandbox.executor import run_in_sandbox
from .forge_log import log_forge_attempt
from registry.registry import add_tool
from critic.critic import review_code
from registry.vector_store import upsert_tool_embedding
from registry.registry import add_new_version, get_tool_by_name
from registry.gate import check_candidate, save_tests

load_dotenv()

client = Groq(api_key=os.getenv("GROQ_API_KEY"))

CODEGEN_SYSTEM_PROMPT = """You are the Tool Forge of an AI agent called ANVIL.

Your job: write a single, self-contained Python tool that fills a capability gap.

STRICT REQUIREMENTS:
1. The tool must be a class that subclasses `Tool` from `core.tool_base`.
2. It must define: name (str), description (str), input_schema (dict), risk_tier (str), and a run(self, **kwargs) method.
3. risk_tier must be either "read_only" (the tool only reads/computes, never writes files, sends anything,
   deletes anything, or has any external effect) or "side_effecting" (the tool writes, deletes, sends,
   or otherwise changes state outside its own return value). If genuinely unsure, use "side_effecting" — safer default.
4. run() must return a dict shaped like {"success": True, "output": ...} or {"success": False, "error": "..."}.
5. Only use Python standard library — no external packages, no network access, no file access outside a "scratch/" directory.
6. Wrap risky operations in try/except and return a clean error dict instead of raising.
7. Do NOT include the `from core.tool_base import Tool` import line yourself — it will be added automatically.
8. Output ONLY the Python class code. No explanation, no markdown fences, no extra text.

Example shape:

class ExampleTool(Tool):
    name = "example_tool"
    description = "Does something specific."
    input_schema = {"some_input": {"type": "string", "description": "..."}}
    risk_tier = "read_only"

    def run(self, **kwargs) -> dict:
        try:
            value = kwargs.get("some_input", "")
            result = value.upper()
            return {"success": True, "output": result}
        except Exception as e:
            return {"success": False, "error": str(e)}

NETWORK ACCESS: You may use urllib to call these specific allowlisted APIs
ONLY — no other network access is permitted:

- Currency exchange rates: https://api.frankfurter.dev/v2/rates
  Example: https://api.frankfurter.dev/v2/rates?base=USD&quotes=INR
  (parameter is "quotes", NOT "symbols" — this is a v2 API, older examples
  online use v1 syntax and will fail)

- Weather: https://api.open-meteo.com (see their docs for exact parameters)

For ANY request to these APIs, you MUST set a User-Agent header, or the
request will be rejected with a 403:
    req = urllib.request.Request(url, headers={"User-Agent": "ANVIL-Agent/1.0"})
    urllib.request.urlopen(req, timeout=5)

Always wrap network calls in try/except and return a clean error dict on
failure — timeouts and API errors are expected, not exceptional.
"""


def generate_tool_code(task_description: str, reason: str, prior_failure: str = None) -> str:
    user_prompt = f"""A user requested: "{task_description}"

No existing tool could handle it. Reason: {reason}

Write a new Tool class that would accomplish this task. Follow all requirements exactly."""

    if prior_failure:
        user_prompt += f"""

IMPORTANT: A previous attempt failed. Here is what went wrong — fix this specific issue:
{prior_failure}"""

    response = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=[
            {"role": "system", "content": CODEGEN_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.2,  # slight creativity allowed for code generation, unlike the Planner
    )

    raw = response.choices[0].message.content.strip()
    usage = {"prompt_tokens": response.usage.prompt_tokens, "completion_tokens": response.usage.completion_tokens}

    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.startswith("python"):
            raw = raw[6:]
        raw = raw.strip()

    return raw, usage


TEST_GEN_SYSTEM_PROMPT = """You are a test-writer for AI-generated tools.

Given a Tool class's code, write 2-3 test cases as a Python list of dicts.
Each dict must have:
- "input": a dict of kwargs to pass to run()
- "expect_success": True or False (whether you expect this call to succeed)

IMPORTANT rules for choosing expect_success:
- A normal, valid, well-formed input should expect_success: True
- An EMPTY REQUIRED STRING (e.g. filename="", or any field that represents a
  required name/path/identifier) is usually INVALID input and should expect
  the tool to either fail gracefully OR handle it with a sensible default —
  do not assume it succeeds unless the tool's purpose clearly treats empty
  string as meaningful (e.g. a text-formatting tool where empty text is valid).
- Missing optional keys should test whatever the tool's own kwargs.get()
  defaults imply.
- At least one test case should cover a genuinely normal, realistic input.
- Do not invent edge cases that don't make sense for the tool's actual purpose.

Output ONLY a valid Python list literal, nothing else. No markdown, no explanation.

Example output:
[
    {"input": {"text": "hello"}, "expect_success": True},
    {"input": {"text": ""}, "expect_success": True}
]
"""


def generate_test_cases(tool_code: str) -> list:
    user_prompt = f"""Here is the tool code:

{tool_code}

Write 2-3 test cases for it."""

    response = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=[
            {"role": "system", "content": TEST_GEN_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0,
    )

    raw = response.choices[0].message.content.strip()

    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.startswith("python"):
            raw = raw[6:]
        raw = raw.strip()

    usage = {"prompt_tokens": response.usage.prompt_tokens, "completion_tokens": response.usage.completion_tokens}
    try:
        import ast
        test_cases = ast.literal_eval(raw)
        return test_cases, usage
    except (ValueError, SyntaxError):
        return [], usage

def forge_tool(task_description: str, reason: str, max_attempts: int = 2, auto_register: bool = True) -> dict:
    """
    Given a task the agent couldn't accomplish with existing tools,
    generates a new tool, tests it in the sandbox, and reports the outcome.
    Registration (Phase 4) comes next — for now we just validate.
    """
    last_error = None
    total_tokens = {"prompt_tokens": 0, "completion_tokens": 0}

    def _accumulate(usage):
        total_tokens["prompt_tokens"] += usage.get("prompt_tokens", 0)
        total_tokens["completion_tokens"] += usage.get("completion_tokens", 0)

    for attempt in range(1, max_attempts + 1):
        generated_code, codegen_usage = generate_tool_code(task_description, reason, prior_failure=last_error)
        _accumulate(codegen_usage)
        class_name = _extract_class_name(generated_code)

        if not class_name:
            last_error = "Could not find a valid Tool subclass in generated code."
            continue

        test_cases, testgen_usage = generate_test_cases(generated_code)
        _accumulate(testgen_usage)
        if not test_cases:
            last_error = "Could not generate valid test cases."
            continue

        test_script = _build_test_script(generated_code, class_name, test_cases)
        sandbox_result = run_in_sandbox(test_script, timeout=10)

        if sandbox_result["success"] and "ALL_PASSED" in sandbox_result["stdout"]:
            critic_verdict = review_code(generated_code)
            _accumulate(critic_verdict.get("_usage", {}))

            if critic_verdict.get("verdict") != "approve":
                # Tests passed, but the Critic caught something the tests didn't.
                last_error = (
                    f"Critic rejected the code ({critic_verdict.get('verdict')}): "
                    f"{critic_verdict.get('reason')}"
                )
                continue  # retry with this feedback, same as a test failure

            try:
                tool_name, description, input_schema, risk_tier = _extract_tool_metadata(generated_code, class_name)
            except (SyntaxError, ValueError) as e:
                last_error = f"Invalid tool metadata: {e}"
                continue

            if auto_register:
                add_tool(
                    name=tool_name,
                    description=description,
                    input_schema=input_schema,
                    code=generated_code,
                    class_name=class_name,
                    source="forged",
                    risk_tier=risk_tier,
                )
                upsert_tool_embedding(tool_name, description)
                save_tests(tool_name, test_cases)
            result = {
                "success": True,
                "generated_code": generated_code,
                "class_name": class_name,
                "tool_name": tool_name,
                "risk_tier": risk_tier,
                "test_cases": test_cases,
                "test_output": sandbox_result["stdout"],
                "critic_verdict": critic_verdict,
                "attempts": attempt,
                "token_usage": dict(total_tokens),
            }
            log_forge_attempt(task_description, reason, result)
            return result
        else:
            last_error = (
                f"Tests failed.\nstdout: {sandbox_result['stdout']}\nstderr: {sandbox_result['stderr']}"
            )
            
            # Loop continues — retry with a fresh generation attempt

    # Only reached if the loop finishes without ever returning above —
    # i.e. every attempt failed.
    final_result = {
        "success": False,
        "error": f"Failed after {max_attempts} attempts. Last error: {last_error}",
        "token_usage": dict(total_tokens),
    }
    log_forge_attempt(task_description, reason, final_result)
    return final_result

def _extract_tool_metadata(tool_code: str, class_name: str):
    """Reads class attributes from the source. Never runs the generated code."""
    wanted = ("name", "description", "input_schema", "risk_tier")
    attrs = {}
    for node in ast.parse(tool_code).body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            for item in node.body:
                if isinstance(item, ast.Assign):
                    for target in item.targets:
                        if isinstance(target, ast.Name) and target.id in wanted:
                            attrs[target.id] = ast.literal_eval(item.value)

    missing = [k for k in ("name", "description", "input_schema") if k not in attrs]
    if missing:
        raise ValueError(f"Missing class attributes: {missing}")

    risk_tier = attrs.get("risk_tier")
    if risk_tier not in ("read_only", "side_effecting"):
        risk_tier = "side_effecting"
    return attrs["name"], attrs["description"], attrs["input_schema"], risk_tier

def _extract_class_name(tool_code: str) -> str:
    match = re.search(r"class\s+(\w+)\s*\(\s*Tool\s*\)", tool_code)
    return match.group(1) if match else None


def _build_test_script(tool_code: str, class_name: str, test_cases: list) -> str:
    test_script = f'''
import sys
sys.path.insert(0, r"{os.getcwd()}")
from core.tool_base import Tool

{tool_code}

instance = {class_name}()
test_cases = {test_cases}

all_passed = True
for i, case in enumerate(test_cases):
    try:
        result = instance.run(**case["input"])
        actual_success = result.get("success", False)
        expected_success = case["expect_success"]
        if actual_success == expected_success:
            print(f"TEST {{i}} PASS")
        else:
            print(f"TEST {{i}} FAIL - expected success={{expected_success}}, got {{actual_success}}, result={{result}}")
            all_passed = False
    except Exception as e:
        print(f"TEST {{i}} ERROR - {{e}}")
        all_passed = False

print("ALL_PASSED" if all_passed else "SOME_FAILED")
'''
    return test_script



def reforge_tool(tool_name: str) -> dict:
    """Re-forges a failing tool. The new version ships only if it passes the gate."""
    existing = get_tool_by_name(tool_name)
    if not existing:
        return {"success": False, "error": f"Tool '{tool_name}' not found for re-forging."}

    reason = (
        f"This tool (v{existing['version']}) failed {existing['failure_count']} of "
        f"{existing['success_count'] + existing['failure_count']} calls and needs improvement. "
        f"Keep the same input names: {existing['input_schema']}"
    )
    result = forge_tool(existing["description"], reason, auto_register=False)
    if not result.get("success"):
        return result

    _, description, input_schema, risk_tier = _extract_tool_metadata(
        result["generated_code"], result["class_name"]
    )
    passed, note = check_candidate(tool_name, result["generated_code"], result["class_name"], input_schema)
    if not passed:
        return {"success": False, "error": f"Rejected by the promotion gate: {note}"}

    add_new_version(
        name=tool_name,
        description=description,
        input_schema=input_schema,
        code=result["generated_code"],
        class_name=result["class_name"],
        risk_tier=risk_tier,
    )
    save_tests(tool_name, json.loads(existing["tests"]))
    upsert_tool_embedding(tool_name, description)
    result["new_version"] = get_tool_by_name(tool_name)["version"]
    return result