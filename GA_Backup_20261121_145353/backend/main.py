from fastapi import FastAPI
from backend.api.routes.health import router as health_router
from backend.api.routes.design import router as design_router
from backend.api.routes.connections import router as connections_router
from backend.api.routes.engineering_ai import router as engineering_ai_router
from backend.api.routes.calculations import router as calculations_router
from backend.api.routes.protection import router as protection_router

app = FastAPI(
    title="AI Panel Designer",
    description="AI-assisted electrical panel engineering and drawing system",
    version="0.4.0"
)

app.include_router(health_router, prefix="/api", tags=["System and AI"])
app.include_router(design_router, prefix="/api/design", tags=["Panel Engineering"])
app.include_router(connections_router, prefix="/api/design", tags=["Connection Engine"])
app.include_router(connections_router, prefix="/api/connections", tags=["Connection Engine"])
app.include_router(engineering_ai_router, prefix="/api/ai", tags=["Engineering AI"])
app.include_router(calculations_router, prefix="/api/engineering/calculations", tags=["Engineering Calculations"])
app.include_router(protection_router, prefix="/api/engineering/protection", tags=["Protection Checks"])


@app.get("/")
def root():
    return {
        "message": "AI Panel Designer backend is running",
        "docs": "/docs"
    }

from backend.api.routes.components import router as components_router

app.include_router(components_router, prefix="/api/catalogue", tags=["Component Catalogue"])



from backend.api.routes.workspace import router as workspace_router
app.include_router(workspace_router, prefix="/api/workspace", tags=["Design Workspace"])


from backend.api.routes.outputs import router as outputs_router
app.include_router(outputs_router, prefix="/api/workspace", tags=["Design Outputs"])

# AI Panel Designer browser frontend
from fastapi.staticfiles import StaticFiles
from pathlib import Path as _FrontendPath
_frontend_dir = _FrontendPath(__file__).resolve().parent.parent / "frontend"
app.mount("/ui", StaticFiles(directory=str(_frontend_dir), html=True), name="panel_designer_frontend")

from backend.api.routes.prompt_design import router as prompt_design_router
app.include_router(prompt_design_router, prefix="/api/ai", tags=["AI Panel Design"])


# Dynamic 2D general arrangement design, independent of load calculations.
from backend.api.routes.ga_design import router as ga_design_router
app.include_router(ga_design_router, prefix='/api/ga', tags=['Dynamic Panel GA'])
