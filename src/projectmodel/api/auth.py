"""Who is using the app: read from Identity-Aware Proxy on GCP, a fixed person on a local run.

On Cloud Run behind IAP, Google signs the person in before a request reaches us and adds two headers:

    X-Goog-Authenticated-User-Email   accounts.google.com:ana@example.com
    X-Goog-IAP-JWT-Assertion          a signed token saying the same

    PM_AUTH=iap           (the deployed app) a request without the headers is refused. With PM_IAP_AUDIENCE set
                          (/projects/<number>/locations/us-central1/services/<service>), the token is checked against
                          Google's keys too, so a request that skipped the proxy cannot pretend to be someone.
    PM_AUTH=dev (default) no proxy: everyone is PM_DEV_USER (dev@localhost), so a local run needs no login.

The person's email is what review decisions and conversations record as who did them.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

from fastapi import HTTPException, Request

EMAIL_HEADER = "x-goog-authenticated-user-email"
JWT_HEADER = "x-goog-iap-jwt-assertion"
IAP_CERTS = "https://www.gstatic.com/iap/verify/public_key"


@dataclass(frozen=True)
class User:
    email: str
    name: str
    via: str  # iap | dev

    def to_dict(self) -> dict:
        return {"email": self.email, "name": self.name, "via": self.via}


def mode() -> str:
    return os.environ.get("PM_AUTH", "dev").strip().lower() or "dev"


def _name(email: str) -> str:
    local = email.split("@", 1)[0]
    return " ".join(w.capitalize() for w in local.replace("_", ".").split(".") if w) or email


@lru_cache(maxsize=1)
def _request():
    from google.auth.transport import requests as grequests
    return grequests.Request()


def verify_jwt(token: str, audience: str) -> str:
    """The email in an IAP token, after checking its signature, issuer and audience. Raises ValueError."""
    from google.oauth2 import id_token
    claims = id_token.verify_token(token, _request(), audience=audience, certs_url=IAP_CERTS)
    if claims.get("iss") != "https://cloud.google.com/iap":
        raise ValueError("not an IAP token")
    return claims["email"]


def user_from_headers(headers) -> User:
    """The person behind a request (see the module docstring). Raises HTTPException 401."""
    if mode() != "iap":
        email = os.environ.get("PM_DEV_USER", "dev@localhost")
        return User(email, _name(email), "dev")
    raw = headers.get(EMAIL_HEADER, "")
    if not raw:
        raise HTTPException(401, "Sign in through the company login (Identity-Aware Proxy).")
    email = raw.split(":", 1)[-1]
    audience = os.environ.get("PM_IAP_AUDIENCE", "")
    if audience:
        token = headers.get(JWT_HEADER, "")
        try:
            checked = verify_jwt(token, audience)
        except Exception as e:  # noqa: BLE001 - any failure is a refusal
            raise HTTPException(401, f"The login token did not check out: {e}") from e
        if checked.lower() != email.lower():
            raise HTTPException(401, "The login headers disagree.")
    return User(email, _name(email), "iap")


def current_user(request: Request) -> User:
    return user_from_headers(request.headers)
