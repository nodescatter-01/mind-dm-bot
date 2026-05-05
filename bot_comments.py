"""Comment poller — runs every 2 min via GitHub Actions.

Strict at-most-once guarantee: each comment is locked in state.json
BEFORE any API call. Mid-flow crashes/timeouts can never trigger a
second reply on the next cron — the lock is already on disk.

For each tracked post in flows.yaml:
  1. List recent comments
  2. Filter to new + matching keyword (case-insensitive)
  3. Apply guards: quiet hours / hourly DM cap / organic skip
  4. Lock comment in state, save immediately
  5. Public reply (random pick from 12 variations)
  6. Send Private Reply DM (random pick)
  7. Update state to AWAITING_YES, save again
"""
import json
import os
import random
import sys
import time
from pathlib import Path

import yaml

import guards
import ig

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).parent
FLOWS_PATH = ROOT / "flows.yaml"
TEMPLATES_PATH = ROOT / "templates.yaml"
STATE_PATH = ROOT / "state.json"

JITTER_MIN = float(os.environ.get("JITTER_MIN_SECONDS", 5))
JITTER_MAX = float(os.environ.get("JITTER_MAX_SECONDS", 15))


def load_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_state() -> dict:
    if not STATE_PATH.exists():
        return {"processed_comments": {}, "users": {}, "processed_messages": {}, "dm_log": []}
    with open(STATE_PATH, "r", encoding="utf-8") as f:
        s = json.load(f)
    s.setdefault("processed_comments", {})
    s.setdefault("users", {})
    s.setdefault("processed_messages", {})
    s.setdefault("dm_log", [])
    return s


def save_state(state: dict) -> None:
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


def matches(text: str, keyword: str) -> bool:
    return bool(text) and bool(keyword) and keyword.lower() in text.lower()


def render(template: str, **vars) -> str:
    out = template
    for k, v in vars.items():
        out = out.replace("{" + k + "}", str(v) if v is not None else "")
    return out


def jitter():
    time.sleep(random.uniform(JITTER_MIN, JITTER_MAX))


def main():
    if guards.is_quiet_hours():
        print(f"[quiet-hours] skip — audience hour={guards.audience_hour()}")
        return

    flows = load_yaml(FLOWS_PATH).get("flows", []) or []
    templates = load_yaml(TEMPLATES_PATH)
    state = load_state()

    active_flows = [f for f in flows if f.get("active", True)]
    if not active_flows:
        print("[poll] no active flows in flows.yaml")
        return

    processed = state["processed_comments"]
    users = state["users"]

    print(f"[poll] {len(active_flows)} active flow(s) | dms_last_hour={guards.dms_in_last_hour(state)}/{guards.DM_RATE_LIMIT_PER_HOUR}")

    matched = 0
    rate_limited = False

    for flow in active_flows:
        if rate_limited:
            break
        post_id = str(flow["post_id"])
        keyword = flow["keyword"]
        link = flow.get("link", "")
        print(f"[poll] post={post_id} keyword='{keyword}'")

        try:
            comments = ig.list_comments(post_id, limit=50)
        except ig.IGError as e:
            print(f"  [error] list_comments: {e}")
            continue

        for c in comments:
            cid = c["id"]
            if cid in processed:
                continue
            text = c.get("text", "")
            if not matches(text, keyword):
                continue
            if c.get("parent_id"):
                processed[cid] = {"flow": post_id, "stage": "SKIP_REPLY", "ts": int(time.time())}
                save_state(state)
                continue

            username = c.get("username", "friend")
            print(f"  [match] cid={cid} user=@{username} text='{text[:40]}'")

            existing = users.get(username, {})
            if existing.get("stage") in ("AWAITING_YES", "AWAITING_FOLLOW"):
                processed[cid] = {"flow": post_id, "stage": "DUP_USER", "ts": int(time.time())}
                save_state(state)
                print(f"  [skip] @{username} already in flow")
                continue

            if guards.should_skip_organic():
                processed[cid] = {"flow": post_id, "stage": "SKIP_ORGANIC", "ts": int(time.time())}
                save_state(state)
                print(f"  [skip-organic] @{username}")
                continue

            if not guards.can_send_dm(state):
                print(f"  [rate-limit] {guards.dms_in_last_hour(state)}/{guards.DM_RATE_LIMIT_PER_HOUR} this hour — deferring rest to next cycle")
                rate_limited = True
                break

            # ── PRE-LOCK before any API call ───────────────────────────
            # Persist the lock to disk NOW so a crash/timeout in the next
            # API call cannot cause a duplicate reply on the next cron.
            now = int(time.time())
            processed[cid] = {
                "flow": post_id,
                "username": username,
                "stage": "ATTEMPTING",
                "ts": now,
            }
            save_state(state)
            # ───────────────────────────────────────────────────────────

            try:
                reply_text = render(
                    random.choice(templates.get("comment_replies", ["Sent to your DMs!"])),
                    username=username,
                )
                ig.reply_to_comment(cid, reply_text)
                print(f"  [public-reply] sent")
            except ig.IGError as e:
                print(f"  [error] reply_to_comment: {e}")
                processed[cid]["stage"] = "REPLY_FAILED"
                processed[cid]["err"] = str(e)[:200]
                save_state(state)
                continue

            jitter()

            try:
                dm_text = render(
                    random.choice(templates.get("dm_first", ["Make sure you follow @aashirathar — reply YES."])),
                    username=username,
                    keyword=keyword,
                )
                ig.send_private_reply(cid, dm_text)
                guards.record_dm(state, "private_reply")
                print(f"  [private-reply-dm] sent")
            except ig.IGError as e:
                print(f"  [error] send_private_reply: {e}")
                processed[cid]["stage"] = "PR_FAILED"
                processed[cid]["err"] = str(e)[:200]
                save_state(state)
                continue

            processed[cid]["stage"] = "AWAITING_YES"
            users[username] = {
                "username": username,
                "comment_id": cid,
                "post_id": post_id,
                "keyword": keyword,
                "link": link,
                "stage": "AWAITING_YES",
                "follow_retries": 0,
                "ts": now,
            }
            save_state(state)
            matched += 1
            jitter()

    save_state(state)
    print(f"[done] new matches: {matched}")


if __name__ == "__main__":
    main()
