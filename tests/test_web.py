import pytest
from fastapi.testclient import TestClient

from mine_analyzer import web


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "JOBS_DIR", tmp_path / "jobs")
    return TestClient(web.app)


def test_page_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Stardew Mine Analyzer" in response.text


def test_needs_file_or_link(client):
    response = client.post("/api/jobs", data={"link": ""})
    assert response.status_code == 400
    assert "Choose a video file" in response.json()["detail"]


def test_rejects_bad_link(client):
    response = client.post("/api/jobs", data={"link": "not a link"})
    assert response.status_code == 400


def test_rejects_wrong_file_type(client, tmp_path):
    response = client.post("/api/jobs", files={"clip": ("notes.txt", b"hello")})
    assert response.status_code == 400
    assert not (tmp_path / "jobs").exists()


def test_rejects_bad_start_time(client):
    response = client.post("/api/jobs", data={"link": "https://x.y", "start": "abc"})
    assert response.status_code == 400


def test_unknown_job(client):
    assert client.get("/api/jobs/nope").status_code == 404


def test_file_names_cannot_escape(client):
    web.jobs["abc"] = web.Job(id="abc", name="x")
    assert client.get("/api/jobs/abc/files/..%2Fsecret").status_code in (400, 404)
