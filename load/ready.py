"""Wait for DB initialization before sending requests to the benchmark API."""

import time

import requests

for attempt in range(60):
    try:
        for engine in ("my", "pg"):
            response = requests.post(
                "http://api:8000/setup",
                params={"engine": engine, "mode": "s", "size": 1},
                timeout=10,
            )
            response.raise_for_status()
        break
    except requests.RequestException:
        if attempt == 59:
            raise
        time.sleep(2)
