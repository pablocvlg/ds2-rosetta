import re

from fastapi.testclient import TestClient

from rosetta.main import app

client = TestClient(app)


def test_healthz():
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_index_page():
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Rosetta" in response.text


def test_page_uses_relative_urls():
    html = client.get("/").text
    assert not re.search(r"""(?:href|src|action)=["']/""", html)
    assert client.get("/styles.css").status_code == 200
