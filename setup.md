# Setup — first-time deploy

You should already have:
- `.env` with a working `IG_LONG_LIVED_TOKEN` and `IG_USER_ID`
- `python check_token.py` passing all 6 steps

If not, do those first.

## 1. Smoke-test locally

Pick a flow, run the bots once by hand, watch what happens.

```powershell
cd d:\Carousels\dm-bot
python list_posts.py
```

Copy a post_id from the output. Open `flows.yaml`:

```yaml
flows:
  - post_id: "PASTE_HERE"
    keyword: "KING"
    link: "https://your-real-link.com"
    active: true
    notes: "test run"
```

Save. Now have someone (or a test account) comment "KING" on that post.

```powershell
python bot_comments.py
```

You should see:

```
[poll] post=... keyword='KING'
  [match] cid=... user=@someuser text='KING'
  [public-reply] sent
  [private-reply-dm] sent
[done] new matches: 1
```

Wait for the test user to reply in the DM, then:

```powershell
python bot_dms.py
```

Should show `[delivered]` if they're following you, or `[follow-prompt]` if not.

## 2. Push to GitHub

The dm-bot folder is self-contained — make it its own repo.

```powershell
cd d:\Carousels\dm-bot
git init
git add .
git commit -m "init"
gh repo create dm-bot --private --source=. --push
```

(If you don't have `gh`, create the repo manually on github.com and `git push`.)

## 3. Add Secrets to the repo

GitHub Actions can't read your local `.env`. Add the same values as Repository Secrets:

1. Go to your repo on github.com → **Settings** → **Secrets and variables** → **Actions**
2. Click **"New repository secret"** for each:

| Name | Value |
|---|---|
| `IG_USER_ID` | `17841402166101535` |
| `IG_LONG_LIVED_TOKEN` | (your token from .env) |
| `IG_HANDLE` | `aashirathar` |

## 4. Enable Actions

1. Go to **Actions** tab in your repo
2. If prompted, click **"I understand my workflows, go ahead and enable them"**
3. Click **"DM Bot Poll"** in the sidebar
4. Click **"Run workflow"** to trigger a manual test run

Watch the run — should complete in ~30 seconds. Check the logs for `[poll]` output.

After the manual run succeeds, the cron schedule (`*/2 * * * *`) takes over automatically.

## 5. Verify state commits

After a successful run that processed at least one comment, check your repo's commit history. You should see:

```
state: 2026-05-05T14:32:01Z   by dm-bot
```

The bot commits `state.json` after every run that changes anything. This is how it remembers what's been processed across runs.

## 6. Adding new posts going forward

Every time you publish a new carousel:

```powershell
cd d:\Carousels\dm-bot
git pull
python list_posts.py
notepad flows.yaml          # add new entry
git add flows.yaml
git commit -m "flow: new post"
git push
```

Within 2 minutes, the bot starts watching that post.

## Troubleshooting

**`check_token.py` fails on step 5 (read access)**
Token is valid but doesn't have access to your IG account. Re-run the OAuth flow and ensure the Page is selected in the popup.

**`bot_comments.py` runs but never matches**
- Verify the comment actually contains your keyword (case-insensitive substring match)
- Verify the post_id in flows.yaml is correct (numeric ID, not the shortcode)
- Verify `active: true` on the flow

**Private Reply DM fails with "outside messaging window"**
The comment is older than 7 days. The bot will mark it `PR_FAILED` and skip it. New comments inside the 7-day window will work.

**`is_user_follow_business` returns False even though they follow**
Instagram's follow signal can take 30–60 seconds to propagate after a tap-to-follow. If a user complains, manually mark their state to DONE in `state.json` and re-deliver.

**GitHub Actions stops running**
Free Actions minutes reset monthly. Public repos have unlimited minutes — flip the repo to public if you exceed quota.

## Updating the templates

Edit `templates.yaml`. Variations are picked at random per send, so the more you have, the more natural the bot feels. Keep the placeholders (`{username}`, `{link}`, `{keyword}`) intact.
