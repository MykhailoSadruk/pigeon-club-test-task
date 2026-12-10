"""Wait until the API is healthy, then stay running."""

from __future__ import annotations

import os
import time
import urllib.request


def main() -> None:
    base_url = os.environ.get("API_URL", "http://app:8000").rstrip("/")
    while True:
        try:
            with urllib.request.urlopen(f"{base_url}/health", timeout=2) as response:
                if response.status == 200:
                    break
        except Exception:
            time.sleep(0.5)
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
