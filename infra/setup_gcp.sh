#!/usr/bin/env bash
# One-time GCP setup for the app, run by an admin of the project. See docs/deploy_gcp.md for the plain-words guide.
#
#   PROJECT_ID=my-project ACCESS=domain:example.com ./infra/setup_gcp.sh
#   DRY_RUN=1 PROJECT_ID=my-project ./infra/setup_gcp.sh      prints every command, runs none
#
# It is safe to run again: each step checks whether its piece exists first.
#
# What it makes, all in us-central1:
#   - the APIs: Cloud Run, Cloud SQL, Cloud Storage, Artifact Registry, Cloud Build, Secret Manager, IAP, Vertex AI
#   - a service account the app runs as (Vertex AI User, Cloud SQL Client, Secret Accessor, Log Writer)
#   - a service account Cloud Build deploys with
#   - an Artifact Registry repository for the app's images
#   - a bucket for uploaded documents (the app's service account may read and write it)
#   - a Postgres instance, its database and user; the password and the database URL go to Secret Manager
#   - the first deploy (from this checkout), then login through IAP for the people in ACCESS
#   - with GITHUB_OWNER and GITHUB_REPO set: the trigger that deploys every push to main
set -euo pipefail

: "${PROJECT_ID:?Set PROJECT_ID to the GCP project id}"
REGION="${REGION:-us-central1}"
SERVICE="${SERVICE:-graph-builder}"  # the address: https://graph-builder-<project-number>.us-central1.run.app
REPO="${REPO:-projectmodel}"
BUCKET="${BUCKET:-${PROJECT_ID}-projectmodel-files}"
SQL_INSTANCE="${SQL_INSTANCE:-projectmodel-db}"
SQL_TIER="${SQL_TIER:-db-g1-small}"
DB_NAME="${DB_NAME:-pm}"
DB_USER="${DB_USER:-pm}"
RUN_SA_NAME="${RUN_SA_NAME:-projectmodel-run}"
BUILD_SA_NAME="${BUILD_SA_NAME:-projectmodel-build}"
LIVE_SA_NAME="${LIVE_SA_NAME:-projectmodel-live}"  # the browser's voice token: Vertex AI only (voice-and-actions.md §11)
ACCESS="${ACCESS:-}"              # who may open the app: user:ana@example.com, group:team@example.com, domain:example.com
GITHUB_OWNER="${GITHUB_OWNER:-}"  # for the deploy trigger; connect the repository to Cloud Build first (see the doc)
GITHUB_REPO="${GITHUB_REPO:-}"
FIRST_DEPLOY="${FIRST_DEPLOY:-1}" # 0 skips the first deploy from this checkout
DRY_RUN="${DRY_RUN:-0}"

RUN_SA="${RUN_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
BUILD_SA="${BUILD_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
LIVE_SA="${LIVE_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
CONNECTION="${PROJECT_ID}:${REGION}:${SQL_INSTANCE}"
IMAGE_REPO="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}"

say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
run() {
  if [[ "$DRY_RUN" == 1 ]]; then printf '  $ %s\n' "$*" >&2; else "$@"; fi
}
exists() { [[ "$DRY_RUN" != 1 ]] && "$@" >/dev/null 2>&1; }

say "Project ${PROJECT_ID}, region ${REGION}"
run gcloud config set project "$PROJECT_ID" --quiet
# Bill gcloud's own API reads to this project: the shared default quota runs out on the IAM steps
run gcloud config set billing/quota_project "$PROJECT_ID" --quiet
if [[ "$DRY_RUN" == 1 ]]; then PROJECT_NUMBER="<project-number>"; else
  PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
fi
IAP_AUDIENCE="/projects/${PROJECT_NUMBER}/locations/${REGION}/services/${SERVICE}"

say "1. Turn on the APIs"
run gcloud services enable run.googleapis.com sqladmin.googleapis.com storage.googleapis.com \
  artifactregistry.googleapis.com cloudbuild.googleapis.com secretmanager.googleapis.com iap.googleapis.com \
  aiplatform.googleapis.com iam.googleapis.com iamcredentials.googleapis.com cloudresourcemanager.googleapis.com

say "2. Service accounts"
for sa in "$RUN_SA_NAME:The app on Cloud Run" "$BUILD_SA_NAME:Cloud Build deploys the app" \
  "$LIVE_SA_NAME:Voice tokens for the browser (Vertex AI only)"; do
  name="${sa%%:*}"
  exists gcloud iam service-accounts describe "${name}@${PROJECT_ID}.iam.gserviceaccount.com" ||
    run gcloud iam service-accounts create "$name" --display-name="${sa#*:}"
done
for role in roles/aiplatform.user roles/cloudsql.client roles/secretmanager.secretAccessor roles/logging.logWriter; do
  run gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:${RUN_SA}" --role="$role" \
    --condition=None --quiet >/dev/null
done
for role in roles/run.admin roles/artifactregistry.writer roles/logging.logWriter roles/cloudsql.client; do
  run gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:${BUILD_SA}" --role="$role" \
    --condition=None --quiet >/dev/null
done
# The voice call's token goes to the browser, so it is minted for an account that can only call Vertex AI, never for
# the app's own account (which reads the database secret and the bucket). The app may mint tokens for it, nothing else.
run gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:${LIVE_SA}" --role=roles/aiplatform.user \
  --condition=None --quiet >/dev/null
run gcloud iam service-accounts add-iam-policy-binding "$LIVE_SA" --member="serviceAccount:${RUN_SA}" \
  --role=roles/iam.serviceAccountTokenCreator --quiet >/dev/null
# Cloud Build deploys the service as the app's account
run gcloud iam service-accounts add-iam-policy-binding "$RUN_SA" --member="serviceAccount:${BUILD_SA}" \
  --role=roles/iam.serviceAccountUser --quiet >/dev/null

# Cloud Build reads the uploaded source from the project's _cloudbuild bucket as this account
exists gcloud storage buckets describe "gs://${PROJECT_ID}_cloudbuild" ||
  run gcloud storage buckets create "gs://${PROJECT_ID}_cloudbuild" --location=US --uniform-bucket-level-access
run gcloud storage buckets add-iam-policy-binding "gs://${PROJECT_ID}_cloudbuild" --member="serviceAccount:${BUILD_SA}" \
  --role=roles/storage.objectViewer --quiet >/dev/null

say "3. Image repository"
exists gcloud artifacts repositories describe "$REPO" --location="$REGION" ||
  run gcloud artifacts repositories create "$REPO" --repository-format=docker --location="$REGION" \
    --description="The app's container images"

say "4. Bucket for documents: gs://${BUCKET}"
exists gcloud storage buckets describe "gs://${BUCKET}" ||
  run gcloud storage buckets create "gs://${BUCKET}" --location="$REGION" --uniform-bucket-level-access \
    --public-access-prevention
run gcloud storage buckets add-iam-policy-binding "gs://${BUCKET}" --member="serviceAccount:${RUN_SA}" \
  --role=roles/storage.objectAdmin --quiet >/dev/null

say "5. Postgres: ${SQL_INSTANCE} (this one takes several minutes the first time)"
exists gcloud sql instances describe "$SQL_INSTANCE" ||
  run gcloud sql instances create "$SQL_INSTANCE" --database-version=POSTGRES_17 --edition=ENTERPRISE \
    --tier="$SQL_TIER" --region="$REGION" --storage-auto-increase --backup-start-time=03:00 \
    --database-flags=max_connections=200
exists gcloud sql databases describe "$DB_NAME" --instance="$SQL_INSTANCE" ||
  run gcloud sql databases create "$DB_NAME" --instance="$SQL_INSTANCE"

say "6. Database password and URL in Secret Manager"
if exists gcloud secrets describe pm-database-url; then
  echo "  pm-database-url exists: kept (delete it and run again to make a new password)"
else
  PASSWORD="$(openssl rand -base64 30 | tr -dc 'A-Za-z0-9' | head -c 32)"
  [[ "$DRY_RUN" == 1 ]] && PASSWORD="<generated>"
  if exists gcloud sql users describe "$DB_USER" --instance="$SQL_INSTANCE"; then
    run gcloud sql users set-password "$DB_USER" --instance="$SQL_INSTANCE" --password="$PASSWORD"
  else
    run gcloud sql users create "$DB_USER" --instance="$SQL_INSTANCE" --password="$PASSWORD"
  fi
  # Cloud Run reaches Cloud SQL over a local socket in /cloudsql (the --add-cloudsql-instances flag)
  URL="postgresql://${DB_USER}:${PASSWORD}@/${DB_NAME}?host=/cloudsql/${CONNECTION}"
  if [[ "$DRY_RUN" == 1 ]]; then echo "  $ gcloud secrets create pm-database-url (the URL, never printed)"; else
    printf '%s' "$URL" | gcloud secrets create pm-database-url --replication-policy=automatic --data-file=-
  fi
fi

say "7. First deploy from this checkout"
SUBS="_REGION=${REGION},_SERVICE=${SERVICE},_IMAGE_REPO=${IMAGE_REPO},_BUCKET=${BUCKET},_SQL=${CONNECTION},_RUN_SA=${RUN_SA},_LIVE_SA=${LIVE_SA},_IAP_AUDIENCE=${IAP_AUDIENCE}"
if [[ "$FIRST_DEPLOY" == 1 ]]; then
  run gcloud builds submit --region="$REGION" --config=infra/cloudbuild.yaml --service-account="projects/${PROJECT_ID}/serviceAccounts/${BUILD_SA}" \
    --substitutions="${SUBS},_TAG=first,_RUN_TESTS=0" .
else
  echo "  skipped (FIRST_DEPLOY=0)"
fi

say "8. Login through IAP"
# IAP itself calls the service, so its service agent needs the invoker role
run gcloud components install beta --quiet >/dev/null 2>&1 || true
run gcloud beta services identity create --service=iap.googleapis.com --project="$PROJECT_ID" >/dev/null
run gcloud run services add-iam-policy-binding "$SERVICE" --region="$REGION" \
  --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-iap.iam.gserviceaccount.com" --role=roles/run.invoker --quiet >/dev/null
if [[ -n "$ACCESS" ]]; then
  IFS=',' read -ra WHO <<< "$ACCESS"
  for m in "${WHO[@]}"; do
    run gcloud iap web add-iam-policy-binding --resource-type=cloud-run --service="$SERVICE" --region="$REGION" \
      --member="$m" --role=roles/iap.httpsResourceAccessor --condition=None --quiet >/dev/null
  done
else
  echo "  ACCESS is empty: nobody can open the app yet. Run again with ACCESS=user:you@example.com"
fi

say "9. Deploy on every push to main"
if [[ -n "$GITHUB_OWNER" && -n "$GITHUB_REPO" ]]; then
  exists gcloud builds triggers describe projectmodel-main --region="$REGION" ||
    run gcloud builds triggers create github --name=projectmodel-main --region="$REGION" \
      --repo-owner="$GITHUB_OWNER" --repo-name="$GITHUB_REPO" --branch-pattern='^main$' \
      --build-config=infra/cloudbuild.yaml --service-account="projects/${PROJECT_ID}/serviceAccounts/${BUILD_SA}" \
      --substitutions="${SUBS}"
else
  echo "  skipped: set GITHUB_OWNER and GITHUB_REPO (after connecting the repository to Cloud Build)"
fi

say "Done"
if [[ "$DRY_RUN" != 1 ]]; then
  echo "  The app: $(gcloud run services describe "$SERVICE" --region="$REGION" --format='value(status.url)' 2>/dev/null || echo 'not deployed yet')"
fi
