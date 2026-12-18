"""Fetch a job posting from a URL as text.

TODO: use Olostep (URL -> markdown) once the key and network access are set up. For now a plain HTTP fetch
with naive HTML stripping, good enough for simple career pages.
"""
import re

import httpx


def fetch_text(url: str) -> str:
    resp = httpx.get(url, timeout=20, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 (job-parser)"})
    resp.raise_for_status()
    html = resp.text
    html = re.sub(r"(?is)<(script|style|noscript|svg).*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", "\n", html)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()[:20000]
