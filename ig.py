"""Instagram Graph API wrappers — comments, DMs, follow checks.

All messaging endpoints use a Page Access Token derived from the User Token.
Comment endpoints work fine with the User Token directly.
"""
import os
import sys
from pathlib import Path
from typing import Optional

import requests

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Lightweight .env loader (BOM-tolerant)
ENV_PATH = Path(__file__).parent / ".env"
if ENV_PATH.exists():
    for _line in ENV_PATH.read_text(encoding="utf-8-sig").splitlines():
        _line = _line.strip()
        if not _line or _line.startswith("#") or "=" not in _line:
            continue
        _k, _v = _line.split("=", 1)
        os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

USER_TOKEN = os.environ.get("IG_LONG_LIVED_TOKEN", "")
IG_USER_ID = os.environ.get("IG_USER_ID", "")

if not USER_TOKEN or not IG_USER_ID:
    raise RuntimeError("Missing IG_LONG_LIVED_TOKEN or IG_USER_ID — check .env or workflow secrets")

V = "v21.0"
BASE = "https://graph.facebook.com"

_page_token: Optional[str] = None
_page_id: Optional[str] = None


class IGError(Exception):
    pass


def page_token() -> str:
    """Lazy-fetch a Page Access Token from /me/accounts.

    The User Token has Page-admin role, so each entry in /me/accounts
    carries an access_token field that is a Page-scoped token. Messaging
    endpoints (DMs, private replies, follow check) require this token.
    """
    global _page_token, _page_id
    if _page_token:
        return _page_token
    r = requests.get(
        f"{BASE}/{V}/me/accounts",
        params={
            "access_token": USER_TOKEN,
            "fields": "id,name,access_token,instagram_business_account",
        },
        timeout=30,
    )
    if not r.ok:
        raise IGError(f"page_token fetch failed: {r.status_code} {r.text}")
    for p in r.json().get("data", []):
        igb = p.get("instagram_business_account") or {}
        if igb.get("id") == IG_USER_ID:
            _page_token = p.get("access_token")
            _page_id = p.get("id")
            return _page_token
    raise IGError(f"No Page found linked to IG_USER_ID={IG_USER_ID}")


def _get(path: str, use_page: bool = False, **params) -> dict:
    params["access_token"] = page_token() if use_page else USER_TOKEN
    r = requests.get(f"{BASE}/{V}/{path}", params=params, timeout=30)
    if not r.ok:
        raise IGError(f"GET {path} -> {r.status_code} {r.text[:300]}")
    return r.json()


def _post_form(path: str, use_page: bool = False, **form) -> dict:
    form["access_token"] = page_token() if use_page else USER_TOKEN
    r = requests.post(f"{BASE}/{V}/{path}", data=form, timeout=30)
    if not r.ok:
        raise IGError(f"POST {path} -> {r.status_code} {r.text[:300]}")
    return r.json()


def _post_json(path: str, body: dict, use_page: bool = False) -> dict:
    token = page_token() if use_page else USER_TOKEN
    r = requests.post(
        f"{BASE}/{V}/{path}",
        params={"access_token": token},
        json=body,
        timeout=30,
    )
    if not r.ok:
        raise IGError(f"POST {path} -> {r.status_code} {r.text[:300]}")
    return r.json()


# ── Media + Comments ────────────────────────────────────────────────────

def list_media(limit: int = 25) -> list[dict]:
    """List recent posts on the connected IG account."""
    fields = "id,permalink,timestamp,caption,media_type"
    data = _get(f"{IG_USER_ID}/media", fields=fields, limit=limit)
    return data.get("data", [])


def list_comments(media_id: str, limit: int = 50) -> list[dict]:
    """Top-level comments on a media. Includes replies (filter by parent_id if needed)."""
    fields = "id,text,username,timestamp,from,parent_id,like_count"
    data = _get(f"{media_id}/comments", fields=fields, limit=limit)
    return data.get("data", [])


def reply_to_comment(comment_id: str, message: str) -> dict:
    """Public reply. Limits: 300 chars, ≤4 hashtags, ≤1 URL, no all-caps."""
    return _post_form(f"{comment_id}/replies", message=message)


# ── DMs (Page Token required) ───────────────────────────────────────────

def send_private_reply(comment_id: str, message: str) -> dict:
    """First DM to a commenter via the Private Replies API.

    Within 7-day window of the comment timestamp. Initiates a DM thread
    that doesn't otherwise exist.
    """
    body = {
        "recipient": {"comment_id": comment_id},
        "message": {"text": message},
    }
    return _post_json(f"{IG_USER_ID}/messages", body, use_page=True)


def send_dm(psid: str, message: str) -> dict:
    """Send a DM in an existing thread (within 24h reply window)."""
    body = {
        "recipient": {"id": psid},
        "message": {"text": message},
    }
    return _post_json(f"{IG_USER_ID}/messages", body, use_page=True)


def list_conversations(limit: int = 50) -> list[dict]:
    """List DM threads, most recent first."""
    fields = "id,updated_time,participants{id,username}"
    data = _get(
        f"{IG_USER_ID}/conversations",
        use_page=True,
        fields=fields,
        platform="instagram",
        limit=limit,
    )
    return data.get("data", [])


def list_messages(conversation_id: str, limit: int = 25) -> list[dict]:
    """Messages in a conversation, most recent first."""
    fields = f"messages.limit({limit}){{id,from,to,created_time,message}}"
    data = _get(conversation_id, use_page=True, fields=fields)
    return (data.get("messages") or {}).get("data") or []


def check_follow(psid: str) -> bool:
    """True if the user follows the business account.

    Field is only readable once a messaging context exists — i.e., after
    we've sent a private reply or they've messaged us first.
    """
    data = _get(psid, use_page=True, fields="is_user_follow_business")
    return bool(data.get("is_user_follow_business", False))


def get_user_profile(psid: str) -> dict:
    """name + username + follow status for a PSID."""
    return _get(psid, use_page=True, fields="name,username,is_user_follow_business")
