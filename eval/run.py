import json
import re
import sys
import time
from pathlib import Path

from eval.setup_db import use_eval_db

use_eval_db()  # must run before the agent touches the database

from groq import RateLimitError

from core.agent import run_agent
from core.session import Session

HERE = Path(__file__).parent
RESULTS = HERE / "results.jsonl"


def correct(answer, expected):
    pattern = r"(?<![\w.])" + re.escape(expected) + r"(?!\w)(?!\.\d)"
    return re.search(pattern, answer, re.IGNORECASE) is not None


def run_task(task):
    trace, seconds = [], 0.0
    for _ in range(3):
        start = time.time()
        try:
            answer = run_agent(task["prompt"], Session(), approval_fn=lambda *a: True, trace=trace)
        except RateLimitError:
            answer = "[ERROR] rate limit"
        except Exception as e:
            answer = f"[CRASH] {type(e).__name__}: {e}"
        seconds += time.time() - start
        if not answer.startswith("[ERROR]"):
            break
        print("  waiting 60s...")
        time.sleep(60)
    else:
        return None

    forged = any(s["type"] == "forge_attempt" and s["success"] for s in trace)
    called = any(s.get("action") == "call_tool" for s in trace)
    tokens = sum(s.get("tokens", {}).get("prompt_tokens", 0) + s.get("tokens", {}).get("completion_tokens", 0)
                 for s in trace)
    return {**task, "answer": answer, "success": correct(answer, task["expected"]), "forged": forged,
            "used_tool": called, "reused": called and not forged, "tokens": tokens,
            "seconds": round(seconds, 1)}


tasks = json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))
done = set()
if RESULTS.exists():
    done = {json.loads(line)["id"] for line in RESULTS.read_text(encoding="utf-8").splitlines()}

limit = int(sys.argv[1]) if len(sys.argv) > 1 else len(tasks)
for task in [t for t in tasks if t["id"] not in done][:limit]:
    print(f"\n### {task['id']}")
    result = run_task(task)
    if result is None:
        print("Stopped: still failing after 3 tries. Run again later to resume.")
        break
    with RESULTS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(result) + "\n")
    print(f"### success={result['success']} forged={result['forged']} reused={result['reused']} "
          f"tokens={result['tokens']} time={result['seconds']}s")
    time.sleep(20)  # stay under free-tier rate limits