"""FastAPI app: health check, the data API and the static web UI."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from rosetta.library import Library

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def create_app(library: Library | None = None) -> FastAPI:
    library = library or Library()
    app = FastAPI(title="Rosetta")
    app.state.library = library

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        """Liveness only: never touches the data, the Connector or the LLM."""
        return {"status": "ok"}

    @app.get("/api/datasets")
    def datasets(load: bool = True) -> dict:
        return library.datasets(load)

    @app.get("/api/datasets/{dataset_id}/card")
    def card(dataset_id: str) -> dict:
        found = library.card(dataset_id)
        if found is None:
            raise HTTPException(404, "unknown dataset")
        return found

    @app.get("/api/connector/log")
    def connector_log() -> dict:
        return library.connector_log()

    # Mounted last so that API routes take precedence. Serves index.html at "/".
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app


app = create_app()
