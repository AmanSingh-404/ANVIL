from dotenv import load_dotenv
from daytona import Daytona

load_dotenv()

code = '''
import os, urllib.request
print("GROQ key visible:", "GROQ_API_KEY" in os.environ)
try:
    urllib.request.urlopen("https://example.com", timeout=5)
    print("Network: OPEN")
except Exception as e:
    print("Network: BLOCKED", type(e).__name__)
'''

daytona = Daytona()
sandbox = daytona.v2.create(wait_seconds=60, network_policy={"block_all": True})
try:
    response = sandbox.run_code(code)
    print(response.logs.stdout)
    print(response)
finally:
    daytona.v2.delete(sandbox)