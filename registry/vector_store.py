import os

import psycopg
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

MAX_LESSONS = 200
DIMENSIONS = 768

_client = None
_ready = False


def embed_text(text: str) -> list:
    global _client
    if _client is None:
        _client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    result = _client.models.embed_content(
        model="gemini-embedding-001",
        contents=text,
        config=types.EmbedContentConfig(output_dimensionality=DIMENSIONS),
    )
    return result.embeddings[0].values


def _connect():
    global _ready
    conn = psycopg.connect(os.environ["DATABASE_URL"])
    if not _ready:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute(f"""
            CREATE TABLE IF NOT EXISTS embeddings (
                kind TEXT NOT NULL,
                id TEXT NOT NULL,
                content TEXT NOT NULL,
                embedding vector({DIMENSIONS}) NOT NULL,
                PRIMARY KEY (kind, id)
            )
        """)
        conn.commit()
        _ready = True
    return conn


def _upsert(kind: str, item_id: str, content: str):
    vector = str(list(embed_text(content)))
    with _connect() as conn:
        conn.execute("""
            INSERT INTO embeddings (kind, id, content, embedding)
            VALUES (%s, %s, %s, %s::vector)
            ON CONFLICT (kind, id)
            DO UPDATE SET content = EXCLUDED.content, embedding = EXCLUDED.embedding
        """, (kind, item_id, content, vector))


def _search(kind: str, text: str, top_k: int) -> list:
    vector = str(list(embed_text(text)))
    with _connect() as conn:
        return conn.execute("""
            SELECT id, content FROM embeddings
            WHERE kind = %s
            ORDER BY embedding <=> %s::vector
            LIMIT %s
        """, (kind, vector, top_k)).fetchall()


def store_lesson(lesson_id: str, lesson_text: str):
    _upsert("lesson", lesson_id, lesson_text)


def query_relevant_lessons(task_description: str, top_k: int = 3) -> list:
    try:
        return [content for _, content in _search("lesson", task_description, top_k)]
    except Exception as e:
        print(f"Warning: lesson lookup failed: {type(e).__name__}")
        return []


def lesson_count() -> int:
    with _connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM embeddings WHERE kind = 'lesson'").fetchone()[0]


def upsert_tool_embedding(tool_name: str, description: str):
    _upsert("tool", tool_name, description)


def query_relevant_tools(task_description: str, top_k: int = 5) -> list:
    return [name for name, _ in _search("tool", task_description, top_k)]