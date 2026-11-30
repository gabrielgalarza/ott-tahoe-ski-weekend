// Tappable programming cards: toggle .is-open
document.querySelectorAll('[data-card]').forEach((card) => {
  card.addEventListener('click', (e) => {
    if (e.target.closest('a')) return;
    if (e.target.closest('.b-rail__nav')) return;
    if (card.hasAttribute('aria-hidden')) return;
    card.classList.toggle('b-is-open');
  });
});

// Carousel rails: continuous auto-scroll that seamlessly loops + arrow nav.
// We duplicate the track contents in JS so once the user (or auto-scroll)
// reaches the end of the original set, we silently jump scroll position
// back to the start of the duplicate set, giving an infinite-loop feel.
document.querySelectorAll('[data-rail]').forEach((rail) => {
  const viewport = rail.querySelector('.b-rail__viewport');
  const track = rail.querySelector('.b-rail__track');
  const prevBtn = rail.querySelector('.b-rail__nav--prev');
  const nextBtn = rail.querySelector('.b-rail__nav--next');
  if (!viewport || !track) return;

  // Clone all cards once to enable seamless looping. Clones are marked
  // aria-hidden so card-click handlers ignore them.
  const originals = Array.from(track.children);
  let originalsWidth = 0; // computed after layout
  originals.forEach((card) => {
    const clone = card.cloneNode(true);
    clone.setAttribute('aria-hidden', 'true');
    clone.setAttribute('tabindex', '-1');
    track.appendChild(clone);
  });

  const measure = () => {
    // Width of one original set (including the gap that follows it)
    const styles = getComputedStyle(track);
    const gap = parseFloat(styles.columnGap || styles.gap || '16') || 0;
    let w = 0;
    originals.forEach((c) => { w += c.offsetWidth + gap; });
    originalsWidth = w;
  };

  const stepSize = () => {
    const card = track.querySelector('.b-card--rail');
    if (!card) return viewport.clientWidth * 0.8;
    const styles = getComputedStyle(track);
    const gap = parseFloat(styles.columnGap || styles.gap || '16') || 0;
    return card.offsetWidth + gap;
  };

  // If scroll position has passed the originals set, wrap silently to
  // the equivalent position within the originals set (no smooth scroll).
  const normalize = () => {
    if (!originalsWidth) return;
    if (viewport.scrollLeft >= originalsWidth) {
      viewport.scrollLeft = viewport.scrollLeft - originalsWidth;
    } else if (viewport.scrollLeft < 0) {
      viewport.scrollLeft = viewport.scrollLeft + originalsWidth;
    }
  };

  let autoTimer = null;
  let hoverPaused = false;

  const tick = () => {
    if (hoverPaused) return;
    viewport.scrollBy({ left: stepSize(), behavior: 'smooth' });
  };

  const startAuto = () => {
    if (autoTimer) return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    autoTimer = setInterval(tick, 4200);
  };

  const stopAuto = () => {
    if (autoTimer) clearInterval(autoTimer);
    autoTimer = null;
  };

  // Wrap after each smooth-scroll completes (~ 600ms is generous)
  let normalizeTimer = null;
  viewport.addEventListener('scroll', () => {
    clearTimeout(normalizeTimer);
    normalizeTimer = setTimeout(normalize, 500);
  }, { passive: true });

  prevBtn?.addEventListener('click', () => {
    viewport.scrollBy({ left: -stepSize(), behavior: 'smooth' });
  });
  nextBtn?.addEventListener('click', () => {
    viewport.scrollBy({ left: stepSize(), behavior: 'smooth' });
  });

  // Pause only while pointer is over the rail; resume on leave.
  // Auto-scroll never stops permanently; it always resumes.
  rail.addEventListener('mouseenter', () => { hoverPaused = true; });
  rail.addEventListener('mouseleave', () => { hoverPaused = false; });

  // Re-measure on resize
  window.addEventListener('resize', () => {
    requestAnimationFrame(measure);
  });

  // Wait for images to settle so widths are accurate
  if (document.readyState === 'complete') {
    measure();
  } else {
    window.addEventListener('load', measure, { once: true });
  }
  // Fallback in case the load event has already fired
  setTimeout(measure, 600);

  // Hold at the first card until the rail is actually on screen. Started on a
  // timer instead, the lineup had already scrolled several DJs along by the
  // time anyone reached it, so the carousel never opened on DJ Puffy.
  if ('IntersectionObserver' in window) {
    const seen = new IntersectionObserver((entries, obs) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        obs.disconnect();
        setTimeout(startAuto, 1800);
      });
    }, { threshold: 0.25 });
    seen.observe(rail);
  } else {
    setTimeout(startAuto, 1800);
  }
});

// Reveal-on-scroll for non-marquee cards (marquee cards animate via the track)
const io = new IntersectionObserver((entries) => {
  entries.forEach((entry) => {
    if (entry.isIntersecting) {
      entry.target.style.opacity = '1';
      entry.target.style.transform = 'translateY(0)';
      io.unobserve(entry.target);
    }
  });
}, { threshold: 0.1 });

document.querySelectorAll('.b-stat').forEach((el) => {
  el.style.opacity = '0';
  el.style.transform = 'translateY(14px)';
  el.style.transition = 'opacity .5s ease, transform .5s ease';
  io.observe(el);
});

// Meta Pixel: Register CTA clicks. The links leave for the ticketing page, so
// this is the only place registration intent is recorded. content_name comes
// from data-register (cta.pixel_name in event.json). There is no Amplitude:
// earlier sites called window.amplitude without ever loading it.
document.querySelectorAll('[data-register]').forEach((el) => {
  el.addEventListener('click', () => {
    if (typeof window.fbq === 'function') {
      const section = el.closest('section');
      window.fbq('track', 'Lead', {
        content_name: el.dataset.register || 'Register',
        content_category: section ? section.id || 'unknown' : 'nav'
      });
    }
  });
});

// Countdown to the on-sale moment. The bar ships hidden with empty digits and
// is only revealed once this runs, so a browser with JS off never sees an
// empty yellow strip, and a stale cached page never shows a negative clock.
document.querySelectorAll('[data-countdown]').forEach((bar) => {
  const clock = bar.querySelector('[data-countdown-clock]');
  const target = Date.parse(bar.dataset.countdown);
  if (!clock || Number.isNaN(target)) return;

  const label = bar.querySelector('.b-countdown__label');
  const endedLabel = bar.dataset.ended || '';

  const pad = (n) => String(n).padStart(2, '0');

  // Declared before tick() runs: the first call is synchronous, and on a page
  // whose target has already passed it reaches clearInterval immediately. A
  // `const timer` below would still be in its temporal dead zone there, and the
  // ReferenceError would kill every script after this block.
  let timer = null;

  const tick = () => {
    const left = target - Date.now();
    if (left <= 0) {
      // Past the target: swap to the ended message, or hide if none given.
      if (endedLabel) {
        if (label) label.textContent = endedLabel;
        clock.textContent = '';
        bar.hidden = false;
      } else {
        bar.hidden = true;
      }
      clearInterval(timer);
      timer = false;
      return;
    }
    const d = Math.floor(left / 86400000);
    const h = Math.floor((left % 86400000) / 3600000);
    const m = Math.floor((left % 3600000) / 60000);
    const s = Math.floor((left % 60000) / 1000);
    clock.textContent = (d > 0 ? d + 'd ' : '') + pad(h) + 'h ' + pad(m) + 'm ' + pad(s) + 's';
    bar.hidden = false;
  };

  tick();
  if (timer !== false) timer = setInterval(tick, 1000);
});

// Flyer pop-up. Shows shortly after load, once per browser session, and never
// on top of a page the visitor arrived at via an in-page anchor. Dismissal is
// remembered in sessionStorage (wrapped: it throws in private mode).
document.querySelectorAll('[data-modal]').forEach((modal) => {
  const KEY = 'ott-modal-seen';
  let seen = false;
  try { seen = sessionStorage.getItem(KEY) === '1'; } catch (err) { seen = false; }
  if (seen || window.location.hash) return;

  let lastFocus = null;

  const close = () => {
    modal.hidden = true;
    document.body.style.overflow = '';
    try { sessionStorage.setItem(KEY, '1'); } catch (err) { /* private mode */ }
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  };

  const open = () => {
    lastFocus = document.activeElement;
    modal.hidden = false;
    document.body.style.overflow = 'hidden';
    const first = modal.querySelector('.b-modal__close');
    if (first) first.focus();
  };

  modal.querySelectorAll('[data-modal-close]').forEach((el) => {
    el.addEventListener('click', close);
  });
  // Taking the CTA counts as answering it.
  modal.querySelectorAll('a[href]').forEach((a) => a.addEventListener('click', close));
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !modal.hidden) close();
  });

  setTimeout(open, 900);
});

// Swipe carousels (passes, schedule days). Arrows move one card at a time and
// disable at the ends, so nothing wraps around: these are ordered options, not
// a looping marquee like the DJ rail.
document.querySelectorAll('[data-swipe]').forEach((swipe) => {
  const viewport = swipe.querySelector('.b-swipe__viewport');
  const track = swipe.querySelector('.b-swipe__track');
  const prev = swipe.querySelector('.b-swipe__nav--prev');
  const next = swipe.querySelector('.b-swipe__nav--next');
  if (!viewport || !track) return;

  const step = () => {
    const first = track.firstElementChild;
    if (!first) return viewport.clientWidth;
    const styles = getComputedStyle(track);
    const gap = parseFloat(styles.columnGap || styles.gap || '12') || 0;
    return first.getBoundingClientRect().width + gap;
  };

  const sync = () => {
    // When the grid takes over at 820px there is nothing left to scroll.
    const scrollable = viewport.scrollWidth - viewport.clientWidth > 2;
    [prev, next].forEach((b) => { if (b) b.hidden = !scrollable; });
    if (!scrollable) return;
    if (prev) prev.disabled = viewport.scrollLeft <= 2;
    if (next) next.disabled = viewport.scrollLeft >= viewport.scrollWidth - viewport.clientWidth - 2;
  };

  prev?.addEventListener('click', () => viewport.scrollBy({ left: -step(), behavior: 'smooth' }));
  next?.addEventListener('click', () => viewport.scrollBy({ left: step(), behavior: 'smooth' }));
  viewport.addEventListener('scroll', sync, { passive: true });
  window.addEventListener('resize', () => requestAnimationFrame(sync));
  sync();
  setTimeout(sync, 400);
});

// Tabs (passes, schedule days, lodging + mountain). The markup ships with every
// panel visible; the data-tabs-ready attribute set here is what lets the CSS
// hide the inactive ones, so a visitor with JS off still reads the whole page
// instead of only the first tab.
document.querySelectorAll('[data-tabs]').forEach((group) => {
  const bar = group.querySelector('.b-tabs__bar');
  const tabs = Array.from(group.querySelectorAll('.b-tabs__tab'));
  const panels = Array.from(group.querySelectorAll('.b-tabs__panel'));
  if (!bar || tabs.length < 2 || tabs.length !== panels.length) return;

  const select = (i) => {
    tabs.forEach((t, n) => {
      t.classList.toggle('b-is-active', n === i);
      t.setAttribute('aria-selected', n === i ? 'true' : 'false');
    });
    panels.forEach((p, n) => p.classList.toggle('b-is-active', n === i));
  };

  tabs.forEach((tab, i) => {
    tab.addEventListener('click', () => select(i));
    // Left/right arrows move between tabs, which is what a tablist should do.
    tab.addEventListener('keydown', (e) => {
      if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
      e.preventDefault();
      const next = (i + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length;
      select(next);
      tabs[next].focus();
    });
  });

  select(0);
  group.setAttribute('data-tabs-ready', '');
});

// Sticky CTA bar on phones. Hidden while the hero is on screen, because the
// hero has its own button and two at once is just noise; shown from the moment
// the hero scrolls away so the decision is never more than one tap off.
// Both bars appear and disappear together, on the same two landmarks: they
// are off while the hero is on screen, and off again once the closing
// section is, where the page's own button is right there and a second one
// stacked under it just reads as a mistake.
(() => {
  const bars = document.querySelectorAll('[data-stickybar], [data-jumpbar]');
  const hero = document.querySelector('.b-hero');
  if (!bars.length || !hero || !('IntersectionObserver' in window)) return;
  const ends = [hero, document.getElementById('register')].filter(Boolean);
  const showing = new Map();
  const watcher = new IntersectionObserver((entries) => {
    entries.forEach((entry) => showing.set(entry.target, entry.isIntersecting));
    const atAnEnd = ends.some((el) => showing.get(el));
    bars.forEach((bar) => { bar.hidden = atAnEnd; });
  }, { threshold: 0 });
  ends.forEach((el) => watcher.observe(el));
})();

// Jump bar: highlight the chip for whatever section you are currently in.
// The jumping itself is plain anchors plus scroll-margin-top, so this is
// only the highlight and it can fail without breaking navigation.
document.querySelectorAll('[data-jumpbar]').forEach((group) => {
  const bar = group.querySelector('.b-jumpbar__bar');
  const links = Array.from(group.querySelectorAll('.b-jumpbar__link'));
  if (!bar || links.length < 2) return;

  const targets = links
    .map((a) => ({ link: a, el: document.getElementById(a.getAttribute('href').slice(1)) }))
    .filter((t) => t.el);
  if (!targets.length) return;

  const keepChipInView = (el) => {
    const b = bar.getBoundingClientRect();
    const e = el.getBoundingClientRect();
    if (e.left < b.left) bar.scrollLeft += e.left - b.left - 12;
    else if (e.right > b.right) bar.scrollLeft += e.right - b.right + 12;
  };

  let current = null;
  const sync = () => {
    // Deliberately runs while the bar is still hidden, so it is already
    // showing the right chip at the moment it is revealed.
    const line = (bar.getBoundingClientRect().bottom || 56) + 4;
    let found = targets[0];
    targets.forEach((t) => {
      if (t.el.getBoundingClientRect().top <= line) found = t;
    });
    if (found === current) return;
    current = found;
    targets.forEach((t) => t.link.classList.toggle('b-is-active', t === found));
    if (bar.offsetParent !== null) keepChipInView(found.link);
  };

  let queued = false;
  window.addEventListener('scroll', () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; sync(); });
  }, { passive: true });
  window.addEventListener('resize', sync);
  // The reveal flips [hidden] on the wrapper; re-run so the strip scrolls the
  // live chip into view the first time anyone sees it.
  if ('MutationObserver' in window) {
    new MutationObserver(() => { current = null; sync(); })
      .observe(group, { attributes: true, attributeFilter: ['hidden'] });
  }
  sync();
});
