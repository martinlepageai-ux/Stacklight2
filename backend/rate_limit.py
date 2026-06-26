"""MongoDB-backed sliding-window rate limiter (no Redis required)."""
import time
from datetime import datetime, timezone
from fastapi import HTTPException
from pymongo import ReturnDocument

from database import db


async def enforce_rate_limit(key: str, limit: int, window: int):
    """Sliding window: allow up to `limit` hits per `window` seconds for `key`.
    Raises HTTP 429 with a Retry-After header when exceeded."""
    now = time.time()
    cutoff = now - window
    # Drop expired hits, then record this hit, atomically read the result back.
    await db.rate_limits.update_one({"_id": key}, {"$pull": {"hits": {"$lt": cutoff}}}, upsert=True)
    doc = await db.rate_limits.find_one_and_update(
        {"_id": key},
        {"$push": {"hits": now}, "$set": {"updated_at": datetime.now(timezone.utc)}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    hits = doc.get("hits", [])
    if len(hits) > limit:
        oldest = min(hits)
        retry = max(int(oldest + window - now) + 1, 1)
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please slow down and try again shortly.",
            headers={"Retry-After": str(retry)},
        )
