from fastapi.testclient import TestClient

from rosetta.agent import templates
from rosetta.library import Library
from rosetta.main import create_app
from tests.connector_helpers import REGISTRY
from tests.insights_helpers import library


def test_ask_with_no_key_and_usage():
    client = TestClient(create_app(Library()))  # settings from the environment: template mode
    body = client.post("/api/ask", json={"question": "How does Murska Sobota's air compare with Cluj's?",
                                         "lang": "en"}).json()
    assert body["written_by"] == "template" and body["tools"] == ["compare_air"]
    assert body["labels"] == ["TEST DATA"] and body["sources_line"] in body["answer"]
    assert {s["dataset_id"] for s in body["sources"]} == {"moms-air-qualkity-measurements", "cluj-airquality-history", "gr-air-quality-v2"}
    assert client.get("/api/usage").json()["answers_logged"] == 1


def test_unknown_question_and_language():
    client = TestClient(create_app(library()))
    body = client.post("/api/ask", json={"question": "Tell me a joke", "lang": "de"}).json()
    assert body["text"] == templates.HELP and body["requested_lang"] == "en" and body["tools"] == []


def test_bad_input():
    client = TestClient(create_app(library()))
    for payload in ({}, {"question": ""}, {"question": "   "}, {"question": "x" * 1001}):
        assert client.post("/api/ask", json=payload).status_code == 422


def test_ask_with_every_dataset_unavailable():
    client = TestClient(create_app(library(broken=[d.id for d in REGISTRY])))
    for question in ("Where can I park?", "Did more water give more yield?", "How is the air?",
                     "Which datasets do you have?"):
        response = client.post("/api/ask", json={"question": question})
        assert response.status_code == 200 and response.json()["answer"]


def test_side_by_side_is_labelled_and_not_counted_as_use():
    client = TestClient(create_app(library()))
    air, bikes = client.get("/api/compare/air").json(), client.get("/api/compare/bikes").json()
    for result in (air, bikes):
        assert result["status"] == "ok" and result["labels"] == ["TEST DATA"]
        assert [c["city"] for c in result["facts"]["cities"]][:2] == ["Murska Sobota", "Cluj-Napoca"]
    assert client.get("/api/compare/air", params={"period": "nonsense"}).json()["status"] == "error"
    assert client.get("/api/usage").json()["answers_logged"] == 0


def test_side_by_side_with_data_unavailable():
    client = TestClient(create_app(library(broken=[d.id for d in REGISTRY])))
    for name in ("air", "bikes"):
        result = client.get(f"/api/compare/{name}").json()
        assert result["status"] == "unavailable"
        assert not any(c["available"] for c in result["facts"]["cities"])
