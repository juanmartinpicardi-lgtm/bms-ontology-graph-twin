# Putting the app on Google Cloud

This guide is for the admin of the Google Cloud project. You run one script once. After that, every push to `main`
deploys the app on its own.

## What you get

- **The app** runs on **Cloud Run**, in `us-central1`. It is the React app and its Python API, in one container.
- **Login**: since 2 Dec 2026 the live app uses its own **Firebase email + password login** (see "Firebase login" below);
  the IAP setup described here is what it used before, and what "Going back" returns to. With IAP, people sign in with their Google account. Only the people,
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
  A new instance (after a deploy too) loads what the first agent question and document view need in the background
  (`_warm` in `api/main.py`, about a minute; the log lines start with `warm:`). What was read from PDFs comes back from
  the bucket (`derived/`), so no file is read twice.
- **2 CPUs, 4 GB** of memory. The 3D views and PDF reading need it.
- **Postgres size**: `SQL_TIER=db-custom-2-7680 ./infra/setup_gcp.sh` before the first run makes a larger one.

## Adding people later

```bash
gcloud iap web add-iam-policy-binding --resource-type=cloud-run --service=graph-builder --region=us-central1 \
  --member=user:new.person@yourcompany.com --role=roles/iap.httpsResourceAccessor
```

## Firebase login (on since 2 Dec 2026)

The app can use its own email + password login instead of IAP, so colleagues at Honeywell can be invited by email.
Decided and switched on 2 Dec 2026: `infra/cloudbuild.yaml` deploys with `PM_AUTH=firebase` and IAP off. The trigger
`projectmodel-main` carries `_FIREBASE_TENANT` and `_FIREBASE_API_KEY`.

**How it works**

- People are invited by the admin (`juan_martin@buildings.honeywell.com`, shown as "Picardi, Juan-Martin"), on the
  **Admin** page. Only `@honeywell.com` and `@buildings.honeywell.com` addresses, matched exactly. No sign-up, no
  Google sign-in, no second step.
- **No email is ever sent**, by the app or by Firebase. An invite creates the account and shows the admin a short
  set-password link, `<app>/i/XXXX-XXXX`, with a Copy button; the admin sends it by hand. On that page the invitee
  chooses a password (it goes from the browser straight to Firebase, never to our server) and lands in the app. A
  link works once and expires after 55 minutes; the server keeps only a hash of the code, in the Firestore collection
  `inviteLinks`, and lookups are limited per address. **New password link** on any row makes a fresh one at any time
  (an expired invite, a forgotten password; the older link stops working) and is logged as `password_link_created`;
  setting the password is logged as `password_set`.
- The login screen has no reset email: it says "Forgot your password? Ask the admin for a new link."
- The server is the lock. Every `/api` route refuses a request without a valid sign-in, and so do the API docs.
  At sign-in the browser trades Firebase's token for our own cookie: `pm_session`, httpOnly, Secure, SameSite=Lax,
  signed with `PM_SESSION_KEY`, two hours, renewed while the page is open. Each request also checks the account,
  at most a minute old. Disabled, removed or signed-out accounts are refused, and **Disable** takes effect on the
  next request.
- The admin is decided on the server: the custom claim `admin: true` **and** the admin's address.
- Each sign-in, page opened, invite, new password link, disable, enable and removal is written by the server to the Firestore collection
  `accessLogs`. Profiles live in `users/{uid}`. The Admin page reads both, with filters by person, action and date,
  and a search.

**Where it lives, kept apart from the project's other apps**

| Piece | Where |
|---|---|
| Accounts | Identity Platform tenant `projectmodel` (its own users; the project-level users and Google sign-in are untouched) |
| Access log, profiles | Firestore database `projectmodel` in `us-central1`, rules in `infra/firestore.rules` (deny all; only the admin reads; nobody writes from a browser) |
| Cookie key | Secret Manager `pm-session-key` |
| Code | `src/projectmodel/api/auth_firebase.py`, `admin.py`; `web/src/auth/`, `web/src/pages/admin/` |

**1. The one-time setup** (changes the GCP project: run it only with the owner's OK)

```bash
./infra/setup_firebase.sh            # shows what it would do; changes nothing
./infra/setup_firebase.sh --apply    # does it; safe to run again
```

It turns on multi-tenancy, comparing the project-level settings, providers and user count before and after (it stops
if they changed). It then makes the tenant, the `projectmodel` database with its rules, and the secret. It grants
`projectmodel-run` Firebase Authentication Admin, Identity Toolkit Viewer (without it every tenant call is refused), Identity Toolkit Admin on the tenant only (to create people in it), Cloud Datastore User on the `projectmodel` database only, and Secret
Accessor on the key. Last, it makes the admin account with no password, the admin claim and a profile. At the end it
prints the admin's set-password link (asked for with `returnOobLink`, so no email is sent) and the values for step 2.
Open the link and choose the password; no one else ever sees it.

**2. The switch-over** (production: run it only with the owner's OK)

In `infra/cloudbuild.yaml`, add `_FIREBASE_TENANT` and `_FIREBASE_API_KEY` to the substitutions (and to the trigger
`projectmodel-main`), then change the deploy step:

```diff
-      - --set-secrets=PM_DATABASE_URL=pm-database-url:latest
-      - --set-env-vars=PM_AUTH=iap,PM_BUCKET=${_BUCKET},...
-      - --no-allow-unauthenticated
-      - --iap
+      - --set-secrets=PM_DATABASE_URL=pm-database-url:latest,PM_SESSION_KEY=pm-session-key:latest
+      - --set-env-vars=PM_AUTH=firebase,PM_FIREBASE_TENANT=${_FIREBASE_TENANT},PM_FIREBASE_API_KEY=${_FIREBASE_API_KEY},PM_BUCKET=${_BUCKET},...
+      - --allow-unauthenticated
+      - --no-iap
```

Push to `main` and watch the build. Then open the app: it shows the login screen. Sign in as the admin, open
**Admin**, and invite `juan-martin.picardi@honeywell.com` as the first test.

**Going back**: undo that change and push. IAP comes back on the next deploy; the Firebase accounts and the log stay.

**Good to know**

- With IAP off, `/api/health` and the app's page and scripts are public; every `/api` answer and the API docs need a
  sign-in. The page and scripts hold no data.
- If sign-in ever fails with `auth/unauthorized-domain`, the app's `run.app` address must be added to the project's
  authorized domains. That is a project-level setting, so ask first. Email + password doesn't normally need it.
- Local runs stay on `PM_AUTH=dev`. To try the login locally, run the Firebase Auth emulator
  (`firebase emulators:start --only auth`), make a tenant in it, and start the API with `PM_AUTH=firebase`,
  `FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099`, `PM_AUDIT=memory` and `PM_FIREBASE_TENANT=<tenant id>`. `.claude/launch.json` has both
  as `auth-emulator` (config in `infra/firebase.emulator.json`) and `login-api` (port 8097; put the tenant id in
  it). Make the tenant with `POST /identitytoolkit.googleapis.com/v2/projects/demo-pm/tenants` on the emulator
  (header `Authorization: Bearer owner`), an account with `.../v1/projects/demo-pm/tenants/<id>/accounts`, and the
  admin claim with `accounts:update` and `customAttributes`. Requests for access are kept in memory in this mode.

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
