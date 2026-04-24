from __future__ import annotations

import hashlib
import re
from typing import Iterable



def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()



def split_keywords(value: str) -> list[str]:
    if not value:
        return []
    parts = re.split(r"\s*\|\s*", value.strip())
    return [p.strip().lower() for p in parts if p.strip()]



def first_matching_keyword(text: str, keywords: Iterable[str]) -> str | None:
    haystack = text.lower()
    for keyword in keywords:
        if keyword and keyword in haystack:
            return keyword
    return None



def find_matching_lines(text: str, keywords: Iterable[str], max_items: int = 20) -> list[str]:
    keyword_list = [k for k in keywords if k]
    if not keyword_list:
        return []

    results: list[str] = []
    seen: set[str] = set()
    chunks = re.split(r"[\n\r]+", text)
    if len(chunks) <= 1:
        chunks = re.split(r"\s{2,}|\s*\|\s*", text)

    for chunk in chunks:
        normalized = normalize_space(chunk)
        lower = normalized.lower()
        if not normalized:
            continue
        if any(keyword in lower for keyword in keyword_list):
            if normalized not in seen:
                seen.add(normalized)
                results.append(normalized)
            if len(results) >= max_items:
                break
    return results



def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()



def stable_hash_lines(lines: Iterable[str]) -> str:
    payload = "\n".join(sorted(normalize_space(line) for line in lines if normalize_space(line)))
    return content_hash(payload)



def compact_snippet(text: str, max_len: int = 500) -> str:
    clean = normalize_space(text)
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1].rstrip() + "…"
