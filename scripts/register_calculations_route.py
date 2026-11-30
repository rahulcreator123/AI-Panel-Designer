from pathlib import Path
import shutil
from datetime import datetime

path = Path("backend/main.py")
source = path.read_text(encoding="utf-8")

import_line = (
    "from backend.api.routes.calculations "
    "import router as calculations_router"
)
include_line = (
    'app.include_router(calculations_router, '
    'prefix="/api/engineering/calculations", '
    'tags=["Engineering Calculations"])'
)

if import_line not in source:
    marker = "from backend.api.routes.engineering_ai import router as engineering_ai_router"
    if marker not in source:
        raise SystemExit("Could not find engineering_ai_router import. No changes made.")
    source = source.replace(marker, marker + "\n" + import_line, 1)

if include_line not in source:
    marker = 'app.include_router(engineering_ai_router, prefix="/api/ai", tags=["Engineering AI"])'
    if marker not in source:
        raise SystemExit("Could not find engineering_ai_router registration. No changes made.")
    source = source.replace(marker, marker + "\n" + include_line, 1)

backup = path.with_name(
    path.name + ".backup_" + datetime.now().strftime("%Y%m%d_%H%M%S")
)
shutil.copy2(path, backup)
path.write_text(source, encoding="utf-8")
print("Registered calculation API.")
print("Backup:", backup)
