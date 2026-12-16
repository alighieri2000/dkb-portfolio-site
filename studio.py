"""
studio.py: a local editor for the site. Double-click studio.bat (or run `python studio.py`) and a
page opens at http://localhost:8001/ where you can add projects to either section, upload covers,
hover clips and images, edit the text, rebuild the site, preview it, and publish with one button.

Everything it does is ordinary file edits inside content/, a run of build.py, and git. It listens
on this computer only.

Only one studio runs at a time. Starting it again closes the one already running, so the studio
you are looking at always runs the code that is in this folder now.
"""
import html, json, mimetypes, os, re, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request, webbrowser
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parent
CONTENT, SITE = ROOT / "content", ROOT / "site"
PORT = int(os.environ.get("STUDIO_PORT", "8001"))  # the variable is for tests; the studio itself always uses 8001


def code_stamp():
    """Size and change time of the studio's own code, to notice when it changes under a running studio."""
    return [(p.stat().st_mtime_ns, p.stat().st_size) for p in (ROOT / "studio.py", ROOT / "build.py") if p.exists()]


LOADED_CODE = code_stamp()
IMG = {".jpg", ".jpeg", ".png", ".webp"}
MOTION = {".mp4", ".webm", ".gif"}
FIELDS = [("title", "Title"), ("subtitle", "Subtitle (one line under the title)"), ("year", "Year"),
          ("client", "Client"), ("developer", "Developer / team"), ("role", "Role"), ("platform", "Platform"),
          ("materials", "Materials"), ("tools", "Tools"), ("timeline", "Timeline"), ("context", "Context"),
          ("awards", "Awards"), ("links", "Links  (Label | https://url ; Label | https://url)")]
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")


def sections():
    site = json.loads((CONTENT / "site.json").read_text(encoding="utf-8"))
    secs = site.get("sections") or [{"dir": "projects", "path": "", "title": "Work"}]
    return {s["dir"]: s for s in secs}


CSS = """
body{margin:0;background:#f3f4f6;color:#16181b;font:15px/1.5 "Instrument Sans","Segoe UI",Arial,sans-serif}
a{color:inherit} .wrap{max-width:1100px;margin:0 auto;padding:24px 20px 60px}
h1,h2{font-family:"Bricolage Grotesque",Arial,sans-serif;letter-spacing:-.01em;margin:0 0 12px} h1{font-size:28px} h2{font-size:18px;margin-top:28px}
.bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:22px}
.btn{display:inline-block;padding:8px 14px;border:1px solid #c9ced5;border-radius:6px;background:#fff;font:inherit;cursor:pointer;text-decoration:none;color:inherit}
.btn.primary{background:#16181b;color:#fff;border-color:#16181b}
.btn.danger{color:#b23a3a}
table{border-collapse:collapse;width:100%;background:#fff;border:1px solid #dcdfe4;border-radius:8px;overflow:hidden;margin-bottom:8px}
td,th{padding:10px 12px;border-bottom:1px solid #eceef1;text-align:left;vertical-align:middle} th{font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:#6b727b}
.thumb{width:72px;height:48px;object-fit:cover;border-radius:4px;background:#e8eaee}
label{display:block;font-size:13px;color:#6b727b;margin:14px 0 4px}
input[type=text],input[type=number],select,textarea{width:100%;padding:8px 10px;border:1px solid #c9ced5;border-radius:6px;font:inherit;background:#fff}
textarea{min-height:360px;font-family:"JetBrains Mono",Consolas,monospace;font-size:13.5px;line-height:1.5}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:0 24px} .grid .full{grid-column:1/-1}
.files{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px;margin-top:8px}
.file{background:#fff;border:1px solid #dcdfe4;border-radius:8px;padding:8px;font-size:12px}
.file img,.file video{width:100%;height:96px;object-fit:cover;border-radius:4px;background:#e8eaee;display:block;margin-bottom:6px}
.file .name{font-family:"JetBrains Mono",Consolas,monospace;word-break:break-all}
.file .acts{display:flex;gap:6px;margin-top:6px} .file .acts button{font-size:12px;padding:4px 8px}
.note{background:#fff7d6;border:1px solid #f0dc8a;padding:10px 12px;border-radius:6px;margin:12px 0}
pre{background:#16181b;color:#e7ecef;padding:12px;border-radius:6px;overflow:auto;font-size:12.5px}
textarea.short{min-height:84px;font:inherit}
.ok{color:#2e8b57} .muted{color:#6b727b} .warn{color:#a8620a;font-weight:600}
.framing{display:flex;flex-wrap:wrap;gap:20px;align-items:flex-end;margin:6px 0 4px}
.fr{display:flex;flex-direction:column;gap:6px;font-size:12px;color:#6b727b}
.fr .box{position:relative;overflow:hidden;border-radius:4px;background:#e8eaee;cursor:grab;touch-action:none;outline:1px solid #c9ced5}
.fr .box img,.fr .box video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;user-select:none;pointer-events:none;max-width:none}
.fr.w2 .box{width:440px;max-width:100%;aspect-ratio:5/2} .fr.w1 .box{width:300px;max-width:100%;aspect-ratio:16/9} .fr.w43 .box{width:224px;aspect-ratio:4/3} .fr.w11 .box{width:168px;aspect-ratio:1/1}
@media (max-width:760px){.grid{grid-template-columns:1fr}}
"""


# ----------------------------------------------------------------- project files
def read_project(folder):
    p = folder / "project.md"
    if not p.exists():
        return {}, ""
    text = p.read_text(encoding="utf-8")
    meta, body = {}, text
    if text.startswith("---"):
        _, fm, body = text.split("---", 2)
        for line in fm.strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    return meta, body.strip()


def write_project(folder, meta, body):
    order = ["title", "subtitle", "year", "client", "developer", "role", "platform", "materials", "tools", "timeline",
             "context", "awards", "summary", "links", "cover", "focus", "framing", "hero", "hover", "cover_mode", "slides", "slide_hold", "slide_fade", "size", "order", "draft"]
    keys = [k for k in order if meta.get(k)] + [k for k in meta if k not in order and meta.get(k)]
    fm = "\n".join(f"{k}: {meta[k]}" for k in keys)
    (folder / "project.md").write_text(f"---\n{fm}\n---\n\n{body.strip()}\n", encoding="utf-8")


def files_of(folder):
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMG | MOTION)


def projects(sec_dir):
    out = []
    src = CONTENT / sec_dir
    if not src.exists():
        return out
    for f in sorted(p for p in src.iterdir() if p.is_dir()):
        meta, _ = read_project(f)
        if meta:
            out.append((f, meta))
    out.sort(key=lambda x: (int(x[1].get("order", 999) or 999), x[1].get("title", "").lower()))
    return out


def cover_of(folder, meta):
    want = meta.get("cover", "cover").rsplit(".", 1)[0]
    for p in files_of(folder):
        if p.stem == want and p.suffix.lower() in IMG:
            return p.name
    return None


def is_draft(meta):
    return meta.get("draft", "").lower() in ("true", "yes", "1")


def git(*args, cwd=None):
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd or ROOT)


# ----------------------------------------------------------------- where this folder lives
# The site is either its own git repository (the public one GitHub Pages builds from), or a folder
# inside a larger repository, for example projects/portfolio-site in a private knowledge base. In
# the second case Publish sends only this folder to the public repository named under "deploy" in
# content/site.json, using git subtree, and then pushes the larger repository.
LIVE_REF = "refs/remotes/site-deploy/live"


def repo_layout():
    """(top, prefix): the git working tree this folder belongs to and this folder's path inside it.
    prefix is "" when the site is its own repository."""
    r = git("rev-parse", "--show-toplevel")
    if r.returncode != 0 or not r.stdout.strip():
        return ROOT, ""
    top = Path(r.stdout.strip())
    try:
        prefix = ROOT.resolve().relative_to(top.resolve()).as_posix()
    except ValueError:
        return ROOT, ""
    return top, ("" if prefix == "." else prefix)


def deploy_target():
    d = json.loads((CONTENT / "site.json").read_text(encoding="utf-8")).get("deploy") or {}
    return d.get("repository", ""), d.get("branch", "main")


def have_live_ref(top):
    return git("rev-parse", "--verify", "--quiet", LIVE_REF, cwd=top).returncode == 0


def refresh_live_ref():
    """Inside a larger repository: note what the public site repository holds right now."""
    top, prefix = repo_layout()
    url, branch = deploy_target()
    if prefix and url:
        try:
            subprocess.run(["git", "fetch", "--quiet", url, f"+{branch}:{LIVE_REF}"], capture_output=True, text=True, cwd=top, timeout=45)
        except (subprocess.TimeoutExpired, OSError):
            pass


def live_file(path):
    """A file as the live site's repository has it, or None if it is not there."""
    top, prefix = repo_layout()
    if not prefix:
        r = git("show", f"origin/main:{path}")
    elif have_live_ref(top):
        r = git("show", f"{LIVE_REF}:{path}", cwd=top)
    else:
        r = git("show", f"HEAD:{prefix}/{path}", cwd=top)
    return r.stdout if r.returncode == 0 else None


def has_unpublished():
    """Changes the live site does not have: edits not yet saved to git, or, inside a larger
    repository, commits to this folder that were never sent to the public site repository."""
    if git("status", "--porcelain", "--", "content").stdout.strip():
        return True
    top, prefix = repo_layout()
    if prefix and have_live_ref(top):
        mine = git("rev-parse", f"HEAD:{prefix}", cwd=top).stdout.strip()
        live = git("rev-parse", f"{LIVE_REF}^{{tree}}", cwd=top).stdout.strip()
        return bool(mine and live and mine != live)
    return False


def publish(msg):
    """Commit this folder and send it to the repository the live site builds from.
    Returns (log text, whether the site was published)."""
    top, prefix = repo_layout()
    out = []

    def run(*cmd, cwd):
        r = subprocess.run(["git", *cmd], capture_output=True, text=True, cwd=cwd)
        lines = [l for l in (r.stdout + r.stderr).splitlines()
                 if l.strip() and not re.fullmatch(r"\s*\d+/\s*\d+ \(\d+\)( \[\d+\])?\s*", l)]   # drop subtree's progress counter
        out.append(f"$ git {' '.join(cmd)}\n" + "\n".join(lines))
        return r

    if not prefix:   # the site is its own repository: commit everything and push
        for cmd in (("add", "-A"), ("commit", "-m", msg), ("push",)):
            r = run(*cmd, cwd=ROOT)
            if r.returncode != 0 and not (cmd[0] == "commit" and "nothing to commit" in r.stdout):
                return "\n".join(out), False
        return "\n".join(out), True

    url, branch = deploy_target()
    if not url:
        out.append('This folder sits inside a larger repository, so Publish needs the address of the public site repository. '
                   'Add "deploy": {"repository": "https://github.com/NAME/REPO.git", "branch": "main"} to content/site.json.')
        return "\n".join(out), False
    if git("status", "--porcelain", "--", ".").stdout.strip():
        run("add", "-A", "--", ".", cwd=ROOT)
        if run("commit", "-m", msg, "--", prefix, cwd=top).returncode != 0:
            return "\n".join(out), False
    push = ("subtree", "push", f"--prefix={prefix}", url, branch)
    r = run(*push, cwd=top)
    if r.returncode != 0 and re.search(r"rejected|fetch first|non-fast-forward", r.stdout + r.stderr):
        # the public repository has commits this copy lacks (edited on github.com or from another clone)
        out.append("The public site repository has changes this copy does not have. Merging them in, then trying again.")
        m = run("subtree", "pull", f"--prefix={prefix}", url, branch, "-m", "Merge site changes from the public repository", cwd=top)
        if m.returncode != 0:
            if (top / ".git" / "MERGE_HEAD").exists():
                run("merge", "--abort", cwd=top)
            out.append("Those changes could not be merged automatically, so nothing was published. If the message above says the working tree "
                       "has modifications, commit the other changes in the larger repository first and press Publish again. Otherwise the same "
                       "file was edited in both places and needs a manual merge.")
            return "\n".join(out), False
        r = run(*push, cwd=top)
    if r.returncode != 0:
        return "\n".join(out), False
    git("fetch", "--quiet", url, f"+{branch}:{LIVE_REF}", cwd=top)
    if run("push", cwd=top).returncode != 0:
        out.append("The site is published. Saving to the larger repository did not work (see above); pull it and push it when convenient.")
    return "\n".join(out), True


def on_live_site(d, slug):
    """Whether the last published commit shows this project (hidden projects and new ones do not)."""
    text = live_file(f"content/{d}/{slug}/project.md")
    if text is None:
        return False
    parts = text.split("---", 2)
    front = parts[1] if len(parts) == 3 else ""
    return not re.search(r"^draft:\s*(true|yes|1)\s*$", front, re.M | re.I)


def status_label(d, folder, meta, cov):
    """What the visitor sees now, and what publishing would change."""
    if not cov:
        return '<span class="muted">No cover, so it will not show</span>'
    live, hidden = on_live_site(d, folder.name), is_draft(meta)
    if hidden and live:
        return '<strong class="warn">Set to hidden, still on the live site until you publish</strong>'
    if not hidden and not live:
        return '<strong class="warn">Set to show, not on the live site until you publish</strong>'
    return '<span class="muted">Hidden</span>' if hidden else '<span class="ok">Live</span>'


FRAMING = r"""<div class="full"><label for="fz-pick">Cover framing. Every cover image keeps its own shift and scale. Pick one, drag it inside any frame to shift it, and move Scale to zoom in.</label>
<div class="bar" style="margin:6px 0 10px"><select id="fz-pick" style="width:auto;max-width:100%" aria-label="Image to frame"></select>
<label for="fz-zoom" style="margin:0">Scale</label><input type="range" id="fz-zoom" min="1" max="__MAXZOOM__" step="0.01" value="1" style="width:200px">
<button type="button" class="btn" id="fz-reset">Reset this image</button>
<span class="muted" id="fz-read"></span></div>
<div class="framing" id="framing">
<div class="fr w2"><div class="box"></div><span>Full row (5:2)</span></div>
<div class="fr w1"><div class="box"></div><span>Half, two to a row (16:9)</span></div>
<div class="fr w43"><div class="box"></div><span>Third, three to a row; halves and thirds on phones (4:3)</span></div>
<div class="fr w11"><div class="box"></div><span>Full row on phones (square)</span></div></div>
<input type="hidden" name="framing" id="fz-data" value="{}"></div>
<script>
(function(){
  // frames: file name -> [x%, y%, scale]. A file without its own entry starts from the project-wide default.
  var base='/files/__DIR__/__SLUG__/', frames=__FRAMES__, fallback=__FALLBACK__, maxZoom=__MAXZOOM__;
  var boxes=[].slice.call(document.querySelectorAll('#framing .box'));
  var pick=document.getElementById('fz-pick'), zoom=document.getElementById('fz-zoom');
  var read=document.getElementById('fz-read'), data=document.getElementById('fz-data');
  var cs=document.querySelector('select[name=cover]'), hs=document.querySelector('select[name=hover]');
  var ms=document.getElementById('cover-mode');
  function clamp(v,lo,hi){return Math.max(lo,Math.min(hi,v));}
  function get(name){if(!frames[name])frames[name]=fallback.slice();return frames[name];}
  // Every file the gallery frame can show right now, with what it is used for.
  function listed(){
    var names=[], use={};
    function add(name,what){if(!name)return;if(use[name]){use[name].push(what);return;}use[name]=[what];names.push(name);}
    add(cs&&cs.value,'cover');
    if(ms&&ms.value==='slideshow'){
      [].slice.call(document.querySelectorAll('.slide-order')).filter(function(el){return Number(el.value)>0;})
        .sort(function(a,b){return Number(a.value)-Number(b.value);})
        .forEach(function(el,i){add(el.dataset.name,'slide '+(i+1));});
    }
    if(!ms||ms.value==='clip')add(hs&&hs.value,'hover clip');
    return names.map(function(n){return [n,use[n].join(', ')];});
  }
  function save(){
    var out={};
    Object.keys(frames).forEach(function(n){
      var f=frames[n], v=[Math.round(f[0]*10)/10,Math.round(f[1]*10)/10,Math.round(f[2]*100)/100];
      if(v[0]!==fallback[0]||v[1]!==fallback[1]||v[2]!==fallback[2])out[n]=v;
    });
    data.value=JSON.stringify(out);
  }
  function apply(){
    var name=pick.value;
    if(!name){read.textContent='Choose a cover image first.';zoom.disabled=true;save();return;}
    var f=get(name), at=f[0]+'% '+f[1]+'%';
    boxes.forEach(function(b){var m=b.firstChild;if(!m)return;m.style.objectPosition=at;m.style.transformOrigin=at;m.style.transform='scale('+f[2]+')';});
    zoom.disabled=false;zoom.value=f[2];
    read.textContent='Shift '+Math.round(f[0])+'% '+Math.round(f[1])+'%, scale '+f[2].toFixed(2)+'x';
    save();
  }
  function show(){
    var name=pick.value;
    boxes.forEach(function(b){
      b.innerHTML='';if(!name)return;
      var el;
      if(/\.(mp4|webm)$/i.test(name)){el=document.createElement('video');el.muted=true;el.loop=true;el.autoplay=true;el.playsInline=true;}
      else el=document.createElement('img');
      el.src=base+encodeURIComponent(name);el.draggable=false;b.appendChild(el);
    });
    apply();
  }
  function options(){
    var current=pick.value, list=listed();
    pick.innerHTML='';
    list.forEach(function(r){var o=document.createElement('option');o.value=r[0];o.textContent=r[0]+' ('+r[1]+')';pick.appendChild(o);});
    if(list.some(function(r){return r[0]===current;}))pick.value=current;
    show();
  }
  function natural(m){return m.tagName==='VIDEO'?[m.videoWidth,m.videoHeight]:[m.naturalWidth,m.naturalHeight];}
  boxes.forEach(function(b){
    b.addEventListener('pointerdown',function(e){
      var m=b.firstChild, name=pick.value;if(!m||!name)return;var n=natural(m);if(!n[0])return;
      var f=get(name), fw=b.clientWidth, fh=b.clientHeight, sc=Math.max(fw/n[0],fh/n[1])*f[2];
      var ox=n[0]*sc-fw, oy=n[1]*sc-fh, sx=e.clientX, sy=e.clientY, p0=[f[0],f[1]];
      b.setPointerCapture(e.pointerId);b.style.cursor='grabbing';
      function mv(ev){
        if(ox>1)f[0]=clamp(p0[0]-(ev.clientX-sx)/ox*100,0,100);
        if(oy>1)f[1]=clamp(p0[1]-(ev.clientY-sy)/oy*100,0,100);
        apply();
      }
      function up(){b.removeEventListener('pointermove',mv);b.removeEventListener('pointerup',up);b.style.cursor='grab';}
      b.addEventListener('pointermove',mv);b.addEventListener('pointerup',up);
    });
  });
  pick.addEventListener('change',show);
  zoom.addEventListener('input',function(){var name=pick.value;if(!name)return;get(name)[2]=clamp(Number(zoom.value)||1,1,maxZoom);apply();});
  document.getElementById('fz-reset').onclick=function(){var name=pick.value;if(!name)return;frames[name]=[50,50,1];apply();};
  [cs,hs,ms].forEach(function(el){if(el)el.addEventListener('change',options);});
  [].slice.call(document.querySelectorAll('.slide-order')).forEach(function(el){el.addEventListener('input',options);});
  options();
})();
</script>"""


SIZE_LABELS = [("third", "Third: three to a row"), ("half", "Half: two to a row"), ("full", "Full: the whole row")]


def size_options(meta):
    import build
    chosen = build.cover_size(meta)
    return "".join(f'<option value="{v}"{" selected" if v == chosen else ""}>{label}</option>' for v, label in SIZE_LABELS)


def gallery_rows(listed):
    """Where each project lands on the live gallery: {folder name: (row number, size drawn, size chosen)}.
    Hidden projects and projects without a cover are not on the live site, so they are left out."""
    import build
    live = [(folder, meta) for folder, meta in listed if not is_draft(meta) and cover_of(folder, meta)]
    chosen = [build.cover_size(meta) for _, meta in live]
    out, at = {}, 0
    for number, row in enumerate(build.pack_rows(chosen), 1):
        for drawn in row:
            out[live[at][0].name] = (number, drawn, chosen[at])
            at += 1
    return out


def row_cell(place):
    if not place:
        return '<span class="muted">not shown</span>'
    number, drawn, chosen = place
    note = f' <span class="warn">widened from {chosen} to fill the row</span>' if drawn != chosen else ""
    return f"Row {number} · {drawn}{note}"


def framing_block(d, slug, meta, folder):
    import build
    frames = {name: [round(x, 1), round(y, 1), round(z, 2)] for name, (x, y, z) in build.framing_settings(meta, folder).items()}
    fx, fy, _ = build.frame_of(meta, {}, "")  # the project-wide `focus:` line, or centered
    return (FRAMING.replace("__DIR__", d).replace("__SLUG__", slug).replace("__MAXZOOM__", f"{build.MAX_ZOOM:g}")
            .replace("__FRAMES__", json.dumps(frames).replace("</", "<\\/"))
            .replace("__FALLBACK__", json.dumps([round(fx, 1), round(fy, 1), 1])))


# ----------------------------------------------------------------- pages
def page(title, body):
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} · Studio</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:wght@700&family=Instrument+Sans:wght@400;500&family=JetBrains+Mono&display=swap">
<style>{CSS}</style></head><body><div class="wrap">{STALE_NOTE if code_stamp() != LOADED_CODE else ''}{body}</div></body></html>"""


STALE_NOTE = ('<div class="note"><strong>This studio is out of date.</strong> Its code changed after it started, so new features are missing here. '
              'Save your work, then start the studio again (double-click studio.bat). The new one closes this one.</div>')


def index_page(msg=""):
    secs = sections()
    tables = []
    for d, sec in secs.items():
        rows = []
        listed = projects(d)
        places = gallery_rows(listed)
        for folder, meta in listed:
            cov = cover_of(folder, meta)
            thumb = f'<img class="thumb" src="/files/{d}/{folder.name}/{cov}" alt="">' if cov else '<div class="thumb"></div>'
            state = status_label(d, folder, meta, cov)
            rows.append(f'<tr><td>{thumb}</td><td><a href="/edit/{d}/{folder.name}"><strong>{html.escape(meta.get("title", folder.name))}</strong></a>'
                        f'<br><span class="muted">{html.escape(meta.get("subtitle", ""))}</span></td><td>{html.escape(meta.get("order", ""))}</td>'
                        f'<td>{row_cell(places.get(folder.name))}</td>'
                        f'<td>{state}</td><td>{"cover" if cov else "<strong>no cover</strong>"}</td></tr>')
        pv = "/preview/" + (sec["path"] + "/" if sec["path"] else "")
        tables.append(f'<h2>{html.escape(sec["title"])} <a class="btn" href="{pv}" target="_blank" style="font-size:13px;margin-left:8px">Preview this gallery</a></h2>'
                      f'<table><tr><th></th><th>Project</th><th>Order</th><th>Row on the live site</th><th>Live site</th><th>Cover</th></tr>{"".join(rows) or "<tr><td colspan=6 class=muted>No projects yet.</td></tr>"}</table>')
    sec_opts = "".join(f'<option value="{d}">{html.escape(s["title"])}</option>' for d, s in secs.items())
    body = f"""<h1>Site studio</h1>
<div class="bar"><form method="post" action="/build"><button class="btn">Build and preview</button></form>
<a class="btn" href="/preview/" target="_blank">Open preview</a>
<a class="btn" href="/site">Edit header and site text</a>
<form method="post" action="/publish" onsubmit="return confirm('Commit everything and push to GitHub?')">
<input type="hidden" name="msg" value="Update site"><button class="btn primary">Publish to GitHub</button></form></div>
{f'<div class="note">{msg}</div>' if msg else ''}
{'<div class="note">You have changes the live site does not have yet. Press Publish to GitHub to send them; the live site updates about a minute later.</div>' if has_unpublished() else ''}
{''.join(tables)}
<h2>New project</h2>
<form method="post" action="/new" class="grid">
<div><label>Section</label><select name="section">{sec_opts}</select></div>
<div><label>Title</label><input type="text" name="title" required></div>
<div><label>Folder name (lowercase, hyphens; becomes the web address)</label><input type="text" name="slug" pattern="[a-z0-9][a-z0-9-]*" required placeholder="emma-frost"></div>
<div class="full" style="margin-top:12px"><button class="btn primary">Create as draft</button></div></form>
<p class="muted" style="margin-top:28px">Lowest order number shows first in its gallery. Each project has a size: a third (three to a row), a half (two to a row) or a full row. Mix them to shape the page; rows always fill. A hidden project stays off the live site. It still appears in Preview, dimmed with a yellow tag, so you can keep working on it.</p>"""
    return page("Projects", body)


def edit_page(d, slug, msg=""):
    sec = sections()[d]
    folder = CONTENT / d / slug
    meta, body = read_project(folder)
    files = files_of(folder)
    imgs = [p for p in files if p.suffix.lower() in IMG]
    clips = [p for p in files if p.suffix.lower() in MOTION]
    cov = cover_of(folder, meta)
    hov = meta.get("hover", "hover").rsplit(".", 1)[0]
    cur_hover = next((p.name for p in clips if p.stem == hov), "")
    import build
    selected, hold, fade = build.slideshow_settings(meta, folder)
    mode = meta.get("cover_mode", "clip")
    modes = "".join(f'<option value="{value}"{" selected" if mode == value else ""}>{label}</option>'
                    for value, label in [("clip", "Hover video / GIF"), ("slideshow", "Image slideshow"), ("still", "Still image")])
    slide_choices = "".join(
        f'<label style="display:flex;align-items:center;gap:12px"><img class="thumb" src="/files/{d}/{slug}/{urllib.parse.quote(p.name)}" alt="">'
        f'<span style="flex:1">{html.escape(p.name)}</span><input aria-label="Slide order for {html.escape(p.name)}" '
        f'type="number" min="1" step="1" style="width:85px" class="slide-order" data-name="{html.escape(p.name)}" '
        f'value="{selected.index(p) + 1 if p in selected else ""}" placeholder="Skip"></label>' for p in imgs)

    def opts(items, current, none_label):
        o = [f'<option value="">{none_label}</option>']
        o += [f'<option value="{p.name}"{" selected" if p.name == current else ""}>{p.name}</option>' for p in items]
        return "".join(o)

    fields = "".join(
        f'<div><label>{label}</label><input type="text" name="{k}" value="{html.escape(meta.get(k, ""))}"></div>' for k, label in FIELDS)
    tiles = []
    for p in files:
        if p.suffix.lower() in IMG:
            media = f'<img src="/files/{d}/{slug}/{p.name}" alt="">'
            insert = f'<button type="button" onclick="ins(\'{p.name}\')">Insert</button>'
        else:
            media = (f'<video src="/files/{d}/{slug}/{p.name}" muted loop playsinline onmouseover="this.play()" onmouseout="this.pause()"></video>'
                     if p.suffix.lower() != ".gif" else f'<img src="/files/{d}/{slug}/{p.name}" alt="">')
            insert = f'<button type="button" onclick="ins(\'{p.name}\')">Insert</button>'
        tiles.append(f'<div class="file">{media}<div class="name">{p.name}</div><div class="acts">{insert}'
                     f'<button type="button" class="btn danger" onclick="del(\'{p.name}\')">Delete</button></div></div>')
    pv = "/preview/" + (sec["path"] + "/" if sec["path"] else "") + slug + "/"
    body_html = f"""<div class="bar"><a class="btn" href="/">All projects</a><a class="btn" href="{pv}" target="_blank">Preview this page</a>
<span class="muted">{html.escape(sec["title"])} · {html.escape(d)}/{html.escape(slug)}</span></div>
<h1>{html.escape(meta.get("title", slug))}</h1>
{f'<div class="note">{msg}</div>' if msg else ''}
{'' if cov else '<div class="note">No cover yet. Upload an image below and choose it as the cover.</div>'}
<form method="post" action="/save/{d}/{slug}" id="f">
<div class="grid">{fields}
<div><label>Cover image (fills the gallery frame)</label><select name="cover">{opts(imgs, cov or "", "choose an image")}</select></div>
<div><label>Hover clip (plays over the cover on hover)</label><select name="hover">{opts(clips, cur_hover, "none")}</select></div>
<div><label for="cover-mode">Cover animation</label><select id="cover-mode" name="cover_mode">{modes}</select></div>
<div class="full" id="slide-settings">
<h2>Slideshow images</h2><p class="muted">Number the images in playback order. Leave an image blank to skip it. Choose at least two. Plays on hover or keyboard focus, and while visible on phones.</p>
{slide_choices or '<p>Upload images below to create a slideshow.</p>'}
<input type="hidden" name="slides" id="slides">
<div class="grid"><div><label for="slide-hold">Hold each image (seconds)</label><input id="slide-hold" name="slide_hold" type="number" min="0.1" max="60" step="0.1" value="{hold:g}"></div>
<div><label for="slide-fade">Crossfade duration (seconds)</label><input id="slide-fade" name="slide_fade" type="number" min="0" max="60" step="0.1" value="{fade:g}"></div></div>
<p class="muted">With a mouse, the change to the second image starts at once, because the first image is already showing as the cover. Hold time starts after each crossfade finishes. Zero transition time makes a straight cut. The cover stays visible when playback stops.</p></div>
<div><label>Size in the gallery</label><select name="size">{size_options(meta)}</select>
<span class="muted" style="font-size:13px">Rows always fill. A row that comes up short is widened to fit: two thirds become halves, and a cover left alone takes the whole row. The project list shows each row.</span></div>
<div><label>Order in the gallery (1 = first)</label><input type="number" name="order" value="{html.escape(meta.get("order", ""))}"></div>
<div><label>Visibility</label><label style="font-size:15px;color:inherit"><input type="checkbox" name="draft" {"checked" if is_draft(meta) else ""}> Hide from the live site</label>
<span class="muted" style="font-size:13px">Save, then Publish, to change the live site. Preview always shows hidden projects, tagged.</span></div>
{framing_block(d, slug, meta, folder)}
<div class="full"><label>Summary (the paragraph in the side panel)</label><input type="text" name="summary" value="{html.escape(meta.get("summary", ""))}"></div>
<div class="full"><label>Write-up. Images and clips go where you put ![caption](file.jpg) (mp4, webm and gif work the same way); two on one line sit side by side; ## makes a heading; a line with @youtube VIDEOID embeds a video.</label>
<textarea name="body" id="body">{html.escape(body)}</textarea></div>
<div class="full" style="margin-top:14px"><button class="btn primary">Save</button> <span class="muted">Saving writes project.md. Build to see it.</span></div>
</div></form>
<h2>Files in this project</h2>
<form method="post" action="/upload/{d}/{slug}" enctype="multipart/form-data" class="bar">
<input type="file" name="files" multiple accept=".jpg,.jpeg,.png,.webp,.gif,.mp4,.webm"><button class="btn">Upload</button>
<span class="muted">Covers: 2400 px wide or more. Clips: short, silent, under ~4 MB; MP4 beats GIF.</span></form>
<div class="files">{''.join(tiles) or '<p class="muted">Nothing uploaded yet.</p>'}</div>
<form method="post" action="/delete/{d}/{slug}" id="delf"><input type="hidden" name="name" id="delname"></form>
<script>
var modeSelect=document.getElementById('cover-mode');
function slideSettings(){{document.getElementById('slide-settings').hidden=modeSelect.value!=='slideshow';}}
modeSelect.addEventListener('change',slideSettings);slideSettings();
document.getElementById('f').addEventListener('submit',function(e){{
  var chosen=Array.from(document.querySelectorAll('.slide-order')).filter(function(el){{return Number(el.value)>0;}}).sort(function(a,b){{return Number(a.value)-Number(b.value);}});
  if(modeSelect.value==='slideshow'&&chosen.length<2){{e.preventDefault();alert('Choose at least two slideshow images by numbering their order.');return;}}
  document.getElementById('slides').value=JSON.stringify(chosen.map(function(el){{return el.dataset.name;}}));
}});
function ins(n){{var t=document.getElementById('body');var s=t.selectionStart;t.value=t.value.slice(0,s)+'\\n![]('+n+')\\n'+t.value.slice(s);t.focus();}}
function del(n){{if(confirm('Delete '+n+' from this project folder?')){{document.getElementById('delname').value=n;document.getElementById('delf').submit();}}}}
</script>"""
    return page(meta.get("title", slug), body_html)


# ----------------------------------------------------------------- site text
LINK_OK = re.compile(r"^(https?://|mailto:|#|/)", re.I)


def normalize_link(href):
    """Accept what people naturally type: a bare email becomes mailto:, a bare domain becomes https://."""
    if re.fullmatch(r"[^@\s/:]+@[^@\s/:]+\.[^@\s/:]+", href):
        return "mailto:" + href
    if re.match(r"^[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}(/\S*)?$", href, re.I):
        return "https://" + href
    return href


def read_site():
    return json.loads((CONTENT / "site.json").read_text(encoding="utf-8"))


def links_text(site):
    return "\n".join(f'{l["label"]} | {l["href"]}' for l in site.get("links", []))


def one_line(value):
    return " ".join(value.split())


def apply_site_fields(site, fields):
    """Copy the form into site.json's structure. Anything the form doesn't cover (such as parked
    sections) is left alone. Returns the link lines that could not be understood."""
    name = one_line(fields.get("name", ""))
    if name:
        site["name"] = name
    site["description"] = one_line(fields.get("description", ""))
    site["email"] = one_line(fields.get("email", ""))
    if fields.get("autoplay"):
        site["autoplay"] = True
    else:
        site.pop("autoplay", None)
    secs = site.get("sections") or []
    small_line_bad = []
    for i, sec in enumerate(secs):
        for k in ("headline", "intro", "where"):
            sec[k] = one_line(fields.get(f"sec{i}_{k}", ""))
        if f"sec{i}_where_link" in fields:  # a form from before this field existed changes nothing stored
            target = normalize_link(one_line(fields[f"sec{i}_where_link"]))
            if not target:
                sec.pop("where_link", None)
            elif LINK_OK.match(target):
                sec["where_link"] = target
            else:
                small_line_bad.append("small line link: " + target)
        title = one_line(fields.get(f"sec{i}_title", ""))
        if len(secs) > 1 and title:
            sec["title"] = title
    links, bad = [], small_line_bad
    for line in fields.get("links", "").splitlines():
        if not line.strip():
            continue
        label, sep, href = line.partition("|")
        label, href = label.strip(), normalize_link(href.strip())
        if sep and label and LINK_OK.match(href):
            links.append({"label": label, "href": href})
        else:
            bad.append(line.strip())
    if not bad:
        site["links"] = links
    return bad


def site_page(msg="", site=None, links=None):
    site = site or read_site()
    links = links_text(site) if links is None else links
    esc = lambda v: html.escape(v or "")
    secs = site.get("sections") or []
    blocks = []
    for i, sec in enumerate(secs):
        heading = f'<h2>{esc(sec.get("title"))} page</h2>' if len(secs) > 1 else "<h2>Home page introduction</h2>"
        title = (f'<div class="full"><label>Section name (in the navigation)</label><input type="text" name="sec{i}_title" value="{esc(sec.get("title"))}"></div>'
                 if len(secs) > 1 else "")
        blocks.append(f"""{heading}<div class="grid">{title}
<div class="full"><label>Big headline</label><textarea class="short" name="sec{i}_headline">{esc(sec.get("headline"))}</textarea></div>
<div class="full"><label>Paragraph under the headline</label><textarea class="short" name="sec{i}_intro">{esc(sec.get("intro"))}</textarea></div>
<div class="full"><label>Small line below that (location, availability)</label><input type="text" name="sec{i}_where" value="{esc(sec.get("where"))}"></div>
<div class="full"><label>Make the small line a link to (optional: an email address or a web address)</label><input type="text" name="sec{i}_where_link" value="{esc(sec.get("where_link"))}"></div>
</div>""")
    body = f"""<div class="bar"><a class="btn" href="/">All projects</a></div>
<h1>Header and site text</h1>
{f'<div class="note">{msg}</div>' if msg else ''}
<form method="post" action="/site">
<h2>Header and footer</h2><div class="grid">
<div><label>Your name (top left of every page, footer, browser tab)</label><input type="text" name="name" required value="{esc(site.get("name"))}"></div>
<div><label>Email (footer, click to copy)</label><input type="text" name="email" value="{esc(site.get("email"))}"></div>
<div class="full"><label>Links at the top right, one per line: Label | address</label><textarea class="short" name="links">{esc(links)}</textarea>
<span class="muted" style="font-size:13px">An address can be a web address, an email address, or #contact to jump to the footer.</span></div>
<div class="full"><label>Description (shown in search results and link previews, not on the page)</label><textarea class="short" name="description">{esc(site.get("description"))}</textarea></div>
</div>
{''.join(blocks)}
<h2>Cover playback</h2>
<label style="font-size:15px;color:inherit"><input type="checkbox" name="autoplay" {"checked" if site.get("autoplay") else ""}> Play covers by themselves, one after another</label>
<span class="muted" style="font-size:13px">Off: on a computer, a cover's clip or slideshow plays only while the mouse is on it, so visitors see the cover images you chose.
On: the covers on screen take turns playing, and the mouse still takes over. Phones play a cover as it scrolls into view either way.</span>
<div style="margin-top:18px"><button class="btn primary">Save</button> <button class="btn" name="then" value="preview">Save and preview</button>
<span class="muted">The live site changes when you press Publish on the project list.</span></div>
</form>"""
    return page("Site text", body)


# ----------------------------------------------------------------- server
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def send_html(self, text, code=200):
        data = text.encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def redirect(self, to):
        self.send_response(303); self.send_header("Location", to); self.end_headers()

    def send_file(self, path):
        if not path.is_file():
            return self.send_html(page("Not found", "<h1>Not found</h1>"), 404)
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        data = path.read_bytes()
        self.send_response(200); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")  # the preview always shows the files as they are now
        self.end_headers(); self.wfile.write(data)

    def target(self, d, slug):
        """The project folder for a section dir + slug, or None if either is not valid."""
        if d in sections() and SLUG.match(slug) and (CONTENT / d / slug).is_dir():
            return CONTENT / d / slug
        return None

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        msg = html.escape(q.get("msg", [""])[0])
        parts = [p for p in u.path.split("/") if p]
        if not parts:
            return self.send_html(index_page(msg))
        if parts == ["site"]:
            return self.send_html(site_page(msg))
        if parts[0] == "edit" and len(parts) == 3 and self.target(parts[1], parts[2]):
            return self.send_html(edit_page(parts[1], parts[2], msg))
        if parts[0] == "files" and len(parts) == 4 and self.target(parts[1], parts[2]):
            return self.send_file(CONTENT / parts[1] / parts[2] / Path(parts[3]).name)
        if parts[0] == "preview":
            rel = Path(*parts[1:]) if len(parts) > 1 else Path(".")
            t = (SITE / rel).resolve()
            if SITE.resolve() not in t.parents and t != SITE.resolve():
                return self.send_html("forbidden", 403)
            if t.is_dir():
                t = t / "index.html"
            if not t.exists() and not SITE.exists():
                return self.send_html(page("No build yet", '<h1>No build yet</h1><p><a href="/">Back</a> and press Build.</p>'), 404)
            return self.send_file(t)
        self.send_html(page("Not found", '<h1>Not found</h1><p><a href="/">Back to projects</a></p>'), 404)

    def form(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        ctype = self.headers.get("Content-Type", "")
        if ctype.startswith("multipart/form-data"):
            msg = BytesParser(policy=policy.default).parsebytes(b"Content-Type: " + ctype.encode() + b"\r\nMIME-Version: 1.0\r\n\r\n" + raw)
            fields, files = {}, []
            for part in msg.iter_parts():
                name = part.get_param("name", header="content-disposition")
                fn = part.get_filename()
                if fn:
                    files.append((fn, part.get_payload(decode=True)))
                elif name:
                    fields[name] = part.get_content().strip() if part.get_content_type() == "text/plain" else part.get_payload(decode=True).decode("utf-8", "ignore")
            return fields, files
        return {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode("utf-8")).items()}, []

    def build_and_preview(self):
        r = subprocess.run([sys.executable, str(ROOT / "build.py"), "--drafts"], capture_output=True, text=True, cwd=ROOT)
        if r.returncode != 0:
            hint = ("<p>This Python is missing a package the build needs. Close the studio, run <code>python -m pip install -r requirements.txt</code> "
                    "in a terminal in this folder, then start the studio again.</p>" if "ModuleNotFoundError" in r.stderr else "")
            return self.send_html(page("Build failed", f'<h1>Build failed</h1>{hint}<pre>{html.escape(r.stdout + r.stderr)}</pre><a class="btn" href="/">Back</a>'))
        return self.redirect("/preview/")

    def do_POST(self):
        parts = [p for p in self.path.split("?")[0].split("/") if p]
        fields, files = self.form()
        if parts == ["quit"] and self.headers.get("X-Studio-Quit") == "1":
            # A newer studio is starting (see open_server). Web pages cannot send this header.
            self.send_html("closing")
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        if parts == ["site"]:
            site = read_site()
            bad = apply_site_fields(site, fields)
            if bad:
                problem = ("Nothing was saved. Each link line needs a label, a | and an address such as https://example.com or you@example.com. "
                           "Check: " + html.escape("; ".join(bad)))
                return self.send_html(site_page(problem, site, fields.get("links", "")))
            (CONTENT / "site.json").write_text(json.dumps(site, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            if fields.get("then") == "preview":
                return self.build_and_preview()
            return self.redirect("/site?msg=" + urllib.parse.quote("Saved here. The live site changes when you press Publish on the project list."))
        if parts == ["new"]:
            d, slug, title = fields.get("section", ""), fields.get("slug", "").strip(), fields.get("title", "").strip()
            if d not in sections() or not SLUG.match(slug) or (CONTENT / d / slug).exists():
                return self.redirect("/?msg=" + urllib.parse.quote("That folder name is taken or invalid."))
            (CONTENT / d / slug).mkdir(parents=True)
            nxt = max([int(m.get("order", 0) or 0) for _, m in projects(d)] + [0]) + 1
            write_project(CONTENT / d / slug, {"title": title or slug, "order": str(nxt), "draft": "true"}, "")
            return self.redirect(f"/edit/{d}/{slug}?msg=" + urllib.parse.quote("Created. Upload a cover and write the page."))
        if parts == ["build"]:
            return self.build_and_preview()
        if parts == ["publish"]:
            log, ok = publish(fields.get("msg", "Update site") or "Update site")
            note = ("<p>GitHub rebuilds the site about a minute after a successful push.</p>" if ok else
                    '<p class="warn">Publishing did not finish, and the live site is unchanged. Your edits are still here; the details are above.</p>')
            return self.send_html(page("Publish", f'<h1>Publish</h1><pre>{html.escape(log)}</pre>{note}<a class="btn" href="/">Back</a>'))
        if len(parts) == 3 and self.target(parts[1], parts[2]):
            d, slug = parts[1], parts[2]
            folder = CONTENT / d / slug
            if parts[0] == "save":
                meta, _ = read_project(folder)
                import build
                mode = fields.get("cover_mode", meta.get("cover_mode", "clip"))
                slides, hold, fade = build.slideshow_settings(fields, folder)
                if mode == "slideshow" and len(slides) < 2:
                    return self.send_html(edit_page(d, slug, "Nothing saved. Choose at least two slideshow images."))
                meta.update(cover_mode=mode if mode in ("clip", "slideshow", "still") else "clip",
                            slides=json.dumps([p.name for p in slides]), slide_hold=f"{hold:g}", slide_fade=f"{fade:g}")
                for k, _label in FIELDS:
                    meta[k] = fields.get(k, "").strip()
                meta["summary"] = fields.get("summary", "").strip()
                meta["cover"] = Path(fields.get("cover", "")).name
                meta["hover"] = Path(fields.get("hover", "")).name
                if "framing" in fields:
                    # Each file's own shift and scale. An entry equal to the project-wide default
                    # (the `focus:` line at scale 1, which the studio leaves alone) is not written.
                    fx, fy, _ = build.frame_of(meta, {}, "")
                    default = (round(fx, 1), round(fy, 1), 1.0)
                    own = {name: [round(x, 1), round(y, 1), round(z, 2)]
                           for name, (x, y, z) in build.framing_settings(fields, folder).items()
                           if (round(x, 1), round(y, 1), round(z, 2)) != default}
                    meta["framing"] = json.dumps(own) if own else ""
                meta["order"] = fields.get("order", "").strip()
                meta["size"] = fields.get("size") if fields.get("size") in ("half", "third") else ""
                meta["draft"] = "true" if fields.get("draft") else ""
                write_project(folder, meta, fields.get("body", "").replace("\r\n", "\n"))
                return self.redirect(f"/edit/{d}/{slug}?msg=" + urllib.parse.quote("Saved here. The live site changes when you press Publish on the project list."))
            if parts[0] == "upload":
                saved = 0
                for fn, data in files:
                    name = re.sub(r"[^A-Za-z0-9._-]+", "-", Path(fn).name)
                    if Path(name).suffix.lower() in IMG | MOTION and data:
                        (folder / name).write_bytes(data); saved += 1
                return self.redirect(f"/edit/{d}/{slug}?msg=" + urllib.parse.quote(f"Uploaded {saved} file(s)."))
            if parts[0] == "delete":
                name = Path(fields.get("name", "")).name
                t = folder / name
                if t.is_file() and t.suffix.lower() in IMG | MOTION:
                    t.unlink()
                return self.redirect(f"/edit/{d}/{slug}?msg=" + urllib.parse.quote(f"Deleted {name}."))
        self.send_html(page("Not found", "<h1>Not found</h1>"), 404)


class StudioServer(ThreadingHTTPServer):
    # With address reuse on, Windows lets several programs listen on one port and sends every
    # request to the oldest. A studio left running then keeps answering with its old code no
    # matter how many newer ones are started. Off on Windows, so a second studio cannot share the port.
    allow_reuse_address = os.name != "nt"


def port_owners():
    """Process ids listening on the studio port. Windows only; empty anywhere else or on any failure."""
    if os.name != "nt":
        return []
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True, timeout=15).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return sorted({line.split()[-1] for line in out.splitlines()
                   if "LISTENING" in line and f":{PORT} " in line.replace("\t", " ")}, key=int)


def ask_running_studio_to_close():
    """True when the studio already on the port said it is closing."""
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/quit", data=b"", method="POST", headers={"X-Studio-Quit": "1"})
    try:
        with urllib.request.urlopen(req, timeout=5) as answer:
            return answer.read() == b"closing"
    except urllib.error.HTTPError as refused:  # an older studio, which answers "Not found"
        refused.close()
        return False
    except OSError:  # nothing there, or a timeout
        return False


def open_server():
    """Listen on the port, taking over from a studio that is already running. None if the port stays taken."""
    asked = False
    for _ in range(40):
        try:
            return StudioServer(("127.0.0.1", PORT), Handler)
        except OSError:
            if not asked:
                print("A studio is already running. Asking it to close so this one takes over.")
                asked = True
                if not ask_running_studio_to_close():
                    return None
            time.sleep(0.25)
    return None


if __name__ == "__main__":
    import build  # noqa: F401  (first run on a new computer: installs Pillow and Markdown for this Python)
    for d in sections():
        (CONTENT / d).mkdir(parents=True, exist_ok=True)
    server = open_server()
    if server is None:
        pids = port_owners()
        print(f"\nThe studio did not start. Port {PORT} is held by a program that would not close.")
        print("It is most likely an older copy of the studio. Close its window and start the studio again.")
        if pids:
            print("If you cannot find the window, this stops it:\n  taskkill /F " + " ".join(f"/PID {p}" for p in pids))
        sys.exit(1)
    refresh_live_ref()
    print(f"Studio at http://localhost:{PORT}/  (Ctrl+C or close this window to stop)")
    if "--no-open" not in sys.argv:
        webbrowser.open(f"http://localhost:{PORT}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    else:
        print("This studio closed because a newer one started. You can close this window.")
    finally:
        server.server_close()
