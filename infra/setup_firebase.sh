#!/usr/bin/env bash
# Firebase email + password login for Graph Builder (PM_AUTH=firebase): the one-time GCP setup. See docs/deploy_gcp.md
# ("Firebase login") for the plain-words guide and the switch-over.
#
#   ./infra/setup_firebase.sh            shows what it would do and changes nothing (the default)
#   ./infra/setup_firebase.sh --apply    does it
#
# Safe to run again: each step checks first and only adds what is missing.
#
# What it changes in the project (PROJECT_ID, default juan-martin-468414), and nothing else:
#   1. turns on the APIs it needs, if they are off: Identity Toolkit, Firestore, Firebase Rules, Secret Manager
#   2. turns on multi-tenancy in Identity Platform ("allow tenants"). Before and after, it compares the project-level
#      sign-in settings, providers and number of users, and stops if anything there changed
#   3. makes the tenant TENANT_NAME (default projectmodel): email + password on; email link, anonymous and sign-up off;
#      people can't delete their own account; passwords of at least 12 characters; email privacy on
#   4. makes the Firestore database DB (default projectmodel) in us-central1, native mode, with delete protection
#   5. deploys infra/firestore.rules to that database only (release cloud.firestore/<DB>)
#   6. makes the secret pm-session-key (a random cookie-signing key, never printed)
#   7. grants the app's service account projectmodel-run:
#        Firebase Authentication Admin (project)    to invite, list, disable and remove people in the tenant
#        Identity Toolkit Viewer (project)          to see the tenant at all: without it every tenant call is refused
#        Identity Toolkit Admin (this tenant only)  to create people in the tenant (invites)
#                                                   (InsufficientPermissionError at sign-in; found 2 Dec 2026)
#        Cloud Datastore User, only on database DB  to write the access log and profiles
#        Secret Accessor, only on pm-session-key
#   8. makes the admin ADMIN_EMAIL in the tenant, with no password, the display name ADMIN_NAME, the claim admin=true
#      and a profile in users/{uid}; then prints a set-password link (it works once, for about an hour). The link is
#      asked for with returnOobLink, so no email is sent, now or ever: the app and Firebase never send email
#
# It never changes project-level users, providers or settings other than "allow tenants", and never touches the
# Firestore databases (default), triathlon or the AI Studio one. No password is ever in this script or its output:
# the admin chooses it on Firebase's own page from the link.
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-juan-martin-468414}"
REGION="${REGION:-us-central1}"
TENANT_NAME="${TENANT_NAME:-projectmodel}"
DB="${DB:-projectmodel}"
RUN_SA="${RUN_SA:-projectmodel-run@${PROJECT_ID}.iam.gserviceaccount.com}"
SECRET="${SECRET:-pm-session-key}"
ADMIN_EMAIL="${ADMIN_EMAIL:-juan_martin@buildings.honeywell.com}"
ADMIN_NAME="${ADMIN_NAME:-Picardi, Juan-Martin}"
RULES="$(cd "$(dirname "$0")" && pwd)/firestore.rules"
APPLY=0
[[ "${1:-}" == "--apply" ]] && APPLY=1

IDT="https://identitytoolkit.googleapis.com"
say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
plan() { printf '  would: %s\n' "$*"; }
TOKEN="$(gcloud auth print-access-token)"
# api METHOD URL [JSON]: an authenticated call billed to the project; prints the body, fails on an HTTP error
api() {
  local out code
  out="$(curl -sS -X "$1" "$2" -H "Authorization: Bearer ${TOKEN}" -H "x-goog-user-project: ${PROJECT_ID}" \
    -H "Content-Type: application/json" ${3:+--data "$3"} -w '\n%{http_code}')"
  code="${out##*$'\n'}"; out="${out%$'\n'*}"
  if [[ "$code" -ge 300 ]]; then echo "HTTP $code from $1 $2: ${out:0:600}" >&2; return 1; fi
  printf '%s' "$out"
}
# j EXPR: read JSON on stdin with Python, print EXPR (d is the parsed document)
j() { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }

# The project-level picture multi-tenancy must not change: sign-in settings (as a fingerprint, the hash key is never
# printed), the default providers and whether each is on, and the number of project-level users.
snapshot() {
  local cfg idps users
  cfg="$(api GET "${IDT}/admin/v2/projects/${PROJECT_ID}/config")"
  idps="$(api GET "${IDT}/admin/v2/projects/${PROJECT_ID}/defaultSupportedIdpConfigs")"
  users="$(api POST "${IDT}/v1/projects/${PROJECT_ID}/accounts:query" '{"returnUserInfo": false}')"
  CFG="$cfg" IDPS="$idps" USERS="$users" python3 -c '
import hashlib, json, os
cfg, idps, users = (json.loads(os.environ[k]) for k in ("CFG", "IDPS", "USERS"))
sign = hashlib.sha256(json.dumps(cfg.get("signIn", {}), sort_keys=True).encode()).hexdigest()[:16]
prov = sorted((p["name"].rsplit("/", 1)[-1], bool(p.get("enabled"))) for p in idps.get("defaultSupportedIdpConfigs", []))
print(json.dumps({"signIn": sign, "providers": prov, "users": int(users.get("recordsCount", 0)),
                  "authorizedDomains": len(cfg.get("authorizedDomains", []))}))'
}

say "Project ${PROJECT_ID} ($([[ $APPLY == 1 ]] && echo 'applying' || echo 'showing the plan only; add --apply to do it'))"

say "1. APIs"
APIS="identitytoolkit.googleapis.com firestore.googleapis.com firebaserules.googleapis.com secretmanager.googleapis.com"
ON="$(gcloud services list --enabled --project="$PROJECT_ID" --format='value(config.name)')"
for a in $APIS; do
  if grep -qx "$a" <<<"$ON"; then echo "  $a is on"
  elif [[ $APPLY == 1 ]]; then gcloud services enable "$a" --project="$PROJECT_ID" --quiet; echo "  turned on $a"
  else plan "turn on $a"; fi
done

say "2. Multi-tenancy (project-level users and providers must not change)"
BEFORE="$(snapshot)"
echo "  project level now: ${BEFORE}"
ALLOW="$(api GET "${IDT}/admin/v2/projects/${PROJECT_ID}/config" | j 'd.get("multiTenant", {}).get("allowTenants", False)')"
if [[ "$ALLOW" == "True" ]]; then echo "  already on"
elif [[ $APPLY == 1 ]]; then
  api PATCH "${IDT}/admin/v2/projects/${PROJECT_ID}/config?updateMask=multiTenant.allowTenants" \
    '{"multiTenant": {"allowTenants": true}}' >/dev/null
  AFTER="$(snapshot)"
  echo "  project level after: ${AFTER}"
  if [[ "$AFTER" != "$BEFORE" ]]; then
    echo "STOP: the project-level settings changed when multi-tenancy was turned on. Nothing else was done." >&2
    echo "  To undo: PATCH ${IDT}/admin/v2/projects/${PROJECT_ID}/config?updateMask=multiTenant.allowTenants {\"multiTenant\":{\"allowTenants\":false}}" >&2
    exit 1
  fi
  echo "  turned on; project level unchanged"
else plan "PATCH config multiTenant.allowTenants=true, then compare the project level again (stop if it changed)"; fi

say "3. Tenant ${TENANT_NAME}"
TENANT_BODY='{
  "displayName": "'"${TENANT_NAME}"'",
  "allowPasswordSignup": true,
  "enableEmailLinkSignin": false,
  "enableAnonymousUser": false,
  "disableAuth": false,
  "client": {"permissions": {"disabledUserSignup": true, "disabledUserDeletion": true}},
  "emailPrivacyConfig": {"enableImprovedEmailPrivacy": true},
  "passwordPolicyConfig": {"passwordPolicyEnforcementState": "ENFORCE",
                           "passwordPolicyVersions": [{"customStrengthOptions": {"minPasswordLength": 12}}]}
}'
TENANT_MASK="allowPasswordSignup,enableEmailLinkSignin,enableAnonymousUser,disableAuth,client.permissions.disabledUserSignup,client.permissions.disabledUserDeletion,emailPrivacyConfig.enableImprovedEmailPrivacy,passwordPolicyConfig"
TENANT=""
if [[ "$ALLOW" == "True" || $APPLY == 1 ]]; then
  TENANT="$(api GET "${IDT}/v2/projects/${PROJECT_ID}/tenants?pageSize=100" | python3 -c '
import json, sys
d = json.load(sys.stdin)
print(next((t["name"].rsplit("/", 1)[-1] for t in d.get("tenants", []) if t.get("displayName") == sys.argv[1]), ""))' "$TENANT_NAME")"
fi
if [[ -n "$TENANT" ]]; then
  echo "  exists: ${TENANT}; making sure its settings are as above"
  [[ $APPLY == 1 ]] && api PATCH "${IDT}/v2/projects/${PROJECT_ID}/tenants/${TENANT}?updateMask=${TENANT_MASK}" "$TENANT_BODY" >/dev/null
elif [[ $APPLY == 1 ]]; then
  TENANT="$(api POST "${IDT}/v2/projects/${PROJECT_ID}/tenants" "$TENANT_BODY" | j 'd["name"].rsplit("/", 1)[-1]')"
  echo "  made ${TENANT}"
else plan "create the tenant: email + password, no sign-up, no email link, no anonymous, 12+ character passwords"; fi

say "4. Firestore database ${DB} in ${REGION}"
if gcloud firestore databases describe --database="$DB" --project="$PROJECT_ID" >/dev/null 2>&1; then
  echo "  exists: $(gcloud firestore databases describe --database="$DB" --project="$PROJECT_ID" --format='value(locationId,type)')"
elif [[ $APPLY == 1 ]]; then
  gcloud firestore databases create --database="$DB" --location="$REGION" --type=firestore-native \
    --delete-protection --project="$PROJECT_ID" --quiet
else plan "gcloud firestore databases create --database=${DB} --location=${REGION} --type=firestore-native --delete-protection"; fi

say "5. Rules for ${DB} only"
RELEASE="projects/${PROJECT_ID}/releases/cloud.firestore/${DB}"
if [[ $APPLY == 1 ]]; then
  SOURCE="$(sed "s/__TENANT__/${TENANT}/g" "$RULES" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))')"
  RULESET="$(api POST "https://firebaserules.googleapis.com/v1/projects/${PROJECT_ID}/rulesets" \
    '{"source": {"files": [{"name": "firestore.rules", "content": '"${SOURCE}"'}]}}' | j 'd["name"]')"
  if api GET "https://firebaserules.googleapis.com/v1/${RELEASE}" >/dev/null 2>&1; then
    api PATCH "https://firebaserules.googleapis.com/v1/${RELEASE}" \
      '{"release": {"name": "'"${RELEASE}"'", "rulesetName": "'"${RULESET}"'"}}' >/dev/null
  else
    api POST "https://firebaserules.googleapis.com/v1/projects/${PROJECT_ID}/releases" \
      '{"name": "'"${RELEASE}"'", "rulesetName": "'"${RULESET}"'"}' >/dev/null
  fi
  echo "  ${RELEASE} -> ${RULESET}"
else plan "create a ruleset from infra/firestore.rules (tenant filled in) and release it as ${RELEASE} only"; fi

say "6. Secret ${SECRET} (the cookie-signing key)"
if gcloud secrets describe "$SECRET" --project="$PROJECT_ID" >/dev/null 2>&1; then echo "  exists"
elif [[ $APPLY == 1 ]]; then
  python3 -c 'import secrets; print(secrets.token_urlsafe(48), end="")' | \
    gcloud secrets create "$SECRET" --project="$PROJECT_ID" --replication-policy=automatic --data-file=- --quiet
  echo "  made (the value is never shown)"
else plan "gcloud secrets create ${SECRET} with a random 48-byte key"; fi

say "7. Roles for ${RUN_SA}"
DB_CONDITION="expression=resource.name==\"projects/${PROJECT_ID}/databases/${DB}\",title=only-${DB}-db"
if [[ $APPLY == 1 ]]; then
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:${RUN_SA}" \
    --role=roles/firebaseauth.admin --condition=None --quiet >/dev/null
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:${RUN_SA}" \
    --role=roles/identitytoolkit.viewer --condition=None --quiet >/dev/null
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:${RUN_SA}" \
    --role=roles/datastore.user --condition="$DB_CONDITION" --quiet >/dev/null
  gcloud secrets add-iam-policy-binding "$SECRET" --project="$PROJECT_ID" --member="serviceAccount:${RUN_SA}" \
    --role=roles/secretmanager.secretAccessor --quiet >/dev/null
  # Identity Toolkit Admin on this tenant only: creating people in a tenant needs it (Firebase Authentication Admin
  # at project level is not enough; found 2 Dec 2026). It gives nothing outside the tenant.
  if [[ -n "$TENANT" ]]; then
    POLICY="$(api POST "${IDT}/v2/projects/${PROJECT_ID}/tenants/${TENANT}:getIamPolicy" '{}')"
    NEWPOLICY="$(python3 -c '
import json, sys
p, m = json.loads(sys.argv[1] or "{}"), "serviceAccount:" + sys.argv[2]
b = p.setdefault("bindings", [])
r = [x for x in b if x["role"] == "roles/identitytoolkit.admin"]
if not r: b.append({"role": "roles/identitytoolkit.admin", "members": [m]})
elif m not in r[0]["members"]: r[0]["members"].append(m)
print(json.dumps({"policy": p}))' "$POLICY" "$RUN_SA")"
    api POST "${IDT}/v2/projects/${PROJECT_ID}/tenants/${TENANT}:setIamPolicy" "$NEWPOLICY" >/dev/null
  fi
  echo "  Firebase Authentication Admin; Identity Toolkit Viewer; Identity Toolkit Admin on the tenant only; Cloud Datastore User on ${DB} only; Secret Accessor on ${SECRET}"
else
  plan "roles/firebaseauth.admin on the project"
  plan "roles/identitytoolkit.viewer on the project (read-only: lets it see the tenant)"
  plan "roles/identitytoolkit.admin on the tenant only (to create people in it)"
  plan "roles/datastore.user with the condition resource.name == projects/${PROJECT_ID}/databases/${DB}"
  plan "roles/secretmanager.secretAccessor on the secret ${SECRET}"
fi

say "8. The admin ${ADMIN_EMAIL}"
if [[ $APPLY != 1 ]]; then
  plan "create ${ADMIN_EMAIL} in the tenant (no password), name \"${ADMIN_NAME}\", claim admin=true, profile users/{uid}"
  plan "print a set-password link (no email is sent)"
  say "Nothing was changed. Run again with --apply to do the above."
  exit 0
fi
T="${IDT}/v1/projects/${PROJECT_ID}/tenants/${TENANT}"
UID_="$(api POST "${T}/accounts:lookup" '{"email": ["'"${ADMIN_EMAIL}"'"]}' | j '(d.get("users") or [{}])[0].get("localId", "")')"
if [[ -z "$UID_" ]]; then
  UID_="$(api POST "${T}/accounts" '{"email": "'"${ADMIN_EMAIL}"'", "displayName": "'"${ADMIN_NAME}"'", "emailVerified": false}' | j 'd["localId"]')"
  echo "  made ${UID_}"
else echo "  exists: ${UID_}"; fi
api POST "${T}/accounts:update" '{"localId": "'"${UID_}"'", "displayName": "'"${ADMIN_NAME}"'", "customAttributes": "{\"admin\": true}"}' >/dev/null
NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
api PATCH "https://firestore.googleapis.com/v1/projects/${PROJECT_ID}/databases/${DB}/documents/users/${UID_}?updateMask.fieldPaths=email&updateMask.fieldPaths=username&updateMask.fieldPaths=role&updateMask.fieldPaths=invitedBy&updateMask.fieldPaths=createdAt&updateMask.fieldPaths=status" \
  '{"fields": {"email": {"stringValue": "'"${ADMIN_EMAIL}"'"}, "username": {"stringValue": "'"${ADMIN_NAME}"'"},
    "role": {"stringValue": "admin"}, "invitedBy": {"stringValue": "infra/setup_firebase.sh"},
    "createdAt": {"timestampValue": "'"${NOW}"'"}, "status": {"stringValue": "invited"}}}' >/dev/null
echo "  claim admin=true and profile set"
# returnOobLink: Firebase hands the link back and sends no email
LINK="$(api POST "${IDT}/v1/projects/${PROJECT_ID}/accounts:sendOobCode" \
  '{"requestType": "PASSWORD_RESET", "email": "'"${ADMIN_EMAIL}"'", "tenantId": "'"${TENANT}"'", "returnOobLink": true}' | j 'd["oobLink"]')"
API_KEY="$(api GET "${IDT}/admin/v2/projects/${PROJECT_ID}/config" | j 'd.get("client", {}).get("apiKey", "")')"

say "Done"
cat <<EOF
  Open this link to choose the admin's password (no email was sent). It works once, within about an hour; run the
  script again for a new one, or, once signed in, use New password link on the Admin page:

    ${LINK}

  For the switch-over (docs/deploy_gcp.md, "Firebase login"), the Cloud Run settings are:
    PM_AUTH=firebase
    PM_FIREBASE_TENANT=${TENANT}
    PM_FIREBASE_API_KEY=${API_KEY}
    PM_SESSION_KEY from the secret ${SECRET}
EOF
