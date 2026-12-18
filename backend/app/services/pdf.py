from pathlib import Path

import pymupdf


def pdf_to_text(path: str | Path) -> str:
    with pymupdf.open(path) as doc:
        return "\n".join(page.get_text() for page in doc).strip()


def bytes_to_text(data: bytes) -> str:
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        return "\n".join(page.get_text() for page in doc).strip()
