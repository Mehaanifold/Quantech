"""Start both development servers and stop both when either exits."""

import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


def wait_for_api(process: subprocess.Popen) -> None:
    """Publish the frontend only after its upstream can handle requests."""
    deadline = time.monotonic() + 30
    while process.poll() is None:
        try:
            with urlopen("http://127.0.0.1:8000/health", timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, URLError):
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError("API startup did not become healthy within 30 seconds.")
        time.sleep(0.1)
    raise RuntimeError("API process exited before becoming healthy.")

ROOT = Path(__file__).resolve().parents[1]
env = dict(os.environ, PYTHONPATH=str(ROOT / "backend"))
processes = []
try:
    processes.append(subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "quantech.api.main:app", "--host", "0.0.0.0"],
        cwd=ROOT, env=env,
    ))
    wait_for_api(processes[0])
    processes.append(subprocess.Popen(
        ["npm.cmd" if os.name == "nt" else "npm", "run", "dev"],
        cwd=ROOT / "frontend",
    ))
    while all(p.poll() is None for p in processes):
        time.sleep(0.5)
except KeyboardInterrupt:
    pass
finally:
    for process in processes:
        if process.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], check=False)
            else:
                process.terminate()
    for process in processes:
        process.wait()
