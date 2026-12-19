"""DynamoDB job + recipe store. Single table, pk-only:

    pk = "job#<jobId>"     → the full Job document
    pk = "recipe#<id>"     → a saved Recipe

DynamoDB rejects None and float, so documents are cleaned before writing and
the API layer lets Pydantic coerce Decimals back to numbers on read.

Jobs carry `createdAt` / `updatedAt` epoch seconds for stale-job detection.
`touch_job` uses an atomic UpdateItem so the worker heartbeat never races with
stage progress writes (which are read-modify-write through `update_job`).
"""

from __future__ import annotations

import time
from decimal import Decimal
from typing import Any

import boto3
from botocore.config import Config

from . import config

_BOTO_CFG = Config(retries={"max_attempts": 4, "mode": "standard"})
_table = boto3.resource("dynamodb", region_name=config.REGION, config=_BOTO_CFG).Table(config.TABLE)


def _clean(value: Any) -> Any:
    """Drop None keys (DynamoDB rejects them) and normalise numbers."""
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    if isinstance(value, float):
        return Decimal(str(value))
    return value


def _key(pk: str) -> dict:
    return {"pk": pk}


def put_job(job: dict) -> None:
    now = time.time()
    doc = dict(job)
    doc.setdefault("createdAt", now)
    doc["updatedAt"] = now
    _table.put_item(Item=_clean({"pk": f"job#{job['id']}", **doc}))


def get_job(job_id: str) -> dict | None:
    res = _table.get_item(Key=_key(f"job#{job_id}"))
    item = res.get("Item")
    if not item:
        return None
    item.pop("pk", None)
    return item


def update_job(job_id: str, **fields: Any) -> dict | None:
    """Read-modify-write. Callers serialise per-job writes inside one process
    (pipeline holds a lock) and the worker is the only writer, so this is safe.
    The heartbeat uses `touch_job`, which only sets `updatedAt` atomically."""
    job = get_job(job_id)
    if job is None:
        return None
    job.update(fields)
    put_job(job)
    return job


def touch_job(job_id: str) -> bool:
    """Atomic heartbeat: bump updatedAt without reading the whole document."""
    try:
        _table.update_item(
            Key=_key(f"job#{job_id}"),
            UpdateExpression="SET updatedAt = :now",
            ConditionExpression="attribute_exists(pk)",
            ExpressionAttributeValues={":now": Decimal(str(time.time()))},
        )
        return True
    except Exception:
        return False


def save_recipe(recipe: dict) -> str:
    recipe_id = recipe.get("id") or ""
    if not recipe_id:
        raise ValueError("recipe.id is required")
    _table.put_item(Item=_clean({"pk": f"recipe#{recipe_id}", **recipe}))
    return recipe_id


def get_recipe(recipe_id: str) -> dict | None:
    res = _table.get_item(Key=_key(f"recipe#{recipe_id}"))
    item = res.get("Item")
    if not item:
        return None
    item.pop("pk", None)
    return item
