import unittest
import xml.etree.ElementTree as ET

from datetime import datetime, timezone

from build_feed import MAX_ITEMS, build, build_new

FEED = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>Show</title>
<item><title>Talk with Katelyn Lesse &amp; friends</title><guid>g1</guid>
<pubDate>Fri, 04 Dec 2026 06:00:00 GMT</pubDate><description>&lt;p&gt;All about &lt;b&gt;payments&lt;/b&gt;&lt;/p&gt;</description>
<enclosure url="https://cdn.example.com/a.mp3?x=1&amp;y=2" length="123" type="audio/mpeg"/></item>
<item><title>Video only with Thariq</title><pubDate>Thu, 03 Dec 2026 06:00:00 GMT</pubDate></item>
<item><title>Old episode</title><guid>g0</guid><pubDate>Sun, 01 Nov 2026 06:00:00 GMT</pubDate>
<enclosure url="https://cdn.example.com/old.mp3" length="9" type="audio/mpeg"/></item>
</channel></rss>"""


def pick(title, terms, added):
    return {"title": title, "show": "Show", "match": terms, "addedAt": added, "url": "https://x"}


class BuildTest(unittest.TestCase):
    def test_matches_caps_and_reports(self):
        picks = [pick(f"p{i:02}", ["katelyn"], f"2026-11-{i:02}T10:00:00Z") for i in range(1, MAX_ITEMS + 2)]
        picks.append(pick("no audio", ["thariq"], "2026-12-01T09:00:00Z"))
        feed, status = build(picks, {"Show": "https://feed"}, get=lambda u: FEED, find_feed=lambda s: None)
        root = ET.fromstring(feed.encode())
        encs = root.findall("channel/item/enclosure")
        self.assertEqual(len(encs), MAX_ITEMS)  # capped
        self.assertEqual(encs[0].get("url"), "https://cdn.example.com/a.mp3?x=1&y=2")  # copied exactly
        self.assertEqual(status["waiting"], ["p01"])  # oldest pick drops off
        self.assertEqual(status["unmatched"][0]["title"], "no audio")

    def test_match_by_guid(self):
        p = {**pick("old", [], "2026-12-01T00:00:00Z"), "guid": "g0"}
        feed, status = build([p], {"Show": "https://feed"}, get=lambda u: FEED, find_feed=lambda s: None)
        encs = ET.fromstring(feed.encode()).findall("channel/item/enclosure")
        self.assertEqual([e.get("url") for e in encs], ["https://cdn.example.com/old.mp3"])
        p = {**pick("fallback", ["old episode"], "2026-12-01T00:00:00Z"), "guid": "garbled"}
        feed, _ = build([p], {"Show": "https://feed"}, get=lambda u: FEED, find_feed=lambda s: None)
        self.assertEqual(len(ET.fromstring(feed.encode()).findall("channel/item")), 1)

    def test_new_episodes(self):
        now = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)
        new = build_new(["Show", "Missing"], {"Show": "https://feed"}, [], now=now,
                        get=lambda u: FEED, find_feed=lambda s: None)
        self.assertEqual([e["guid"] for e in new["episodes"]], ["g1"])  # recent, has audio
        self.assertEqual(new["episodes"][0]["summary"], "All about payments")
        self.assertEqual(new["problems"], [{"show": "Missing", "reason": "show's feed not found"}])
        picked = build_new(["Show"], {"Show": "https://feed"}, [{"guid": "g1"}], now=now,
                           get=lambda u: FEED, find_feed=lambda s: None)
        self.assertEqual(picked["episodes"], [])  # already picked

    def test_unknown_show(self):
        feed, status = build([pick("x", ["a"], "2026-12-01T00:00:00Z")], {}, get=lambda u: FEED, find_feed=lambda s: None)
        self.assertEqual(status["unmatched"][0]["reason"], "show's feed not found")
        self.assertEqual(ET.fromstring(feed.encode()).findall("channel/item"), [])


if __name__ == "__main__":
    unittest.main()
