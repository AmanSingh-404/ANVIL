import httpx
from groq import RateLimitError

import core.planner as planner
import api_server


def fake_create(**kwargs):
    response = httpx.Response(429, request=httpx.Request("POST", "http://test"))
    raise RateLimitError("limit", response=response, body=None)


planner.client.chat.completions.create = fake_create

reply = api_server.app.test_client().post(
    "/api/chat", json={"message": "hello"}, headers={"X-Session-Id": "t"})
print(reply.status_code, reply.get_json())