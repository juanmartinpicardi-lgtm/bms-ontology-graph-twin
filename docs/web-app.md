# The web app (React + API)

The new app: a React front end (`web/`) and a Python API (`src/projectmodel/api/`). It replaces the Streamlit app page
by page. Pages not moved yet open in the Streamlit app from the menu.

## Run it with one command

You need Docker.

```bash
docker compose up --build
```

Then open **http://localhost:8080**. It runs the app on a local Postgres, with no login (everyone is
`dev@localhost`). The first start maps the Alpha site into the empty database, about a minute.

For the AI agent, the app calls Vertex AI with your Google account:

```bash
gcloud auth application-default login
PM_GCP_PROJECT=your-project docker compose up --build
```

Uploads and added documents are kept in Docker volumes, so they survive a restart. `docker compose down -v` wipes
everything, database included.

## Work on it

Two terminals: the API, then the React app with live reload.

```bash
uv sync
uv run uvicorn projectmodel.api.main:app --reload --port 8000
```

```bash
cd web && npm install && npm run dev
```

Open **http://localhost:5173**. Vite forwards `/api` and `/fonts` to the API. Without `PM_DATABASE_URL` the API uses
the SQLite file `data/kg.sqlite`, the same one the Streamlit app uses.

The API's routes, with their shapes, are listed at **http://localhost:8000/api/docs**. (`/docs` is the app's user guide.)

## What is where

| Where | What |
|---|---|
| `web/src/shell/` | The frame: top bar, left menu, search (⌘K), the agent dock (⌘J) |
| `web/src/pages/` | One file per page: projects, guided setup, twin, tree, graph, equipment, review, documents |
| `web/src/dock/` | The agent: the answer streams in, with its steps and its citations |
| `src/projectmodel/api/` | The routes: projects and graph, review, setup, documents, agent |
| `src/projectmodel/db/backend.py` | SQLite file, or Postgres when `PM_DATABASE_URL` is set |
| `src/projectmodel/db/sqlmap.py`, `pg.py` | The store's SQLite SQL, run on Postgres unchanged |
| `src/projectmodel/db/blobs.py` | Uploaded files copied to Cloud Storage when `PM_BUCKET` is set |
| `infra/` | The one-time GCP setup and the deploy pipeline (see [`deploy_gcp.md`](deploy_gcp.md)) |

The 3D viewers (`src/projectmodel/app/*.html`) are embedded unchanged. They talk to the page over `postMessage`, as
`app/bridge.py` describes.

## Keys

| Key | Does |
|---|---|
| ⌘K | Search pages, projects, equipment and actions |
| ⌘J | Open or close the agent |
| ⌘\ | Fold the menu |
| g then t, r, e, d… | Go to twin, review, equipment, documents… |
| ↑ ↓ ← → | Move in the tree and the equipment list |
| A, R, F | Review: accept, reject, fix the class of the selected rows |

## Settings

| Variable | Default | Does |
|---|---|---|
| `PM_DATABASE_URL` | none (SQLite) | Postgres address |
| `PM_BUCKET` | none (local disk) | Cloud Storage bucket for documents |
| `PM_AUTH` | `dev` | `iap` on GCP: login through Identity-Aware Proxy |
| `PM_IAP_AUDIENCE` | none | With IAP: check the signed login token too |
| `PM_DEV_USER` | `dev@localhost` | Who you are on a local run |
| `PM_GCP_PROJECT` | from `.streamlit/secrets.toml` | Where Vertex AI runs |
| `GOOGLE_MAPS_API_KEY` | none (OpenStreetMap) | Better address search in the guided setup |

## Tests

```bash
uv run python -m pytest tests/test_api.py tests/test_sqlmap.py
```

```bash
scripts/test_postgres.sh
```

The second runs the whole suite on a throwaway Postgres in Docker.
