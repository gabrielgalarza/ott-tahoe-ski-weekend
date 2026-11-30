#!/usr/bin/env python3
"""Generate the Webflow embed bundle from the standalone site.

The site is served two ways: as its own GitHub Pages page, and pasted into a
Webflow Code Embed. The Webflow copy needs three things the standalone site
does not:

  1. Namespaced classes. Webflow's theme defines .line, .btn, .container,
     .card, .hero, .gallery, .h2 and .text-center, and we share all eight
     names. Scoping under the wrapper ID is NOT enough: specificity only picks a
     winner when both stylesheets declare the same property, so wherever ours
     is silent Webflow's rule applies unopposed. (This shipped a broken hero
     once: Webflow's `.line { height: 1px }` is a divider style, our title
     lines never declared a height, and all three rendered 1px tall.)
  2. Scoped selectors, so our global resets (*, html/body, img, a, button)
     cannot reach the Webflow nav.
  3. Absolute asset URLs, because a relative path resolves against
     overthetopxp.com, not our host.

Normally run for you by `python3 build.py`. Standalone:

    python3 build_embed.py

Writes embed.css and embed.js (commit + push these so Pages serves them) and
prints the markup to paste into the Code Embed.
"""

import io
import json
import os
import re
import sys

# Filled from event.json (site.pages_base, site.scope_id, nav.event_label).
BASE = None
SCOPE = None
LABEL = None
PREFIX = "b-"
OUT = "webflow-embed.html"

# Classes toggled from JS that may not appear as selectors in styles.css.
RUNTIME_CLASSES = {"is-open"}

ROOT = os.path.dirname(os.path.abspath(__file__))


def read(name):
    return io.open(os.path.join(ROOT, name), encoding="utf-8").read()


def write(name, text):
    io.open(os.path.join(ROOT, name), "w", encoding="utf-8").write(text)


def class_names(css):
    bare = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    found = set(re.findall(r"\.([A-Za-z][A-Za-z0-9_-]*)", bare)) | RUNTIME_CLASSES
    # Longest first so `.card` never eats the front of `.card__title`.
    return sorted(found, key=len, reverse=True)


def add_prefix(text, names):
    for n in names:
        text = re.sub(r"\." + re.escape(n) + r"(?![\w-])", "." + PREFIX + n, text)
    return text


def js_string_spans(js):
    """Character spans of every string literal in `js`, comments excluded.

    Hand-written rather than a regex because a regex cannot tell a quote in
    code from one in a comment: script.js says "page's own button" in a
    comment, and a regex scanner treats that apostrophe as opening a string,
    mis-reading everything after it. No regex-literal state is tracked --
    script.js has none, and a lone `/` is read as division.
    """
    spans, i, n = [], 0, len(js)
    while i < n:
        c = js[i]
        if c == "/" and i + 1 < n and js[i + 1] == "/":
            i = js.find("\n", i)
            if i < 0:
                break
        elif c == "/" and i + 1 < n and js[i + 1] == "*":
            j = js.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif c in "'\"`":
            j = i + 1
            while j < n:
                if js[j] == "\\":
                    j += 2
                    continue
                if js[j] == c:
                    break
                j += 1
            spans.append((i, min(j + 1, n)))
            i = j + 1
        else:
            i += 1
    return spans


CLASSLIST_RE = re.compile(
    r"(classList\.(?:add|remove|toggle|contains)\(\s*)(['\"])([^'\"]*)\2"
)

# A mangled property access: `dataset.b-countdown`. Inside a string the dot of
# a selector is always preceded by a quote or a space, never by a word
# character, so this matches only broken code.
MANGLED_RE = re.compile(r"[A-Za-z0-9_$\])]\." + re.escape(PREFIX))


def add_prefix_js(js, names, nameset):
    """Prefix class names in JS, but ONLY inside string literals.

    A CSS class only ever reaches JS inside quotes: as a selector
    ('.tabs__tab') or as a classList argument ('is-active'). Running the CSS
    prefixer over the whole file rewrites real code that merely looks like a
    selector -- `bar.dataset.countdown` became `bar.dataset.b-countdown`,
    which parses as a subtraction against an undeclared `countdown`, so the
    file threw ReferenceError on load and every component in it (countdown,
    modal, tabs, rail, jump bar) was dead. The embed shipped that way; it was
    never caught because the assets it loads from pages_base 404, so nobody
    had ever got far enough for the script to run.
    """
    out, last = [], 0
    for a, b in js_string_spans(js):
        out.append(js[last:a])
        out.append(js[a] + add_prefix(js[a + 1:b - 1], names) + js[b - 1])
        last = b
    out.append(js[last:])
    js = "".join(out)

    # classList arguments are bare names, so the dot-prefixer above misses
    # them. Unprefixed, JS toggles `is-active` while the stylesheet now says
    # `.b-is-active`, and tab switching silently stops restyling anything.
    def bare(m):
        toks = m.group(3).split()
        if toks and all(t in nameset for t in toks):
            return m.group(1) + m.group(2) + " ".join(PREFIX + t for t in toks) + m.group(2)
        return m.group(0)

    return CLASSLIST_RE.sub(bare, js)


def stray_identifiers(js):
    """Lines where PREFIX landed on a property access instead of a selector."""
    return [js[max(0, m.start() - 40):m.end() + 20].strip().splitlines()[0]
            for m in MANGLED_RE.finditer(js)]


def split_blocks(s):
    """Split CSS into (prelude, body) pairs, brace-matched so nested at-rules survive.

    Comments are skipped rather than counted. A brace inside one does not open
    a block: styles.css documents a rule as `.pass--feature { grid-column:
    1 / -1 }` inside a comment, and counting that `{` split the selector that
    followed into a prelude of its own, which came back out of scope_css with
    no #scope on it. The ID-less rule then lost on specificity to the scoped
    rule it exists to override, so on desktop every tab panel but the first
    stayed hidden -- one pass and one day instead of all of them.
    """
    out, i, n, start = [], 0, len(s), 0
    while i < n:
        if s.startswith("/*", i):
            j = s.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif s[i] == "{":
            depth, j = 1, i + 1
            while j < n and depth:
                if s.startswith("/*", j):
                    k = s.find("*/", j + 2)
                    j = n if k < 0 else k + 2
                    continue
                if s[j] == "{":
                    depth += 1
                elif s[j] == "}":
                    depth -= 1
                j += 1
            out.append((s[start:i], s[i + 1:j - 1]))
            start = j
            i = j
        else:
            i += 1
    if s[start:].strip():
        out.append((s[start:], None))
    return out


def unscoped_selectors(css):
    """Selectors in the generated CSS that escaped the #scope prefix.

    An unscoped rule is both a bug for us (it loses to the scoped rule it
    should override) and a hazard for the host page, since it reaches
    Webflow's own markup.
    """
    bad = []
    for prelude, body in split_blocks(css):
        if body is None:
            continue
        m = re.match(r"^(\s*(?:/\*.*?\*/\s*)*)(.*)$", prelude, re.S)
        sel = m.group(2).strip()
        if sel.startswith(("@keyframes", "@-webkit-keyframes", "@font-face")):
            continue
        if sel.startswith(("@media", "@supports")):
            bad += unscoped_selectors(body)
            continue
        for one in sel.split(","):
            one = one.strip()
            if one and SCOPE not in one:
                bad.append(one)
    return bad


def scope_selector(sel):
    parts = []
    for one in [x.strip() for x in sel.split(",") if x.strip()]:
        if one in (":root", "html", "body"):
            parts.append(SCOPE)
        elif one == "*":
            parts.append(SCOPE + ", " + SCOPE + " *")
        else:
            parts.append(SCOPE + " " + one)
    return ", ".join(parts)


def scope_css(s):
    res = []
    for prelude, body in split_blocks(s):
        if body is None:
            res.append(prelude)
            continue
        # Peel leading comments BEFORE classifying, or a commented at-rule
        # gets scoped into invalid "#scope @media {...}".
        m = re.match(r"^(\s*(?:/\*.*?\*/\s*)*)(.*)$", prelude, re.S)
        lead, sel = m.group(1), m.group(2).strip()
        if sel.startswith(("@keyframes", "@-webkit-keyframes", "@font-face")):
            res.append(lead + sel + "{" + body + "}")
        elif sel.startswith(("@media", "@supports")):
            res.append(lead + sel + "{" + scope_css(body) + "}")
        else:
            res.append(lead + scope_selector(sel) + "{" + body + "}")
    return "".join(res)


def ascii_entities(html):
    """Replace every non-ASCII character with an HTML numeric entity.

    The embed is pasted by hand, and the clipboard is the weak link: on a shell
    with no UTF-8 locale (LANG unset, which is this machine) pbcopy reads the
    file's UTF-8 bytes as MacRoman, so the clipboard ends up holding "\u00ac\u2211"
    where the file had "\u00b7". That text is what Webflow stores, and the live page
    showed "SOUTH LAKE TAHOE \u00ac\u2211 FEB 18\u2018\u00c4\u00ec21".

    Entities are plain ASCII, so no encoding step in the chain can corrupt
    them, and the browser renders them identically. Safe for markup only:
    entities are NOT decoded inside <script> or <style>, so this must never be
    run over those (embed.js and embed.css are pure ASCII anyway).
    """
    return "".join(c if ord(c) < 128 else "&#%d;" % ord(c) for c in html)


def load_config():
    global BASE, SCOPE, LABEL
    if BASE and SCOPE:
        return
    cfg = json.loads(read("event.json"))
    BASE = cfg["site"]["pages_base"]
    SCOPE = "#" + cfg["site"]["scope_id"]
    LABEL = cfg["nav"]["event_label"]


def main():
    load_config()
    if not BASE.endswith("/"):
        print("ERROR site.pages_base must end with /")
        return 1
    html, css, js = read("index.html"), read("styles.css"), read("script.js")
    names = class_names(css)
    nameset = set(names)

    write("embed.css", scope_css(add_prefix(css, names)))

    out_js = add_prefix_js(js, names, nameset | RUNTIME_CLASSES)
    for n in RUNTIME_CLASSES:
        out_js = re.sub(
            r"(['\"])" + re.escape(n) + r"\1",
            lambda m, n=n: m.group(1) + PREFIX + n + m.group(1),
            out_js,
        )
    strays = stray_identifiers(out_js)
    if strays:
        print("ERROR embed.js has a mangled identifier (not valid JavaScript):")
        for line in strays:
            print("   ", line)
        return 1
    write("embed.js", out_js)

    body = html[html.index("<body>") + len("<body>"):html.index("</body>")]
    # The Webflow site has its own nav; ours would stack a second one on top.
    body = re.sub(r'<header class="nav">.*?</header>\s*', "", body, flags=re.S)
    body = re.sub(r'<script src="script\.js\?v=\w+"></script>\s*', "", body)
    body = re.sub(
        r'(class=")([^"]*)(")',
        lambda m: m.group(1)
        + " ".join((PREFIX + t if t in nameset else t) for t in m.group(2).split())
        + m.group(3),
        body,
    )
    body = re.sub(
        r'(src|href)="(images/|logos/)',
        lambda m: '%s="%s%s' % (m.group(1), BASE, m.group(2)),
        body,
    )

    body = ascii_entities(body)

    # Bump the query string so browsers drop the previously cached bundle.
    ver = re.search(r"styles\.css\?v=(\w+)", html)
    ver = ver.group(1) if ver else "1"

    # Read the font request out of index.html rather than keeping a second
    # copy here. Hardcoded, it silently kept asking for Inter after the page
    # moved to Barlow Condensed, so the embed rendered in a fallback face
    # while the standalone page looked right.
    fonts = re.search(r'href="(https://fonts\.googleapis\.com/css2\?[^"]+)"', html)
    if not fonts:
        raise SystemExit("build_embed: no Google Fonts link found in index.html")

    snippet = (
        "<!-- %s -->\n"
        '<link rel="stylesheet" href="%s">\n'
        '<link rel="stylesheet" href="%sembed.css?v=%s">\n\n'
        '<div id="%s">\n%s\n</div>\n\n'
        '<script src="%sembed.js?v=%s"></script>\n'
    ) % (LABEL, fonts.group(1), BASE, ver, SCOPE.lstrip("#"), body.strip(), BASE, ver)
    write(OUT, snippet)

    leftovers = sorted(
        {t for m in re.finditer(r'class="([^"]*)"', snippet) for t in m.group(1).split()
         if not t.startswith(PREFIX)}
    )
    print("embed.css  %6.1f KB" % (os.path.getsize(os.path.join(ROOT, "embed.css")) / 1024))
    print("embed.js   %6.1f KB" % (os.path.getsize(os.path.join(ROOT, "embed.js")) / 1024))
    print("%s  %d chars (Webflow Code Embed limit is 50,000)" % (OUT, len(snippet)))
    if leftovers:
        print("WARNING un-namespaced classes:", leftovers)
        return 1
    if 'data-register="' in snippet and 'href=""' in snippet:
        print("WARNING a link has an empty href (is cta.url set in event.json?)")
    if SCOPE + " @" in read("embed.css"):
        print("WARNING mangled at-rule in embed.css")
        return 1
    loose = unscoped_selectors(read("embed.css"))
    if loose:
        print("ERROR unscoped selectors in embed.css (they would reach Webflow's own markup):")
        for one in loose:
            print("   ", one)
        return 1
    print("ok - paste %s into the Webflow Code Embed, and push embed.css/embed.js" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
