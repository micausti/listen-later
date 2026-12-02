# listen-later

Michelle's personal podcast feed: https://micausti.github.io/listen-later/feed.xml

- `picks.json` — saved podcasts (written by Claude from the morning brief's Read later list). `match` lists keywords that must appear in the episode title, such as the guest's name.
- `shows.json` — each show's public RSS feed. Unknown shows are looked up in Apple's podcast directory.
- `build_feed.py` — reads the show feeds, matches each pick, and writes `feed.xml` (max 3 episodes, oldest picks first) and `status.json` (what's in the feed, waiting, or unmatched).
- `.github/workflows/build.yml` — runs the tests and the build on every push and hourly, then publishes to GitHub Pages.
