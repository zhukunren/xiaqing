import argparse
import json
import os
import threading
import time
import webbrowser
from pathlib import Path
from urllib.request import urlopen

import uvicorn


def running(url):
    try:
        with urlopen(url + "api/status", timeout=.6) as response:
            return json.load(response).get("speech_model") == "qwen3-asr-flash-realtime"
    except (OSError, ValueError, AttributeError):
        return False


def show_when_ready(url):
    for _ in range(60):
        if running(url):
            webbrowser.open(url)
            return
        time.sleep(.25)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Soochow customer service workbench")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--open", action="store_true", help="Open the workbench in the default browser")
    args = parser.parse_args()
    os.chdir(Path(__file__).resolve().parent)
    if args.open:
        address = f"http://127.0.0.1:{args.port}/"
        if running(address):
            webbrowser.open(address)
            raise SystemExit(0)
        threading.Thread(target=show_when_ready, args=(address,), daemon=True).start()
    uvicorn.run("backend.app:app", host="127.0.0.1", port=args.port, ws_max_size=512 * 1024)
