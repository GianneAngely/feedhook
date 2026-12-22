# feedhook

**Tech news in your Discord channel, without a bot.**

feedhook watches RSS and Atom feeds and posts every new article to a Discord channel as a clean embed, with the article image. It runs free on GitHub Actions every 20 minutes. No server, no bot account, no database, no dependencies.

<p>
  <img src="docs/screenshot-image.png" width="380" alt="A Claude Blog article posted as a Discord embed with its cover image">
  <img src="docs/screenshot-status.png" width="380" alt="GitHub Status and Hacker News items posted as Discord embeds">
</p>

## Why

If your team lives in Claude, ChatGPT, Gemini and GitHub all day, you want to know right away when a new model ships, when a status page reports an outage, or when something big hits Hacker News. Scrolling social media for that is slow. feedhook drops it in one channel.

## What you get

- **Outage alerts**: Claude Status and GitHub Status incidents as they are posted.
- **AI news**: Anthropic, the Claude blog, OpenAI, Google AI, The Verge AI.
- **Trending tech**: Hacker News stories with 300+ points.
- **Images**: taken from the feed, or from the article's preview image when the feed has none.
- **No spam**: the first run only remembers what already exists, and each feed posts at most 3 items per run.
- **No pings**: embeds never mention `@everyone` or roles.

## Setup (5 minutes)

1. **Get your own copy.** Click **Use this template** above, then **Create a new repository**. Public or private both work: public repos get unlimited Actions minutes, private ones use about 2,200 of your monthly minutes.
2. **Create a webhook.** In Discord open the channel settings, then **Integrations > Webhooks > New Webhook**. Give it a name and avatar if you like, then **Copy Webhook URL**.
3. **Add it as a secret.** In your new repo go to **Settings > Secrets and variables > Actions > New repository secret**. Name: `DISCORD_WEBHOOK_URL`, value: the URL you copied.
4. **Start it.** Open the **Actions** tab, pick **feedhook**, click **Run workflow**. Leave *preview* ticked: you will see the newest item of each feed in your channel within a minute.

That's it. From now on it checks every 20 minutes and only posts what is new.

> Treat the webhook URL like a password: anyone who has it can post in your channel. It stays safe as a repo secret. If it ever leaks, delete the webhook in Discord and make a new one.

## Choose your feeds

Edit [`feeds.json`](feeds.json). Each entry:

```json
{"name": "Claude Status", "url": "https://status.claude.com/history.rss", "color": "#E5484D", "icon": "🚨", "tag": "Claude down / incident", "images": false}
```

| Field | Required | What it does |
|---|---|---|
| `name` | yes | Shown at the top of the embed |
| `url` | yes | Any RSS 2.0 or Atom feed |
| `color` | no | Embed side bar color (hex) |
| `icon` | no | Emoji before the name |
| `tag` | no | Small footer text |
| `images` | no | `false` to skip images (good for status pages) |

Some feeds worth adding:

| Source | Feed |
|---|---|
| Claude Code releases | `https://github.com/anthropics/claude-code/releases.atom` |
| OpenAI Status | `https://status.openai.com/history.rss` |
| Anthropic Engineering | `https://raw.githubusercontent.com/Olshansk/rss-feeds/main/feeds/feed_anthropic_engineering.xml` |
| Simon Willison | `https://simonwillison.net/atom/everything/` |
| Any GitHub repo's releases | `https://github.com/OWNER/REPO/releases.atom` |

Anthropic has no official news feed, so the Anthropic entries use the community-maintained [Olshansk/rss-feeds](https://github.com/Olshansk/rss-feeds).

## Settings

Optional environment variables, set in [`.github/workflows/feedhook.yml`](.github/workflows/feedhook.yml):

| Variable | Default | |
|---|---|---|
| `FEEDHOOK_NAME` | `Tech News` | Display name of the poster |
| `FEEDHOOK_MAX_PER_FEED` | `3` | Max posts per feed per run |
| `FEEDHOOK_PREVIEW` | off | `1` posts the newest item of each feed on the first run |

To change how often it runs, edit the `cron` line. GitHub may delay scheduled runs by a few minutes when it is busy.

## How it works

```
GitHub Actions (every 20 min)
  └─ feedhook.py
       ├─ fetch each feed in feeds.json
       ├─ compare with seen.json (kept in the Actions cache)
       └─ POST new items to your Discord webhook
```

- One broken feed never stops the others; it is skipped and logged.
- If the cache is lost, the next run quietly re-learns the current items instead of reposting them.
- GitHub pauses scheduled workflows in public repos after 60 days without commits. The workflow re-enables itself on every run, so it keeps going.

## Run it locally

```bash
DISCORD_WEBHOOK_URL="https://discord.com/api/webhooks/..." python3 feedhook.py
```

Python 3.10 or newer, standard library only. Tests:

```bash
python3 -m unittest discover -s tests -t .
```

## FAQ

**Does it need a Discord bot or admin rights?** No. A webhook is enough, and you only need the *Manage Webhooks* permission on that channel.

**Can I post to more than one channel?** Make one copy of the repo per channel, each with its own webhook and `feeds.json`.

**Why didn't my first run post anything?** That is on purpose, so you don't get dozens of old articles. Run it manually with *preview* ticked to see a sample.

## License

[MIT](LICENSE)
