"""FastAPI app: health check and the static web UI."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

app = FastAPI(title="Rosetta")


@app.get("/healthz")
def healthz() -> dict[str, str]:
    """Liveness only: never touches the data, the Connector or the LLM."""
    return {"status": "ok"}


# Mounted last so that API routes take precedence. Serves index.html at "/".
app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
