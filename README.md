# Project Model

A prototype that turns engineering-tool exports and project documents into a reviewed knowledge graph of a building,
using a reusable knowledge model, and measures how good it is against ground truth.

## Open the app

**https://graph-builder-683110702152.us-central1.run.app** (Cloud Run `graph-builder`, project `juan-martin-468414`)

Sign in with a Google account the owner has allowed (Identity-Aware Proxy). An email + password login for invited
Honeywell colleagues is built and waits for the switch-over (`docs/deploy_gcp.md`, "Firebase login"). Every push to
`main` deploys; the first visit after a quiet spell takes a few seconds.

To try the guided setup end to end: **Projects → Add a building** (locate, five documents, review, then tribal
knowledge). Each step has a **Use the test file** button that loads the matching file from
[`test_packages/troop_d/`](test_packages/troop_d/README.md).

Buildings, documents and reviews are kept in Cloud SQL and Cloud Storage, so a restart loses nothing.

The older Streamlit version of the app is still in the code (`src/projectmodel/app/`) and runs locally (below); the
app above is the one to use.

## Run it locally

```bash
uv sync
.venv/bin/streamlit run src/projectmodel/app/main.py
```

### The new web app (React + API)

```bash
docker compose up --build
```

Then open http://localhost:8080. See [`docs/web-app.md`](docs/web-app.md), and
[`docs/deploy_gcp.md`](docs/deploy_gcp.md) to put it on Google Cloud.

## More

- [`CLAUDE.md`](CLAUDE.md): the build brief (goal, vocabulary, architecture, phase 0 tasks)
- [`docs/`](docs/README.md): feature specs
- [`docs/deploy_streamlit_cloud.md`](docs/deploy_streamlit_cloud.md): how the app is deployed
