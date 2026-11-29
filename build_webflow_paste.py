"""Split the Webflow embed into self-contained, paste-sized blocks.

webflow-embed.html loads embed.css and embed.js from site.pages_base. Until
those are hosted the paste renders as unstyled text. These two files carry the
stylesheet and the script inside them, so the paste needs no stylesheet host
at all -- only the photos still come from pages_base.

Webflow's Code Embed cap is 50,000 characters and the inlined page is ~94,000,
so it goes into two embeds on the same page: the stylesheet first, then the
markup and script. Both are plain <style>/<script>, so order on the page does
not matter; the browser applies the CSS to the markup either way.

Generated. Do not hand-edit; change event.json or build.py and rebuild.
"""
import re
import sys

LIMIT = 50000
CSS_OUT = "webflow-paste-1-styles.html"
PAGE_OUT = "webflow-paste-2-page.html"


def read(p):
    with open(p, "r", encoding="utf-8") as f:
        return f.read()


def minify_css(css):
    """Conservative: comments out, indentation and newlines collapsed.

    Deliberately does not touch spacing inside selectors or values. The
    stylesheet has escapes like content:"\\2013" and descendant selectors
    where aggressive space-stripping changes meaning, and the saving is not
    worth the risk of a silent visual break.
    """
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r"\s*\n\s*", "\n", css)
    css = re.sub(r"\n{2,}", "\n", css)
    css = re.sub(r"\s*\{\s*", "{", css)
    css = re.sub(r";\s*\n", ";", css)
    css = re.sub(r"\s*\}\s*", "}", css)
    return css.strip()


# The script is pasted verbatim. An earlier version here stripped comment
# lines and indentation; that broke the countdown ("countdown is not defined")
# and left the tabs dead, because flattening lines changes where JavaScript
# inserts semicolons. At 14 KB it fits inside the 50,000 budget untouched, so
# there is nothing to gain by rewriting it.


def main():
    html = read("webflow-embed.html")
    css = minify_css(read("embed.css"))
    js = read("embed.js").strip()

    fonts = re.search(r'<link rel="stylesheet" href="(https://fonts\.googleapis[^"]+)">', html)
    if not fonts:
        raise SystemExit("build_webflow_paste: no Google Fonts link in webflow-embed.html")

    # Drop both external references; their contents travel in the blocks.
    html = re.sub(r'<link rel="stylesheet" href="[^"]*embed\.css[^"]*">\n?', "", html)
    html = re.sub(r'<script src="[^"]*embed\.js[^"]*">\s*</script>\s*', "", html)
    html = re.sub(r'<link rel="stylesheet" href="https://fonts\.googleapis[^"]+">\n?', "", html)
    html = html.strip()

    block1 = "<!-- TAHOE SKI WKND - 1 of 2: styles. Paste into its own Code Embed. -->\n" \
             '<link rel="stylesheet" href="%s">\n<style>\n%s\n</style>\n' % (fonts.group(1), css)

    block2 = "<!-- TAHOE SKI WKND - 2 of 2: page. Paste into a second Code Embed. -->\n" \
             "%s\n\n<script>\n%s\n</script>\n" % (html, js)

    ok = True
    for name, block in ((CSS_OUT, block1), (PAGE_OUT, block2)):
        with open(name, "w", encoding="utf-8") as f:
            f.write(block)
        room = LIMIT - len(block)
        flag = "ok" if room >= 0 else "OVER LIMIT"
        ok = ok and room >= 0
        print("%-28s %6d chars  (%+d vs 50,000)  %s" % (name, len(block), room, flag))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
