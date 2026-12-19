# The Listening Post

Plain-language summaries of UFO and UAP podcast episodes, with links to the originals.

Episodes live in `data/episodes.json`, topics in `data/topics.json` and guests in `data/guests.json`. Summaries are added automatically from full transcripts.

The site is static HTML generated from those files: after changing either one, run

    python3 build.py

and commit the results. It writes `index.html`, a page per episode (`episodes/<slug>/`), show and topic pages, `about/`, `404.html` and `sitemap.xml`. Don't edit the generated HTML by hand; change `build.py` or `assets/site.css` instead. `SITE` at the top of `build.py` is the public address used for canonical links and the sitemap.

Independent and unaffiliated with any show.
