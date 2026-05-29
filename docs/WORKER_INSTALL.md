# Worker Install Guide

This app runs locally from the project folder. It does not deploy to cloud hosting and does not send PDFs to an external service.

## macOS

1. Install Python 3.10+ from <https://www.python.org/downloads/>.
2. Install Node.js LTS from <https://nodejs.org/>.
3. Optional: install Ollama and run `ollama pull gemma3:12b`.
4. Double-click `START_LOCAL_PO_CHECKER.command`.
5. Keep the terminal window open while using the app.

If Homebrew is installed, the script may ask before installing missing Python or Node dependencies. It will not install them silently.

## Windows

1. Install Python 3.10+ from <https://www.python.org/downloads/>.
2. Install Node.js LTS from <https://nodejs.org/>.
3. Optional: install Ollama and run `ollama pull gemma3:12b`.
4. Double-click `START_LOCAL_PO_CHECKER.bat`.
5. Keep the terminal window open while using the app.

If winget is installed, the script may ask before installing missing Python or Node dependencies. It will not install them silently.

## Linux

1. Install Python 3.10+ and Node.js LTS using your distro package manager or official installers.
2. Optional: install Ollama and run `ollama pull gemma3:12b`.
3. Run `./START_LOCAL_PO_CHECKER.sh`.
4. Keep the terminal window open while using the app.

## What The Script Does

- Checks Python and Node/npm.
- Creates `backend/.venv` when needed.
- Installs Python packages from `backend/requirements.txt`.
- Installs frontend packages from `frontend/package.json`.
- Builds the React frontend into `frontend/dist`.
- Starts FastAPI on `127.0.0.1`.
- Opens the browser to the local app.
- Writes local logs under `logs/`.

The app still works if Ollama is missing. Ollama is only for optional local advisory help. The app checks Ollama through `http://localhost:11434/api/tags`; workers do not need to know where model files are stored.

## Troubleshooting

- If Python is missing, install Python 3.10+ and run the start script again.
- If Node/npm is missing, install Node.js LTS and run the start script again.
- If the browser does not open, read the URL printed in the terminal and open it manually.
- If Ollama is missing, deterministic comparison still works. For local AI help, install/open Ollama and run `ollama pull gemma3:12b`.
- Do not close the terminal window while using the app; it owns the local backend process.
