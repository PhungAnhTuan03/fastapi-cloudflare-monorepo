import asyncio
import json
import sys
from urllib.request import Request, urlopen


async def post_json(url: str, payload: dict, timeout: int = 15) -> dict:
    body = json.dumps(payload, separators=(",", ":"))
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if sys.platform == "emscripten":
        from workers import fetch

        response = await fetch(url, method="POST", headers=headers, body=body)
        if not response.ok:
            raise RuntimeError(f"Payment provider HTTP {response.status}")
        return await response.json()

    def send() -> dict:
        request = Request(url, data=body.encode("utf-8"), headers=headers, method="POST")
        with urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    return await asyncio.to_thread(send)
