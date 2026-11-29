#!/usr/bin/env python3
"""Render tests/kitchen-sink.json (every section and option on) to tests/kitchen-sink.html.

Use it to eyeball every section at once, and as the source of truth for which
CSS classes the template can emit.
"""
import io, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import build

cfg = json.load(io.open(os.path.join(HERE, "kitchen-sink.json"), encoding="utf-8"))
out = build.render(cfg).replace('href="styles.css', 'href="../styles.css').replace(
    'src="script.js', 'src="../script.js').replace('src="images/', 'src="../images/').replace(
    'src="logos/', 'src="../logos/')
io.open(os.path.join(HERE, "kitchen-sink.html"), "w", encoding="utf-8").write(out)
print("tests/kitchen-sink.html written")
