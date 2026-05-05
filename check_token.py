"""Token health check — run this BEFORE deploying the bot.

Verifies:
  1. Token is valid + lists granted scopes (highlights anything missing)
  2. Account identity (/me)
  3. Linked Facebook Page -> Instagram Business Account
  4. Read access to your IG media

Usage:
  1. Copy .env.example -> .env
  2. Paste your IG_LONG_LIVED_TOKEN into .env
  3. python check_token.py
"""
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# Force UTF-8 stdout on Windows so emoji in captions don't crash
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

try:
    import requests
except ImportError:
    print("ERROR: 'requests' not installed. Run: pip install -r requirements.txt")
    sys.exit(1)


ENV_PATH = Path(__file__).parent / ".env"


def load_env():
    if not ENV_PATH.exists():
        return
    for line in ENV_PATH.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()

TOKEN = os.environ.get("IG_LONG_LIVED_TOKEN", "")
IG_USER_ID = os.environ.get("IG_USER_ID", "")

if not TOKEN:
    print("ERROR: IG_LONG_LIVED_TOKEN is empty.")
    print("Edit dm-bot/.env and paste your token.")
    sys.exit(1)

V = "v21.0"
BASE = "https://graph.facebook.com"


def call(url: str, **params):
    params["access_token"] = TOKEN
    try:
        r = requests.get(url, params=params, timeout=30)
        ct = r.headers.get("content-type", "")
        body = r.json() if ct.startswith("application/json") else {"raw": r.text}
        return r.status_code, body
    except Exception as e:
        return 0, {"error": str(e)}


print("=" * 72)
print("INSTAGRAM GRAPH API — TOKEN HEALTH CHECK")
print("=" * 72)

ok = True

# 1. Token validity + scopes
print("\n[1/6] Token introspection")
sc, body = call(f"{BASE}/debug_token", input_token=TOKEN)
if sc == 200 and "data" in body:
    d = body["data"]
    print(f"    valid:        {d.get('is_valid')}")
    print(f"    type:         {d.get('type')}")
    print(f"    app_id:       {d.get('app_id')}")
    expires = d.get("expires_at", 0)
    if expires == 0:
        print(f"    expires:      never")
    else:
        dt = datetime.fromtimestamp(expires, tz=timezone.utc)
        days = (dt - datetime.now(timezone.utc)).days
        print(f"    expires:      {dt.isoformat()}  ({days} days from now)")
        if days < 7:
            print(f"    !! WARNING:   token expires soon — refresh before {days} days")
    scopes = d.get("scopes", [])
    print(f"    scopes ({len(scopes)}):")
    for s in scopes:
        print(f"                  - {s}")
    needed = {"instagram_basic", "instagram_manage_comments", "instagram_manage_messages"}
    missing = needed - set(scopes)
    if missing:
        print(f"    >> MISSING SCOPES: {', '.join(sorted(missing))}")
        print(f"    >> regenerate the token with these permissions added")
        ok = False
    else:
        print(f"    >> all required scopes present")
    if not d.get("is_valid"):
        ok = False
else:
    print(f"    FAIL ({sc}): {body}")
    ok = False

# 2. /me identity
print("\n[2/6] Account identity (/me)")
sc, body = call(f"{BASE}/{V}/me", fields="id,name")
if sc == 200:
    print(f"    id:           {body.get('id')}")
    print(f"    name:         {body.get('name')}")
else:
    print(f"    FAIL ({sc}): {body}")
    ok = False

# 3. Linked Page -> IG Business Account (only matters for FB-Page flow)
print("\n[3/6] Linked Facebook Pages (FB-Page flow only)")
sc, body = call(
    f"{BASE}/{V}/me/accounts",
    fields="id,name,instagram_business_account{id,username}",
)
fb_page_flow = False
if sc == 200:
    pages = body.get("data", [])
    print(f"    pages found:  {len(pages)}")
    for p in pages:
        igb = p.get("instagram_business_account") or {}
        ig_id = igb.get("id")
        ig_un = igb.get("username")
        line = f"    - page='{p.get('name')}' page_id={p.get('id')}"
        if ig_id:
            line += f"  IG=@{ig_un} (id={ig_id})"
            fb_page_flow = True
        print(line)
    if not fb_page_flow:
        print("    note: no Pages — that's expected for the Instagram Login flow (next step)")
else:
    print(f"    skip ({sc}): {body}")

# 4. Instagram Login API check — graph.instagram.com host
# The new "Instagram API with Business Login" flow doesn't use FB Pages.
# It exposes /me on graph.instagram.com directly.
print("\n[4/6] Instagram Login API check (graph.instagram.com/me)")
ig_host = "https://graph.instagram.com"
sc, body = call(f"{ig_host}/{V}/me", fields="user_id,username,account_type,id")
detected_ig_id = None
if sc == 200 and (body.get("user_id") or body.get("id")):
    detected_ig_id = body.get("user_id") or body.get("id")
    print(f"    user_id:      {body.get('user_id')}")
    print(f"    id:           {body.get('id')}")
    print(f"    username:     @{body.get('username')}")
    print(f"    account_type: {body.get('account_type')}")
    print(f"    >> this IS the Instagram Login API flow")
    print(f"    >> use IG_USER_ID={detected_ig_id} in your .env")
else:
    print(f"    not Instagram Login flow ({sc}): {body}")
    print(f"    (this is fine if you're using Facebook-Page flow)")

# 5. Read access on IG media — try detected ID first, then env, then "me"
candidates = [c for c in [detected_ig_id, IG_USER_ID, "me"] if c]
# de-dupe while preserving order
seen = set()
candidates = [c for c in candidates if not (c in seen or seen.add(c))]

print(f"\n[5/6] Read access on /<id>/media (trying: {candidates})")
read_ok = False
for cand in candidates:
    # Try graph.instagram.com first (works for both flows), fall back to graph.facebook.com
    for host_label, host in [("graph.instagram.com", ig_host), ("graph.facebook.com", BASE)]:
        sc, body = call(
            f"{host}/{V}/{cand}/media",
            limit=3,
            fields="id,permalink,timestamp,caption",
        )
        if sc == 200:
            items = body.get("data", [])
            print(f"    OK via {host_label}/{cand}/media -- {len(items)} item(s)")
            for m in items[:3]:
                cap = (m.get("caption") or "")[:50]
                print(f"    - id={m.get('id')}")
                print(f"      url={m.get('permalink')}")
                print(f"      caption={cap}{'...' if len(cap) >= 50 else ''}")
            read_ok = True
            print(f"    >> WORKING COMBO: host={host_label} IG_USER_ID={cand}")
            break
        else:
            err = (body.get("error") or {}).get("message", str(body))[:80]
            print(f"    fail {host_label}/{cand}/media -> {sc} {err}")
    if read_ok:
        break

if not read_ok:
    print(f"    >> NO COMBINATION WORKED — token may lack read scope on this account")
    ok = False

# 6. Business Portfolio probe — find Pages owned by Business Managers
print("\n[6/6] Business Portfolio probe (/me/businesses)")
sc, body = call(f"{BASE}/{V}/me/businesses", fields="id,name")
if sc == 200:
    bizes = body.get("data", [])
    print(f"    business portfolios: {len(bizes)}")
    for b in bizes:
        bid = b.get("id")
        bname = b.get("name")
        print(f"    - portfolio='{bname}' id={bid}")
        # owned pages
        s2, b2 = call(
            f"{BASE}/{V}/{bid}/owned_pages",
            fields="id,name,instagram_business_account{id,username}",
        )
        if s2 == 200:
            pages = b2.get("data", [])
            print(f"      owned_pages: {len(pages)}")
            for p in pages:
                igb = p.get("instagram_business_account") or {}
                ig_id = igb.get("id")
                ig_un = igb.get("username")
                line = f"        - page='{p.get('name')}' page_id={p.get('id')}"
                if ig_id:
                    line += f"  IG=@{ig_un} (id={ig_id})"
                    print(line)
                    print(f"        >> USE THIS: IG_USER_ID={ig_id}")
                else:
                    print(line)
        else:
            err = (b2.get("error") or {}).get("message", "")[:80]
            print(f"      owned_pages fail ({s2}): {err}")
else:
    err = (body.get("error") or {}).get("message", str(body))[:80]
    print(f"    skip ({sc}): {err}")
    if sc == 400 and "business_management" in str(body).lower():
        print(f"    >> token needs 'business_management' scope to enumerate Business-owned Pages")

print()
print("=" * 72)
if ok:
    print("RESULT: ALL GOOD — token is healthy, bot will work")
else:
    print("RESULT: ISSUES FOUND — see notes above before deploying")
print("=" * 72)

sys.exit(0 if ok else 1)
