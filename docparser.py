"""Module 1: document parser (PDF / DOCX / TXT / pasted text)."""
import io
from pypdf import PdfReader
from docx import Document

def extract(filename: str, data: bytes) -> str:
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    try:
        if ext == "pdf":
            return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)
        if ext == "docx":
            d = Document(io.BytesIO(data))
            out = [("# " if p.style.name.startswith("Heading") else "") + p.text for p in d.paragraphs]
            for t in d.tables:
                out += ["| " + " | ".join(c.text.strip() for c in r.cells) + " |" for r in t.rows]
            return "\n".join(out)
        if ext == "txt":
            return data.decode("utf-8", errors="replace")
    except Exception as e:
        raise ValueError(f"Could not extract text from the file: {e}")
    raise ValueError("Unsupported file type. Use PDF, DOCX or TXT.")
