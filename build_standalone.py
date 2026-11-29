"""Emit a single self-contained HTML file.

Why this exists: webflow-embed.html points embed.css and embed.js at
site.pages_base. Until those two files are actually hosted there, a paste
renders as unstyled text, which is exactly what happened. This file has the
stylesheet and the script inlined, so nothing external is needed except the
Google Fonts request and the photos in images/ and logos/.

Keep the folder together: tahoe-ski-wknd.html sits next to images/ and logos/
and references them by relative path. Zip the three and the page works
anywhere, including opened straight off disk.

Generated. Do not hand-edit; change event.json or build.py and rebuild.
"""
import re
import sys


def read(p):
    with open(p, "r", encoding="utf-8") as f:
        return f.read()


OUT = "tahoe-ski-wknd.html"


def main():
    html = read("index.html")
    css = read("styles.css")
    js = read("script.js")

    # Swap the two external references for their contents. The ?v= hash is
    # pointless once the bytes are in the file, so it goes with them.
    css_link = re.search(r'\n<link rel="stylesheet" href="styles\.css\?v=[^"]+" />\n', html)
    if not css_link:
        raise SystemExit("build_standalone: no styles.css link in index.html")
    html = html.replace(css_link.group(0), "\n<style>\n%s\n</style>\n" % css)

    js_tag = re.search(r'\n<script src="script\.js\?v=[^"]+"></script>\n', html)
    if not js_tag:
        raise SystemExit("build_standalone: no script.js tag in index.html")
    html = html.replace(js_tag.group(0), "\n<script>\n%s\n</script>\n" % js)

    if "styles.css" in html or 'src="script.js' in html:
        raise SystemExit("build_standalone: an external reference survived")

    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    print("%s written (%d chars)" % (OUT, len(html)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
