"""FastAPI app: health check, the data API and the static web UI."""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from rosetta.agent import tools, wording
from rosetta.agent.chat import Agent
from rosetta.insights.charts import all_charts
from rosetta.insights.mapdata import map_layers
from rosetta.insights.names import field_names, rename
from rosetta.library import Library

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000, pattern=r"\S")
    lang: str | None = None
    tz: str | None = Field(default=None, max_length=64)  # the browser's time zone


def create_app(library: Library | None = None, agent: Agent | None = None) -> FastAPI:
    library = library or (agent.library if agent else Library())
    agent = agent or Agent(library)
    app = FastAPI(title="Rosetta")
    app.state.library = library

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        """Liveness only: never touches the data, the Connector or the LLM."""
        return {"status": "ok"}

    @app.get("/readyz")
    def readyz(response: Response) -> dict:
        state = library.readiness()
        if not state["ready"]:
            response.status_code = 503
        return state

    @app.post("/api/refresh")
    def refresh() -> dict:
        return library.refresh()

    @app.get("/api/datasets")
    def datasets(load: bool = True) -> dict:
        return library.datasets(load)

    @app.get("/api/datasets/{dataset_id}/status")
    def dataset_status(dataset_id: str) -> dict:
        found = library.dataset_status(dataset_id)
        if found is None:
            raise HTTPException(404, "unknown dataset")
        return found

    @app.get("/api/datasets/{dataset_id}/card")
    def card(dataset_id: str) -> dict:
        found = library.card(dataset_id)
        if found is None:
            raise HTTPException(404, "unknown dataset")
        # The same number format as the answers; the card's own wording stays.
        if dataset_id in ("gr-crop-yield", "gr-irrigation", "gr-soil-weather"):
            names = field_names(library)
            found = {**found, "quality": rename(found["quality"], names), "fields": [
                {**f, "examples": rename(f["examples"], names)} for f in found["fields"]]}
        return {**found, "caveats": [wording.numbers(c) for c in found["caveats"]], "quality": {
            **found["quality"],
            "flags": [{**f, "message": wording.numbers(f["message"])} for f in found["quality"]["flags"]]}}

    @app.get("/api/connector/log")
    def connector_log() -> dict:
        return library.connector_log()

    # Looking at a view is not a question, so these are not written to the usage log.
    @app.get("/api/compare/air")
    def compare_air(period: str | None = Query(default=None, max_length=64)) -> dict:
        return tools.run(library, agent.usage, "compare_air", {"period": period})

    @app.get("/api/compare/bikes")
    def compare_bikes() -> dict:
        return tools.run(library, agent.usage, "compare_bikes", {})

    @app.get("/api/charts")
    def charts() -> dict:
        return all_charts(library)

    @app.get("/api/map")
    def map_data() -> dict:
        return map_layers(library)

    @app.post("/api/ask")
    def ask(body: Question) -> dict:
        return agent.answer(body.question, body.lang, body.tz)

    @app.get("/api/usage")
    def usage(dataset_id: str | None = None) -> dict:
        return agent.usage.summary(dataset_id)

    # Mounted last so that API routes take precedence. Serves index.html at "/".
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app


app = create_app()
