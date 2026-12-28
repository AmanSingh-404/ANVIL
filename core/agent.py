from core.planner import plan
from tools.calculator import CalculatorTool
from tools.read_file import ReadFileTool
from core.session import Session
from forge.tool_forge import forge_tool
from registry.registry import list_tools
import json
import re
from registry.registry import get_tool_by_name
from registry.registry import increment_approval_count, mark_auto_approved
from core.approval import request_approval_cli, offer_graduation
from core.audit_log import log_approval_event
from registry.vector_store import query_relevant_tools
from memory.reflection import reflect_and_store
from registry.vector_store import query_relevant_lessons
from registry.registry import record_tool_outcome
from registry.registry import needs_reforge
from forge.tool_forge import reforge_tool
from sandbox.tool_runner import run_tool

MAX_ITERATIONS = 5

# Registry of available tools (hardcoded for now — Phase 4 makes this dynamic)
TOOL_INSTANCES = {
    "calculator": CalculatorTool(),
    "read_file": ReadFileTool(),
}


def get_tool_descriptions(task_description: str = None, top_k: int = 5) -> list:
    hardcoded = [tool.to_registry_entry() for tool in TOOL_INSTANCES.values()]
    all_forged = {
        t["name"]: {
            "name": t["name"],
            "description": t["description"],
            "input_schema": json.loads(t["input_schema"]),
        }
        for t in list_tools()
    }

    if task_description is None or len(all_forged) <= top_k:
        # Small registry or no task context yet — just return everything
        return hardcoded + list(all_forged.values())

    relevant_names = query_relevant_tools(task_description, top_k=top_k)
    forged_subset = [all_forged[name] for name in relevant_names if name in all_forged]
    return hardcoded + forged_subset


FILE_CHANGE = re.compile(
    r"\b(append|write|save|create|delete|remove|edit|rename|overwrite)\b"
    r".{0,80}?(\b(file|folder|directory)\b|\b[\w-]+\.(txt|csv|json|md|log|py|html|css)\b)",
    re.IGNORECASE | re.DOTALL,
)

def run_agent(user_request: str, session: Session, approval_fn=None, trace: list = None) -> str:
    if approval_fn is None:
        approval_fn = request_approval_cli
    if trace is None:
        trace = []
    if FILE_CHANGE.search(user_request):
        return "[UNSUPPORTED] ANVIL can't create, change or delete files yet: tools run in a temporary sandbox."
    tools_available = get_tool_descriptions(task_description=user_request)
    task_context = ""  # scoped to this single task's tool-call trace
    executed_calls = {}  # (tool_name, sorted args json) -> result, prevents duplicate execution
    forged = False

    for iteration in range(MAX_ITERATIONS):
        relevant_lessons = query_relevant_lessons(user_request)
        lessons_text = "\n".join(f"[Lesson] {l}" for l in relevant_lessons) if relevant_lessons else ""
        full_context = session.as_context_string() + "\n" + task_context + "\n" + lessons_text
        decision = plan(user_request, tools_available, full_context)
        action = decision.get("action")
        usage = decision.get("_usage", {})
        trace.append({"type": "plan", "iteration": iteration + 1, "action": action, "tokens": usage})

        print(f"\n[Iteration {iteration + 1}] Planner decided: {action}")

        if action == "answer":
            final_answer = decision.get("content", "")
            reflect_and_store(user_request, task_context, final_answer)
            return final_answer

        elif action == "call_tool":
            tool_name = decision.get("tool_name")
            arguments = decision.get("arguments", {})
            call_key = (tool_name, json.dumps(arguments, sort_keys=True))

            if call_key in executed_calls:
                cached_result = executed_calls[call_key]
                print(f"  → Duplicate call detected for {tool_name} — reusing cached result, not re-executing.")
                trace.append({"type": "duplicate_skipped", "tool": tool_name, "arguments": arguments})
                task_context += (
                    f"\n[System] You already called {tool_name}({arguments}) and got: {cached_result}. "
                    f"Do NOT call this again — use this result to answer now."
                )
                continue

            tool = TOOL_INSTANCES.get(tool_name)

            if tool:
                print(f"  → Calling hardcoded tool {tool_name} with {arguments}")
                try:
                    result = tool.run(**arguments)
                except Exception as e:
                    result = {"success": False, "error": f"Tool crashed: {str(e)}"}
                if result.get("success"):
                    executed_calls[call_key] = result
                trace.append({"type": "tool_call", "tool": tool_name, "arguments": arguments, "result": result, "source": "hardcoded"})
            else:
                # Not hardcoded — try loading it from the registry
                stored_tool = get_tool_by_name(tool_name)
                if not stored_tool:
                    task_context += f"\n[System] Tool '{tool_name}' does not exist."
                    continue
                if stored_tool["risk_tier"] == "side_effecting" and not stored_tool["auto_approved"]:
                    approved = approval_fn(
                        tool_name, arguments, stored_tool["description"]
                    )
                    if not approved:
                        log_approval_event(tool_name, arguments, "denied")
                        result = {"success": False, "error": "User denied approval for this action."}
                        print(f"  → Denied by user.")
                        task_context += f"\n[Tool Call] {tool_name}({arguments}) -> DENIED by user"
                        continue

                    log_approval_event(tool_name, arguments, "approved")
                    new_count = increment_approval_count(tool_name)
                    if approval_fn is request_approval_cli and offer_graduation(tool_name, new_count):
                        mark_auto_approved(tool_name)
                        print(f"  → '{tool_name}' will now auto-approve going forward.")
                elif stored_tool["risk_tier"] == "side_effecting" and stored_tool["auto_approved"]:
                    log_approval_event(tool_name, arguments, "auto_approved")
                    print(f"  → '{tool_name}' is auto-approved, skipping prompt.")

                print(f"  → Calling forged tool {tool_name} with {arguments}")
                result = run_tool(stored_tool["code"], stored_tool["class_name"], arguments)

                record_tool_outcome(tool_name, succeeded=result.get("success", False))
                trace.append({"type": "tool_call", "tool": tool_name, "arguments": arguments, "result": result, "source": "forged"})
                if result.get("success"):
                    executed_calls[call_key] = result
                elif needs_reforge(tool_name):
                    # trace.append({"type": "tool_call", "tool": tool_name, "arguments": arguments, "result": result, "source": "forged"})
                    print(f"  → '{tool_name}' has crossed the failure threshold — attempting re-forge...")
                    reforge_result = reforge_tool(tool_name)
                    if reforge_result.get("success"):
                        print(f"  → Re-forged '{tool_name}' to v{reforge_result.get('new_version')} — will be used next time it's called.")
                    else:
                        print(f"  → Re-forge attempt failed: {reforge_result.get('error')}")

            print(f"  → Result: {result}")
            task_context += f"\n[Tool Call] {tool_name}({arguments}) -> {result}"

        elif action == "error":
            return "[ERROR] I couldn't plan that request. Please try again."

        elif action == "unsupported":
            reason = decision.get("reason", "This is outside ANVIL's capabilities.")
            print(f"  → Task is unsupported (known limitation): {reason}")
            return f"[UNSUPPORTED] {reason}"

        elif action == "no_tool_fits":
            reason = decision.get("reason", "Unknown capability gap.")
            if forged:
                return "[FORGE_FAILED] I built a tool, but it didn't fit this request."
            print(f"  → No existing tool fits. Reason: {reason}")
            print(f"  → Attempting to forge a new tool...")

            forge_result = forge_tool(user_request, reason)
            trace.append({
                "type": "forge_attempt",
                "success": forge_result.get("success"),
                "tool_name": forge_result.get("tool_name"),
                "critic_verdict": forge_result.get("critic_verdict"),
                "tokens": forge_result.get("token_usage", {}),
            })
            if forge_result.get("success"):
                print(f"\n  === TOOL FORGED, TESTED, AND CRITIC-APPROVED ===")
                print(f"  Class: {forge_result.get('class_name')}")
                print(f"  Attempts: {forge_result.get('attempts')}")
                print(f"  Critic verdict: {forge_result.get('critic_verdict')}")
                print(f"  Risk tier: {forge_result.get('risk_tier')}")
                print(f"  === END ===\n")
                forged = True
                tools_available = get_tool_descriptions(task_description=user_request)
                task_context += f"\n[System] New tool '{forge_result.get('tool_name')}' was created for this request. Call it now."
                continue
            else:
                return f"[FORGE_FAILED] Could not create a tool for this task. Reason: {forge_result.get('error')}"

        else:
            return f"[ERROR] Unrecognized planner action: {action}"

    return "[MAX_ITERATIONS_REACHED] Agent could not complete the task in time."


if __name__ == "__main__":
    print("ANVIL — type your request (or 'exit' to quit)\n")
    session = Session()
    while True:
        user_input = input("You: ").strip()
        if user_input.lower() in ("exit", "quit"):
            break
        answer = run_agent(user_input, session)
        session.add_turn("user", user_input)
        session.add_turn("agent", answer)
        print(f"\nANVIL: {answer}\n")