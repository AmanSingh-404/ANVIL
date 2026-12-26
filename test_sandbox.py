from sandbox.executor import run_in_sandbox

cases = {
    "normal": "print(2 + 2)",
    "secret": "import os; print('GROQ_API_KEY' in os.environ)",
    "tool import": "from core.tool_base import Tool; print(Tool.__name__)",
    "crash": "raise ValueError('boom')",
    "blocked site": "import urllib.request; urllib.request.urlopen('https://example.com', timeout=5)",
    "allowed site": "import urllib.request; r = urllib.request.Request('https://api.frankfurter.dev/v2/rates?base=USD&quotes=INR', headers={'User-Agent': 'ANVIL'}); print(urllib.request.urlopen(r, timeout=5).status)",
    "infinite loop": "while True: pass",
}

for name, code in cases.items():
    r = run_in_sandbox(code, timeout=10)
    print(f"\n{name}: success={r['success']}")
    print((r["stdout"] + r["stderr"])[-300:])