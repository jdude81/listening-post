# UAPdate

Plain-language summaries of UFO and UAP podcast episodes, with links to the originals.

Episodes live in `data/episodes.json`, topics in `data/topics.json` and guests in `data/guests.json`. Summaries are added automatically from full transcripts.

The site is static HTML generated from those files: after changing either one, run

    python3 build.py

and commit the results. It writes `index.html`, a page per episode (`episodes/<slug>/`) and per news brief (`news/<id>/`), show and topic pages, `about/`, `404.html` and `sitemap.xml`. Don't edit the generated HTML by hand; change `build.py` or `assets/site.css` instead. `site.json` holds the settings that change when the site moves or gets analytics:

- `domain`: set it to `uapdate.com` once that domain's DNS points at GitHub Pages; the build then uses it for every canonical link, the sitemap, the feed and the emails, and writes the `CNAME` file. Empty means the github.io address.
- `goatcounter`: the GoatCounter site code; when set, every page carries the GoatCounter tag (no cookies).
- `google_site_verification`: the code from Google Search Console's "HTML tag" verification.

Besides the pages, the build writes `feed.xml` (RSS of news and episodes), `robots.txt` and `llms.txt` (a plain summary of the site for AI assistants). Each news brief gets its own page at `news/<id>/` with news-article structured data.

Independent and unaffiliated with any show.
