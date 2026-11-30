import sqlite3
from pathlib import Path

db = Path("knowledge_base/engineering_knowledge.sqlite3")

print("\n========== KNOWLEDGE DATABASE ==========")

con = sqlite3.connect(db)
cur = con.cursor()

tables = cur.execute("""
    SELECT name FROM sqlite_master
    WHERE type='table'
    ORDER BY name
""").fetchall()

for (table,) in tables:
    print(f"\nTABLE: {table}")
    count = cur.execute(
        f'SELECT COUNT(*) FROM "{table}"'
    ).fetchone()[0]
    print("RECORDS:", count)

    columns = cur.execute(
        f'PRAGMA table_info("{table}")'
    ).fetchall()

    print("COLUMNS:", [c[1] for c in columns])

    if count:
        rows = cur.execute(
            f'SELECT * FROM "{table}" LIMIT 2'
        ).fetchall()
        for row in rows:
            print("SAMPLE:", str(row)[:1200])

con.close()

print("\n========== PDF EXTRACTION ==========")

pdf = Path(
    "knowledge_base/manufacturer_datasheets/Schneider/"
    "Electrical_Installation_Guide_2018.pdf"
)

try:
    from pypdf import PdfReader
    reader = PdfReader(str(pdf))
    print("PAGES:", len(reader.pages))

    for i in range(min(3, len(reader.pages))):
        print(f"\nPAGE {i+1}:")
        print((reader.pages[i].extract_text() or "")[:1500])

except Exception as e:
    print("PDF extraction status:", repr(e))

print("\n========== INSPECTION COMPLETE ==========")
