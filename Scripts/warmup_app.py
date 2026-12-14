"""Warm up a running Streamlit server so the first real visitor does not wait.

Streamlit only runs src/ui.py when a browser session connects, and that first run imports
the agent and loads the embedding model (st.cache_resource) into the server process.
This script acts as that first browser: it waits for the health endpoint, opens a session
over the WebSocket, asks for one script run and waits until it finishes.

Run inside the app container next to the server (see deploy/entrypoint.sh):
    python Scripts/warmup_app.py
"""
import os
import sys
import time
import urllib.request

from streamlit.proto.BackMsg_pb2 import BackMsg
from streamlit.proto.ForwardMsg_pb2 import ForwardMsg
from websockets.sync.client import connect

PORT = os.getenv("STREAMLIT_SERVER_PORT", "8501")
BASE = os.getenv("STREAMLIT_SERVER_BASE_URL_PATH", "").strip("/")
PREFIX = f"/{BASE}" if BASE else ""
HEALTH_URL = f"http://localhost:{PORT}{PREFIX}/_stcore/health"
STREAM_URL = f"ws://localhost:{PORT}{PREFIX}/_stcore/stream"
HEALTH_WAIT_S = 120
RUN_WAIT_S = 600


def wait_for_health() -> None:
    deadline = time.time() + HEALTH_WAIT_S
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(HEALTH_URL, timeout=3) as resp:
                if resp.status == 200:
                    return
        except OSError:
            pass
        time.sleep(1)
    raise TimeoutError(f"server not healthy at {HEALTH_URL} after {HEALTH_WAIT_S}s")


def run_once() -> str:
    """Open a session, trigger one script run, return how it finished."""
    with connect(STREAM_URL, subprotocols=["streamlit"], max_size=None, open_timeout=30) as ws:
        rerun = BackMsg()
        rerun.rerun_script.query_string = ""
        rerun.rerun_script.page_script_hash = ""
        ws.send(rerun.SerializeToString())

        deadline = time.time() + RUN_WAIT_S
        while time.time() < deadline:
            raw = ws.recv(timeout=max(1.0, deadline - time.time()))
            if isinstance(raw, str):
                continue
            msg = ForwardMsg()
            msg.ParseFromString(raw)
            if msg.WhichOneof("type") == "script_finished":
                return ForwardMsg.ScriptFinishedStatus.Name(msg.script_finished)
    raise TimeoutError(f"script did not finish within {RUN_WAIT_S}s")


def main() -> int:
    start = time.time()
    try:
        wait_for_health()
        status = run_once()
    except Exception as exc:  # warm-up is best effort: never take the app down
        print(f"[warmup] failed after {time.time() - start:.1f}s: {exc}", flush=True)
        return 1
    print(f"[warmup] app warmed in {time.time() - start:.1f}s ({status})", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
