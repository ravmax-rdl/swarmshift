import json
import socket
import subprocess
import sys
import time
import urllib.request


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_serve_answers_health_and_lists_runs(tmp_path):
    port = free_port()
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "swarmshift",
            "serve",
            "--runs",
            "tests/golden",
            "--static",
            str(tmp_path / "missing"),
            "--port",
            str(port),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        base = f"http://127.0.0.1:{port}"
        deadline = time.time() + 15
        while True:
            try:
                with urllib.request.urlopen(f"{base}/api/health", timeout=1) as r:
                    health = json.load(r)
                break
            except OSError:
                assert time.time() < deadline, "server did not start"
                time.sleep(0.2)
        assert health["status"] == "ok"
        with urllib.request.urlopen(f"{base}/api/runs", timeout=2) as r:
            ids = sorted(run["id"] for run in json.load(r))
            assert ids == ["tiny-fifo-0", "tiny-full-fifo-0", "tiny-full-swarmshift-0"]
    finally:
        proc.terminate()
        output = proc.communicate(timeout=10)[0]
    assert "viewer not built" in output.lower()
