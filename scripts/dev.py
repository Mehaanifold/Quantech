"""Start both development servers and stop both when either exits."""

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
env = dict(os.environ, PYTHONPATH=str(ROOT / "backend"))
processes = []
try:
    processes.append(subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "quantech.api.main:app", "--host", "0.0.0.0"],
        cwd=ROOT, env=env,
    ))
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
