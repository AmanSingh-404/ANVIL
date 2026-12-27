import os
import psycopg
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    print("Database OK, pgvector enabled")

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
result = client.models.embed_content(
    model="gemini-embedding-001",
    contents="reverse the words in a sentence",
    config=types.EmbedContentConfig(output_dimensionality=768),
)
print("Embedding length:", len(result.embeddings[0].values))