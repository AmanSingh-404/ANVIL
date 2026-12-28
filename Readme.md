# ⚒️ ANVIL

**An AI agent that builds the tools it's missing.**

When no tool fits a request, ANVIL writes one, tests it in an isolated sandbox, has it reviewed, saves it, and reuses it next time.

**[Live demo](https://anvil-seven-pi.vercel.app)** · **[Evaluation](eval/RESULTS.md)**

> The free backend sleeps when idle, so the first request can take about a minute. The free LLM quota is small, so the demo may be temporarily rate-limited.

![ANVIL dashboard](docs/dashboard.png)

## Highlights

| | |
|---|---|
| **Runtime tool synthesis** | Writes new Python tools without a redeploy |
| **Isolated execution** | Forged code runs in a Daytona sandbox, never in the server process |
| **Human approval** | Side-effecting tools wait for a yes or no |
| **Promotion gate** | Re-forged tools must match the old version's saved tests |
| **Semantic retrieval** | Finds relevant tools and past lessons with pgvector |

## Architecture

```mermaid
flowchart TD
    U[User request] --> P{Planner}
    P -->|answer| R[Response]
    P -->|unsupported| R
    P -->|call tool| A{Side-effecting?}
    A -->|yes, approved| X[Daytona sandbox]
    A -->|no| X
    A -->|denied| R
    X --> P
    P -->|no tool fits| F[Tool Forge]
    F --> T[Generate tests and run in sandbox]
    T --> C{Critic review}
    C -->|approve| S[(Tool registry)]
    C -->|reject| F
    S --> P
```

Built-in tools (calculator, file reader) run on the server. All forged tools run in the sandbox.

A forged tool that fails in at least half of its calls (minimum three) is re-forged. The new version ships only if it passes the promotion gate.

## Safety model

| Risk | Defence |
|---|---|
| Generated code reads secrets | Runs on a separate sandbox without the server's environment |
| Data sent to unknown hosts | Network limited to Frankfurter and Open-Meteo APIs |
| Endless loops | Execution timeout |
| Unwanted actions | Approval required; no answer means denied |
| Worse tool versions | Promotion gate and rollback |
| Abuse of the demo | Per-IP and global rate limits, generic error messages |

## Evaluation

**24 of 24 tasks passed** (12 skills, each asked twice). Across the 10 forge-then-reuse pairs:

| Average per task | Forge | Reuse |
|---|---|---|
| Tokens | 7642 | 3125 |
| Seconds | 33.5 | 16.3 |

Reuse cut tokens by 59% and roughly halved latency.

This was a single run on small deterministic tasks with automatic approvals. Token counts exclude reflection and embedding calls.

```
python eval/make_tasks.py
python -m eval.setup_db
python -m eval.run
python -m eval.report
```

`eval.run` skips tasks already in `eval/results.jsonl`. Move that file aside for a fresh run.

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Python, Flask, Waitress |
| Frontend | Next.js |
| LLM | `openai/gpt-oss-20b` on Groq |
| Sandbox | Daytona |
| Database | Neon Postgres with pgvector |
| Embeddings | Gemini |
| Hosting | Render (API), Vercel (dashboard) |

## Run locally

You need Python 3.12, Node.js, [uv](https://docs.astral.sh/uv/) and accounts for Groq, Daytona, Gemini and Neon.

```
git clone https://github.com/AmanSingh-404/ANVIL.git
cd ANVIL
uv venv --python 3.12
```

Activate with `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (macOS/Linux).

Create `.env`:

```
GROQ_API_KEY=
DAYTONA_API_KEY=
GEMINI_API_KEY=
DATABASE_URL=
```

Start the API on port 5000:

```
uv pip install -r requirements.txt
python api_server.py
```

Start the dashboard in a second terminal:

```
cd dashboard
npm install
npm run dev
```

There is also a terminal mode: `python -m core.agent`.

### Optional settings

| Variable | Purpose | Default |
|---|---|---|
| `ANVIL_ENV` | Set to `production` behind a proxy | production server |
| `ANVIL_FRONTEND_URL` | Allowed dashboard origin | localhost only |
| `ANVIL_APPROVAL_TIMEOUT` | Seconds before a request is denied | 120 |
| `NEXT_PUBLIC_API_URL` | API address used by the dashboard | `http://localhost:5000` |

## API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/chat` | Send a request |
| GET | `/api/tools` | List tools |
| GET | `/api/history` | Session history |
| GET | `/api/cost-summary` | Token use per task |
| GET | `/api/approval/pending` | Pending approval |
| POST | `/api/approval/resolve` | Approve or deny |
| GET | `/api/health` | Health check |

Session endpoints use an `X-Session-Id` header.

## Project structure

```
core/       agent loop, planner, approvals, sessions
forge/      tool generation and testing
critic/     code review
sandbox/    isolated execution
registry/   tools, versions, promotion gate, vector search
memory/     reflection
tools/      built-in tools
eval/       tasks, runner, results
dashboard/  Next.js frontend
```

## Limitations

- Forged tools are shared by all visitors.
- Visitors approve their own requests, so approval isn't access control. The sandbox is the security boundary.
- Forge tests are model-written and shallow, and generated code could fake a pass.
- Tools forged before the promotion gate have no saved tests, so they aren't replaced automatically.
- Chat history is kept in memory and lost on restart.
- Forged tools can't create, change or delete files, since each runs in a temporary sandbox. A keyword check refuses these requests, and unusual wording may get past it.

## Roadmap

- Tamper-resistant test results
- Harder evaluation tasks, with repeated runs
- Persistent session history

## Author

**Aman Singh** · [GitHub](https://github.com/AmanSingh-404)