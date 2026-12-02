"""Web page: upload a clip, watch the live log, then browse the mine stats.

Run with `mine-analyzer-web` and open http://127.0.0.1:8000
"""

import asyncio
import json
import re
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from mine_analyzer import cli, ocr_check, report, sources
from mine_analyzer.video import VideoError

STATIC = Path(__file__).parent / "static"
JOBS_DIR = Path("jobs")
SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")

app = FastAPI(title="Stardew Mine Analyzer")


@dataclass
class Job:
    id: str
    name: str
    state: str = "running"  # running, done, failed
    progress: float = 0.0
    log: list[str] = field(default_factory=list)
    result: dict | None = None
    error: str | None = None
    video_path: Path | None = None

    def folder(self) -> Path:
        return JOBS_DIR / self.id


jobs: dict[str, Job] = {}


def _run_job(job: Job, source: str, is_link: bool, start: float, duration: float | None) -> None:
    def log(line: str) -> None:
        job.log.append(line)

    try:
        ocr_check.require_tesseract()
        if is_link:
            log(f"downloading {source} …")
            path = sources.download_link(source, job.folder())
        else:
            path = sources.check_local_file(source)
        job.video_path = Path(path)
        result = report.run(
            path, job.name, job.folder() / "results", 4.0, start, duration, log,
            progress=lambda value: setattr(job, "progress", value),
        )
        job.result = result.data
        job.progress = 1.0
        job.state = "done"
        log("done")
    except VideoError as error:
        job.error = str(error)
        job.state = "failed"
        log(f"error: {error}")
    except Exception as error:  # noqa: BLE001 - keep the page informed instead of hanging
        job.error = f"Unexpected error: {error}"
        job.state = "failed"
        log(f"error: {job.error}")


def _parse_optional_time(value: str, label: str) -> float | None:
    if not value.strip():
        return None
    try:
        return cli.parse_time(value.strip())
    except Exception as error:
        raise HTTPException(400, f"{label}: '{value}' is not a time like 95 or 01:35") from error


@app.post("/api/jobs")
async def create_job(
    clip: Annotated[UploadFile | None, File()] = None,
    link: Annotated[str, Form()] = "",
    start: Annotated[str, Form()] = "",
    duration: Annotated[str, Form()] = "",
) -> dict:
    start_s = _parse_optional_time(start, "Start") or 0.0
    duration_s = _parse_optional_time(duration, "Length")
    has_file = clip is not None and clip.filename
    if not has_file and not link.strip():
        raise HTTPException(400, "Choose a video file or paste a link.")
    if has_file:
        suffix = Path(clip.filename).suffix.lower()
        if suffix not in sources.ACCEPTED_EXTENSIONS:
            accepted = ", ".join(sorted(sources.ACCEPTED_EXTENSIONS))
            raise HTTPException(400, f"'{clip.filename}' is not a supported video type ({accepted}).")
    elif not sources.is_link(link):
        raise HTTPException(400, "The link must start with http:// or https://")
    job = Job(id=uuid.uuid4().hex[:12], name="")
    job.folder().mkdir(parents=True, exist_ok=True)
    if has_file:
        target = job.folder() / f"input{suffix}"
        with target.open("wb") as out:
            while chunk := await clip.read(1024 * 1024):
                out.write(chunk)
        job.name, source, is_link = clip.filename, str(target), False
    else:
        job.name, source, is_link = link.strip(), link.strip(), True
    jobs[job.id] = job
    thread = threading.Thread(
        target=_run_job, args=(job, source, is_link, start_s, duration_s), daemon=True
    )
    thread.start()
    return {"id": job.id}


def _get(job_id: str) -> Job:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "No such job.")
    return job


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str) -> dict:
    job = _get(job_id)
    return {
        "id": job.id,
        "name": job.name,
        "state": job.state,
        "progress": round(job.progress, 3),
        "error": job.error,
        "result": job.result,
    }


@app.get("/api/jobs/{job_id}/events")
async def job_events(job_id: str) -> StreamingResponse:
    """Server-sent events: each new log line, the progress, and the final state."""
    job = _get(job_id)

    async def stream():
        sent = 0
        while True:
            while sent < len(job.log):
                yield f"data: {json.dumps({'line': job.log[sent]})}\n\n"
                sent += 1
            yield f"data: {json.dumps({'progress': round(job.progress, 3)})}\n\n"
            if job.state != "running" and sent >= len(job.log):
                yield f"data: {json.dumps({'state': job.state, 'error': job.error})}\n\n"
                return
            await asyncio.sleep(0.4)

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.get("/api/jobs/{job_id}/video")
def job_video(job_id: str) -> FileResponse:
    job = _get(job_id)
    if job.video_path is None or not job.video_path.exists():
        raise HTTPException(404, "Video not available.")
    return FileResponse(job.video_path)


@app.get("/api/jobs/{job_id}/files/{name}")
def job_file(job_id: str, name: str) -> FileResponse:
    job = _get(job_id)
    if not SAFE_NAME.match(name):
        raise HTTPException(400, "Bad file name.")
    path = job.folder() / "results" / name
    if not path.is_file():
        raise HTTPException(404, "File not found.")
    return FileResponse(path)


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")


def main() -> None:
    print("Stardew Mine Analyzer → http://127.0.0.1:8000  (Ctrl+C to stop)")
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")


if __name__ == "__main__":
    main()
