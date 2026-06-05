<div align="center">

<h1>🤖 mind-dm-bot</h1>

<p><strong>Your private, self-hosted ManyChat replacement — auto-reply to Instagram comments and send follow-gated DM links in pure Python, for free.</strong></p>

[![Stars](https://img.shields.io/github/stars/aashir-athar/mind-dm-bot?style=for-the-badge&logo=github&color=FFD33D)](https://github.com/aashir-athar/mind-dm-bot/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/aashir-athar/mind-dm-bot?style=for-the-badge)](https://github.com/aashir-athar/mind-dm-bot/commits/main)
[![Top language](https://img.shields.io/github/languages/top/aashir-athar/mind-dm-bot?style=for-the-badge&logo=python&logoColor=white)](https://github.com/aashir-athar/mind-dm-bot)
[![Build](https://img.shields.io/github/actions/workflow/status/aashir-athar/mind-dm-bot/poll.yml?style=for-the-badge&label=cron%20build)](https://github.com/aashir-athar/mind-dm-bot/actions)
[![Repo size](https://img.shields.io/github/repo-size/aashir-athar/mind-dm-bot?style=for-the-badge)](https://github.com/aashir-athar/mind-dm-bot)

<a href="#-getting-started"><strong>Getting Started</strong></a> ·
<a href="./setup.md"><strong>Setup Guide</strong></a> ·
<a href="https://github.com/aashir-athar/mind-dm-bot/issues"><strong>Report Bug</strong></a> ·
<a href="https://github.com/aashir-athar/mind-dm-bot/issues"><strong>Request Feature</strong></a>

</div>

---

**mind-dm-bot** is a self-hosted **Instagram DM automation bot** written in pure **Python** — a free, open-source **ManyChat alternative** that auto-replies to comments and sends a follow-gated DM link using the **Instagram Graph API**. Drop a keyword like `KING` on your post, and the bot publicly replies, slides into the DMs, verifies the user follows you, and delivers your link — all on a **GitHub Actions** cron with no monthly fee and no SaaS lock-in.

> No webhooks server to host. No subscription. Just two dependencies, a YAML config, and a cron job that runs every 2 minutes.

> 🚧 **Active development** — this is a working, single-account tool built around the Instagram Graph API. Review Meta's automation and rate-limit policies before running it against your account.

## ✨ Features

| | Feature | Description |
|---|---|---|
| 💬 | **Keyword comment automation** | Detects a keyword on a post and posts a public reply (5 rotating variations) |
| 📩 | **Private Reply DMs** | Sends a Private Reply DM to the commenter via the Graph API |
| 🔒 | **Follow-gating** | Checks `is_user_follow_business` and only delivers the link once the user follows |
| 🔁 | **Retry + soft close** | Re-prompts non-followers up to `MAX_FOLLOW_RETRIES`, then sends a soft close and mutes |
| 🧩 | **Per-post flows** | Configure `post_id`, `keyword`, `link`, and `active` per post in `flows.yaml` |
| 📝 | **Template variations** | 5 variations across 5 message types in `templates.yaml` to avoid robotic repetition |
| 🛡️ | **Rate-limit & safety guards** | Hourly DM cap, quiet hours, and randomized send jitter to respect Instagram's API limits |
| 💾 | **Stateful & idempotent** | Tracks processed comment IDs and user states in `state.json` — no double-DMs |
| ☁️ | **Runs on GitHub Actions** | A `*/2` cron runs both bots and commits state — zero servers to maintain |

## 🛠️ Tech Stack

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Instagram Graph API](https://img.shields.io/badge/Instagram_Graph_API-E4405F?style=for-the-badge&logo=instagram&logoColor=white)
![Requests](https://img.shields.io/badge/Requests-2.32-2C5BB4?style=for-the-badge&logo=python&logoColor=white)
![PyYAML](https://img.shields.io/badge/PyYAML-6.0-CB171E?style=for-the-badge&logo=yaml&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)

| Layer | Choice |
|---|---|
| **Language** | Python 3 |
| **HTTP** | `requests` 2.32.3 |
| **Config** | `PyYAML` 6.0.2 (`flows.yaml`, `templates.yaml`) |
| **API** | Instagram Graph API (comments, Private Replies, DMs, follow check) |
| **Scheduler** | GitHub Actions cron (`.github/workflows/poll.yml`) |
| **State** | `state.json` committed back by the workflow |

## 🔄 How It Works

```text
1. User comments "KING" on your post
   → Bot posts a public reply        (5 variations)  e.g. "Sent to your DMs!"
   → Bot sends a Private Reply DM     (5 variations)  e.g. "Follow @handle + reply YES"

2. User replies in the DM
   → Bot checks follow status (is_user_follow_business)
       • following     → send the link DM       (5 variations) → DONE
       • not following → send "follow first" DM  (5 variations) → retry

3. After MAX_FOLLOW_RETRIES of "follow first"
   → Bot sends a soft close           (5 variations) → user MUTED
```

`bot_comments.py` handles step 1 (comments → public reply + Private Reply DM). `bot_dms.py` handles steps 2–3 (DM replies → follow check → link or follow-first). `guards.py` enforces rate limits, quiet hours, and jitter on every send.

## 🚀 Getting Started

### Prerequisites
- **Python 3**
- An **Instagram Business / Creator account** connected to a Facebook Page
- A **long-lived Instagram Graph API token** + your IG User ID
- A GitHub account (for the free Actions cron)

### Installation
```bash
git clone https://github.com/aashir-athar/mind-dm-bot.git
cd mind-dm-bot
pip install -r requirements.txt
```

### Configure
```bash
cp .env.example .env      # then add IG_USER_ID + IG_LONG_LIVED_TOKEN
python check_token.py     # must pass before you deploy
python list_posts.py      # find the post_id you want to automate
```

Edit `flows.yaml` to set your `keyword`, `link`, and `active: true` for that post. See **[setup.md](./setup.md)** for the full first-time walkthrough.

### Run locally
```bash
python bot_comments.py    # smoke-test the comment → DM flow
python bot_dms.py         # process DM replies + follow gating
```

## 📖 Usage

Each post you automate is one entry in `flows.yaml`:

```yaml
flows:
  - post_id: "1784xxxxxxxxxxx"
    keyword: "KING"
    link: "https://your-link.com"
    active: true
```

Tune the bot's behavior and safety guards via `.env`:

```bash
IG_USER_ID=
IG_LONG_LIVED_TOKEN=
IG_HANDLE=aashirathar

DM_RATE_LIMIT_PER_HOUR=25   # cap DMs per hour
QUIET_HOURS_START=1         # pause sends overnight (local time)
QUIET_HOURS_END=7
SKIP_PROBABILITY=0.10       # occasionally skip a cycle to keep volume gentle
MAX_FOLLOW_RETRIES=2        # follow-first re-prompts before soft close
```

Push to GitHub, add `IG_USER_ID` and `IG_LONG_LIVED_TOKEN` as repository **Secrets**, and the cron in `.github/workflows/poll.yml` runs both bots every 2 minutes and commits the updated `state.json`.

<details>
<summary><strong>API windows &amp; limits to know</strong></summary>

- **Private Reply window:** 7 days from the comment timestamp — older comments can't be DMed.
- **DM reply window:** 24 hours from the user's last message — after that you can't reply until they message again.
- **Comment reply rules:** ≤300 chars, ≤4 hashtags, ≤1 URL, no all-caps.
- **Token:** a long-lived token doesn't expire on a schedule, but regenerate via the Graph API Explorer if Meta revokes the app or your password changes.

</details>

<details>
<summary><strong>Cost on GitHub Actions</strong></summary>

Public repos get **unlimited** Actions minutes. Private repos get 2,000 free minutes/month; at ~30s per poll every 2 minutes (~180 hrs/month) you'll exceed the free private tier, so a **public repo is recommended** for continuous polling.

</details>

## 🗺️ Roadmap

- [x] Keyword comment detection + public auto-reply
- [x] Private Reply DM with template variations
- [x] Follow-gating via `is_user_follow_business`
- [x] Retry + soft-close logic
- [x] Rate-limit & safety guards (rate limit, quiet hours, jitter)
- [x] GitHub Actions cron runner
- [ ] Multi-account support
- [ ] Analytics / conversion logging
- [ ] Webhook mode as an alternative to polling

## 🤝 Contributing

Contributions, issues, and feature requests are welcome.

1. Fork the repo
2. Create a branch (`git checkout -b feat/your-idea`)
3. Commit your changes and push
4. Open a Pull Request — for large changes, please open an issue first

## 📄 License

No license file is currently included, so all rights are reserved by default. If you intend to reuse this code, please open an issue to request terms — an open-source license (e.g. MIT) is planned.

> ⚠️ **Disclaimer:** This project automates actions on Instagram. You are responsible for complying with the [Instagram Platform Policy](https://developers.facebook.com/docs/instagram-platform) and applicable rate limits. Use at your own risk.

## 👤 Author

**Aashir Athar**

[![GitHub](https://img.shields.io/badge/GitHub-aashir--athar-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/aashir-athar)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-aashirathar-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/aashirathar/)
[![X](https://img.shields.io/badge/X_(Twitter)-aashirathar-000000?style=for-the-badge&logo=x&logoColor=white)](https://x.com/aashirathar)

---

<div align="center">

<sub>Built by <a href="https://github.com/aashir-athar">aashir-athar</a> · If this saved you a ManyChat subscription, consider leaving a ⭐</sub>

<br/><br/>

<sub><strong>Keywords:</strong> instagram dm bot · instagram automation · manychat alternative · instagram comment bot · follow-gated dm · instagram graph api python · private reply automation · social media automation · github actions cron bot</sub>

</div>
