import os
from pathlib import Path

from dotenv import load_dotenv
from daytona import Daytona

load_dotenv()

DEFAULT_TIMEOUT_SECONDS = int(os.getenv("ANVIL_SANDBOX_TIMEOUT", "3"))
ALLOWED_HOSTS = ["api.frankfurter.dev", "api.frankfurter.app", "api.open-meteo.com"]
TOOL_BASE = Path(__file__).resolve().parent.parent / "core" / "tool_base.py"


def _prelude() -> str:
    source = TOOL_BASE.read_text(encoding="utf-8")
    return f'''
import os, sys, types
os.makedirs("scratch", exist_ok=True)
_core = types.ModuleType("core")
_base = types.ModuleType("core.tool_base")
exec({source!r}, _base.__dict__)
_core.tool_base = _base
sys.modules["core"] = _core
sys.modules["core.tool_base"] = _base
'''


def _failure(message: str) -> dict:
    return {"success": False, "stdout": "", "stderr": message, "returncode": None}


def run_in_sandbox(code: str, timeout: int = DEFAULT_TIMEOUT_SECONDS, memory_limit_mb: int = None) -> dict:
    # memory_limit_mb is kept for old callers; Daytona sets its own limits.
    try:
        daytona = Daytona()
        sandbox = daytona.v2.create(wait_seconds=60, network_policy={"allow_domains": ALLOWED_HOSTS})
    except Exception as e:
        return _failure(f"Sandbox unavailable: {e}")

    try:
        result = sandbox.run_code(_prelude() + "\n" + code, timeout=timeout)
        ok = result.error is None and result.process.exit_code == 0
        return {
            "success": ok,
            "stdout": result.logs.stdout,
            "stderr": result.logs.stderr + ("" if result.error is None else str(result.error)),
            "returncode": result.process.exit_code,
        }
    except Exception as e:
        return _failure(f"Sandbox execution failed: {type(e).__name__}: {e}")
    finally:
        try:
            daytona.v2.delete(sandbox)
        except Exception as e:
            print(f"Warning: could not delete sandbox: {e}")