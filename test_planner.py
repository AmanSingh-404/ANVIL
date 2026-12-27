from types import SimpleNamespace
import core.planner as planner

def fake_create(**kwargs):
    return SimpleNamespace(
        usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1),
        choices=[SimpleNamespace(message=SimpleNamespace(content=""))],
    )

planner.client.chat.completions.create = fake_create
print(planner.plan("test", []))