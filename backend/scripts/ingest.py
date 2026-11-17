"""Rebuild the RAG knowledge base (lessons + kb/*.md -> chunks -> embeddings).

Usage (from backend/):
    python -m scripts.ingest           # only if empty
    python -m scripts.ingest --force   # wipe and rebuild (after editing content)
"""

import argparse
import asyncio

from app.db import SessionLocal, init_db
from app.llm.factory import get_llm
from app.rag.ingest import ingest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="rebuild even if chunks already exist")
    args = parser.parse_args()

    init_db()
    with SessionLocal() as db:
        n = asyncio.run(ingest(db, get_llm(), force=args.force))
    print(f"Ingested {n} chunks." if n else "Knowledge base already present (use --force to rebuild).")


if __name__ == "__main__":
    main()
