#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any


REQUIRED_PYTHON = (3, 10)
DEFAULT_MODEL = "gemma3:12b"
STATE_FILE = ".local_setup_state.json"


def main() -> int:
    parser = argparse.ArgumentParser(description="Set up and run Local PO Invoice Checker in worker mode.")
    parser.add_argument("--platform", choices=["mac", "linux", "windows"], default=_default_platform())
    parser.add_argument("--run", action="store_true", help="Install dependencies, build frontend, and start the app.")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    logs_dir = root / "logs"
    logs_dir.mkdir(exist_ok=True)
    setup_log = logs_dir / "setup.log"
    app_log = logs_dir / "app.log"

    def log(message: str) -> None:
        print(message, flush=True)
        with setup_log.open("a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
        with app_log.open("a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")

    log("Local PO Invoice Checker is starting...")
    log("This app runs locally only. Do not close this window while using the app.")

    if sys.version_info < REQUIRED_PYTHON:
        log(f"Python {REQUIRED_PYTHON[0]}.{REQUIRED_PYTHON[1]}+ is required. Current Python is {sys.version.split()[0]}.")
        return 1

    if not _check_node(args.platform, log):
        return 1

    _check_ollama(log)

    if not args.run:
        return 0

    state = _read_state(root)
    state_changed = False

    venv_python, venv_changed = _ensure_backend(root, state, log)
    state_changed = state_changed or venv_changed

    frontend_changed = _ensure_frontend(root, state, log)
    state_changed = state_changed or frontend_changed

    if state_changed:
        _write_state(root, state)

    port = _select_port(log)
    if port is None:
        return 1

    if _is_app_ready(port):
        url = f"http://127.0.0.1:{port}"
        log(f"Local PO Invoice Checker is already running at {url}.")
        _open_browser(url)
        return 0

    return _run_backend(root, venv_python, port, log)


def _default_platform() -> str:
    if sys.platform == "darwin":
        return "mac"
    if os.name == "nt":
        return "windows"
    return "linux"


def _check_node(platform_name: str, log) -> bool:
    node = shutil.which("node")
    npm = shutil.which("npm")
    if node and npm:
        node_version = _command_output([node, "--version"])
        npm_version = _command_output([npm, "--version"])
        log(f"Node detected: {node_version}; npm detected: {npm_version}.")
        return True

    log("Node.js LTS is required. Install it from https://nodejs.org/ then run this again.")
    if platform_name == "mac" and shutil.which("brew"):
        if _confirm("Homebrew was found. Install Node.js now with 'brew install node'?"):
            return _run_checked(["brew", "install", "node"], log) == 0
    if platform_name == "windows" and shutil.which("winget"):
        if _confirm("winget was found. Install Node.js LTS now with winget?"):
            return _run_checked(["winget", "install", "--id", "OpenJS.NodeJS.LTS", "-e"], log) == 0
    if platform_name == "linux":
        log("Linux guidance: install Node.js LTS using your distro package manager or https://nodejs.org/.")
    return False


def _check_ollama(log) -> None:
    try:
        with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=1.5) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception:
        log("Ollama is optional. App still works without local AI. To use local AI, install/open Ollama and pull gemma3:12b.")
        return

    models = payload.get("models", []) if isinstance(payload, dict) else []
    names = {str(model.get("name")) for model in models if isinstance(model, dict) and model.get("name")}
    if DEFAULT_MODEL in names:
        log(f"Ollama is running and {DEFAULT_MODEL} is installed.")
    else:
        log(f"Ollama is running, but {DEFAULT_MODEL} is not installed. Run: ollama pull {DEFAULT_MODEL}")


def _ensure_backend(root: Path, state: dict[str, Any], log) -> tuple[Path, bool]:
    backend_dir = root / "backend"
    venv_dir = backend_dir / ".venv"
    requirements = backend_dir / "requirements.txt"
    venv_python = _venv_python(venv_dir)
    req_hash = _hash_paths([requirements])

    changed = False
    if not venv_python.exists():
        log("Creating backend Python virtual environment...")
        _run_or_exit([sys.executable, "-m", "venv", str(venv_dir)], log)
        changed = True

    if changed or state.get("backend_requirements_hash") != req_hash:
        log("Installing backend Python packages...")
        _run_or_exit([str(venv_python), "-m", "pip", "install", "--upgrade", "pip"], log)
        _run_or_exit([str(venv_python), "-m", "pip", "install", "-r", str(requirements)], log)
        state["backend_requirements_hash"] = req_hash
        changed = True
    else:
        log("Backend dependencies already installed.")

    return venv_python, changed


def _ensure_frontend(root: Path, state: dict[str, Any], log) -> bool:
    frontend_dir = root / "frontend"
    package_files = [frontend_dir / "package.json"]
    lock_file = frontend_dir / "package-lock.json"
    if lock_file.exists():
        package_files.append(lock_file)
    package_hash = _hash_paths(package_files)
    source_hash = _hash_frontend_sources(frontend_dir)

    changed = False
    npm = _npm_command()
    if not (frontend_dir / "node_modules").exists() or state.get("frontend_package_hash") != package_hash:
        log("Installing frontend npm packages...")
        _run_or_exit([npm, "install"], log, cwd=frontend_dir)
        state["frontend_package_hash"] = package_hash
        changed = True
    else:
        log("Frontend dependencies already installed.")

    if not (frontend_dir / "dist" / "index.html").exists() or state.get("frontend_source_hash") != source_hash:
        log("Building frontend production bundle...")
        _run_or_exit([npm, "run", "build"], log, cwd=frontend_dir)
        state["frontend_source_hash"] = source_hash
        changed = True
    else:
        log("Frontend production bundle is current.")

    return changed


def _run_backend(root: Path, venv_python: Path, port: int, log) -> int:
    backend_log = root / "logs" / "backend.log"
    url = f"http://127.0.0.1:{port}"
    command = [
        str(venv_python),
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]
    env = os.environ.copy()
    env["PYTHONPATH"] = "."
    log(f"Starting local backend at {url}...")
    process = subprocess.Popen(
        command,
        cwd=root / "backend",
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    stop_reader = threading.Event()

    def read_output() -> None:
        with backend_log.open("a", encoding="utf-8") as handle:
            assert process.stdout is not None
            for line in process.stdout:
                print(line, end="", flush=True)
                handle.write(line)
                handle.flush()
                if stop_reader.is_set():
                    break

    reader = threading.Thread(target=read_output, daemon=True)
    reader.start()

    ready = False
    try:
        for _ in range(60):
            if process.poll() is not None:
                break
            if _is_app_ready(port):
                ready = True
                break
            time.sleep(0.5)
    except KeyboardInterrupt:
        log("Stopping Local PO Invoice Checker...")
        process.send_signal(signal.SIGINT)
        try:
            return process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.terminate()
            return process.wait(timeout=5)

    if ready:
        log(f"Local PO Invoice Checker is ready: {url}")
        _open_browser(url)
    else:
        log("The backend did not become ready. Review logs/backend.log for details.")
        stop_reader.set()
        return process.wait()

    try:
        return process.wait()
    except KeyboardInterrupt:
        log("Stopping Local PO Invoice Checker...")
        process.send_signal(signal.SIGINT)
        try:
            return process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.terminate()
            return process.wait(timeout=5)


def _select_port(log) -> int | None:
    for port in range(8000, 8011):
        if _port_available(port) or _is_app_ready(port):
            if port != 8000:
                log(f"Port 8000 is busy. Using local port {port}.")
            return port
    log("No local port was available from 8000 through 8010. Close another local server and try again.")
    return None


def _port_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.2)
        try:
            sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _is_app_ready(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.7) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return isinstance(payload, dict) and payload.get("status") == "ok"
    except Exception:
        return False


def _open_browser(url: str) -> None:
    try:
        script = Path(__file__).resolve().parent / "open_browser.py"
        subprocess.Popen([sys.executable, str(script), url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        webbrowser.open(url)


def _venv_python(venv_dir: Path) -> Path:
    if os.name == "nt":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def _npm_command() -> str:
    return "npm.cmd" if os.name == "nt" else "npm"


def _hash_frontend_sources(frontend_dir: Path) -> str:
    paths: list[Path] = []
    for name in ("index.html", "package.json", "package-lock.json", "vite.config.ts", "tailwind.config.js", "postcss.config.js"):
        path = frontend_dir / name
        if path.exists():
            paths.append(path)
    for folder in ("src", "public"):
        root = frontend_dir / folder
        if root.exists():
            paths.extend(path for path in root.rglob("*") if path.is_file())
    return _hash_paths(paths)


def _hash_paths(paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(str(path.name).encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _read_state(root: Path) -> dict[str, Any]:
    path = root / STATE_FILE
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_state(root: Path, state: dict[str, Any]) -> None:
    (root / STATE_FILE).write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")


def _command_output(command: list[str]) -> str:
    try:
        completed = subprocess.run(command, check=True, capture_output=True, text=True)
        return completed.stdout.strip() or completed.stderr.strip()
    except Exception:
        return "unknown"


def _run_checked(command: list[str], log, cwd: Path | None = None) -> int:
    log(f"Running: {' '.join(command)}")
    completed = subprocess.run(command, cwd=cwd)
    if completed.returncode != 0:
        log(f"Command failed with exit code {completed.returncode}.")
    return completed.returncode


def _run_or_exit(command: list[str], log, cwd: Path | None = None) -> None:
    code = _run_checked(command, log, cwd)
    if code != 0:
        raise SystemExit(code)


def _confirm(prompt: str) -> bool:
    try:
        answer = input(f"{prompt} [y/N] ").strip().lower()
    except EOFError:
        return False
    return answer in {"y", "yes"}


if __name__ == "__main__":
    raise SystemExit(main())
