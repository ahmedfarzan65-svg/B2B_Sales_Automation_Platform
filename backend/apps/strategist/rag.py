"""Workspace knowledge base and retrieval (FR-AI-07).

Lexical BM25 over the workspace's own chunks: no external service, deterministic and explainable.
ponytail: scores up to 2,000 chunks in Python; move to PostgreSQL full text search or embeddings past that.
"""
import math
import re
from collections import Counter

from django.db import transaction

from .models import KnowledgeChunk, KnowledgeDocument

CHUNK = 800
MAX_BODY = 50_000
MAX_DOCUMENTS = 200
_WORD = re.compile(r"[a-z0-9]{2,}")
STOP = frozenset("the and for with that this from are was our your you their have has not but all can will "
                 "into about how what when who why".split())


def tokens(value):
    return [w for w in _WORD.findall(value.lower()) if w not in STOP]


def chunks(body):
    out, current = [], ""
    for paragraph in (p.strip() for p in re.split(r"\n\s*\n", body)):
        while len(paragraph) > CHUNK:
            cut = paragraph.rfind(" ", 0, CHUNK)
            cut = cut if cut > 0 else CHUNK
            out.append(paragraph[:cut])
            paragraph = paragraph[cut:].strip()
        if current and len(current) + len(paragraph) > CHUNK:
            out.append(current)
            current = ""
        current = f"{current}\n\n{paragraph}".strip()
    return out + [current] if current else out


@transaction.atomic
def save_document(ws, *, title, body, document=None):
    if document is None:
        document = KnowledgeDocument.objects.create(workspace_id=ws.id, title=title, body=body)
    else:
        document.title, document.body = title, body
        document.save(update_fields=["title", "body"])
        document.chunks.all().delete()
    KnowledgeChunk.objects.bulk_create([
        KnowledgeChunk(workspace_id=ws.id, document=document, position=i, text=t)
        for i, t in enumerate(chunks(body))])
    return document


def search(ws, query, limit=4):
    terms = set(tokens(query))
    if not terms:
        return []
    rows = list(KnowledgeChunk.objects.select_related("document").filter(workspace_id=ws.id)
                .order_by("-created_at")[:2000])
    bags = [Counter(tokens(f"{r.document.title} {r.text}")) for r in rows]
    if not rows:
        return []
    average = sum(sum(b.values()) for b in bags) / len(bags) or 1
    scored = []
    for row, bag in zip(rows, bags):
        length = sum(bag.values())
        score = 0.0
        for term in terms:
            if bag[term]:
                seen = sum(1 for b in bags if b[term])
                idf = math.log(1 + (len(bags) - seen + 0.5) / (seen + 0.5))
                score += idf * bag[term] * 2.2 / (bag[term] + 1.2 * (0.25 + 0.75 * length / average))
        if score:
            scored.append((score, row))
    return [{"document_id": str(r.document_id), "title": r.document.title, "text": r.text, "score": round(s, 3)}
            for s, r in sorted(scored, key=lambda pair: pair[0], reverse=True)[:limit]]
