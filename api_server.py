from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.middleware.proxy_fix import ProxyFix
from groq import RateLimitError
import os

from core.agent import run_agent
from core.session import Session
from core.approval import request_approval_web, get_pending_approval, resolve_pending_approval
from registry.registry import list_tools
from registry.db import init_db
from registry.migrate_add_risk_tier import migrate as migrate_risk_tier
from registry.migrate_add_approval_tracking import migrate as migrate_approval_tracking

app = Flask(__name__)
if os.getenv("ANVIL_ENV") == "production":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)

ALLOWED_ORIGINS = [
    "http://localhost:3000",  # local dev
    os.getenv("ANVIL_FRONTEND_URL", ""),  # production frontend
]
CORS(app, origins=[o for o in ALLOWED_ORIGINS if o])

# In-memory, per-session state (lost on restart)
sessions = {}
session_histories = {}


def get_or_create_session(session_id: str):
    if session_id not in sessions:
        sessions[session_id] = Session()
        session_histories[session_id] = []
    return sessions[session_id], session_histories[session_id]


# Limits follow the visitor's IP, which a client can't pick like a session ID
limiter = Limiter(
    app=app,
    key_func=get_remote_address,
    default_limits=["60 per hour"],
    storage_uri="memory://",
)


@app.route("/api/chat", methods=["POST"])
@limiter.limit("10 per minute;60 per hour")
@limiter.shared_limit("300 per day", scope="llm", key_func=lambda: "everyone")
def chat():
    data = request.get_json(silent=True) or {}
    user_message = data.get("message", "")
    session_id = request.headers.get("X-Session-Id")

    if not session_id:
        return jsonify({"error": "Missing X-Session-Id header"}), 400
    if not user_message:
        return jsonify({"error": "No message provided"}), 400

    user_session, history = get_or_create_session(session_id)

    trace = []
    try:
        response = run_agent(user_message, user_session, approval_fn=request_approval_web(session_id), trace=trace)
    except RateLimitError:
        return jsonify({"error": "ANVIL's LLM provider is temporarily rate-limited. Please try again in a few minutes."}), 503
    except Exception:
        app.logger.exception("Chat request failed")
        return jsonify({"error": "Something went wrong. Please try again."}), 500

    user_session.add_turn("user", user_message)
    user_session.add_turn("agent", response)
    history.append({"request": user_message, "response": response, "trace": trace})
    return jsonify({"response": response, "trace": trace})


@app.route("/api/health", methods=["GET"])
@limiter.exempt
def health():
    return jsonify({"status": "ok"})


@app.route("/api/tools", methods=["GET"])
def get_tools():
    # Leave raw code out of the list view
    summary = [
        {
            "name": t["name"],
            "version": t["version"],
            "source": t["source"],
            "risk_tier": t["risk_tier"],
            "success_count": t["success_count"],
            "failure_count": t["failure_count"],
            "auto_approved": bool(t["auto_approved"]),
            "created_at": t["created_at"],
        }
        for t in list_tools()
    ]
    return jsonify({"tools": summary})


@app.route("/api/approval/pending", methods=["GET"])
@limiter.exempt
def approval_pending():
    session_id = request.headers.get("X-Session-Id")
    if not session_id:
        return jsonify({"error": "Missing X-Session-Id header"}), 400
    return jsonify({"pending": get_pending_approval(session_id)})


@app.route("/api/approval/resolve", methods=["POST"])
def approval_resolve():
    data = request.get_json(silent=True) or {}
    session_id = request.headers.get("X-Session-Id")
    if not session_id:
        return jsonify({"error": "Missing X-Session-Id header"}), 400
    decision = data.get("approved") is True
    return jsonify({"resolved": resolve_pending_approval(session_id, decision)})


@app.route("/api/history", methods=["GET"])
def get_history():
    session_id = request.headers.get("X-Session-Id")
    if not session_id:
        return jsonify({"error": "Missing X-Session-Id header"}), 400
    _, history = get_or_create_session(session_id)
    return jsonify({"history": history})


@app.route("/api/cost-summary", methods=["GET"])
def cost_summary():
    session_id = request.headers.get("X-Session-Id")
    if not session_id:
        return jsonify({"error": "Missing X-Session-Id header"}), 400
    _, history = get_or_create_session(session_id)

    summary = []
    grand_total = 0
    for task in history:
        task_tokens = 0
        forged_this_task = False

        for step in task.get("trace", []):
            tk = step.get("tokens", {})
            task_tokens += tk.get("prompt_tokens", 0) + tk.get("completion_tokens", 0)
            if step.get("type") == "forge_attempt":
                forged_this_task = True

        grand_total += task_tokens
        summary.append({
            "request": task["request"],
            "tokens": task_tokens,
            "forged": forged_this_task,
        })

    return jsonify({"tasks": summary, "grand_total": grand_total})


if __name__ == "__main__":
    # Make sure the schema exists and is current on every startup
    init_db()
    migrate_risk_tier()
    migrate_approval_tracking()

    port = int(os.getenv("PORT", 5000))
    if os.getenv("ANVIL_ENV", "production") == "production":
        from waitress import serve
        print("Starting ANVIL API in production mode (waitress)...")
        serve(app, host="0.0.0.0", port=port, threads=8)
    else:
        app.run(port=port, debug=False, threaded=True)