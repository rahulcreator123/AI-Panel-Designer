import traceback

try:
    from backend.main import app

    print("\n========== REGISTERED API ROUTES ==========")
    paths = app.openapi()["paths"]

    for path, methods in sorted(paths.items()):
        print(path, sorted(methods.keys()))

    print("\n========== REQUIRED OUTPUT ROUTES ==========")

    required = [
        "/api/workspace/designs",
        "/api/workspace/designs/{project_id}",
        "/api/workspace/designs/{project_id}/outputs",
        "/api/workspace/designs/{project_id}/terminal-schedule",
        "/api/workspace/designs/{project_id}/export/{file_format}",
    ]

    for path in required:
        print(
            "[FOUND]" if path in paths else "[MISSING]",
            path
        )

except Exception:
    print("\n========== APPLICATION IMPORT / ROUTE ERROR ==========")
    traceback.print_exc()
    raise SystemExit(1)
