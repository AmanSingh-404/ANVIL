import json
from pathlib import Path

HERE = Path(__file__).parent
rows = [json.loads(line) for line in (HERE / "results.jsonl").read_text(encoding="utf-8").splitlines()]
first = {r["skill"]: r for r in rows if r["round"] == 1}
pairs = [(first[r["skill"]], r) for r in rows
         if r["round"] == 2 and first[r["skill"]]["forged"] and r["reused"]]


def average(items, key):
    return sum(i[key] for i in items) / len(items)


forge, reuse = [a for a, _ in pairs], [b for _, b in pairs]
lines = [
    "# ANVIL evaluation",
    "",
    f"Passed: {sum(r['success'] for r in rows)}/{len(rows)} tasks",
    f"Forge-then-reuse pairs: {len(pairs)}",
    "",
    "| Average per task | Forge | Reuse |",
    "|---|---|---|",
    f"| Tokens | {average(forge, 'tokens'):.0f} | {average(reuse, 'tokens'):.0f} |",
    f"| Seconds | {average(forge, 'seconds'):.1f} | {average(reuse, 'seconds'):.1f} |",
    "",
    "Limits: a single run on small deterministic tasks. Token counts exclude reflection and embedding calls.",
    "Model: openai/gpt-oss-20b on Groq. Approvals were automatic during the run.",
]
report = "\n".join(lines)
(HERE / "RESULTS.md").write_text(report + "\n", encoding="utf-8")
print(report)