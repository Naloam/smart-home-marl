"""Start the offline Pandeng Cup console on loopback only."""

import json
import os
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:8765"


def ready():
    try:
        with urllib.request.urlopen(URL + "/api/v1/lab", timeout=0.5) as res:
            return "evening" in [row["id"] for row in json.load(res)["scenarios"]]
    except (OSError, KeyError, ValueError, TypeError):
        return False


def show():
    for _ in range(40):
        if ready():
            webbrowser.open(URL)
            break
        time.sleep(0.25)


if __name__ == "__main__":
    os.chdir(ROOT)
    os.environ.update(SMARTHOME_DATA_SOURCE="mock", SMARTHOME_MQTT_ENABLED="false")
    if ready():
        webbrowser.open(URL)
        sys.exit()
    if "--no-browser" not in sys.argv:
        threading.Thread(target=show, daemon=True).start()
    uvicorn.run("backend.app.main:app", host="127.0.0.1", port=8765, access_log=False)
