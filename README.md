# listen-later

Michelle's personal podcast feed: https://micausti.github.io/listen-later/feed.xml

Subscribe to it in Pocket Casts with auto-download and "add new episodes to Up Next" turned on, and every pick lands in Up Next, downloaded.

- `picks.json`: saved episodes. A pick has `guid` (the episode's exact guid, as the weekly round-up writes), `match` (keywords that must appear in the episode title, such as the guest's name), or both: `guid` is tried first.
- `shows.json`: each show's public RSS feed. Unknown shows are looked up in Apple's podcast directory.
- `favourites.json`: shows the weekly round-up checks for new episodes.
- `listened.json`: the listening log. Each entry has `date` (when it was logged), `show`, `episodeTitle`, `guid`, `status` (`finished` or `skipped`) and an optional one-line `note` on what was learned.
- `build_feed.py`: reads the show feeds and writes three files.
  - `feed.xml`: the 10 most recent picks.
  - `status.json`: what's in the feed, what has dropped off (`waiting`) and what's unmatched.
  - `new.json`: episodes from the favourite shows published in the last 8 days and not picked yet. https://micausti.github.io/listen-later/new.json
- `cover.jpg` / `cover.svg`: the feed's artwork (3000×3000), published at https://micausti.github.io/listen-later/cover.jpg.
- `.github/workflows/build.yml`: runs the tests and the build on every push and hourly, publishes to GitHub Pages, and force-pushes `new.json` and `status.json` to the `data` branch (one commit, replaced each run) so the round-up can read them with git.
