# Session log

Newest at the bottom. One entry per working session: date, who (Dante plus which assistant), what changed, what was left open.

## Before this repo (late October to early November 2026)

Dante and a Claude session worked through resume versions, the ArtStation structure and captions (RSC, Body of Mine, City of Apparition), a personal knowledge base, and job-search tooling. A portfolio reviewer then asked for a fabrication-only, cover-first site, which led to this repo. See `RELATED_WORK.md`.

## 2026-11-04, Dante with Claude (Claude Code desktop app)

Built the whole site in one long session.

- Created the repo: `build.py`, templates, `site.css`, `site.js`, `preview.bat`, `requirements.txt`, Pages workflow, `CNAME`, README. Seeded five fabrication projects from Dante's ArtStation images (Remmick, Bloodhound with a hover GIF, Cashout Station, Six Bullets, ARC Wasp) and three drafts without photos (LEGO Knight, Galactic PLINKO, Emma Frost).
- Dante created `github.com/alighieri2000/dkb-portfolio-site`, pushed, made it public, and deployed. Domain DNS left with the GoDaddy account holder.
- Added the studio (`studio.py`, `studio.bat`): project list, editor, uploads, cover and hover selection, build, preview, publish.
- Polish round: header and intro above the gallery, project pages with gallery left and sticky spec sheet right (`summary:` and `links:` front matter).
- Scraped the old Webflow site into `webflow-archive/` and converted its eleven project pages into `content/techart/` as a second section with `@youtube` embeds and trailer-frame covers; rewrote them in first person by hand.
- Dante's feedback: titles back onto the covers, smaller margins, full and half tile sizes. Implemented the 2:1 and 1:1 grid, `size: half`, overlaid labels, tight gutters, and a size select in the studio.
- Dante parked tech art: section moved to `parked_sections`, nav hides section links when only one section exists. Live site is fabrication only.
- Dante hit a build failure on a second computer (`D:\Github\dkb-portfolio-site`, Python without Markdown and Pillow). Added `ensure_packages()` to `build.py`, a startup import in `studio.py`, a hint on the studio's failure page, and a README note. Tested from a bare venv. Pushed as `aa8cb02`.
- Wrote this `ai/` folder so the work can continue in another assistant.

Open at the end of the session: photos for the three drafts; real write-ups for Cashout Station and Remmick; cleaner covers for Cashout and ARC Wasp; order tie between Bloodhound and Cashout (both 3); domain cutover after DNS; tech art parked for a possible separate site.

## 2026-11-05 to 11-09, Dante with other Claude sessions (forks of the 11-04 session) and the studio

Known from the git history and the files, not from a log: the domain went live; Dante added hover videos for Emma Frost and Remmick, new covers, and renamed the titles (Self-Illuminating Diamonds, Smoking Wearable Wound Prop, Cyberpunk Deer Mask and Costume); Cashout Station and Six Bullets were set back to drafts. A session added the studio's Cover framing panel (`focus:` key), dark-mode colours in the CSS, the git-ignored `source-media/` folder, a first re-encode of the Emma Frost clip, a link field that accepts plain addresses, and a fix for images that sit directly above a line of text (`IMG_MD` in `build.py`). Commits dc42f42, e8f4ab0, c2a5573.

## 2026-11-10, Dante with Claude (Claude Code desktop app)

- Dante: the Emma Frost and Remmick hover videos do not play on mobile; the Bloodhound GIF does. Both files were H.264 and the host answers range requests, so the likely causes were size (Remmick was 14.5 MB with an audio track) and phones that block autoplay. Re-encoded both with the ffmpeg bundled in the `imageio-ffmpeg` Python package (silent, High profile level 4.0, yuv420p, 960 or 1280 wide, CRF 26, 2 Mbps cap, faststart): Remmick 2.6 MB, Emma Frost 1.3 MB. Originals kept in `source-media/`.
- `site.js` rewritten for covers: on touch screens a clip starts loading one screen before it is visible; the clip is shown only on the video's `playing` event so a stalled video never covers the still; a refused `play()` is retried on the first tap, click or key press. Desktop hover path unchanged.
- Dante: "can you make it so i can insert the videos into the pages too?" `![caption](clip.mp4)` (mp4, webm, gif) in a write-up now renders a `<figure>` with a muted, looping, inline video that keeps its controls and plays while on screen (pauses when scrolled past, stays paused after a manual pause); gifs render as plain images. `mp4_size()` reads the tkhd box so the page reserves the right aspect ratio. The studio's Insert button now works for clips too. README documents both and gives the ffmpeg shrink command.
- Verified in the desktop app's browser pane: phone emulation plays both cover clips once scrolled, the write-up clip plays, pauses and resumes correctly, and the desktop hover path still works. Dante then confirmed on a real phone: "Works now".
- Published together with Dante's pending Bloodhound title change.

Open: whether the Bloodhound GIF should become an MP4; everything listed under HANDOFF's next steps.

## 2026-12-08, Dante with Claude (Claude Code desktop app)

- Dante: "Id also like to consolidate my portfolio site files to my DKB." The site was imported into the private knowledge base repository as a git subtree at `projects/portfolio-site/`, with its full history, alongside the resume, job search and ArtStation staging folders. That folder is now the working copy.
- The knowledge base is private and GitHub Pages needs a public repository, so this repository stays as the one the live site builds from. `studio.py` learned where it is running: standalone it publishes as before; inside the knowledge base it commits only its own folder, sends it here with `git subtree push` (new `deploy` entry in `content/site.json`), and pushes the knowledge base. A rejected push pulls the public changes in and retries; a conflict is aborted and reported. The Live site column reads a fetched copy of this repository's `main`.
- Tested against scratch copies of both repositories before the first real publish (see SITE_INTERNALS, studio.py). No site content changed.
- README has a new section, "Where this folder lives". HANDOFF, SITE_INTERNALS and RELATED_WORK were updated to match.

Open: Dante has not yet retired the old standalone folders; until then, edit from one place.

## 2026-12-14, Dante with Claude (Claude Code desktop app)

- Dante: "Yes, delete them." The old standalone folder on the OneDrive computer was sent to the Recycle Bin after a check that it had no uncommitted work, no stashes, no unpublished commits, the same tree as this repository and the knowledge base copy, and identical `source-media/` files. The knowledge base folder `projects/portfolio-site/` is now the only working copy on that computer.
- No site content or code changed; HANDOFF's "Older copies" line was updated.

Open: the clone on the second computer, if Dante still uses that machine for the site.

## 2026-12-14 (later), Dante with Claude: copy pass

- Dante: "i need copy that isnt confusing (like how i turned 'emma frost' niche reference to 'diamonds')." The rule that came out of it: a title says what the object is and what it does, with no franchise name; the franchise can appear once in the body.
- The photos on most pages are Dante's own process boards with text baked in. The write-ups for Self-Illuminating Diamonds, Smoking Wearable Wound Prop and ARC Raiders Wasp were rewritten from the facts on those boards, with each note placed beside the board it describes. Spec lines were corrected to match the boards (the diamonds are clear PETG printed in single-wall mode, not vacuum formed).
- Hidden pages got plain titles and new copy: Convention Booth Prize Game (`galactic-plinko`), Life-Sized Toy Knight Armor (`lego-knight`), Wearable Life-Size Prop, Built from Flat Panels (`cashout-station`), Six Posable Character Props (`six-bullets`). The first two still need photos.
- Live page titles were left alone, except that Dante approved renaming ARC Raiders Wasp to Articulated Drone Kit. Nothing was published in this session; the three live pages change on Dante's next Publish.

Open: Dante to review the copy, answer the comments left in the pages, and publish.

## 2026-12-14, Dante with Codex: bracelet draft

- Added Resin Costume Bracelet at `content/projects/costume-bracelet/` from the prepared copy, with the supplied photo as its cover and body image.
- Set `draft: true`, order 8, and a half-width tile. Unknown dimensions, timeline, and process details remain omitted with a comment for follow-up.
- Added locally for studio review; not published.

## 2026-12-14, Dante with Codex: cover slideshow option

- Added a Cover animation selector to the project editor, with numbered image selection and separate hold/crossfade duration fields in seconds.
- Slideshow covers crossfade on hover/focus and while visible on touch screens. Existing hover clips remain the default; still images are also selectable. Reduced-motion visitors see the cover.
- Added build/editor regression checks and playback lifecycle checks. Local draft build passes. No project was switched to slideshow automatically, and nothing was published.
