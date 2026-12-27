import api_server as s

seen = []

def fake(message, session, **kwargs):
    if message == "boom":
        raise ValueError("secret detail")
    seen.append(session.as_context_string())
    return "ok"

s.run_agent = fake
client = s.app.test_client()

def chat(message, sid="a"):
    return client.post("/api/chat", json={"message": message}, headers={"X-Session-Id": sid})

chat("first")
chat("second")
print("memory:", "first" in seen[1])
print("error:", chat("boom").get_json())
codes = [chat("x", sid=str(i)).status_code for i in range(10)]
print("rate limited:", 429 in codes)