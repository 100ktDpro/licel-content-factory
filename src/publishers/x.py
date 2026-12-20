"""X (Twitter) API v2 publisher using OAuth 1.0a (works on Free tier for text posts)."""

from __future__ import annotations

import os
from typing import Any

import requests
from requests_oauthlib import OAuth1

X_TWEETS_URL = "https://api.x.com/2/tweets"


def publish(text: str) -> dict[str, Any]:
    api_key = os.getenv("X_API_KEY", "").strip()
    api_secret = os.getenv("X_API_SECRET", "").strip()
    access_token = os.getenv("X_ACCESS_TOKEN", "").strip()
    access_secret = os.getenv("X_ACCESS_TOKEN_SECRET", "").strip()

    if not all([api_key, api_secret, access_token, access_secret]):
        return {"platform": "x", "status": "skipped", "reason": "Faltan credenciales X_*"}

    auth = OAuth1(api_key, api_secret, access_token, access_secret)
    resp = requests.post(
        X_TWEETS_URL,
        auth=auth,
        json={"text": text[:280]},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json().get("data", {})
    return {"platform": "x", "status": "published", "id": data.get("id")}
