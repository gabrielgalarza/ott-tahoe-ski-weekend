#!/usr/bin/env python3
"""Build an OTT event landing page from event.json.

    python3 build.py

Writes index.html, then runs build_embed.py to write embed.css, embed.js and
webflow-embed.html (the Webflow Code Embed paste). Commit and push all of them.

Every event-specific fact lives in event.json. The markup lives here, so a new
event never means hand-editing HTML. Text in event.json is plain text: it is
HTML-escaped on the way in, so write "R&B", not "R&amp;B".

Sections (each optional, rendered in this order):
    hero, vision, included, vip, lineup, onsite, schedule, venue, partners,
    gallery, register
Leave a section out of event.json to drop it. Give it "hidden": true to ship it
in the markup behind the `hidden` attribute (with its "todo" as an HTML
comment) — the house rule for anything not yet confirmed.

The ?v= cache-buster on styles.css/script.js is a hash of their contents, so it
changes exactly when they do. Never bump it by hand.
"""

import hashlib
import html
import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def read(name):
    return io.open(os.path.join(ROOT, name), encoding="utf-8").read()


def write(name, text):
    io.open(os.path.join(ROOT, name), "w", encoding="utf-8").write(text)


def e(s):
    """Escape plain text for HTML. Keeps apostrophes readable."""
    return html.escape(s or "", quote=True).replace("&#x27;", "'")


def asset_version():
    h = hashlib.sha1()
    for name in ("styles.css", "script.js"):
        h.update(read(name).encode("utf-8"))
    return h.hexdigest()[:8]


def section_open(key, sec, cls, label):
    """Opening tag plus the label comment and, for hidden sections, the TODO."""
    out = "<!-- %s -->\n" % label
    if sec.get("todo"):
        out = "<!-- %s. TODO: %s -->\n" % (label, e(sec["todo"]))
    hidden = " hidden" if sec.get("hidden") else ""
    return out + '<section class="%s" id="%s"%s>\n' % (cls, key, hidden)


def cta_link(cta, classes):
    return (
        '<a class="%s" data-register="%s" href="%s" target="_blank" rel="noopener">%s</a>'
        % (classes, e(cta.get("pixel_name", "Register")), e(cta["url"]), e(cta["label"]))
    )


def head_block(cfg, ver):
    s = cfg["site"]
    og_image = s.get("og_image", "images/hero.jpg")
    if not og_image.startswith("http"):
        og_image = s["pages_base"] + og_image
    pixel = s.get("meta_pixel_id")
    pixel_block = ""
    if pixel:
        pixel_block = """
<!-- Meta Pixel Code -->
<script>
!function(f,b,e,v,n,t,s)
{if(f.fbq)return;n=f.fbq=function(){n.callMethod?
n.callMethod.apply(n,arguments):n.queue.push(arguments)};
if(!f._fbq)f._fbq=n;n.push=n;n.loaded=!0;n.version='2.0';
n.queue=[];t=b.createElement(e);t.async=!0;
t.src=v;s=b.getElementsByTagName(e)[0];
s.parentNode.insertBefore(t,s)}(window, document,'script',
'https://connect.facebook.net/en_US/fbevents.js');
fbq('init', '%(id)s');
fbq('track', 'PageView');
</script>
<noscript><img height="1" width="1" style="display:none"
src="https://www.facebook.com/tr?id=%(id)s&ev=PageView&noscript=1"
/></noscript>
<!-- End Meta Pixel Code -->
""" % {"id": e(pixel)}
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
<meta name="theme-color" content="#FFD60A" />
<title>%(title)s</title>
<meta name="description" content="%(desc)s" />

<meta property="og:title" content="%(og_title)s" />
<meta property="og:description" content="%(og_desc)s" />
<meta property="og:type" content="website" />
<meta property="og:image" content="%(og_image)s" />

<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Archivo+Black&family=Barlow+Condensed:wght@400;500;600;700&display=swap" rel="stylesheet" />

<link rel="stylesheet" href="styles.css?v=%(ver)s" />
%(pixel)s</head>
<body>
""" % {
        "title": e(s["title"]),
        "desc": e(s["description"]),
        "og_title": e(s.get("og_title", s["title"])),
        "og_desc": e(s.get("og_description", s["description"])),
        "og_image": e(og_image),
        "ver": ver,
        "pixel": pixel_block,
    }


NAV_ORDER = ("vision", "passes", "included", "vip", "lineup", "lodging", "onsite",
             "schedule", "partners", "faq", "register")


def nav(cfg):
    links = []
    for key in NAV_ORDER:
        sec = cfg.get(key)
        if not sec or sec.get("hidden"):
            continue
        label = sec.get("nav", "Vision" if key == "vision" else None)
        if label:
            links.append('    <a href="#%s">%s</a>' % (key, e(label)))
    if len(links) > 6:
        print('WARNING %d nav links; more than 6 crowds the bar. Set "nav": "" on a section to '
              "leave it out of the nav." % len(links))
    return """<!-- Every CTA links straight to the ticketing page (cta.url in event.json). -->
<header class="nav">
  <a href="#top" class="nav__brand">
    <img class="brand-mark" src="logos/ott.png" alt="Over The Top" />
    <span class="brand-divider"></span>
    <span class="brand-event">%s</span>
  </a>
  <nav class="nav__links">
%s
  </nav>
  %s
</header>
""" % (e(cfg["nav"]["event_label"]), "\n".join(links), cta_link(cfg["cta"], "btn btn--small btn--yellow"))


def hero(cfg):
    h = cfg["hero"]
    lines = []
    for ln in h["title"]:
        cls = "line" + (" line--%s" % ln["style"] if ln.get("style") else "")
        lines.append('      <span class="%s">%s</span>' % (cls, e(ln["text"])))
    # Classes, not inline styles: an inline font-size cannot be overridden by a
    # media query, and the subtitle needs to tighten on a phone to stay at two
    # lines instead of three.
    sub = ""
    if h.get("subtitle"):
        cls = "hero__sub" + ("" if h.get("presented_by") else " hero__sub--last")
        sub += '    <p class="%s">%s</p>\n' % (cls, e(h["subtitle"]))
    if h.get("presented_by"):
        sub += '    <p class="hero__by">%s</p>\n' % e(h["presented_by"])
    second = ""
    if h.get("secondary_cta"):
        second = '\n      <a class="btn btn--ghost btn--lg" href="%s">%s</a>' % (
            e(h["secondary_cta"]["href"]), e(h["secondary_cta"]["label"]))
    gtk = ""
    if h.get("good_to_know"):
        gtk = """    <div class="hero__partners">
      <span class="hero__partners-label">Good to know</span>
      <p style="font-size:14px; color:rgba(255,255,255,.82); margin:0; max-width:580px;">
        %s
      </p>
    </div>
""" % e(h["good_to_know"])
    presents = ""
    if h.get("presents"):
        presents = '    <p class="hero__presents">%s</p>\n' % e(h["presents"])
    return """
<!-- HERO -->
<section class="hero" id="top">
  <img class="hero__bg" src="%(img)s" alt="%(alt)s" />
  <div class="hero__overlay"></div>
  <div class="hero__content">
    <div class="hero__eyebrow">
      <span class="dot"></span> %(eyebrow)s
    </div>
%(presents)s    <h1 class="hero__title">
%(lines)s
    </h1>
%(sub)s    <div class="hero__ctas">
      %(cta)s%(second)s
    </div>
%(gtk)s  </div>
  <div class="hero__scroll">scroll ↓</div>
</section>
""" % {
        "img": e(h["image"]), "alt": e(h.get("image_alt", "")), "eyebrow": e(h["eyebrow"]),
        "presents": presents,
        "lines": "\n".join(lines), "sub": sub,
        "cta": cta_link(dict(cfg["cta"], label=cfg["cta"]["label"] + " →"), "btn btn--yellow btn--lg"),
        "second": second, "gtk": gtk,
    }


def community(cfg):
    """Co-hosting community brands, scrolling under the hero.

    Was a static row of wordmarks. Gabriel wants logos moving left to right so
    the names get seen, so this is the partners marquee at a smaller size; the
    item list is emitted twice because the -50% keyframe lands on the seam.
    An item with no logo file yet falls back to its wordmark text.
    """
    s = cfg.get("community")
    if not s or s.get("hidden"):
        return ""
    items = []
    for c in s.get("items", []):
        if c.get("logo"):
            mark = '<img src="%s" alt="%s" />' % (e(c["logo"]), e(c.get("alt", "")))
        else:
            mark = '<span class="community__wordmark">%s</span>' % e(c.get("wordmark", ""))
        items.append('        <div class="marquee__item">%s</div>' % mark)
    label = ('    <span class="community__label">%s</span>\n' % e(s["label"])) if s.get("label") else ""
    row = "\n".join(items)
    return """
<!-- COMMUNITY STRIP -->
<div class="community">
  <div class="community__inner">
%s    <div class="marquee marquee--community" aria-label="Co-hosts">
      <div class="marquee__track">
%s
%s
      </div>
    </div>
  </div>
</div>
""" % (label, row, row)


def vision(cfg):
    v = cfg.get("vision")
    if not v:
        return ""
    stats = "\n".join(
        '        <div class="stat"><div class="stat__num">%s</div><div class="stat__label">%s</div></div>'
        % (e(s["num"]), e(s["label"])) for s in v.get("stats", []))
    return "\n" + section_open("vision", v, "band band--yellow", "VISION + STATS") + """  <div class="container">
    <div class="vision__grid">
      <div class="vision__copy">
        <span class="kicker">%s</span>
        <h2 class="h2">%s</h2>
%s      </div>
      <div class="vision__stats">
%s
      </div>
    </div>
  </div>
</section>
""" % (e(v.get("kicker", "The vision")), e(v["headline"]),
       ("        <p>\n          %s\n        </p>\n" % e(v["body"])) if v.get("body") else "",
       stats)


def card(c, dark, badge_style):
    badge = ""
    if c.get("badge"):
        badge = """              <div class="card__access-row">
                <span class="card__access card__access--%s">%s</span>
                <span class="card__attr">%s</span>
              </div>
""" % (badge_style, e(c["badge"]), e(c.get("attr", "")))
    sub = '              <p class="card__sub">%s</p>\n' % e(c["sub"]) if c.get("sub") else ""
    img = ('            <img class="card__img" src="%s" alt="%s" />\n'
           % (e(c["image"]), e(c.get("alt", "")))) if c.get("image") else ""
    return """          <article class="card card--rail%s" data-card>
%s            <div class="card__body">
%s              <h3 class="card__title">%s</h3>
%s              <div class="card__expand">
                <p>%s</p>
              </div>
              <button class="card__toggle" aria-label="Expand">+</button>
            </div>
          </article>
""" % (" card--dark" if dark else "", img, badge, e(c["title"]), sub, e(c["body"]))


def rail_section(cfg, key, label, band, dark, badge_style):
    s = cfg.get(key)
    if not s:
        return ""
    kicker_cls = "kicker kicker--yellow" if dark else "kicker"
    h2_cls = "h2 h2--light" if dark else "h2"
    lede_style = "color:rgba(255,255,255,.7); " if dark else ""
    cards = "\n".join(card(c, dark, badge_style) for c in s.get("cards", []))
    rail = ""
    if cards:
        rail = """
    <div class="rail" data-rail>
      <button class="rail__nav rail__nav--prev" type="button" aria-label="Previous">‹</button>
      <div class="rail__viewport">
        <div class="rail__track">

%s
        </div>
      </div>
      <button class="rail__nav rail__nav--next" type="button" aria-label="Next">›</button>
    </div>
""" % cards
    return "\n" + section_open(key, s, band, label) + """  <div class="container">
    <span class="%s">%s</span>
    <h2 class="%s">%s</h2>
    <p class="lede" style="%smargin:-12px 0 24px; max-width:780px;">
      %s
    </p>
%s  </div>
</section>
""" % (kicker_cls, e(s["kicker"]), h2_cls, e(s["headline"]), lede_style, e(s.get("lede", "")), rail)


def lineup(cfg):
    s = cfg.get("lineup")
    if not s:
        return ""
    tiles = []
    for d in s.get("djs", []):
        img = ('        <img class="dj__img" src="%s" alt="%s" />\n' % (e(d["image"]), e(d["name"]))
               if d.get("image") else "")
        tiles.append("""      <article class="dj">
%s        <div class="dj__overlay">
          <h3 class="dj__name">%s</h3>
          <p class="dj__role">%s</p>
        </div>
      </article>
""" % (img, e(d["name"]), e(d.get("role", ""))))
    return "\n" + section_open("lineup", s, "band", "DJ LINEUP") + """  <div class="container">
    <span class="kicker">%s</span>
    <h2 class="h2">%s</h2>
    <p class="lede" style="margin:-12px 0 24px; max-width:780px;">
      %s
    </p>

    <div class="rail rail--dj" data-rail>
      <button class="rail__nav rail__nav--prev" type="button" aria-label="Previous">\u2039</button>
      <div class="rail__viewport">
        <div class="rail__track">
%s        </div>
      </div>
      <button class="rail__nav rail__nav--next" type="button" aria-label="Next">\u203a</button>
    </div>
  </div>
</section>
""" % (e(s["kicker"]), e(s["headline"]), e(s.get("lede", "")), "\n".join(tiles))


def tabs(panels, group, label, panels_cls="", always=False):
    """Tab bar plus panels: one screen of content instead of four stacked ones.

    `panels` is a list of (tab label, panel html). Mobile is the whole point of
    this component; from 820px up the bar hides and every panel shows at once,
    so the desktop layout the grid classes describe is exactly what it was.

    Panels are visible until script.js sets data-tabs-ready, so a visitor with
    JS off reads everything rather than only the first tab.

    `always` keeps the tabs at every width. Passes and days want the desktop
    grid (three passes side by side reads as a comparison), but lodging and the
    mountain are two unrelated panels, and stacking them on desktop just made a
    very long column.
    """
    btns, bodies = [], []
    for n, item in enumerate(panels):
        # A third element is an optional flag ("Best value") shown in the tab
        # itself, so the pick is obvious before anyone opens the panel.
        name, body = item[0], item[1]
        flag = item[2] if len(item) > 2 else ""
        inner = e(name)
        if flag:
            inner += '<span class="tabs__flag">%s</span>' % e(flag)
        on = n == 0
        btns.append(
            '        <button class="tabs__tab%s" type="button" role="tab" id="%s-t%d"'
            ' aria-controls="%s-p%d" aria-selected="%s">%s</button>'
            % (" is-active" if on else "", group, n, group, n,
               "true" if on else "false", inner))
        bodies.append(
            '      <div class="tabs__panel%s" role="tabpanel" id="%s-p%d"'
            ' aria-labelledby="%s-t%d">\n%s      </div>'
            % (" is-active" if on else "", group, n, group, n, body))
    return """    <div class="tabs%s" data-tabs>
      <div class="tabs__bar" role="tablist" aria-label="%s">
%s
      </div>
      <div class="tabs__panels %s">
%s
      </div>
    </div>
""" % (" tabs--always" if always else "", e(label), "\n".join(btns),
       panels_cls, "\n".join(bodies))


def swipe(inner, track_cls, label):
    """Carousel on phones, plain grid once there is room (see .swipe in styles.css).

    Deliberately not the DJ rail: that one clones its cards and auto-scrolls,
    which is wrong for options people compare. Order stays fixed, nothing repeats.
    """
    return """    <div class="swipe" data-swipe>
      <button class="swipe__nav swipe__nav--prev" type="button" aria-label="Previous %s">‹</button>
      <div class="swipe__viewport">
        <div class="%s swipe__track">
%s        </div>
      </div>
      <button class="swipe__nav swipe__nav--next" type="button" aria-label="Next %s">›</button>
    </div>
""" % (label, track_cls, inner, label)


def schedule(cfg):
    """Day buckets as a carousel on phones, four across on desktop."""
    s = cfg.get("schedule")
    if not s:
        return ""
    days, labelled = [], []
    for d in s.get("days", []):
        rows = "\n".join(
            """          <li>
            <span class="day__time">%s</span>
            <span class="day__what">%s</span>
          </li>""" % (e(i["time"]), e(i["title"])) for i in d.get("items", []))
        days.append("""      <article class="day">
        <header class="day__head">
          <span class="day__name">%s</span>
          <span class="day__date">%s</span>
        </header>
        <ul class="day__list">
%s
        </ul>
      </article>""" % (e(d["name"]), e(d.get("date", "")), rows))
        # Four tabs have to share 375px, so the bar says Thu/Fri/Sat/Sun.
        labelled.append((d.get("tab") or d["name"][:3], days[-1] + "\n"))
    return "\n" + section_open("schedule", s, "band band--dark", "RUN OF SHOW") + """  <div class="container">
    <span class="kicker kicker--yellow">%s</span>
    <h2 class="h2 h2--light">%s</h2>
%s%s  </div>
</section>
""" % (e(s["kicker"]), e(s["headline"]),
       ('    <p class="lede" style="color:rgba(255,255,255,.7); margin:-12px 0 24px; max-width:720px;">%s</p>\n'
        % e(s["lede"])) if s.get("lede") else "",
       tabs(labelled, "days", "Days", "day-grid"))


def venue(cfg):
    s = cfg.get("venue")
    if not s:
        return ""
    directions = ""
    if s.get("maps_url"):
        directions = """    <div class="venue-cta">
      <a class="btn btn--black btn--lg" href="%s" target="_blank" rel="noopener">Get directions →</a>
    </div>
""" % e(s["maps_url"])
    note = ""
    if s.get("note"):
        note = """    <p style="text-align:center; margin:22px 0 0; font-size:14px; color:var(--gray-500); letter-spacing:.04em;">
      %s
    </p>
""" % e(s["note"]).replace(" · ", " &nbsp;·&nbsp; ")
    return "\n" + section_open("venue", s, "band band--cream", "WHEN & WHERE") + """  <div class="container">
    <span class="kicker">%s</span>
    <h2 class="h2">%s</h2>
    <p class="lede" style="margin:-12px 0 28px; max-width:780px;">
      %s
    </p>
%s%s  </div>
</section>
""" % (e(s["kicker"]), e(s["headline"]), e(s.get("lede", "")), directions, note)


# Fewer marks than this and a scrolling marquee shows its own duplicate,
# so they are laid out in a static row instead.
MARQUEE_MIN_ITEMS = 6


def partners(cfg):
    s = cfg.get("partners")
    if not s:
        return ""
    items = []
    for p in s.get("items", []):
        if p.get("logo"):
            mark = '<img src="%s" alt="%s" />' % (e(p["logo"]), e(p.get("alt", "")))
        else:
            mark = '<span class="partner-pair__wordmark">%s</span>' % "<br />".join(
                e(x) for x in p.get("wordmark", []))
        # No "Powered by" / "Partner" captions: Gabriel wants the marks alone.
        items.append("""        <div class="marquee__item">
          <div class="presenting__logo">
            %s
          </div>
        </div>
""" % mark)
    vendor = ""
    if s.get("vendor_line") and s.get("vendor_email"):
        vendor = ("""    <p class="partners__vendor">%s <a href="mailto:%s">%s</a></p>\n"""
                  % (e(s["vendor_line"]), e(s["vendor_email"]), e(s["vendor_email"])))
    # A marquee loops by rendering the list twice and sliding half its width.
    # That only reads as a loop while one copy fills the screen: with three
    # partners the whole doubled track was narrower than the container, so both
    # copies sat in view at once and the Skam logo appeared twice side by side.
    # Below that threshold, show the marks once in a centred row instead.
    if len(items) < MARQUEE_MIN_ITEMS:
        marks = """    <div class="partner-row">
%s    </div>
""" % "\n".join(items)
    else:
        marks = """    <div class="marquee" aria-label="Partners">
      <div class="marquee__track">
%s%s      </div>
    </div>
""" % ("\n".join(items), "\n".join(items))

    return "\n" + section_open("partners", s, "band band--cream", "PARTNERS") + """  <div class="container text-center">
    <span class="kicker">%s</span>
%s
%s%s  </div>
</section>
""" % (e(s["kicker"]),
       ('    <h2 class="h2">%s</h2>' % e(s["headline"])) if s.get("headline") else "",
       marks, vendor)


def gallery(cfg):
    s = cfg.get("gallery")
    if not s:
        return ""
    imgs = "\n".join('    <img src="%s" alt="" loading="lazy" />' % e(i) for i in s["images"])
    return "\n" + section_open("gallery", s, "band", "GALLERY") + """  <div class="container">
    <span class="kicker">%s</span>
    <h2 class="h2">%s</h2>
  </div>
  <div class="gallery">
%s
  </div>
</section>
""" % (e(s["kicker"]), e(s["headline"]), imgs)


def register(cfg):
    s = cfg["register"]
    c = cfg.get("contact", {})
    contact = ""
    if c:
        bits = []
        if c.get("instagram"):
            bits.append('DM <a href="https://instagram.com/%s" target="_blank" rel="noopener" '
                        'style="font-weight:600; text-decoration:underline;">@%s</a>'
                        % (e(c["instagram"]), e(c["instagram"])))
        if c.get("email"):
            bits.append('email <a href="mailto:%s" style="font-weight:600; text-decoration:underline;">%s</a>'
                        % (e(c["email"]), e(c["email"])))
        contact = """    <p style="margin:24px 0 0; font-size:14px; color:var(--ink-2);">
      Questions? %s
    </p>
""" % "\n      or ".join(bits)
        if c.get("partner_email"):
            contact += ("""    <p style="margin:10px 0 0; font-size:14px; color:var(--ink-2);">
      %s <a href="mailto:%s" style="font-weight:600; text-decoration:underline;">%s</a>
    </p>
""" % (e(c.get("partner_line", "Partnerships and sponsorships:")),
       e(c["partner_email"]), e(c["partner_email"])))
    body = ""
    if s.get("body"):
        body = """    <p style="margin:0 auto 32px; max-width:560px; font-size:16px; color:var(--ink-2);">
      %s
    </p>
""" % e(s["body"])
    return "\n" + section_open("register", s, "band band--yellow", "REGISTER / CTA") + """  <div class="container container--narrow text-center">
    <span class="kicker">%s</span>
    <h2 class="h2" style="margin-bottom:%s;">%s</h2>
%s    <div class="cta-row">
      %s
    </div>
%s  </div>
</section>
""" % (e(s["kicker"]), "16px" if body else "32px", e(s["headline"]), body,
       cta_link(dict(cfg["cta"], label=cfg["cta"]["label"] + " →"), "btn btn--black btn--lg"), contact)


def countdown(cfg):
    """Thin bar above the nav counting down to the on-sale moment.

    Rendered server-side as a static fallback; script.js replaces the digits
    every second. Hidden entirely once the target has passed, so a stale page
    never shows a negative countdown.
    """
    s = cfg.get("countdown")
    if not s:
        return ""
    todo = ""
    if s.get("todo"):
        todo = "<!-- COUNTDOWN. TODO: %s -->\n" % e(s["todo"])
    return todo + """<div class="countdown" data-countdown="%s" data-ended="%s" hidden>
  <span class="countdown__label">%s</span>
  <span class="countdown__clock" data-countdown-clock></span>
</div>
""" % (e(s["target"]), e(s.get("ended_label", "")), e(s.get("label", "")))


def modal(cfg):
    """Flyer pop-up shown once per session on load.

    Ships hidden with no inline styles so a JS-less browser never sees it;
    script.js reveals it and remembers dismissal in sessionStorage.
    """
    s = cfg.get("modal")
    if not s:
        return ""
    img = ('    <img class="modal__img" src="%s" alt="%s" />\n'
           % (e(s["image"]), e(s.get("alt", "")))) if s.get("image") else ""
    # Same target as the top bar, driven by the same ticker in script.js.
    timer = ""
    cd = cfg.get("countdown")
    if cd and s.get("show_timer", True):
        timer = """      <div class="modal__timer" data-countdown="%s" data-ended="%s" hidden>
        <span class="countdown__label">%s</span>
        <span class="countdown__clock" data-countdown-clock></span>
      </div>
      <p class="modal__when">%s</p>
""" % (e(cd["target"]), e(cd.get("ended_label", "")),
       e(s.get("timer_label", "Drops in")), e(s.get("drop_note", "")))
    return """
<div class="modal" data-modal hidden>
  <div class="modal__backdrop" data-modal-close></div>
  <div class="modal__box" role="dialog" aria-modal="true" aria-label="%s">
    <button class="modal__close" type="button" data-modal-close aria-label="Close">&times;</button>
%s    <div class="modal__body">
      <h2 class="modal__title">%s</h2>
      <p class="modal__text">%s</p>
%s      %s
    </div>
  </div>
</div>
""" % (e(s.get("headline", "")), img, e(s.get("headline", "")), e(s.get("body", "")),
       timer, cta_link(dict(cfg["cta"], label=s.get("cta_label") or cfg["cta"]["label"]),
                       "btn btn--yellow btn--lg"))


def passes(cfg):
    """Weekend pass vs the two day passes, each listing what it covers."""
    s = cfg.get("passes")
    if not s:
        return ""
    items, labelled = [], []
    for p in s.get("items", []):
        events = "\n".join("          <li>%s</li>" % e(x) for x in p.get("events", []))
        note = ('        <p class="pass__note">%s</p>\n' % e(p["note"])) if p.get("note") else ""
        items.append("""      <article class="pass%s">
        <h3 class="pass__name">%s</h3>
        <p class="pass__tag">%s</p>
        <ul class="pass__list">
%s
        </ul>
%s      </article>
""" % (" pass--feature" if p.get("feature") else "", e(p["name"]), e(p.get("tag", "")), events, note))
        # "Weekend Pass" is too wide for a phone tab bar; the tab says "Weekend".
        labelled.append((p.get("tab") or p["name"].replace(" Pass", ""),
                         items[-1], p.get("tab_flag", "")))
    foot = ('    <p class="passes__foot">%s</p>\n' % e(s["note"])) if s.get("note") else ""
    return "\n" + section_open("passes", s, "band", "PASSES") + """  <div class="container">
    <span class="kicker">%s</span>
    <h2 class="h2">%s</h2>
%s%s%s  </div>
</section>
""" % (e(s["kicker"]), e(s["headline"]),
       ('    <p class="lede" style="margin:-12px 0 24px; max-width:720px;">%s</p>\n' % e(s["lede"]))
       if s.get("lede") else "",
       tabs(labelled, "passes", "Passes", "pass-grid"), foot)


def ski_body(s):
    """Inner markup for the mountain tab, including the blue lift-pass callout.

    Gabriel's call Nov 28: the callout belongs with the mountain copy rather
    than loose under the tab bar, where it read as a stray notice for the
    whole section.
    """
    points = "\n".join("        <li>%s</li>" % e(p) for p in s.get("points", []))
    callout = ('        <p class="ski__callout">%s</p>\n' % e(s["callout"])) if s.get("callout") else ""
    lede = ('        <p class="lede lede--tab ski__lede">%s</p>\n' % e(s["lede"])) if s.get("lede") else ""
    return """        <h3 class="tabs__title">%s</h3>
%s        <ul class="ticks">
%s
        </ul>
%s""" % (e(s["headline"]), lede, points, callout)


def lodging_body(s):
    """Inner markup for the lodging tab: rates, the no-deposit line, the hotel."""
    rooms = "\n".join("""          <div class="room">
            <span class="room__name">%s</span>
            <span class="room__rate">%s</span>
            <span class="room__unit">%s</span>
          </div>""" % (e(r["name"]), e(r["rate"]), e(r.get("unit", "")))
                      for r in s.get("rooms", []))
    points = "\n".join("          <li>%s</li>" % e(p) for p in s.get("points", []))
    note = ('        <p class="lodging__note">%s</p>\n' % e(s["note"])) if s.get("note") else ""
    lede = ('        <p class="lede lede--tab">%s</p>\n' % e(s["lede"])) if s.get("lede") else ""
    highlight = ('        <p class="lodging__highlight">%s</p>\n' % e(s["highlight"])) if s.get("highlight") else ""
    media = ""
    if s.get("image"):
        cap = ('          <figcaption class="lodging__caption">%s</figcaption>\n'
               % e(s["caption"])) if s.get("caption") else ""
        media = """        <figure class="lodging__media">
          <img src="%s" alt="%s" loading="lazy" />
%s        </figure>
""" % (e(s["image"]), e(s.get("image_alt", "")), cap)
    return """        <h3 class="tabs__title">%s</h3>
%s        <div class="lodging__grid">
          <div>
            <div class="room-grid">
%s
            </div>
%s            <ul class="ticks ticks--tight">
%s
            </ul>
%s          </div>
%s        </div>
""" % (e(s["headline"]), lede, rooms, highlight, points, note, media)


def stay(cfg):
    """Lodging and the mountain in one tabbed section.

    These were two full-height sections stacked on a phone, roughly 1300px of
    scrolling for two short lists. Tabbed they cost one panel, and from 820px
    up they stack exactly as they did before.
    """
    lod = cfg.get("lodging")
    sk = cfg.get("ski")
    if not lod and not sk:
        return ""
    panels = []
    if lod and not lod.get("hidden"):
        panels.append((lod.get("tab", "Lodging"), lodging_body(lod)))
    if sk and not sk.get("hidden"):
        panels.append((sk.get("tab", "On the mountain"), ski_body(sk)))
    head = lod or sk
    return "\n" + section_open("lodging", head, "band", "LODGING + MOUNTAIN") + """  <div class="container">
    <span class="kicker">%s</span>
    <h2 class="h2">%s</h2>
%s  </div>
</section>
""" % (e(head.get("kicker", "")), e(head.get("section_headline", "Where you stay, where you ride.")),
       tabs(panels, "stay", "Lodging and the mountain", "stay-grid", always=True))


def faq(cfg):
    """Answers as an accordion, so eight questions cost one screen, not eight.

    Native <details>, so it works with JS off and the browser handles the
    open/close state. Nothing here is new information: it is the detail that
    was scattered through the passes, lodging and mountain copy, in the words
    people actually ask it in.
    """
    s = cfg.get("faq")
    if not s:
        return ""
    items = "\n".join("""      <details class="faq__item">
        <summary class="faq__q">%s</summary>
        <div class="faq__a">%s</div>
      </details>""" % (e(q["q"]), "\n".join("<p>%s</p>" % e(x) for x in q["a"]))
                       for q in s.get("items", []))
    return "\n" + section_open("faq", s, "band band--cream", "FAQ") + """  <div class="container container--narrow">
    <span class="kicker">%s</span>
    <h2 class="h2">%s</h2>
    <div class="faq">
%s
    </div>
  </div>
</section>
""" % (e(s.get("kicker", "FAQ")), e(s["headline"]), items)


def stickybar(cfg):
    """Bottom CTA bar on phones, revealed once the hero's own button is gone.

    The page is a decision, and the button for it was previously only at the
    top and the very bottom. Hidden above 820px: desktop keeps the nav button
    in view the whole way down and does not need it.

    Black with a yellow button, matching the jump bar at the top of the
    screen. As a solid yellow slab it read as a different design to the rest
    of the chrome, and it spent the brand colour on a background rather than
    on the thing being asked for.
    """
    cta = cfg["cta"]
    return """
<!-- STICKY MOBILE CTA -->
<div class="stickybar" data-stickybar hidden>
  <span class="stickybar__note">%s</span>
  %s
</div>
""" % (e(cfg.get("hero", {}).get("eyebrow", "")),
       cta_link(cta, "btn btn--yellow stickybar__btn"))


JUMP_LINKS = ("passes", "lineup", "lodging", "schedule", "gallery", "faq")


def jumpbar(cfg):
    """Fixed strip of section anchors on phones, revealed with the CTA bar.

    Fixed rather than sticky-over-a-wrapper so it is present for the whole
    page instead of appearing and vanishing partway down, and so it shows and
    hides on exactly the same trigger as the bottom bar: the two are one piece
    of chrome, top and bottom.

    The chips are plain anchors, so they work with JS off, with the back
    button and with any deep link. Script.js only adds the highlight.
    """
    chips = []
    for key in JUMP_LINKS:
        sec = cfg.get(key)
        if not sec or sec.get("hidden"):
            continue
        label = (sec.get("section_tab") or sec.get("nav")
                 or sec.get("kicker") or key.title())
        chips.append('    <a class="jumpbar__link" href="#%s">%s</a>' % (key, e(label)))
    if len(chips) < 2:
        return ""
    return """
<!-- JUMP BAR (phones only) -->
<div class="jumpbar" data-jumpbar hidden>
  <div class="jumpbar__bar" role="navigation" aria-label="Jump to a section">
%s
  </div>
</div>
""" % "\n".join(chips)


def render(cfg):
    ver = asset_version()
    parts = [
        head_block(cfg, ver),
        countdown(cfg),
        modal(cfg),
        nav(cfg),
        hero(cfg),
        community(cfg),
        vision(cfg),
        passes(cfg),
        rail_section(cfg, "included", "INCLUDED WITH EVERY TICKET", "band", False, "vip"),
        rail_section(cfg, "vip", "VIP", "band band--dark", True, "vip"),
        lineup(cfg),
        stay(cfg),
        rail_section(cfg, "onsite", "PROVIDED ON SITE (pay-as-you-go)", "band band--cream", False, "cash"),
        schedule(cfg),
        partners(cfg),
        gallery(cfg),
        faq(cfg),
        register(cfg),
        jumpbar(cfg),
        stickybar(cfg),
        '\n<script src="script.js?v=%s"></script>\n</body>\n</html>\n' % ver,
    ]
    return "".join(parts)


def main():
    cfg = json.loads(read("event.json"))
    write("index.html", render(cfg))
    print("index.html written")

    import build_standalone
    build_standalone.main()

    import build_embed
    build_embed.BASE = cfg["site"]["pages_base"]
    build_embed.SCOPE = "#" + cfg["site"]["scope_id"]
    build_embed.LABEL = cfg["nav"]["event_label"]
    rc = build_embed.main()

    import build_webflow_paste
    return rc or build_webflow_paste.main()


if __name__ == "__main__":
    sys.exit(main())
