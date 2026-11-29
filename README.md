# OTT event landing page template

One config file per event. Edit `event.json`, run `python3 build.py`, push.

- `event.json`: all the event details (date, venue, tickets link, DJs, perks, copy).
- `python3 build.py`: writes `index.html` plus the Webflow paste (`webflow-embed.html`).
- `python3 tests/render_kitchen_sink.py`: renders every section at once for a visual check.

Full instructions, the event.json reference and the house rules are in [CLAUDE.md](CLAUDE.md).
