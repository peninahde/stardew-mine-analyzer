import pytest
from fastapi.testclient import TestClient

from mine_analyzer import report, web
from mine_analyzer.video import VideoError


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "JOBS_DIR", tmp_path / "jobs")
    return TestClient(web.app)


@pytest.fixture
def job(tmp_path, monkeypatch):
    """A job with an uploaded clip, ready to run in this thread instead of a background thread."""
    monkeypatch.setattr(web, "JOBS_DIR", tmp_path / "jobs")
    clip = tmp_path / "run.mp4"
    clip.write_bytes(b"x")
    return web.Job(id="abc", name="run.mp4"), str(clip)


def test_page_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Stardew Mine Analyzer" in response.text


@pytest.mark.parametrize("data,files,message", [
    ({"start": ""}, None, "Choose a screen recording"),
    ({}, {"clip": ("notes.txt", b"hello")}, "not a supported video type"),
    ({"start": "abc"}, {"clip": ("run.mp4", b"x")}, "Start: 'abc' is not a time"),
    ({"start": "nan"}, {"clip": ("run.mp4", b"x")}, "Start: 'nan' is not a time"),
    ({"duration": "-5"}, {"clip": ("run.mp4", b"x")}, "Length: '-5' is not a time"),
])
def test_bad_uploads_are_refused_before_anything_is_saved(client, tmp_path, data, files, message):
    response = client.post("/api/jobs", data=data, files=files)

    assert response.status_code == 400
    assert message in response.json()["detail"]
    assert not (tmp_path / "jobs").exists()


def test_unknown_job(client):
    assert client.get("/api/jobs/nope").status_code == 404


def test_file_names_cannot_escape(client):
    web.jobs["abc"] = web.Job(id="abc", name="x")
    assert client.get("/api/jobs/abc/files/..%2Fsecret").status_code in (400, 404)


@pytest.mark.parametrize("error,shown", [
    (VideoError("Could not read video 'run.mp4': moov atom not found"),
     "Could not read video 'run.mp4': moov atom not found"),
    (PermissionError(13, "Permission denied"), "Unexpected error: [Errno 13] Permission denied"),
])
def test_a_failed_analysis_marks_the_job_failed_and_never_done(job, monkeypatch, error, shown):
    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(report, "run", fail)
    record, path = job

    web._run_job(record, path, 0.0, None)

    assert (record.state, record.error, record.result) == ("failed", shown, None)
    assert record.progress < 1.0
    assert record.log[-1] == f"error: {shown}"
