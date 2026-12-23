"""Start two A2A services and Streamlit. Ctrl+C stops all three children."""

import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent


def main():
    for port in (9000, 9001, 8501):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                raise SystemExit(f"Port {port} is occupied. Stop the existing service first.") from None
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    children = []

    def stop(signum=None, frame=None):
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()

    def wait_ready(child, url):
        for _ in range(100):
            if child.poll() is not None:
                raise RuntimeError("An agent exited during startup. Read its terminal error above.")
            try:
                with urlopen(url, timeout=1) as response:
                    if response.status == 200:
                        return
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("An agent did not become ready within 10 seconds.")

    signal.signal(signal.SIGTERM, lambda s, f: sys.exit(0))
    try:
        for agent, port in (("news", 9001), ("watchlist", 9000)):
            child = subprocess.Popen(
                [sys.executable, "-m", "ticker_gossip.server", agent, "--port", str(port)],
                cwd=ROOT, env=env,
            )
            children.append(child)
            wait_ready(child, f"http://127.0.0.1:{port}/ping")
        children.append(subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", "app.py"], cwd=ROOT, env=env
        ))
        print("\nTicker Gossip: http://127.0.0.1:8501\nPress Ctrl+C to stop all services.\n", flush=True)
        while all(child.poll() is None for child in children):
            time.sleep(0.25)
        raise RuntimeError("A service stopped. All remaining services will now stop.")
    except KeyboardInterrupt:
        pass
    finally:
        stop()


if __name__ == "__main__":
    main()
