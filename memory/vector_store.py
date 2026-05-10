"""
VECTOR STORE
------------
Enables semantic search over stored text — find past events by meaning, not exact keywords.

HOW IT WORKS (concept):
  Real vector stores (Pinecone, Chroma, pgvector) convert text into embedding vectors
  — arrays of ~1536 floats where similar meanings cluster close together in space.
  Searching means: embed the query, then find stored vectors with smallest angle to it.

WHAT WE USE HERE:
  SQLite FTS5 with BM25 ranking — built-in, zero extra dependencies.
  BM25 is term-frequency based, not embedding-based, but it teaches the same
  interface pattern: store(text, metadata) → search(query) → ranked results.

  In a production system you'd swap the FTS5 backend for:
    from sentence_transformers import SentenceTransformer   # local embeddings
    import chromadb                                          # vector DB
  The store/search interface stays identical — that's the point of abstracting it.
"""

import sqlite3
import json
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "vector_store.db"


class VectorStore:
    def __init__(self, db_path: Path = DB_PATH):
        db_path.parent.mkdir(exist_ok=True)
        self._conn = sqlite3.connect(str(db_path))
        self._conn.row_factory = sqlite3.Row
        self._bootstrap()

    def _bootstrap(self) -> None:
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS documents (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                category    TEXT NOT NULL,
                content     TEXT NOT NULL,
                metadata    TEXT,
                created_at  TEXT NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts
            USING fts5(content, content='documents', content_rowid='id');

            CREATE TRIGGER IF NOT EXISTS docs_insert AFTER INSERT ON documents BEGIN
                INSERT INTO documents_fts(rowid, content) VALUES (new.id, new.content);
            END;
        """)
        self._conn.commit()

    def store(self, category: str, content: str, metadata: dict = None) -> int:
        """Store a text document. Returns the document ID."""
        cur = self._conn.execute(
            "INSERT INTO documents (category, content, metadata, created_at) VALUES (?, ?, ?, ?)",
            (category, content, json.dumps(metadata or {}), datetime.utcnow().isoformat()),
        )
        self._conn.commit()
        return cur.lastrowid

    def search(self, query: str, category: str = None, limit: int = 5) -> list[dict]:
        """
        Search stored documents by semantic similarity (BM25 ranking).
        Returns most relevant documents for the query.
        """
        if category:
            rows = self._conn.execute(
                """
                SELECT d.id, d.category, d.content, d.metadata, d.created_at,
                       bm25(documents_fts) AS score
                FROM documents_fts
                JOIN documents d ON d.id = documents_fts.rowid
                WHERE documents_fts MATCH ?
                  AND d.category = ?
                ORDER BY score
                LIMIT ?
                """,
                (self._sanitize(query), category, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT d.id, d.category, d.content, d.metadata, d.created_at,
                       bm25(documents_fts) AS score
                FROM documents_fts
                JOIN documents d ON d.id = documents_fts.rowid
                WHERE documents_fts MATCH ?
                ORDER BY score
                LIMIT ?
                """,
                (self._sanitize(query), limit),
            ).fetchall()

        return [
            {
                "id": r["id"],
                "category": r["category"],
                "content": r["content"],
                "metadata": json.loads(r["metadata"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def _sanitize(self, query: str) -> str:
        # FTS5 MATCH syntax: escape quotes, join words with OR for broader matching
        words = [w.strip('"') for w in query.split() if w.strip()]
        return " OR ".join(f'"{w}"' for w in words) if words else query

    def close(self) -> None:
        self._conn.close()
