import json
import time
from collections import defaultdict

from fastapi import HTTPException, Request

from core.database import runtime_env


_local_hits: dict[str, list[float]] = defaultdict(list)


def client_ip(request: Request) -> str:
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "unknown")


async def enforce_rate_limit(request: Request, action: str, limit: int, window_seconds: int) -> None:
    key = f"rate:{action}:{client_ip(request)}"
    now = int(time.time())
    env = runtime_env()
    if env is not None and hasattr(env, "CACHE"):
        raw = await env.CACHE.get(key)
        state = json.loads(str(raw)) if raw else {"count": 0, "reset": now + window_seconds}
        if int(state.get("reset", 0)) <= now:
            state = {"count": 0, "reset": now + window_seconds}
        if int(state.get("count", 0)) >= limit:
            raise HTTPException(status_code=429, detail="Qua nhieu yeu cau. Vui long thu lai sau.")
        state["count"] = int(state.get("count", 0)) + 1
        await env.CACHE.put(key, json.dumps(state), {"expirationTtl": window_seconds})
        return

    threshold = time.time() - window_seconds
    _local_hits[key] = [hit for hit in _local_hits[key] if hit > threshold]
    if len(_local_hits[key]) >= limit:
        raise HTTPException(status_code=429, detail="Qua nhieu yeu cau. Vui long thu lai sau.")
    _local_hits[key].append(time.time())
