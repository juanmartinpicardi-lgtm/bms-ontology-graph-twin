# Putting the app on Google Cloud

This guide is for the admin of the Google Cloud project. You run one script once. After that, every push to `main`
deploys the app on its own.

## What you get

- **The app** runs on **Cloud Run**, in `us-central1`. It is the React app and its Python API, in one container.
- **Login** goes through **Identity-Aware Proxy (IAP)**. People sign in with their Google account. Only the people,
  groups or domain you allow can open the app. The app reads who they are from IAP, and every review decision records
  that person.
- **The database** is **Cloud SQL for Postgres**. It holds the knowledge graphs, the reviews, the conversations and the
  model-call log.
- **Documents** go to a **Cloud Storage** bucket: the files people add in the guided setup and on the Documents page.
  OEM PDFs may be stored there too. A restart loses nothing.
- **Secrets** live in **Secret Manager**: the database password, inside the database address.
- **The AI** runs on **Vertex AI** in the same project. The app's service account has the *Vertex AI User* role. Every
  model call is logged with its cost.

## Before you start

1. You need the **Owner** role on the project, or enough roles to turn on APIs, make service accounts and grant roles.
2. Install the **gcloud** command line and sign in: `gcloud auth login`.
3. The project must have **billing** turned on.
4. On Vertex AI, turn on the models the app uses (Model Garden: Claude and Gemini). The app works with whichever are on.
5. For deploys on push: in the console, open **Cloud Build → Repositories**, connect GitHub, and pick this repository.
   It is a one-time sign-in to GitHub.

## Run the script

From the root of this repository:

```bash
PROJECT_ID=your-project ACCESS=domain:yourcompany.com GITHUB_OWNER=your-github-org GITHUB_REPO=your-repo ./infra/setup_gcp.sh
```

- `PROJECT_ID`: the Google Cloud project id.
- `ACCESS`: who may open the app. One or more, separated by commas: `user:ana@yourcompany.com`,
  `group:team@yourcompany.com` or `domain:yourcompany.com`.
- `GITHUB_OWNER`, `GITHUB_REPO`: the repository you connected to Cloud Build. Leave them out to skip the trigger.

To see every command first without running anything, add `DRY_RUN=1`.

The script takes about 15 minutes, most of it making the database. It is safe to run again: it skips what exists.

### What it does, step by step

1. Turns on the APIs: Cloud Run, Cloud SQL, Cloud Storage, Artifact Registry, Cloud Build, Secret Manager, IAP,
   Vertex AI.
2. Makes two service accounts:
   - `projectmodel-run`: the app runs as this one. Roles: Vertex AI User, Cloud SQL Client, Secret Manager Secret
     Accessor, Logs Writer, and read and write on the bucket.
   - `projectmodel-build`: Cloud Build deploys with this one.
3. Makes an Artifact Registry repository for the app's images.
4. Makes the bucket `<project>-projectmodel-files`, private, in `us-central1`.
5. Makes the Postgres instance `projectmodel-db` (Postgres 17, small machine, daily backups), a database and a user.
6. Makes a random password and stores the database address in Secret Manager as `pm-database-url`. The password is
   never printed.
7. Builds the app from your checkout and deploys it, with IAP turned on.
8. Lets IAP reach the app, and gives the people in `ACCESS` the right to open it.
9. Makes the trigger: every push to `main` runs the tests, builds and deploys.

At the end it prints the app's address. The service is named `graph-builder`, so the address is
`https://graph-builder-<project-number>.us-central1.run.app` (ours: `https://graph-builder-683110702152.us-central1.run.app`).

## The first start

On first start the database is empty, so the app maps the Alpha example site into it. This takes about a minute. The
page says so while it happens.

## Every push to main

The trigger runs `infra/cloudbuild.yaml`:

1. The fast tests (the API, the SQL translation, review, projects). If they fail, nothing is deployed.
2. Builds the container image and stores it in Artifact Registry.
3. Deploys it on Cloud Run.

See the runs in **Cloud Build → History**.

## Settings you may want to change

These are in `infra/cloudbuild.yaml`, in the deploy step:

- **One instance at most** (`--max-instances=1`). Files from the guided setup are written on the instance's disk and
  then copied to the bucket. Two instances would each have their own disk. Keep it at 1.
- **Scales to zero** (`--min-instances=0`). The first visit after a quiet spell waits a few seconds. Set it to 1 to
  keep the app warm; it then costs about the same as a small machine running all month.
- **2 CPUs, 4 GB** of memory. The 3D views and PDF reading need it.
- **Postgres size**: `SQL_TIER=db-custom-2-7680 ./infra/setup_gcp.sh` before the first run makes a larger one.

## Adding people later

```bash
gcloud iap web add-iam-policy-binding --resource-type=cloud-run --service=graph-builder --region=us-central1 \
  --member=user:new.person@yourcompany.com --role=roles/iap.httpsResourceAccessor
```

## If something goes wrong

- **The app says "Sign in through the company login"**: the request did not come through IAP. Open the app by its Cloud Run address,
  signed in with an allowed account.
- **403 from Google before the app shows**: the account is not in `ACCESS`. Add it (see above).
- **The agent says the models are off**: turn the models on in Vertex AI Model Garden, or check that
  `projectmodel-run` has the Vertex AI User role.
- **Logs**: Cloud Run → `graph-builder` → Logs. Each start logs the database, the bucket and how many files it restored.

## Local runs

`docker compose up --build` runs the same container on a local Postgres, without login. See
[`web-app.md`](web-app.md).
