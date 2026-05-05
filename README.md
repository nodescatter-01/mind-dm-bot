# DM Bot — your private ManyChat replacement

Auto-reply to Instagram comments + send a follow-gated DM with a link.
Pure Python, runs on GitHub Actions cron, no monthly fee.

## What it does

```
1. User comments "KING" on your post
   → Bot publicly replies (5 random variations)         e.g. "Sent to your DMs!"
   → Bot sends them a Private Reply DM (5 variations)   e.g. "Follow @aashirathar + reply YES"

2. User replies in DM
   → Bot checks if they follow you (is_user_follow_business)
       → following:     send the link DM (5 variations) → DONE
       → not following: send "follow first" DM (5 variations) → retry

3. After max retries (default 2) of "follow first":
   → Bot sends a soft close (5 variations) → user MUTED
```

Flow is configurable per post in `flows.yaml`. Templates in `templates.yaml`.

## Files

```
flows.yaml            per-post: post_id, keyword, link, active
templates.yaml        5 variations × 5 message types (comment_replies,
                      dm_first, dm_link_delivery, dm_follow_required,
                      dm_max_retries)
state.json            processed comment IDs + active user states
ig.py                 Graph API wrapper (token, page_token, comments, DMs, follow)
bot_comments.py       polls comments → public reply + private-reply DM
bot_dms.py            polls DM replies → follow check → link OR follow-first
list_posts.py         helper: lists your recent post IDs
check_token.py        token health check (run before deploying)
.env                  IG_USER_ID + IG_LONG_LIVED_TOKEN (gitignored)
.env.example          shows the shape, safe to commit
.github/workflows/    cron */2 min runs both bots, commits state
```

## First-time setup

See `setup.md` for the full guide. Short version:

```powershell
cd dm-bot
copy .env.example .env
notepad .env                       # paste your token
pip install -r requirements.txt
python check_token.py              # must pass
python list_posts.py               # find your post_id
notepad flows.yaml                 # set keyword, link, active: true
python bot_comments.py             # smoke test locally
```

Then push to GitHub and add the same env vars as repo Secrets.

## Operating cost

GitHub Actions free tier: 2000 minutes/month for private repos.
At ~30 sec per poll × 720 polls/day (every 2 min) = 6 hrs/day = 180 hrs/month.
Public repo = unlimited.

## Limits to know

- **Private Reply window:** 7 days from the comment timestamp. Older comments → DM fails.
- **DM reply window:** 24 hours from the user's last message. After that, can't reply until they message again.
- **Comment reply rules:** ≤300 chars, ≤4 hashtags, ≤1 URL, no all-caps.
- **Token:** never expires (you have a long-lived one), but if Meta revokes the app or your password changes, regenerate via Graph API Explorer.

## Adding a new post to automate

1. Publish your carousel.
2. `python list_posts.py` — copy the new `post_id`.
3. Edit `flows.yaml` — add a new entry under `flows:` with the post_id, keyword, link, `active: true`.
4. Commit + push. Within 2 min the bot picks it up.

## Disable a flow

Set `active: false` on its entry in `flows.yaml` and push. Bot skips it.
