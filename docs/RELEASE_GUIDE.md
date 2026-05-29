# Release Guide

This project is local-first. Do not deploy it to a cloud host for worker use.

## Source Repository

The GitHub repository can be cloned or downloaded as a ZIP:

```text
https://github.com/sankeerth-th/PION.git
```

If the repository is private, workers must be invited as collaborators before the link works.

## Worker ZIP

For a simple worker handoff, create a ZIP from the source tree after confirming these files exist at the project root:

- `START_LOCAL_PO_CHECKER.command`
- `START_LOCAL_PO_CHECKER.bat`
- `START_LOCAL_PO_CHECKER.sh`
- `backend/`
- `frontend/`
- `scripts/`
- `README.md`

Do not include generated or private local files:

- `backend/.venv/`
- `frontend/node_modules/`
- `frontend/dist/` unless intentionally creating a prebuilt release artifact
- `backend/data/`
- `logs/`
- uploaded PDFs
- SQLite databases
- exported CSV reports

The normal source repository ignores `frontend/dist`. Worker scripts build it locally on first run. If a future release ZIP intentionally includes a prebuilt `frontend/dist`, build it with:

```bash
cd frontend
npm install
npm run build
```

Then package the ZIP outside the git source workflow.

## Future Desktop Installer

A later installer can wrap this local architecture with Electron, Tauri, PyInstaller, or a native platform package. Keep these boundaries:

- Bind the backend only to `127.0.0.1`.
- Keep PDFs local.
- Do not add OpenAI API, cloud AI, paid APIs, or API keys.
- Keep browser-to-Ollama calls blocked; the frontend talks only to FastAPI.
- Keep deterministic Python responsible for quantities, prices, totals, allocations, and final PO edit actions.

## Verification Before Release

Run:

```bash
cd backend
source .venv/bin/activate
PYTHONPATH=. pytest -q
```

Then:

```bash
cd frontend
npm run build
```

Finally, smoke test worker mode from the project root:

```bash
bash START_LOCAL_PO_CHECKER.sh
```

Open the printed `http://127.0.0.1:<port>` URL and confirm `/api/health` returns `status: ok`.
