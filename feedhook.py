"""feedhook: post new RSS/Atom items to a Discord channel through a webhook.

Run it on a schedule (GitHub Actions cron by default). Each run:
  1. fetches every feed in feeds.json,
  2. posts items it has not seen yet as Discord embeds (with the article image),
  3. saves the ids it has seen to seen.json.

On the very first run (no seen.json) nothing is posted, so you never get a flood
of old articles. Set FEEDHOOK_PREVIEW=1 to post the newest item of each feed on
that first run instead, which is handy to check that everything works.

Standard library only. Python 3.10+.
"""
from __future__ import annotations

import email.utils
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

STATE_FILE = os.environ.get("FEEDHOOK_STATE", "seen.json")
FEEDS_FILE = os.environ.get("FEEDHOOK_FEEDS", "feeds.json")
MAX_PER_FEED = int(os.environ.get("FEEDHOOK_MAX_PER_FEED", "3"))
BOT_NAME = os.environ.get("FEEDHOOK_NAME", "Tech News")
UA = "Mozilla/5.0 (compatible; feedhook/1.0; +https://github.com/GianneAngely/feedhook)"

ATOM = "{http://www.w3.org/2005/Atom}"
MEDIA = "{http://search.yahoo.com/mrss/}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}"
IMG_RE = re.compile(r"<img[^>]+src=[\"']([^\"']+)", re.I)
OG_RE = re.compile(
    r"<meta[^>]+(?:property|name)=[\"'](?:og:image|twitter:image)[\"'][^>]+content=[\"']([^\"']+)"
    r"|<meta[^>]+content=[\"']([^\"']+)[\"'][^>]+(?:property|name)=[\"'](?:og:image|twitter:image)[\"']",
    re.I,
)
EPOCH = datetime.min.replace(tzinfo=timezone.utc)


# ---------- fetching ----------

def fetch(url: str, limit: int | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read(limit) if limit else r.read()


# ---------- parsing ----------

def _text(el, *tags) -> str:
    for t in tags:
        x = el.find(t)
        if x is not None and (x.text or "").strip():
            return x.text.strip()
    return ""


def clean(s: str, n: int = 280) -> str:
    """Strip HTML, collapse whitespace, cut at a word boundary."""
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + "…"


def parse_date(s: str):
    if not s:
        return None
    try:
        return email.utils.parsedate_to_datetime(s)
    except (TypeError, ValueError):
        pass
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def feed_image(it) -> str:
    """Image from the entry itself: media tags, enclosure, or the first <img>."""
    for tag in (MEDIA + "content", MEDIA + "thumbnail"):
        for m in it.iter(tag):
            url = m.get("url", "")
            if url and m.get("medium", "image") == "image":
                return url
    enc = it.find("enclosure")
    if enc is not None and enc.get("type", "").startswith("image"):
        return enc.get("url", "")
    for t in ("description", CONTENT + "encoded", ATOM + "content", ATOM + "summary"):
        x = it.find(t)
        if x is not None and x.text:
            m = IMG_RE.search(x.text)
            if m:
                return html.unescape(m.group(1))
    return ""


def page_image(url: str) -> str:
    """og:image / twitter:image from the article page (reads the first 200 KB)."""
    try:
        head = fetch(url, 200_000).decode("utf-8", "ignore")
    except Exception:
        return ""
    m = OG_RE.search(head)
    img = html.unescape((m.group(1) or m.group(2)) if m else "")
    return urllib.parse.urljoin(url, img) if img else ""


def parse(raw: bytes) -> list[dict]:
    """Return items from an RSS 2.0 or Atom document."""
    root = ET.fromstring(raw)
    out = []
    for it in root.iter("item"):
        link = _text(it, "link")
        out.append({
            "id": _text(it, "guid") or link or _text(it, "title"),
            "title": _text(it, "title"),
            "link": link,
            "summary": _text(it, "description"),
            "date": parse_date(_text(it, "pubDate")),
            "image": feed_image(it),
        })
    for it in root.iter(ATOM + "entry"):
        links = it.findall(ATOM + "link")
        alt = [l for l in links if l.get("rel", "alternate") == "alternate"] or links
        link = alt[0].get("href", "") if alt else ""
        out.append({
            "id": _text(it, ATOM + "id") or link,
            "title": _text(it, ATOM + "title"),
            "link": link,
            "summary": _text(it, ATOM + "summary", ATOM + "content"),
            "date": parse_date(_text(it, ATOM + "updated", ATOM + "published")),
            "image": feed_image(it),
        })
    return out


def key(feed: dict, item: dict) -> str:
    return hashlib.sha1(f"{feed['url']}|{item['id']}".encode()).hexdigest()[:16]


# ---------- discord ----------

def build_embed(feed: dict, item: dict) -> dict:
    embed = {
        "title": clean(item["title"], 250) or feed["name"],
        "url": item["link"],
        "description": clean(item["summary"]),
        "color": int(feed.get("color", "#5865F2").lstrip("#"), 16),
        "author": {"name": f"{feed.get('icon', '📰')}  {feed['name']}"},
        "footer": {"text": feed.get("tag", "")} if feed.get("tag") else None,
    }
    if feed.get("images", True):
        img = item["image"] or (item["link"] and page_image(item["link"]))
        if img and img.startswith("http"):
            embed["image"] = {"url": img}
    embed = {k: v for k, v in embed.items() if v}
    if item["date"]:
        embed["timestamp"] = item["date"].astimezone(timezone.utc).isoformat()
    return embed


def post(webhook: str, embed: dict) -> bool:
    body = json.dumps({
        "username": BOT_NAME,
        "embeds": [embed],
        "allowed_mentions": {"parse": []},
    }).encode()
    req = urllib.request.Request(
        webhook, data=body, method="POST",
        headers={"Content-Type": "application/json", "User-Agent": UA},
    )
    for _ in range(3):
        try:
            urllib.request.urlopen(req, timeout=30).read()
            return True
        except urllib.error.HTTPError as e:
            if e.code == 429:  # rate limited: wait as told, then retry
                time.sleep(float(e.headers.get("Retry-After", 2)) + 0.5)
                continue
            print(f"  post failed {e.code}: {e.read()[:200]!r}")
            return False
    return False


# ---------- main ----------

def run(webhook: str) -> int:
    first_run = not os.path.exists(STATE_FILE)
    preview = first_run and os.environ.get("FEEDHOOK_PREVIEW") == "1"
    seen = set() if first_run else set(json.load(open(STATE_FILE)))
    feeds = json.load(open(FEEDS_FILE))
    posted = 0

    for feed in feeds:
        try:
            items = parse(fetch(feed["url"]))
        except Exception as e:  # one broken feed must not stop the others
            print(f"[{feed['name']}] skipped: {e}")
            continue
        new = sorted((i for i in items if key(feed, i) not in seen),
                     key=lambda i: i["date"] or EPOCH)
        print(f"[{feed['name']}] {len(items)} items, {len(new)} new")

        if preview:
            to_post = new[-1:]
        elif first_run:
            to_post = []
        else:
            to_post = new[-MAX_PER_FEED:]  # older overflow is skipped on purpose

        for item in to_post:
            if post(webhook, build_embed(feed, item)):
                posted += 1
                time.sleep(1.2)
        seen.update(key(feed, i) for i in items)

    json.dump(sorted(seen), open(STATE_FILE, "w"))
    if first_run and not preview:
        print("first run: remembered current items, posted nothing")
    else:
        print(f"posted {posted}")
    return 0


if __name__ == "__main__":
    hook = os.environ.get("DISCORD_WEBHOOK_URL")
    if not hook:  # exit cleanly so a fresh copy without the secret doesn't spam failures
        print("DISCORD_WEBHOOK_URL is not set, nothing to do. See README > Setup.")
        sys.exit(0)
    sys.exit(run(hook))
