"""FastAPI app + Lambda entrypoint.

One container, two jobs:
  * HTTP requests  → Mangum → FastAPI (the four-endpoint contract)
  * {"__worker__": true, "jobId": …} → run the pipeline (async self-invoke)

Locally (uvicorn) the worker runs on a daemon thread instead of a Lambda
invoke, so the same code path works on a laptop.
"""

from __future__ import annotations

import json
import os
import threading
import uuid

import boto3
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from mangum import Mangum

from . import config, pipeline, schema, storage, store

app = FastAPI(title="Andaaz Se API", version="1.0.0")

# The contract has no auth today; the browser calls this from the static
# frontend's origin (localhost while developing, the S3/CloudFront site when
# deployed). Presigned URLs carry their own authorisation.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

_SAMPLE_PATH = os.path.join(os.path.dirname(__file__), "sample_recipe.json")


@app.exception_handler(HTTPException)
async def _http_error(_: Request, exc: HTTPException) -> JSONResponse:
    """The contract says errors are {"error": "…"} — FastAPI defaults to
    {"detail": …}, so translate."""
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.post("/jobs/upload-url", response_model=schema.UploadUrlResponse, status_code=201)
def create_upload_url(body: schema.UploadUrlRequest) -> dict:
    if not body.fileName.strip():
        raise HTTPException(status_code=400, detail="fileName is required.")
    url, key = storage.presign_upload(body.fileName, body.contentType or "video/mp4")
    return {"uploadUrl": url, "s3Key": key, "expiresIn": config.UPLOAD_URL_TTL}


@app.post("/jobs", response_model=schema.CreateJobResponse, status_code=201)
def create_job(body: schema.CreateJobRequest) -> dict:
    if not body.s3Key.startswith(config.CLIP_PREFIX):
        raise HTTPException(status_code=400, detail="s3Key must be a key returned by /jobs/upload-url.")
    if not body.fileName.strip():
        raise HTTPException(status_code=400, detail="fileName is required.")
    head = storage.head_object(body.s3Key)
    if head is None:
        raise HTTPException(status_code=400, detail="The uploaded clip was not found in S3.")
    try:
        size_bytes = int(head.get("ContentLength") or body.fileSize or 0)
    except (TypeError, ValueError):
        size_bytes = 0
    limit_bytes = config.MAX_UPLOAD_MB * 1024 * 1024
    if size_bytes > limit_bytes:
        mb = max(1, round(size_bytes / (1024 * 1024)))
        raise HTTPException(
            status_code=400,
            detail=f"This clip is {mb} MB — the upload limit is {config.MAX_UPLOAD_MB} MB.",
        )
    job_id = uuid.uuid4().hex
    job = {
        "id": job_id,
        "fileName": body.fileName,
        "fileSize": size_bytes or body.fileSize,
        "status": "running",
        "stages": pipeline.initial_stages(),
        "clipKey": body.s3Key,
    }
    store.put_job(job)
    _start_worker(job_id)
    return {"jobId": job_id}


@app.get("/jobs/{job_id}", response_model=schema.Job)
def get_job(job_id: str) -> dict:
    job = store.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f'Unknown job "{job_id}".')
    if pipeline.is_stale(job):
        # The worker died (Lambda timeout, crash, failed invoke) without
        # writing an error. Mark it errored so the UI stops polling forever.
        job = pipeline.reap_if_stale(job_id, job) or job
    return job


@app.get("/recipes/sample", response_model=schema.Recipe)
def get_sample() -> dict:
    with open(_SAMPLE_PATH, encoding="utf-8") as f:
        return json.load(f)


@app.post("/recipes", response_model=schema.SaveRecipeResponse, status_code=201)
def save_recipe(recipe: schema.Recipe) -> dict:
    saved_id = store.save_recipe(recipe.model_dump(exclude_none=True))
    return {"id": saved_id}


def _start_worker(job_id: str) -> None:
    function_name = os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
    if function_name:
        # Async self-invoke: the HTTP response returns immediately, the worker
        # gets the full 15-minute Lambda budget.
        try:
            boto3.client("lambda", region_name=config.REGION).invoke(
                FunctionName=function_name,
                InvocationType="Event",
                Payload=json.dumps({"__worker__": True, "jobId": job_id}).encode("utf-8"),
            )
        except Exception as exc:
            # Never leave the job "running" with no worker behind it.
            print(f"[api] could not start worker for {job_id}: {exc}")
            pipeline._mark_active_error(job_id, "Could not start the analysis worker. Please try again.")
            raise HTTPException(status_code=502, detail="Could not start the analysis worker. Please try again.")
    else:
        threading.Thread(target=_run_worker, args=(job_id,), daemon=True).start()


def _run_worker(job_id: str) -> None:
    try:
        pipeline.run(job_id)
    except Exception as exc:  # pragma: no cover — last-resort logging
        print(f"[worker] crashed on {job_id}: {exc}")


_mangum = Mangum(app, lifespan="off")


def handler(event, context):  # Lambda entrypoint (see Dockerfile CMD)
    if isinstance(event, dict) and event.get("__worker__"):
        job_id = event.get("jobId")
        if job_id:
            pipeline.run(job_id)
        return {"ok": bool(job_id)}
    return _mangum(event, context)
