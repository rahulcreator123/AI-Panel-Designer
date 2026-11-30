from __future__ import annotations

import argparse
import hashlib
import re
import sqlite3
from pathlib import Path

import pymupdf


ROOT = Path(__file__).resolve().parents[3]
KNOWLEDGE_DIR = ROOT / "knowledge_base"
DB_PATH = KNOWLEDGE_DIR / "engineering_knowledge.sqlite3"

CHUNK_SIZE = 1800
CHUNK_OVERLAP = 200


def connect_db():
    KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            source_path TEXT NOT NULL UNIQUE,
            sha256 TEXT NOT NULL,
            page_count INTEGER NOT NULL,
            chunk_count INTEGER NOT NULL DEFAULT 0,
            imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER NOT NULL,
            page_number INTEGER NOT NULL,
            chunk_number INTEGER NOT NULL,
            content TEXT NOT NULL,
            FOREIGN KEY(document_id) REFERENCES documents(id)
        )
    """)

    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts
        USING fts5(content, filename, source_path, tokenize='unicode61')
    """)

    conn.commit()
    return conn


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalize_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_text(text: str):
    text = normalize_text(text)
    if not text:
        return []

    chunks = []
    start = 0

    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))

        if end < len(text):
            boundary = text.rfind(" ", start + CHUNK_SIZE // 2, end)
            if boundary > start:
                end = boundary

        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= len(text):
            break

        start = max(end - CHUNK_OVERLAP, start + 1)

    return chunks


def import_pdf(conn, pdf_path: Path):
    pdf_path = pdf_path.resolve()
    digest = file_hash(pdf_path)
    source_path = str(pdf_path)

    existing = conn.execute(
        "SELECT id, sha256 FROM documents WHERE source_path = ?",
        (source_path,)
    ).fetchone()

    if existing and existing[1] == digest:
        print(f"SKIPPED (unchanged): {pdf_path.name}")
        return 0

    try:
        document = pymupdf.open(pdf_path)
    except Exception as exc:
        print(f"FAILED to open {pdf_path.name}: {exc}")
        return 0

    page_data = []
    total_chunks = 0

    try:
        for page_index, page in enumerate(document):
            text = normalize_text(page.get_text("text"))
            if not text:
                continue

            for chunk_number, chunk in enumerate(split_text(text), start=1):
                page_data.append((page_index + 1, chunk_number, chunk))
                total_chunks += 1

        page_count = len(document)
    finally:
        document.close()

    if existing:
        document_id = existing[0]
        old_chunk_ids = [
            row[0] for row in conn.execute(
                "SELECT id FROM chunks WHERE document_id = ?",
                (document_id,)
            ).fetchall()
        ]

        for chunk_id in old_chunk_ids:
            conn.execute(
                "DELETE FROM chunks_fts WHERE rowid = ?",
                (chunk_id,)
            )

        conn.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
        conn.execute("""
            UPDATE documents
            SET sha256 = ?, page_count = ?, chunk_count = ?,
                imported_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (digest, page_count, total_chunks, document_id))
    else:
        cursor = conn.execute("""
            INSERT INTO documents
                (filename, source_path, sha256, page_count, chunk_count)
            VALUES (?, ?, ?, ?, ?)
        """, (pdf_path.name, source_path, digest, page_count, total_chunks))
        document_id = cursor.lastrowid

    for page_number, chunk_number, content in page_data:
        cursor = conn.execute("""
            INSERT INTO chunks
                (document_id, page_number, chunk_number, content)
            VALUES (?, ?, ?, ?)
        """, (document_id, page_number, chunk_number, content))

        chunk_id = cursor.lastrowid

        conn.execute("""
            INSERT INTO chunks_fts(rowid, content, filename, source_path)
            VALUES (?, ?, ?, ?)
        """, (chunk_id, content, pdf_path.name, source_path))

    conn.commit()

    print(
        f"IMPORTED: {pdf_path.name} | "
        f"Pages: {page_count} | Chunks: {total_chunks}"
    )
    return total_chunks


def import_all():
    pdf_files = sorted(KNOWLEDGE_DIR.rglob("*.pdf"))

    if not pdf_files:
        print("No PDF files found in the knowledge_base folder.")
        return

    conn = connect_db()
    imported_chunks = 0

    try:
        for pdf_path in pdf_files:
            imported_chunks += import_pdf(conn, pdf_path)
    finally:
        conn.close()

    print("\nIMPORT SUMMARY")
    print(f"PDF files discovered: {len(pdf_files)}")
    print(f"New or updated chunks: {imported_chunks}")
    print(f"Database: {DB_PATH}")


def search_knowledge(query: str, limit: int = 5):
    conn = connect_db()

    try:
        safe_query = '"' + query.replace('"', '""') + '"'

        rows = conn.execute("""
            SELECT
                f.filename,
                c.page_number,
                c.chunk_number,
                c.content,
                bm25(chunks_fts) AS relevance
            FROM chunks_fts f
            JOIN chunks c ON c.id = f.rowid
            WHERE chunks_fts MATCH ?
            ORDER BY relevance
            LIMIT ?
        """, (safe_query, limit)).fetchall()

        if not rows:
            print("No matching engineering references found.")
            return

        for index, row in enumerate(rows, start=1):
            filename, page, chunk, content, relevance = row
            print(f"\n[{index}] {filename} | Page {page} | Chunk {chunk}")
            print(content[:1200])
            print("-" * 70)
    finally:
        conn.close()


def show_stats():
    conn = connect_db()
    try:
        documents = conn.execute(
            "SELECT COUNT(*) FROM documents"
        ).fetchone()[0]
        chunks = conn.execute(
            "SELECT COUNT(*) FROM chunks"
        ).fetchone()[0]

        print(f"Indexed documents: {documents}")
        print(f"Searchable chunks: {chunks}")
        print(f"Database: {DB_PATH}")
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Import and search electrical engineering PDF references."
    )
    parser.add_argument("--all", action="store_true",
                        help="Import all PDFs under knowledge_base.")
    parser.add_argument("--pdf", type=str,
                        help="Import one PDF file.")
    parser.add_argument("--search", type=str,
                        help="Search indexed PDF text.")
    parser.add_argument("--stats", action="store_true",
                        help="Show knowledge-base statistics.")

    args = parser.parse_args()

    if args.search:
        search_knowledge(args.search)
    elif args.stats:
        show_stats()
    elif args.pdf:
        conn = connect_db()
        try:
            import_pdf(conn, Path(args.pdf))
        finally:
            conn.close()
    else:
        import_all()
