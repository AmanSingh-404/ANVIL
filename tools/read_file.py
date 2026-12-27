from pathlib import Path

from core.tool_base import Tool

SCRATCH_DIR = Path("scratch").resolve()
MAX_CHARS = 10_000


class ReadFileTool(Tool):
    name = "read_file"
    description = "Reads the contents of a text file inside the scratch directory."
    input_schema = {
        "filename": {"type": "string", "description": "Filename inside the scratch directory"}
    }

    def run(self, **kwargs) -> dict:
        try:
            target = (SCRATCH_DIR / kwargs.get("filename", "")).resolve()
            if not target.is_relative_to(SCRATCH_DIR):
                return {"success": False, "error": "Access outside scratch directory is not allowed."}
            if not target.is_file():
                return {"success": False, "error": "File not found."}
            with open(target, "r", encoding="utf-8") as f:
                return {"success": True, "output": f.read(MAX_CHARS)}
        except Exception:
            return {"success": False, "error": "Could not read that file."}