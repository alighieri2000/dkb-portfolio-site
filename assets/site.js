// Cover slideshows keep the outgoing image opaque while the incoming image fades over it.
(function () {
  var reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
  var hover = window.matchMedia('(hover: hover)').matches;
  document.querySelectorAll('.cover.has-slideshow').forEach(function (cover) {
    var box = cover.querySelector('.slideshow'), slides = Array.from(box.querySelectorAll('.slide'));
    var hold = Number(box.dataset.hold) * 1000, fade = Number(box.dataset.fade) * 1000;
    var timer, run = 0, active = false, visible = false, inside = false, focused = false, spot = false;
    // Is the first slide the same picture that is already showing as the cover?
    var still = cover.querySelector('.still');
    var firstIsCover = !!(still && still.getAttribute && slides.length > 1 && slides[0].dataset.src === still.getAttribute('src'));
    function ready(img) {
      if (img.dataset.src) {
        img.loading = 'eager';
        img.srcset = img.dataset.srcset; img.src = img.dataset.src;
        delete img.dataset.src; delete img.dataset.srcset;
      }
      return img.decode().then(function () { return true; }, function () { return false; });
    }
    function stop() {
      active = false; run++; clearTimeout(timer); cover.classList.remove('sliding');
      slides.forEach(function (img) { img.style.transition = 'none'; img.style.opacity = 0; });
    }
    async function start() {
      if (active) return;
      active = true;
      var token = ++run, current = -1;
      for (var i = 0; i < slides.length; i++) {
        var ok = await ready(slides[i]);
        if (token !== run) return;
        if (ok) { current = i; break; }
      }
      if (current < 0) { stop(); return; }
      slides[current].style.opacity = 1; slides[current].style.zIndex = 0;
      cover.classList.add('sliding');
      async function next() {
        var target = -1;
        for (var offset = 1; offset < slides.length; offset++) {
          var index = (current + offset) % slides.length;
          var loaded = await ready(slides[index]);
          if (token !== run) return;
          if (loaded) { target = index; break; }
        }
        if (target < 0) return;
        var incoming = slides[target], outgoing = slides[current];
        incoming.style.transition = 'none'; incoming.style.opacity = 0; incoming.style.zIndex = 1;
        outgoing.style.zIndex = 0;
        void incoming.offsetWidth;
        incoming.style.transition = 'opacity ' + fade + 'ms linear'; incoming.style.opacity = 1;
        timer = setTimeout(function () {
          if (token !== run) return;
          outgoing.style.transition = 'none'; outgoing.style.opacity = 0;
          incoming.style.zIndex = 0; current = target;
          timer = setTimeout(next, hold);
        }, fade);
      }
      // With a mouse, the visitor was already looking at the cover when the slideshow began, so
      // holding on that same picture is dead time: begin the change to the next one at once. A
      // touch screen starts the slideshow as the cover scrolls into view, so there it keeps its hold.
      timer = setTimeout(next, hover && firstIsCover && current === 0 ? 0 : hold);
    }
    function sync() {
      if (!reduced.matches && !document.hidden && (hover ? inside || focused || spot : visible || focused)) start();
      else stop();
    }
    cover.addEventListener('spot', function (e) { spot = !!e.detail; sync(); });   // its turn in auto-play, below
    cover.addEventListener('pointerenter', function () { inside = true; sync(); });
    cover.addEventListener('pointerleave', function () { inside = false; sync(); });
    cover.addEventListener('focus', function () { focused = true; sync(); });
    cover.addEventListener('blur', function () { focused = false; sync(); });
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (entries) {
        visible = entries[0].intersectionRatio >= 0.6;
        // fetch the second picture once the cover shows at all, so the first change is not kept waiting
        if (entries[0].intersectionRatio > 0 && slides[1]) ready(slides[1]);
        sync();
      }, {threshold: [0, 0.6, 1]}).observe(cover);
    }
    document.addEventListener('visibilitychange', sync);
    reduced.addEventListener('change', sync);
  });
})();

// Covers: play the hover clip (video or gif) on hover; on touch screens, play whichever cover
// is mostly on screen. Clips load only when first needed, so the page stays light.
(function () {
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var covers = Array.prototype.slice.call(document.querySelectorAll(".cover.has-motion"));
  if (!covers.length || reduce) return;

  function motionOf(cover) { return cover.querySelector(".motion"); }

  // Move the clip's address into place the first time it is needed. `preload` says whether the
  // browser should start fetching right away ("auto") or wait for play() ("none").
  function load(m, preload) {
    if (m.dataset.src) {
      m.src = m.dataset.src; delete m.dataset.src;
      if (m.tagName === "VIDEO") {
        m.muted = true; m.playsInline = true;
        if (preload) m.preload = preload;
        m.load();
      }
    }
  }

  // Covers whose video refused to start on its own (iPhone Low Power Mode, "Auto-Play Video
  // Previews" turned off, some Android data savers). The first tap on the page counts as
  // permission, so they are retried then.
  var blocked = [];

  function play(cover) {
    var m = motionOf(cover); load(m);
    cover.dataset.wants = "1";
    if (m.tagName !== "VIDEO") { cover.classList.add("playing"); return; }
    var p = m.play();
    if (p && p.catch) p.catch(function () { if (blocked.indexOf(cover) < 0) blocked.push(cover); });
  }

  function stop(cover) {
    var m = motionOf(cover);
    delete cover.dataset.wants;
    cover.classList.remove("playing");
    if (m.tagName === "VIDEO") m.pause();
  }

  covers.forEach(function (c) {
    var m = motionOf(c);
    if (m.tagName !== "VIDEO") return;
    // Reveal the clip only once frames are actually arriving, so a slow or refused video never
    // hides the still behind an empty box.
    m.addEventListener("playing", function () { if (c.dataset.wants) c.classList.add("playing"); });
    m.addEventListener("waiting", function () { c.classList.remove("playing"); });
    m.addEventListener("pause", function () { c.classList.remove("playing"); });
  });

  function retryBlocked() {
    if (!blocked.length) return;
    blocked.splice(0).forEach(function (c) { if (c.dataset.wants) play(c); });
  }
  ["touchend", "pointerup", "keydown"].forEach(function (ev) {
    document.addEventListener(ev, retryBlocked, { passive: true });
  });

  var canHover = window.matchMedia("(hover: hover)").matches;
  if (canHover) {
    covers.forEach(function (c) {
      c.addEventListener("pointerenter", function () { play(c); });
      c.addEventListener("pointerleave", function () { stop(c); });
      c.addEventListener("focus", function () { play(c); });
      c.addEventListener("blur", function () { stop(c); });
      // its turn in auto-play (below); a cover the visitor is on keeps playing when the turn ends
      c.addEventListener("spot", function (e) {
        if (e.detail) play(c);
        else if (!c.matches(":hover") && document.activeElement !== c) stop(c);
      });
    });
  } else if ("IntersectionObserver" in window) {
    // Start fetching a clip while its cover is still a screen away, so it is buffered by the time
    // it scrolls into view; play at 60% visible, pause when it leaves.
    var warm = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { load(motionOf(e.target), "auto"); warm.unobserve(e.target); }
      });
    }, { rootMargin: "100% 0px" });
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { e.intersectionRatio >= 0.6 ? play(e.target) : stop(e.target); });
    }, { threshold: [0, 0.6, 1] });
    covers.forEach(function (c) { warm.observe(c); io.observe(c); });
  }
})();

// Auto-play, off unless the studio's "Play covers by themselves" box is ticked (the build then
// marks the gallery with data-autoplay). On a computer, the covers on screen take turns: one plays
// its clip or slideshow, then the next. Putting the mouse on any cover hands control back to the
// visitor, and the turns pick up again once the mouse leaves. Touch screens are left alone, since
// they already play whichever cover is on screen.
(function () {
  var grid = document.querySelector(".covers[data-autoplay]");
  if (!grid || !("IntersectionObserver" in window) || !window.matchMedia("(hover: hover)").matches) return;
  var reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  var covers = Array.prototype.slice.call(grid.querySelectorAll(".cover.has-motion, .cover.has-slideshow"));
  if (!covers.length) return;
  var seen = [], current = null, last = -1, timer = null, hovering = false;

  function spot(cover, on) { cover.dispatchEvent(new CustomEvent("spot", { detail: on })); }
  // How long a cover keeps its turn: a slideshow gets one pass through its pictures, a clip 5 seconds.
  function turn(cover) {
    var box = cover.querySelector(".slideshow");
    if (!box) return 5000;
    var each = (Number(box.dataset.hold) + Number(box.dataset.fade)) * 1000;
    return Math.max(3000, Math.min(9000, each * box.querySelectorAll(".slide").length));
  }
  function step() {
    clearTimeout(timer); timer = null;
    var next = null;
    if (!hovering && !document.hidden && !reduced.matches) {
      for (var n = 1; n <= covers.length && !next; n++) {
        var i = (last + n) % covers.length;
        if (seen.indexOf(covers[i]) >= 0) { next = covers[i]; last = i; }
      }
    }
    if (next !== current) {
      if (current) spot(current, false);
      current = next;
      if (current) spot(current, true);
    }
    if (current) timer = setTimeout(step, turn(current));
  }
  function wake() { if (!current && !timer) timer = setTimeout(step, 700); }

  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) {
      var at = seen.indexOf(e.target);
      if (e.intersectionRatio >= 0.6) { if (at < 0) seen.push(e.target); }
      else if (at >= 0) seen.splice(at, 1);
    });
    if (current && seen.indexOf(current) < 0) step(); else wake();
  }, { threshold: [0, 0.6, 1] });
  covers.forEach(function (c) { io.observe(c); });
  Array.prototype.forEach.call(grid.querySelectorAll(".cover"), function (c) {
    c.addEventListener("pointerenter", function () { hovering = true; step(); });
    c.addEventListener("pointerleave", function () { hovering = false; wake(); });
  });
  document.addEventListener("visibilitychange", function () { document.hidden ? step() : wake(); });
  reduced.addEventListener("change", function () { reduced.matches ? step() : wake(); });
})();

// Clips inside a write-up: play silently while on screen, pause when scrolled past. The
// controls stay available for sound or scrubbing, and a clip someone pauses by hand stays paused.
(function () {
  var clips = Array.prototype.slice.call(document.querySelectorAll(".gallery video.clip"));
  if (!clips.length || !("IntersectionObserver" in window)) return;
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  clips.forEach(function (v) {
    v.muted = true; v.playsInline = true;
    v.addEventListener("pause", function () { if (!v.dataset.auto) v.dataset.manual = "1"; delete v.dataset.auto; });
    v.addEventListener("play", function () { if (!v.dataset.auto) delete v.dataset.manual; delete v.dataset.auto; });
  });

  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) {
      var v = e.target;
      if (v.dataset.manual) return;
      if (e.intersectionRatio >= 0.5) {
        if (v.paused) { v.dataset.auto = "1"; var p = v.play(); if (p && p.catch) p.catch(function () { delete v.dataset.auto; }); }
      } else if (!v.paused) {
        v.dataset.auto = "1"; v.pause();
      }
    });
  }, { threshold: [0, 0.5, 1] });
  clips.forEach(function (v) { io.observe(v); });
})();

// Email: written as text so it survives bots and link-blocking; click copies it.
(function () {
  document.querySelectorAll(".email").forEach(function (el) {
    el.style.cursor = "copy";
    el.title = "Click to copy";
    el.addEventListener("click", function () {
      var v = el.dataset.email;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(v).then(function () { el.textContent = "Copied"; setTimeout(function () { el.textContent = v; }, 1200); });
      }
    });
  });
})();
