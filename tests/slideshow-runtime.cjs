const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(require('node:path').join(__dirname, '../assets/site.js'), 'utf8');

async function check(hover) {
  const events = {}, docEvents = {}, timers = new Map(), classes = new Set();
  let id = 0, observe, reducedChange;
  const reduced = {matches: false, addEventListener: (_, fn) => reducedChange = fn};
  const slides = [0, 1].map(i => ({dataset: {src: `${i}.webp`, srcset: `${i}.webp 100w`}, style: {}, decode: () => Promise.resolve(), offsetWidth: 100}));
  const box = {dataset: {hold: '2', fade: '0.5'}, querySelectorAll: () => slides};
  const still = {getAttribute: () => '0.webp'}; // the cover picture is also the first slide
  const cover = {querySelector: q => q === '.still' ? still : box, addEventListener: (e, f) => events[e] = f,
    classList: {add: c => classes.add(c), remove: c => classes.delete(c)}};
  const doc = {hidden: false, querySelector: () => null, querySelectorAll: q => q === '.cover.has-slideshow' ? [cover] : [], addEventListener: (e, f) => docEvents[e] = f};
  const IO = function(fn) { observe = fn; this.observe = () => {}; };
  vm.runInNewContext(source, {window: {matchMedia: q => q.includes('reduced') ? reduced : {matches: hover}, IntersectionObserver: IO},
    document: doc, IntersectionObserver: IO, setTimeout: (fn, ms) => {timers.set(++id, {fn, ms}); return id;}, clearTimeout: n => timers.delete(n)});
  const flush = async () => { await Promise.resolve(); await Promise.resolve(); await Promise.resolve(); };
  const tick = async ms => { const [key, timer] = timers.entries().next().value; assert.equal(timer.ms, ms); timers.delete(key); timer.fn(); await flush(); };
  if (hover) events.pointerenter(); else observe([{intersectionRatio: 0.8}]);
  await flush();
  assert(classes.has('sliding'));
  assert.equal(slides[0].style.opacity, 1);
  await tick(hover ? 0 : 2000); // a mouse skips the hold on the cover picture; a touch screen keeps it
  assert.equal(slides[1].style.transition, 'opacity 500ms linear');
  assert.equal(slides[0].style.opacity, 1); // Outgoing remains opaque during fade.
  await tick(500);
  assert.equal(slides[0].style.opacity, 0);
  await tick(2000); await tick(500); // Loops back to the first image.
  assert.equal(slides[0].style.opacity, 1);
  if (hover) events.pointerleave(); else observe([{intersectionRatio: 0}]);
  assert(!classes.has('sliding')); assert.equal(timers.size, 0);
  events.focus(); await flush(); assert(classes.has('sliding'));
  doc.hidden = true; docEvents.visibilitychange(); assert.equal(timers.size, 0);
  doc.hidden = false; docEvents.visibilitychange(); await flush(); assert(classes.has('sliding'));
  reduced.matches = true; reducedChange(); assert(!classes.has('sliding')); assert.equal(timers.size, 0);
}
(async () => { await check(true); await check(false); console.log('Passed desktop, touch, timing, looping, stop/restart, hidden tab, and reduced-motion checks.'); })().catch(e => { console.error(e); process.exitCode = 1; });
