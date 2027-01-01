from app.routes.chapters import router as chapters_router
from app.routes.ingest import router as ingest_router
from app.routes.library import router as library_router
from app.routes.scenes import router as scenes_router
from app.routes.settings import router as settings_router

__all__ = [
    "chapters_router",
    "ingest_router",
    "library_router",
    "scenes_router",
    "settings_router",
]
