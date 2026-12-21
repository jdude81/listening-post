# UAPdate

Plain-language summaries of UFO and UAP podcast episodes, with links to the originals.

Episodes live in `data/episodes.json`, topics in `data/topics.json` and guests in `data/guests.json`. Summaries are added automatically from full transcripts.

Explainers (`data/explainers.json`, built to `explainers/<key>/`) are evergreen guides to the big recurring stories. Each has a short answer (`dk`), sections (`sec`), a timeline (`tl`, dates as `YYYY`, `YYYY-MM` or `YYYY-MM-DD`), common questions (`faq`, also published as FAQ schema), sources (`src`), the topics (`t`) and threads (`th`) it covers, related explainers (`ex`) and the date it was last checked (`u`). Matching news briefs and episodes are pulled in automatically. Same editorial rules as everything else: own words, claims attributed and labeled unverified, sources on everything. When a big development lands, update the relevant explainer and its `u` date.

The site is static HTML generated from those files: after changing either one, run

    python3 build.py

and commit the results. It writes `index.html`, a page per episode (`episodes/<slug>/`) and per news brief (`news/<id>/`), show and topic pages, `about/`, `404.html` and `sitemap.xml`. Don't edit the generated HTML by hand; change `build.py` or `assets/site.css` instead. `site.json` holds the settings that change when the site moves or gets analytics:

- `domain`: set it to `uapdate.com` once that domain's DNS points at GitHub Pages; the build then uses it for every canonical link, the sitemap, the feed and the emails, and writes the `CNAME` file. Empty means the github.io address.
- `goatcounter`: the GoatCounter site code; when set, every page carries the GoatCounter tag (no cookies).
- `google_site_verification`: the code from Google Search Console's "HTML tag" verification.

Besides the pages, the build writes `feed.xml` (RSS of news and episodes), `robots.txt` and `llms.txt` (a plain summary of the site for AI assistants). Each news brief gets its own page at `news/<id>/` with news-article structured data.

Independent and unaffiliated with any show.
