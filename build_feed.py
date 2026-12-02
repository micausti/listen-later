"""Build Michelle's Listen Later podcast feed from picks.json.

Reads each show's public RSS feed directly, finds the saved episode by
keywords, copies its audio enclosure exactly, and writes site/feed.xml
(at most MAX_ITEMS episodes, oldest picks first) plus site/status.json.
Standard library only, so it runs on a bare GitHub Actions runner.
"""
import json
import pathlib
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import format_datetime
from datetime import datetime
from xml.sax.saxutils import escape

MAX_ITEMS = 3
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


def match_episode(feed_xml, terms):
    """Newest <item> whose title (or title+description) contains every term."""
    terms = [t.casefold() for t in terms if t.strip()]
    if not terms:
        return None
    channel = ET.fromstring(feed_xml).find("channel")
    for item in channel.findall("item"):  # feeds list newest first
        title = item.findtext("title") or ""
        hay = (title + " " + (item.findtext("description") or "")).casefold()
        enc = item.find("enclosure")
        if enc is None or not enc.get("url", "").startswith("https://"):
            continue
        if all(t in title.casefold() for t in terms) or all(t in hay for t in terms):
            return {
                "episodeTitle": title.strip(),
                "audioUrl": enc.get("url"),
                "audioLength": enc.get("length", "0"),
                "audioType": enc.get("type", "audio/mpeg"),
                "guid": (item.findtext("guid") or enc.get("url")).strip(),
            }
    return None


def render_feed(episodes):
    items = []
    for e in episodes:
        added = datetime.fromisoformat(e["addedAt"].replace("Z", "+00:00"))
        items.append(f"""    <item>
      <title>{escape(e['show'] + ': ' + e['episodeTitle'])}</title>
      <description>{escape('Saved from your morning brief. ' + e.get('url', ''))}</description>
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
    <itunes:explicit>false</itunes:explicit>
{chr(10).join(items)}
  </channel>
</rss>
"""


def build(picks, shows, get=fetch, find_feed=lookup_feed):
    feeds, in_feed, waiting, unmatched = {}, [], [], []
    for p in sorted(picks, key=lambda p: p["addedAt"]):
        show = p.get("show", "")
        url = shows.get(show) or find_feed(show)
        if not url:
            unmatched.append({**p, "reason": "show's feed not found"})
            continue
        shows.setdefault(show, url)
        try:
            if url not in feeds:
                feeds[url] = get(url)
            ep = match_episode(feeds[url], p.get("match", []))
        except Exception as e:  # one bad feed shouldn't drop the others
            unmatched.append({**p, "reason": f"couldn't read feed: {e}"})
            continue
        if not ep:
            unmatched.append({**p, "reason": "no audio episode matched yet"})
        elif len(in_feed) < MAX_ITEMS:
            in_feed.append({**p, **ep})
        else:
            waiting.append(p)
    status = {
        "inFeed": [{"title": e["title"], "episodeTitle": e["episodeTitle"]} for e in in_feed],
        "waiting": [p["title"] for p in waiting],
        "unmatched": [{"title": p["title"], "reason": p["reason"]} for p in unmatched],
    }
    return render_feed(in_feed), status


def main():
    picks = json.loads((ROOT / "picks.json").read_text())
    shows = json.loads((ROOT / "shows.json").read_text())
    feed, status = build(picks, shows)
    ET.fromstring(feed.encode())  # refuse to publish invalid XML
    out = ROOT / "site"
    out.mkdir(exist_ok=True)
    (out / "feed.xml").write_text(feed)
    (out / "status.json").write_text(json.dumps(status, indent=2) + "\n")
    (out / "index.html").write_text((ROOT / "index.html").read_text())
    (out / ".nojekyll").write_text("")
    print(json.dumps(status, indent=2))


if __name__ == "__main__":
    sys.exit(main())
