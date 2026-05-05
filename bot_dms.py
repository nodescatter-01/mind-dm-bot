"""DM poller — runs every 2 min after bot_comments.py.

Strict at-most-once guarantee: each user reply (message_id) is locked
in state.json BEFORE the follow-check + DM action. Mid-flow crashes
cannot cause duplicate link-DMs or duplicate "follow first" prompts.

Flow per user reply:
  1. Pre-lock all new message_ids from this user, save state
  2. Check is_user_follow_business
  3. If following: send link DM → mark DONE, save state
  4. If not following:
       a. retries < MAX_FOLLOW_RETRIES → send "follow first" → save state
       b. retries >= MAX           → send max-retries close → save state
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
TEMPLATES_PATH = ROOT / "templates.yaml"
STATE_PATH = ROOT / "state.json"

JITTER_MIN = float(os.environ.get("JITTER_MIN_SECONDS", 5))
JITTER_MAX = float(os.environ.get("JITTER_MAX_SECONDS", 15))
MAX_FOLLOW_RETRIES = int(os.environ.get("MAX_FOLLOW_RETRIES", 2))
IG_HANDLE = os.environ.get("IG_HANDLE", "aashirathar").lstrip("@")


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

    templates = load_yaml(TEMPLATES_PATH)
    state = load_state()
    users = state["users"]
    processed_msgs = state["processed_messages"]

    active = {u: d for u, d in users.items() if d.get("stage") in ("AWAITING_YES", "AWAITING_FOLLOW")}
    if not active:
        print("[poll] no users in active stage")
        return

    print(f"[poll] {len(active)} user(s) in active stage | dms_last_hour={guards.dms_in_last_hour(state)}/{guards.DM_RATE_LIMIT_PER_HOUR}")

    try:
        conversations = ig.list_conversations(limit=50)
    except ig.IGError as e:
        print(f"[error] list_conversations: {e}")
        return

    handled = 0

    for conv in conversations:
        if not guards.can_send_dm(state):
            print(f"  [rate-limit] {guards.dms_in_last_hour(state)}/{guards.DM_RATE_LIMIT_PER_HOUR} this hour — deferring rest to next cycle")
            break

        conv_id = conv["id"]
        participants = (conv.get("participants") or {}).get("data") or []
        other = next(
            (p for p in participants if p.get("username") and p["username"].lower() != IG_HANDLE.lower()),
            None,
        )
        if not other:
            continue

        their_username = other["username"]
        their_psid = other["id"]

        if their_username not in active:
            continue

        user_state = active[their_username]

        try:
            messages = ig.list_messages(conv_id, limit=10)
        except ig.IGError as e:
            print(f"[error] list_messages({conv_id}): {e}")
            continue

        their_new = [
            m for m in messages
            if (m.get("from") or {}).get("id") == their_psid
            and m["id"] not in processed_msgs
        ]

        if not their_new:
            continue

        their_new.sort(key=lambda m: m.get("created_time", ""))
        latest = their_new[-1]
        msg_text = (latest.get("message") or "")[:60]
        print(f"[reply] @{their_username} stage={user_state['stage']} msg='{msg_text}'")

        # ── PRE-LOCK all new messages BEFORE any API call ────────────
        # If we crash after this point, those messages stay locked and
        # cannot trigger a duplicate DM on the next cron.
        now = int(time.time())
        for m in their_new:
            processed_msgs[m["id"]] = {"ts": now, "username": their_username, "stage": "ATTEMPTING"}
        save_state(state)
        # ─────────────────────────────────────────────────────────────

        try:
            following = ig.check_follow(their_psid)
        except ig.IGError as e:
            print(f"  [error] check_follow: {e}")
            continue

        link = user_state.get("link", "")

        if following:
            try:
                msg = render(
                    random.choice(templates.get("dm_link_delivery", ["Here's the link: {link}"])),
                    username=their_username,
                    link=link,
                )
                ig.send_dm(their_psid, msg)
                guards.record_dm(state, "dm")
                user_state["stage"] = "DONE"
                user_state["delivered_ts"] = now
                users[their_username] = user_state
                save_state(state)
                print(f"  [delivered] @{their_username}")
                handled += 1
            except ig.IGError as e:
                print(f"  [error] send_dm link: {e}")
        else:
            retries = user_state.get("follow_retries", 0)
            if retries < MAX_FOLLOW_RETRIES:
                try:
                    msg = render(
                        random.choice(templates.get("dm_follow_required", ["Follow @aashirathar first."])),
                        username=their_username,
                    )
                    ig.send_dm(their_psid, msg)
                    guards.record_dm(state, "dm")
                    user_state["follow_retries"] = retries + 1
                    user_state["stage"] = "AWAITING_FOLLOW"
                    users[their_username] = user_state
                    save_state(state)
                    print(f"  [follow-prompt] @{their_username} retries={retries + 1}/{MAX_FOLLOW_RETRIES}")
                    handled += 1
                except ig.IGError as e:
                    print(f"  [error] send_dm follow-prompt: {e}")
            else:
                try:
                    msg = render(
                        random.choice(templates.get("dm_max_retries", ["Whenever you're ready."])),
                        username=their_username,
                    )
                    ig.send_dm(their_psid, msg)
                    guards.record_dm(state, "dm")
                    user_state["stage"] = "MUTED"
                    users[their_username] = user_state
                    save_state(state)
                    print(f"  [muted] @{their_username}")
                    handled += 1
                except ig.IGError as e:
                    print(f"  [error] send_dm max-retries: {e}")

        jitter()

    save_state(state)
    print(f"[done] handled: {handled}")


if __name__ == "__main__":
    main()
