import subprocess
import os
import sys
import shutil

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VENV_PYTHON = sys.executable

flags = 0
if os.name == "nt":
    flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS

print("[SYSTEM] Starting FastAPI Backend on Port 8008...")
backend_dir = os.path.join(BASE_DIR, "Web Dashboard")
backend_host = os.getenv("DASHBOARD_HOST", "127.0.0.1")
backend = subprocess.Popen(
    [VENV_PYTHON, "-m", "uvicorn", "server:app", "--host", backend_host, "--port", "8008"],
    cwd=backend_dir if os.path.exists(backend_dir) else BASE_DIR,
    creationflags=flags
)
print(f"✅ Backend launched (PID {backend.pid}) on http://localhost:8008")

npm_path = shutil.which("npm.cmd") or shutil.which("npm")
frontend_dir = os.path.join(BASE_DIR, "Web Dashboard", "frontend")

if npm_path and os.path.exists(frontend_dir):
    print("[SYSTEM] Starting Vite Frontend on Port 5173...")
    frontend = subprocess.Popen(
        [npm_path, "run", "dev"],
        cwd=frontend_dir,
        creationflags=flags
    )
    print(f"✅ Frontend launched (PID {frontend.pid}) on http://localhost:5173")
else:
    print("ℹ️ Note: Vite frontend dev server skipped (Node.js/npm or frontend dir missing). FastAPI Backend on Port 8008 handles all API & dashboard requests.")
