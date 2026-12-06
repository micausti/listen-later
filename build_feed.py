"""Build Michelle's Listen Later podcast feed from picks.json.

Reads each show's public RSS feed directly, finds the saved episode by
keywords or guid, copies its audio enclosure exactly, and writes site/feed.xml
(the MAX_ITEMS most recent picks) plus site/status.json. Also writes
site/new.json: recent episodes from the shows in favourites.json, for the
weekly round-up.
Standard library only, so it runs on a bare GitHub Actions runner.
"""
import json
import pathlib
import sys
import urllib.parse
import urllib.request
import html
import re
import xml.etree.ElementTree as ET
from email.utils import format_datetime, parsedate_to_datetime
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape

ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"

MAX_ITEMS = 10
NEW_DAYS = 8  # how far back the weekly round-up looks
ROOT = pathlib.Path(__file__).parent
UA = {"User-Agent": "listen-later-feed/1.0 (+https://micausti.github.io/listen-later/)"}


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def lookup_feed(show):
    """Find a show's RSS feed in Apple's public podcast directory."""
    q = urllib.parse.urlencode({"term": show, "entity": "podcast", "limit": 5})
    data = json.loads(fetch("https://itunes.apple.com/search?" + q))
    for r in data.get("results", []):
        if r.get("feedUrl") and show.casefold() in r.get("collectionName", "").casefold():
            return r["feedUrl"]
    return None


def item_guid(item):
    enc = item.find("enclosure")
    return (item.findtext("guid") or (enc.get("url") if enc is not None else "") or "").strip()


def match_episode(feed_xml, terms, guid=None):
    """The audio <item> with this guid; failing that, the newest whose title
    (or title+description) contains every term."""
    terms = [t.casefold() for t in terms if t.strip()]
    items = []
    for item in ET.fromstring(feed_xml).find("channel").findall("item"):  # newest first
        enc = item.find("enclosure")
        if enc is not None and enc.get("url", "").startswith("https://"):
            items.append((item, enc))

    def by_guid(item):
        return bool(guid) and item_guid(item) == guid

    def by_terms(item):
        title = (item.findtext("title") or "").casefold()
        hay = title + " " + (item.findtext("description") or "").casefold()
        return bool(terms) and (all(t in title for t in terms) or all(t in hay for t in terms))

    for test in (by_guid, by_terms):
        for item, enc in items:
            if test(item):
                return {
                    "episodeTitle": (item.findtext("title") or "").strip(),
                    "audioUrl": enc.get("url"),
                    "audioLength": enc.get("length", "0"),
                    "audioType": enc.get("type", "audio/mpeg"),
                    "guid": item_guid(item),
                }
    return None


def render_feed(episodes):
    items = []
    for e in episodes:
        added = datetime.fromisoformat(e["addedAt"].replace("Z", "+00:00"))
        items.append(f"""    <item>
      <title>{escape(e['show'] + ': ' + e['episodeTitle'])}</title>
      <description>{escape('Saved to Listen Later. ' + e.get('url', ''))}</description>
      <enclosure url="{escape(e['audioUrl'], {'"': '&quot;'})}" length="{escape(str(e['audioLength']))}" type="{escape(e['audioType'])}"/>
      <guid isPermaLink="false">{escape(e['guid'])}</guid>
      <pubDate>{format_datetime(added)}</pubDate>
    </item>""")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>Listen Later</title>
    <link>https://micausti.github.io/listen-later/</link>
    <description>Episodes Michelle saved to listen to. At most {MAX_ITEMS} at a time.</description>
    <language>en-gb</language>
    <itunes:author>Michelle</itunes:author>
    <itunes:image href="https://micausti.github.io/listen-later/cover.jpg"/>
    <image>
      <url>https://micausti.github.io/listen-later/cover.jpg</url>
      <title>Listen Later</title>
      <link>https://micausti.github.io/listen-later/</link>
    </image>
    <itunes:explicit>false</itunes:explicit>
{chr(10).join(items)}
  </channel>
</rss>
"""


def build(picks, shows, get=fetch, find_feed=lookup_feed):
    feeds, in_feed, waiting, unmatched = {}, [], [], []
    for p in sorted(picks, key=lambda p: p["addedAt"], reverse=True):  # newest picks win
        show = p.get("show", "")
        url = shows.get(show) or find_feed(show)
        if not url:
            unmatched.append({**p, "reason": "show's feed not found"})
            continue
        shows.setdefault(show, url)
        try:
            if url not in feeds:
                feeds[url] = get(url)
            ep = match_episode(feeds[url], p.get("match", []), p.get("guid"))
        except Exception as e:  # one bad feed shouldn't drop the others
            unmatched.append({**p, "reason": f"couldn't read feed: {e}"})
            continue
        if not ep:
            unmatched.append({**p, "reason": "no audio episode matched yet"})
        elif len(in_feed) < MAX_ITEMS:
            in_feed.append({**p, **ep})
        else:
            waiting.append(p)
    in_feed.reverse()  # oldest first in the file
    status = {
        "inFeed": [{"title": e["title"], "episodeTitle": e["episodeTitle"]} for e in in_feed],
        "waiting": [p["title"] for p in waiting],
        "unmatched": [{"title": p["title"], "reason": p["reason"]} for p in unmatched],
    }
    return render_feed(in_feed), status


def clean(text, limit=280):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def recent_episodes(show, feed_xml, now, days=NEW_DAYS):
    """Audio episodes of one show published in the last `days` days."""
    out = []
    for item in ET.fromstring(feed_xml).find("channel").findall("item"):
        enc = item.find("enclosure")
        if enc is None or not enc.get("url", "").startswith("https://"):
            continue
        try:
            published = parsedate_to_datetime(item.findtext("pubDate") or "")
        except (TypeError, ValueError):
            continue
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        if published < now - timedelta(days=days):
            continue
        out.append({
            "show": show,
            "episodeTitle": (item.findtext("title") or "").strip(),
            "guid": item_guid(item),
            "published": published.astimezone(timezone.utc).isoformat(),
            "duration": (item.findtext(ITUNES + "duration") or "").strip(),
            "summary": clean(item.findtext(ITUNES + "summary") or item.findtext("description")),
            "link": (item.findtext("link") or "").strip(),
        })
    return out


def build_new(favourites, shows, picks, now=None, get=fetch, find_feed=lookup_feed):
    """Recent episodes from favourite shows that haven't been picked yet."""
    now = now or datetime.now(timezone.utc)
    picked = {p.get("guid") for p in picks if p.get("guid")}
    episodes, problems = [], []
    for show in favourites:
        try:
            url = shows.get(show) or find_feed(show)
            if not url:
                problems.append({"show": show, "reason": "show's feed not found"})
                continue
            episodes += [e for e in recent_episodes(show, get(url), now) if e["guid"] not in picked]
        except Exception as e:  # one bad feed shouldn't drop the others
            problems.append({"show": show, "reason": f"couldn't read feed: {e}"})
    episodes.sort(key=lambda e: e["published"], reverse=True)
    return {"generatedAt": now.isoformat(), "days": NEW_DAYS, "episodes": episodes, "problems": problems}


def main():
    picks = json.loads((ROOT / "picks.json").read_text())
    shows = json.loads((ROOT / "shows.json").read_text())
    feed, status = build(picks, shows)
    ET.fromstring(feed.encode())  # refuse to publish invalid XML
    out = ROOT / "site"
    out.mkdir(exist_ok=True)
    (out / "feed.xml").write_text(feed)
    (out / "status.json").write_text(json.dumps(status, indent=2) + "\n")
    favourites = json.loads((ROOT / "favourites.json").read_text())
    new = build_new(favourites, shows, picks)
    (out / "new.json").write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n")
    (out / "index.html").write_text((ROOT / "index.html").read_text())
    (out / ".nojekyll").write_text("")
    (out / "cover.jpg").write_bytes((ROOT / "cover.jpg").read_bytes())
    print(json.dumps(status, indent=2))


if __name__ == "__main__":
    sys.exit(main())
