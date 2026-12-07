"""The launcher and the Docker command start and stop with presolve workers on and off."""

import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen

import pytest

BACKEND = Path(__file__).resolve().parent
DIST = BACKEND.parent / "frontend" / "dist"


def _free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _status(port, timeout=120):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urlopen(f"http://127.0.0.1:{port}/api/coach/presolve", timeout=5) as response:
                status = json.load(response)
            if status["ready"] or not status["workers"]:
                return status
        except (URLError, OSError, ValueError):
            pass
        time.sleep(0.2)
    raise AssertionError("server did not report presolve status")


def _stop(server):
    if os.name == "nt":
        server.send_signal(signal.CTRL_BREAK_EVENT)
    else:
        server.send_signal(signal.SIGINT)
    try:
        return server.wait(timeout=60)
    except subprocess.TimeoutExpired:
        server.kill()
        raise


def _run(arguments, port, workers, tmp_path):
    env = {**os.environ, "COACH_DB_PATH": str(tmp_path / f"coach-{workers}.sqlite"), "POKER_COACH_WARMUP": "0",
           "POKER_COACH_PRESOLVE_WORKERS": workers, "OPENBLAS_NUM_THREADS": "1"}
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    log = tmp_path / f"server-{workers}.log"
    with log.open("wb") as output:
        server = subprocess.Popen([sys.executable, *arguments], cwd=BACKEND, env=env, creationflags=flags,
                                  stdout=output, stderr=subprocess.STDOUT)
        try:
            status = _status(port)
        except BaseException:
            server.kill()
            raise
        _stop(server)  # Windows reports the re-raised Ctrl+Break as exit code 3
    # The lifespan shutdown ran: presolve and equity helpers were stopped and joined.
    assert "Application shutdown complete" in log.read_text(encoding="utf-8", errors="replace")
    return status


@pytest.mark.parametrize("workers", ["0", "1"])
def test_docker_command_serves_with_presolve_setting(tmp_path, workers):
    # The Dockerfile's CMD: uvicorn main:app.
    port = _free_port()
    status = _run(["-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port)], port, workers, tmp_path)
    assert status["workers"] == int(workers)
    assert status["ready"] == (workers == "1")


@pytest.mark.skipif(not (DIST / "index.html").is_file(), reason="the launcher serves frontend/dist")
@pytest.mark.parametrize("workers", ["0", "1"])
def test_launcher_serves_with_presolve_setting(tmp_path, workers):
    api, web = _free_port(), _free_port()
    status = _run(["-m", "coach.launcher", "--api-port", str(api), "--web-port", str(web)], api, workers, tmp_path)
    assert status["workers"] == int(workers)
    assert status["ready"] == (workers == "1")
