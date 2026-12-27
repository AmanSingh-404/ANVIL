import chromadb

from registry.registry import list_tools
from registry.vector_store import upsert_tool_embedding, store_lesson, lesson_count, query_relevant_tools

tools = list_tools()
for t in tools:
    upsert_tool_embedding(t["name"], t["description"])
print("Tools copied:", len(tools))

old = chromadb.PersistentClient(path="registry/chroma_store").get_or_create_collection("lessons")
data = old.get()
for lesson_id, text in zip(data["ids"], data["documents"]):
    store_lesson(lesson_id, text)
print("Lessons in Neon:", lesson_count())
print("Search test:", query_relevant_tools("reverse the words in a sentence", top_k=3))