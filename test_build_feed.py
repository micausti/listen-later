import unittest
import xml.etree.ElementTree as ET

from build_feed import build

FEED = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>Show</title>
<item><title>Talk with Katelyn Lesse &amp; friends</title><guid>g1</guid>
<enclosure url="https://cdn.example.com/a.mp3?x=1&amp;y=2" length="123" type="audio/mpeg"/></item>
<item><title>Video only with Thariq</title></item>
</channel></rss>"""


def pick(title, terms, added):
    return {"title": title, "show": "Show", "match": terms, "addedAt": added, "url": "https://x"}


class BuildTest(unittest.TestCase):
    def test_matches_caps_and_reports(self):
        picks = [pick(f"p{i}", ["katelyn"], f"2026-12-0{i}T10:00:00Z") for i in range(1, 5)]
        picks.append(pick("no audio", ["thariq"], "2026-12-01T09:00:00Z"))
        feed, status = build(picks, {"Show": "https://feed"}, get=lambda u: FEED, find_feed=lambda s: None)
        root = ET.fromstring(feed.encode())
        encs = root.findall("channel/item/enclosure")
        self.assertEqual(len(encs), 3)  # capped
        self.assertEqual(encs[0].get("url"), "https://cdn.example.com/a.mp3?x=1&y=2")  # copied exactly
        self.assertEqual(status["waiting"], ["p4"])
        self.assertEqual(status["unmatched"][0]["title"], "no audio")

    def test_unknown_show(self):
        feed, status = build([pick("x", ["a"], "2026-12-01T00:00:00Z")], {}, get=lambda u: FEED, find_feed=lambda s: None)
        self.assertEqual(status["unmatched"][0]["reason"], "show's feed not found")
        self.assertEqual(ET.fromstring(feed.encode()).findall("channel/item"), [])


if __name__ == "__main__":
    unittest.main()
