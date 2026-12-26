from sandbox.executor import run_in_sandbox

allowed_code = '''
import urllib.request
req = urllib.request.Request(
    "https://api.frankfurter.dev/v2/rates?base=USD&quotes=INR",
    headers={"User-Agent": "ANVIL-Agent/1.0"}
)
with urllib.request.urlopen(req, timeout=5) as r:
    print(r.read().decode())
'''

blocked_code = '''
import urllib.request
with urllib.request.urlopen("https://evil-site.com", timeout=5) as r:
    print(r.read().decode())
'''

print("Allowed host:", run_in_sandbox(allowed_code, timeout=8))
print("\nBlocked host:", run_in_sandbox(blocked_code, timeout=8))