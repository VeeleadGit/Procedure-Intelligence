import os
import time
import requests

_cache = {}


def managed_identity_token(resource: str) -> str:
    """Token for the Function App's own identity (no secret), cached until shortly before it expires."""
    token, expires = _cache.get(resource, ("", 0))
    if time.time() < expires - 300:
        return token
    endpoint = os.getenv("IDENTITY_ENDPOINT")
    if not endpoint:
        raise RuntimeError("No managed identity here. For local runs set the AZURE_* values in .env.")
    resp = requests.get(endpoint, params={"resource": resource, "api-version": "2019-08-01"},
                        headers={"X-IDENTITY-HEADER": os.environ["IDENTITY_HEADER"]}, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    _cache[resource] = (data["access_token"], float(data["expires_on"]))
    return data["access_token"]
