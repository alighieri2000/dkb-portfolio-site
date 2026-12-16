"""
build.py: turns content/ into a static website in site/.

    python build.py            # build the published projects
    python build.py --drafts   # also include projects marked draft: true
    python build.py --serve    # build, then open a local preview at http://localhost:8000

content/site.json lists the sections. Each section is a folder of projects (content/projects/,
content/techart/) and gets its own gallery page; the first section is the home page. Each project
is a folder with a project.md (a few "key: value" lines between --- markers, then the write-up in
Markdown) plus its images. See README.md.
"""
import hashlib, html, json, math, re, shutil, sys, webbrowser
from pathlib import Path


def ensure_packages():
    """First run on a new computer: install Pillow and Markdown for this Python if they are missing."""
    import importlib, importlib.util, subprocess
    missing = [pkg for mod, pkg in (("PIL", "pillow>=10"), ("markdown", "markdown>=3.5")) if importlib.util.find_spec(mod) is None]
    if not missing:
        return
    print("Installing " + " and ".join(p.split(">=")[0] for p in missing) + " for this Python (first run on this computer)...", flush=True)
    r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *missing])
    if r.returncode != 0:
        sys.exit("Could not install the packages this site needs. In a terminal in this folder, run:" + chr(10) +
                 f"    \"{sys.executable}\" -m pip install -r requirements.txt")
    importlib.invalidate_caches()


ensure_packages()
import markdown  # noqa: E402
from PIL import Image, ImageOps  # noqa: E402

ROOT = Path(__file__).parent
CONTENT, SITE, TPL = ROOT / "content", ROOT / "site", ROOT / "templates"
COVER_WIDTHS, BODY_WIDTHS = (2400, 1200), (1800, 900)
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}
MOTION_EXT = {".mp4": "video", ".webm": "video", ".gif": "gif"}


# ----------------------------------------------------------------- content
def read_project(folder):
    text = (folder / "project.md").read_text(encoding="utf-8")
    meta, body = {}, text
    if text.startswith("---"):
        _, fm, body = text.split("---", 2)
        for line in fm.strip().splitlines():
            if ":" in line and not line.lstrip().startswith("#"):
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    meta["slug"] = folder.name
    meta["draft"] = meta.get("draft", "").lower() in ("true", "yes", "1")
    meta["order"] = int(meta.get("order", 999) or 999)
    meta.setdefault("title", folder.name.replace("-", " ").title())
    return meta, body.strip()


def find(folder, stem, exts):
    for ext in exts:
        p = folder / f"{stem}{ext}"
        if p.exists():
            return p
    return None


def slideshow_settings(meta, folder):
    try:
        names = json.loads(meta.get("slides", "[]"))
    except (ValueError, TypeError):
        names = []
    paths = []
    for name in names if isinstance(names, list) else []:
        if (isinstance(name, str) and Path(name).name == name
                and Path(name).suffix.lower() in IMG_EXT and (folder / name).is_file()
                and folder / name not in paths):
            paths.append(folder / name)
    def seconds(key, default, minimum):
        try:
            value = float(meta.get(key, default))
            return max(minimum, min(60, value)) if math.isfinite(value) else default
        except (ValueError, TypeError):
            return default
    return paths, seconds("slide_hold", 3, 0.1), seconds("slide_fade", 1, 0)


# ----------------------------------------------------------------- images
def variants(src, out_dir, widths):
    """Resized WebP copies of src in out_dir; returns [(width, filename)] largest first and the
    source aspect ratio. Skips work when the copy is newer than the source."""
    out_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)
        w, h = im.size
        made = []
        for target in sorted(widths, reverse=True):
            width = min(target, w)
            dest = out_dir / f"{src.stem}-{width}.webp"
            if not dest.exists() or dest.stat().st_mtime < src.stat().st_mtime:
                copy = im.convert("RGB") if im.mode not in ("RGB", "RGBA") else im
                if width < w:
                    copy = copy.resize((width, round(h * width / w)), Image.LANCZOS)
                copy.save(dest, "WEBP", quality=84, method=4)
            if not made or made[-1][0] != width:
                made.append((width, dest.name))
    return made, f"{w} / {h}"


MAX_ZOOM = 4.0
FOCUS = re.compile(r"^\s*(\d{1,3}(?:\.\d+)?)%?\s+(\d{1,3}(?:\.\d+)?)%?\s*$")


def framing_settings(meta, folder):
    """`framing: {"cover.jpg": [30, 50, 1.4]}` in project.md frames each gallery file on its own:
    the cover, every slideshow image and the hover clip. The first two numbers are the point of
    the picture that stays in view (percent across, percent down) and the third is the scale,
    where 1 just fills the frame. Returns {file name: (x, y, scale)} with bad entries dropped."""
    try:
        raw = json.loads(meta.get("framing", "{}"))
    except (ValueError, TypeError):
        raw = {}
    out = {}
    for name, value in (raw.items() if isinstance(raw, dict) else []):
        if not (Path(name).name == name and Path(name).suffix.lower() in IMG_EXT | MOTION_EXT.keys()
                and (folder / name).is_file() and isinstance(value, list) and len(value) == 3):
            continue
        try:
            x, y, zoom = (float(v) for v in value)
        except (ValueError, TypeError):
            continue
        if all(math.isfinite(v) for v in (x, y, zoom)):
            out[name] = (max(0.0, min(100.0, x)), max(0.0, min(100.0, y)), max(1.0, min(MAX_ZOOM, zoom)))
    return out


def frame_of(meta, framing, name):
    """(x, y, scale) for one file: its own `framing:` entry, else the project-wide `focus: 50% 30%`
    line at scale 1, else centered."""
    if name in framing:
        return framing[name]
    m = FOCUS.match(meta.get("focus", ""))
    x, y = (max(0.0, min(100.0, float(v))) for v in m.groups()) if m else (50.0, 50.0)
    return (x, y, 1.0)


# Gallery rows are six units wide: a third takes two (three to a row), a half takes three (two to
# a row), and a full cover takes the whole row.
UNITS = {"third": 2, "half": 3, "full": 6}
DESK_VW = {"third": 34, "half": 50, "full": 100}


def cover_size(meta):
    """The size chosen for a project's cover: third, half, or full when nothing else is set."""
    value = str(meta.get("size", "")).strip().lower()
    if value == "third":
        return "third"
    return "half" if value in ("half", "square", "small") else "full"


def pack_rows(sizes):
    """Lay covers out in rows without gaps. A row takes covers in order while they fit in six
    units. A row that ends up short shares its width evenly instead: two thirds become halves, and
    a cover left alone takes the whole row. Returns the rows, each a list of the sizes drawn."""
    rows, row = [], []

    def close():
        if row:
            fits = sum(UNITS[s] for s in row) == 6
            rows.append(list(row) if fits else [{1: "full", 2: "half", 3: "third"}[len(row)]] * len(row))
            row.clear()

    for size in sizes:
        if sum(UNITS[s] for s in row) + UNITS[size] > 6:
            close()
        row.append(size)
    close()
    return rows


def frame_css(frame):
    """Inline CSS for a frame: the crop point, and for a scale above 1 the zoom (site.css reads --z)
    growing out of that same point, so the point stays where it is at every frame shape."""
    x, y, zoom = frame
    css = [f"object-position:{x:g}% {y:g}%"] if (x, y) != (50.0, 50.0) else []
    if zoom != 1.0:
        css.append(f"transform-origin:{x:g}% {y:g}%;--z:{zoom:g}")
    return ";".join(css)


def picture(made, ratio, rel, alt="", cls="", eager=False, sizes="100vw", css=""):
    srcset = ", ".join(f"{rel}/{name} {w}w" for w, name in made)
    return (f'<img class="{cls}" src="{rel}/{made[-1][1]}" srcset="{srcset}" sizes="{sizes}" '
            f'alt="{html.escape(alt)}" style="aspect-ratio:{ratio}{";" + css if css else ""}" '
            f'loading="{"eager" if eager else "lazy"}" decoding="async">')


IMG_TAG = re.compile(r'<img\b[^>]*>')
IMG_PARA = re.compile(r'<p>((?:\s*<img\b[^>]*>\s*)+)</p>')
IMG_MD = re.compile(r'(?:!\[[^\]]*\]\([^)]+\)[ \t]*)+')
YT_LINE = re.compile(r"<p>\s*@youtube\s+([A-Za-z0-9_-]{6,})\s*</p>")
NOTE = re.compile(r"<!--.*?-->", re.S)  # a note left in a write-up; never published


def attr(tag, name):
    m = re.search(rf'{name}="([^"]*)"', tag)
    return html.unescape(m.group(1)) if m else ""


def mp4_size(path):
    """Width and height of the first video track in an MP4 (from its tkhd box), or None. Lets the
    page reserve the right space for a clip before it loads."""
    import struct
    try:
        buf = path.read_bytes()
    except OSError:
        return None

    def boxes(start, end):
        pos = start
        while pos + 8 <= end:
            size, typ = struct.unpack(">I4s", buf[pos:pos + 8])
            hdr = 8
            if size == 1:
                size = struct.unpack(">Q", buf[pos + 8:pos + 16])[0]
                hdr = 16
            elif size == 0:
                size = end - pos
            if size < hdr:
                return
            yield typ, pos + hdr, pos + size
            pos += size

    for typ, body, end in boxes(0, len(buf)):
        if typ != b"moov":
            continue
        for t2, b2, e2 in boxes(body, end):
            if t2 != b"trak":
                continue
            for t3, b3, e3 in boxes(b2, e2):
                if t3 == b"tkhd" and e3 - b3 >= 84:
                    off = b3 + (88 if buf[b3] == 1 else 76)
                    w, h = struct.unpack(">II", buf[off:off + 8])
                    if w >> 16 and h >> 16:
                        return w >> 16, h >> 16
    return None


def render_body(md_text, folder, out_dir):
    # Images only get processed when they stand alone, so split them from any text touching them:
    # without a blank line between, Markdown would merge the two and the picture would not load.
    md_text = NOTE.sub("", md_text)
    md_text = IMG_MD.sub(lambda m: "\n\n" + m.group(0).strip() + "\n\n", md_text)
    rendered = markdown.markdown(md_text, extensions=["extra", "sane_lists"])
    rendered = YT_LINE.sub(lambda m: f'<div class="video"><iframe src="https://www.youtube-nocookie.com/embed/{m.group(1)}" '
                                     'title="Video" loading="lazy" allow="fullscreen; picture-in-picture" allowfullscreen></iframe></div>', rendered)

    def figure(match):
        tags = IMG_TAG.findall(match.group(1))
        items = []
        for tag in tags:
            src = attr(tag, "src")
            path = folder / src
            ext = path.suffix.lower()
            if (ext not in IMG_EXT and ext not in MOTION_EXT) or not path.exists():
                print(f"  warning: {folder.name}: image not found: {src}")
                continue
            cap = attr(tag, "alt")
            sizes = "100vw" if len(tags) == 1 else f"{100 // len(tags)}vw"
            if ext in MOTION_EXT:
                # A clip in the write-up: copied as is. Videos play silently while on screen (site.js)
                # and keep their controls; gifs are left untouched since Pillow would flatten them.
                (out_dir / "_img").mkdir(parents=True, exist_ok=True)
                shutil.copy(path, out_dir / "_img" / path.name)
                if MOTION_EXT[ext] == "video":
                    # A clip is never drawn larger than its own pixels: a small video stretched
                    # across a wide screen goes soft and can end up taller than the window.
                    dims = mp4_size(path) if ext == ".mp4" else None
                    ar = f' style="aspect-ratio:{dims[0]} / {dims[1]};max-width:{dims[0]}px"' if dims else ""
                    media = (f'<video class="clip" muted loop playsinline controls preload="metadata"{ar} '
                             f'src="_img/{path.name}"></video>')
                else:
                    try:
                        with Image.open(path) as gif:
                            gw, gh = gif.size
                        box = f' width="{gw}" height="{gh}" style="max-width:{gw}px"'
                    except Exception:
                        box = ""
                    media = f'<img class="clip" src="_img/{path.name}" alt="{html.escape(cap)}"{box} loading="lazy" decoding="async">'
            else:
                made, ratio = variants(path, out_dir / "_img", BODY_WIDTHS)
                media = picture(made, ratio, "_img", cap, sizes=sizes)
            items.append("<figure>" + media + (f"<figcaption>{html.escape(cap)}</figcaption>" if cap else "") + "</figure>")
        if not items:
            return ""
        return items[0] if len(items) == 1 else f'<div class="row" style="--n:{len(items)}">{"".join(items)}</div>'

    return IMG_PARA.sub(figure, rendered)


# ----------------------------------------------------------------- pages
def fill(template, **values):
    out = template
    for _ in range(2):  # nav links carry {{root}} themselves, so substitute twice
        for k, v in values.items():
            out = out.replace("{{" + k + "}}", v)
    return out


def spec_rows(meta):
    rows = []
    for key, label in (("year", "Year"), ("client", "Client"), ("developer", "Developer"), ("role", "Role"),
                       ("platform", "Platform"), ("materials", "Materials"), ("tools", "Tools"),
                       ("timeline", "Timeline"), ("context", "Context"), ("awards", "Awards"), ("status", "Status")):
        if meta.get(key):
            rows.append(f"<div><dt>{label}</dt><dd>{html.escape(meta[key])}</dd></div>")
    return "".join(rows)


def load_section(sec, include_drafts):
    projects = []
    src = CONTENT / sec["dir"]
    if not src.exists():
        return projects
    for folder in sorted(p for p in src.iterdir() if (p / "project.md").exists()):
        meta, body = read_project(folder)
        if meta["draft"] and not include_drafts:
            continue
        cover = find(folder, meta.get("cover", "cover").rsplit(".", 1)[0], IMG_EXT)
        if not cover:
            print(f"  skipping {sec['dir']}/{folder.name}: no cover image")
            continue
        projects.append((meta, body, folder, cover))
    projects.sort(key=lambda p: (p[0]["order"], p[0]["title"].lower()))
    return projects


def build(include_drafts=False):
    site = json.loads((CONTENT / "site.json").read_text(encoding="utf-8"))
    sections = site.get("sections") or [{"dir": "projects", "path": "", "title": "Work"}]
    if SITE.exists():
        for child in SITE.iterdir():  # keep _img caches, replace everything else
            if child.is_dir() and (child / "_img").exists():
                for f in child.iterdir():
                    if f.name != "_img":
                        shutil.rmtree(f) if f.is_dir() else f.unlink()
            elif child.is_dir() and any((g / "_img").exists() for g in child.iterdir() if g.is_dir()):
                for f in child.iterdir():
                    if f.is_dir() and (f / "_img").exists():
                        for g in f.iterdir():
                            if g.name != "_img":
                                shutil.rmtree(g) if g.is_dir() else g.unlink()
                    else:
                        shutil.rmtree(f) if f.is_dir() else f.unlink()
            elif child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
    SITE.mkdir(exist_ok=True)
    shutil.copytree(ROOT / "assets", SITE / "assets")
    if (CONTENT / "CNAME").exists():
        shutil.copy(CONTENT / "CNAME", SITE / "CNAME")
    (SITE / ".nojekyll").write_text("")

    def nav_for(current):
        parts = []
        for s in (sections if len(sections) > 1 else []):  # a lone section needs no link to itself
            href = "{{root}}" + (s["path"] + "/" if s["path"] else "./")
            cur = ' aria-current="page"' if s is current else ""
            parts.append(f'<a href="{href}"{cur}>{html.escape(s["title"])}</a>')
        for l in site.get("links", []):
            ext = ' target="_blank" rel="noopener"' if l["href"].startswith("http") else ""
            parts.append(f'<a href="{html.escape(l["href"])}"{ext}>{html.escape(l["label"])}</a>')
        return "".join(parts)

    # The stamp changes whenever the styles or the script change, so a browser that still holds the
    # old files fetches the new ones with the new page instead of mixing the two.
    stamp = hashlib.sha1((ROOT / "assets" / "site.css").read_bytes() + (ROOT / "assets" / "site.js").read_bytes()).hexdigest()[:8]
    common = dict(site_name=html.escape(site["name"]), site_description=html.escape(site.get("description", "")),
                  email=html.escape(site.get("email", "")), year=str(site.get("copyright_year", "")), v=stamp)
    project_tpl = (TPL / "project.html").read_text(encoding="utf-8")
    index_tpl = (TPL / "index.html").read_text(encoding="utf-8")
    total = 0

    for sec in sections:
        base = SITE / sec["path"] if sec["path"] else SITE
        base.mkdir(parents=True, exist_ok=True)
        depth = 1 if sec["path"] else 0
        root_index, root_page = "../" * depth, "../" * (depth + 1)
        projects = load_section(sec, include_drafts)
        nav = nav_for(sec)
        covers = []
        drawn = [s for row in pack_rows([cover_size(p[0]) for p in projects]) for s in row]
        for i, (meta, body, folder, cover) in enumerate(projects):
            out = base / meta["slug"]
            out.mkdir(exist_ok=True)
            made, ratio = variants(cover, out / "_img", COVER_WIDTHS)
            motion = find(folder, meta.get("hover", "hover").rsplit(".", 1)[0], MOTION_EXT.keys())
            mode = meta.get("cover_mode", "clip")
            slides, hold, fade = slideshow_settings(meta, folder)
            slideshow = mode == "slideshow" and len(slides) >= 2
            if mode != "clip":
                motion = None
            motion_html = ""
            framing = framing_settings(meta, folder)
            size = drawn[i]

            def sizes_for(frame):
                # How wide the cover is drawn on a phone (one column), a tablet (two) and a computer.
                # A zoomed picture is drawn larger than its frame, so ask for a sharper copy.
                phone, tablet, desk = (math.ceil(v * frame[2]) for v in (100, 100 if size == "full" else 50, DESK_VW[size]))
                steps = [f"(max-width:640px) {phone}vw"] if phone != tablet else []
                steps += [f"(max-width:900px) {tablet}vw"] if tablet != desk else []
                return ", ".join(steps + [f"{desk}vw"])

            if motion:
                shutil.copy(motion, out / motion.name)
                motion_css = frame_css(frame_of(meta, framing, motion.name))
                motion_style = f' style="{motion_css}"' if motion_css else ""
                if MOTION_EXT[motion.suffix.lower()] == "video":
                    motion_html = f'<video class="motion" muted loop playsinline preload="none"{motion_style} data-src="{meta["slug"]}/{motion.name}"></video>'
                else:
                    motion_html = f'<img class="motion"{motion_style} data-src="{meta["slug"]}/{motion.name}" alt="">'
            if slideshow:
                images = []
                for slide in slides:
                    smade, sratio = variants(slide, out / "_img", COVER_WIDTHS)
                    sframe = frame_of(meta, framing, slide.name)
                    images.append(picture(smade, sratio, meta["slug"] + "/_img", cls="slide", sizes=sizes_for(sframe), css=frame_css(sframe))
                                  .replace(' src=', ' data-src=').replace(' srcset=', ' data-srcset='))
                motion_html = (f'<div class="slideshow" aria-hidden="true" data-hold="{hold:g}" '
                               f'data-fade="{fade:g}">{"".join(images)}</div>')
            sub = html.escape(meta.get("subtitle", ""))
            line = " · ".join(html.escape(meta[k]) for k in ("year", "materials", "platform") if meta.get(k))
            cframe = frame_of(meta, framing, cover.name)
            covers.append(
                f'<a class="cover {size}{" has-motion" if motion else ""}{" has-slideshow" if slideshow else ""}{" is-hidden" if meta["draft"] else ""}" href="{meta["slug"]}/" style="--i:{i}"><div class="frame">'
                + ('<span class="hidden-badge">Hidden from live site</span>' if meta["draft"] else "")
                + picture(made, ratio, meta["slug"] + "/_img", "", "still", eager=(i < 3), sizes=sizes_for(cframe), css=frame_css(cframe)) + motion_html
                + f'<span class="label"><span class="num">{i + 1:02d}</span><span class="t"><strong>{html.escape(meta["title"])}</strong>'
                + (f"<em>{sub}</em>" if sub else "") + f'</span><span class="meta">{line}</span></span></div></a>')

            prev = projects[i - 1][0] if i > 0 else None
            nxt = projects[i + 1][0] if i + 1 < len(projects) else None
            pn = ((f'<a class="prev" href="../{prev["slug"]}/"><span>Previous</span>{html.escape(prev["title"])}</a>' if prev else "<span></span>")
                  + (f'<a class="next" href="../{nxt["slug"]}/"><span>Next</span>{html.escape(nxt["title"])}</a>' if nxt else "<span></span>"))
            summary = markdown.markdown(meta.get("summary", "")) if meta.get("summary") else ""
            links = ""
            if meta.get("links"):
                items = []
                for pair in meta["links"].split(";"):
                    if "|" in pair:
                        label, url = (s.strip() for s in pair.split("|", 1))
                        items.append(f'<li><a href="{html.escape(url)}" target="_blank" rel="noopener">{html.escape(label)}</a></li>')
                links = f'<ul class="links">{"".join(items)}</ul>' if items else ""
            page = fill(project_tpl, root=root_page, nav=nav, title=html.escape(meta["title"]), subtitle=sub,
                        spec=spec_rows(meta), summary=summary, links=links, body=render_body(body, folder, out),
                        prevnext=pn, section_title=html.escape(sec["title"]), section_href="{{root}}" + (sec["path"] + "/" if sec["path"] else ""),
                        draft_note='<p class="draft-note">Draft: not published yet.</p>' if meta["draft"] else "", **common)
            (out / "index.html").write_text(page, encoding="utf-8")
            print(f"  {sec['dir']}/{meta['slug']}: ok{' (draft)' if meta['draft'] else ''}{' + hover' if motion else ''}")
            total += 1

        where = html.escape(sec.get("where", ""))
        if where and sec.get("where_link"):  # the small line can be a link, such as to an email address
            ext = ' target="_blank" rel="noopener"' if sec["where_link"].startswith("http") else ""
            where = f'<a href="{html.escape(sec["where_link"])}"{ext}>{where}</a>'
        (base / "index.html").write_text(
            fill(index_tpl, root=root_index, nav=nav, covers="\n".join(covers),
                 covers_attr=" data-autoplay" if site.get("autoplay") else "",
                 headline=html.escape(sec.get("headline", "")), intro=html.escape(sec.get("intro", "")),
                 where=where, page_title=("" if not sec["path"] else html.escape(sec["title"]) + " · "), **common),
            encoding="utf-8")

    (SITE / "404.html").write_text(fill((TPL / "404.html").read_text(encoding="utf-8"), root="/", nav=nav_for(None), **common), encoding="utf-8")
    print(f"built {total} project(s) in {len(sections)} section(s) into {SITE}")


if __name__ == "__main__":
    build(include_drafts="--drafts" in sys.argv or "--serve" in sys.argv)
    if "--serve" in sys.argv:
        import functools, http.server
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SITE))
        webbrowser.open("http://localhost:8000/")
        print("Preview at http://localhost:8000/  (Ctrl+C to stop)")
        http.server.ThreadingHTTPServer(("127.0.0.1", 8000), handler).serve_forever()
