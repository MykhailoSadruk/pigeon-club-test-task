"""Post the fixed season scenario, then stay running."""

from __future__ import annotations

import json
import os
import time
import urllib.request
from pathlib import Path
from typing import Any


def load_scenario(path: str | Path) -> list[dict[str, Any]]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main() -> None:
    base_url = os.environ.get("API_URL", "http://app:8000").rstrip("/")
    scenario_path = os.environ.get(
        "SCENARIO_PATH",
        str(Path(__file__).with_name("scenario.json")),
    )
    _wait_until_healthy(base_url)
    for event in load_scenario(scenario_path):
        _post_event(base_url, event)
    print("UA-26-0002 1500, UA-26-0003 1500, UA-26-0001 1000", flush=True)
    while True:
        time.sleep(3600)


def _wait_until_healthy(base_url: str) -> None:
    while True:
        try:
            with urllib.request.urlopen(f"{base_url}/health", timeout=2) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(0.5)


def _post_event(base_url: str, event: dict[str, Any]) -> None:
    request = urllib.request.Request(
        f"{base_url}/events",
        data=json.dumps(event).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        if response.status < 200 or response.status >= 300:
            raise RuntimeError(f"event rejected with {response.status}")


if __name__ == "__main__":
    main()
