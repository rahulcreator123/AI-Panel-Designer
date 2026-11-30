from pathlib import Path
import shutil
from datetime import datetime

path = Path("backend/main.py")
source = path.read_text(encoding="utf-8")

import_line = (
    "from backend.api.routes.protection "
    "import router as protection_router"
)

include_line = (
    'app.include_router(protection_router, '
    'prefix="/api/engineering/protection", '
    'tags=["Protection Checks"])'
)

if import_line not in source:
    marker = (
        "from backend.api.routes.calculations "
        "import router as calculations_router"
    )
    if marker not in source:
        raise SystemExit("Phase 2 calculation router missing. No changes made.")
    source = source.replace(marker, marker + "\n" + import_line, 1)

if include_line not in source:
    marker = (
        'app.include_router(calculations_router, '
        'prefix="/api/engineering/calculations", '
        'tags=["Engineering Calculations"])'
    )
    if marker not in source:
        raise SystemExit("Phase 2 calculation registration missing. No changes made.")
    source = source.replace(marker, marker + "\n" + include_line, 1)

backup = path.with_name(
    path.name + ".backup_" + datetime.now().strftime("%Y%m%d_%H%M%S")
)
shutil.copy2(path, backup)
path.write_text(source, encoding="utf-8")
print("Protection API registered.")
print("Backup:", backup)
