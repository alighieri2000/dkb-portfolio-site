"""Each cover image, slideshow image and hover clip keeps its own shift and scale."""
import json
from pathlib import Path
import re
import socket
import sys
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build
import studio
from PIL import Image


def tag(page, needle):
    """The one <img> or <video> tag in page that mentions needle."""
    found = [t for t in re.findall(r"<(?:img|video)\b[^>]*>", page) if needle in t]
    assert len(found) == 1, (needle, found)
    return found[0]


class FramingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.content, self.site = root / "content", root / "site"
        self.folder = self.content / "projects" / "sample"
        self.folder.mkdir(parents=True)
        for name, color in [("one.png", "red"), ("two.png", "blue"), ("three.png", "green")]:
            Image.new("RGB", (40, 30), color).save(self.folder / name)
        (self.folder / "hover.mp4").write_bytes(b"")
        (self.content / "site.json").write_text(json.dumps({"name": "Test", "sections": [
            {"dir": "projects", "path": "", "title": "Work"}]}))
        for target, value in [(build, self.content), (studio, self.content)]:
            patcher = patch.object(target, "CONTENT", value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(build, "SITE", self.site)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch("builtins.print")
        patcher.start()
        self.addCleanup(patcher.stop)

    def built(self, meta):
        studio.write_project(self.folder, meta, "Body.")
        build.build()
        return (self.site / "index.html").read_text()

    def test_each_file_gets_its_own_shift_and_scale(self):
        page = self.built({
            "title": "Sample", "cover": "one.png", "focus": "20% 80%", "cover_mode": "slideshow",
            "slides": '["one.png", "two.png", "three.png"]',
            "framing": json.dumps({"one.png": [30, 60, 1.5], "two.png": [0, 100, 2]})})
        still = tag(page, 'class="still"')
        self.assertIn("object-position:30% 60%;transform-origin:30% 60%;--z:1.5", still)
        self.assertIn('sizes="150vw"', still)  # drawn 1.5 times the frame, so a sharper copy is asked for
        self.assertIn("object-position:0% 100%;transform-origin:0% 100%;--z:2", tag(page, "two-40.webp"))
        # No entry of its own: the project-wide focus line still applies, at scale 1.
        third = tag(page, "three-40.webp")
        self.assertIn("object-position:20% 80%", third)
        self.assertNotIn("--z", third)
        self.assertIn('sizes="100vw"', third)

    def test_hover_clip_is_framed_apart_from_the_cover(self):
        page = self.built({"title": "Sample", "cover": "one.png", "hover": "hover.mp4", "size": "half",
                           "framing": json.dumps({"hover.mp4": [10, 90, 1.25], "one.png": [50, 50, 3]})})
        self.assertIn('style="object-position:10% 90%;transform-origin:10% 90%;--z:1.25"', tag(page, "hover.mp4"))
        still = tag(page, 'class="still"')
        self.assertIn("transform-origin:50% 50%;--z:3", still)
        self.assertNotIn("object-position", still)
        self.assertIn('sizes="300vw"', still)  # a half alone in its row is widened to a full row, at 3 times

    def test_a_page_without_framing_builds_as_before(self):
        page = self.built({"title": "Sample", "cover": "one.png", "hover": "hover.mp4", "focus": "50% 20%"})
        self.assertIn("object-position:50% 20%", tag(page, 'class="still"'))
        self.assertIn('style="object-position:50% 20%"', tag(page, "hover.mp4"))
        self.assertNotIn("--z", page)

    def test_bad_entries_are_dropped_and_numbers_clamped(self):
        got = build.framing_settings({"framing": json.dumps({
            "one.png": [-5, 250, 99], "two.png": [10, 20, 0.2], "../one.png": [1, 2, 3], "missing.png": [1, 2, 3],
            "project.md": [1, 2, 3], "three.png": [1, 2], "hover.mp4": ["a", 2, 3]})}, self.folder)
        self.assertEqual(got, {"one.png": (0.0, 100.0, build.MAX_ZOOM), "two.png": (10.0, 20.0, 1.0)})
        for broken in ("{nope", "[1, 2]", '"text"', ""):
            self.assertEqual(build.framing_settings({"framing": broken}, self.folder), {})
        self.assertEqual(build.framing_settings({"framing": '{"one.png": [1, 2, NaN]}'}, self.folder), {})

    def test_site_styles_scale_every_kind_of_cover_media(self):
        css = (Path(build.__file__).parent / "assets" / "site.css").read_text(encoding="utf-8")
        self.assertIn(".cover .still,.cover .motion,.cover .slide{transform:scale(var(--z,1))}", css)
        self.assertNotIn("transform:none", css)  # reduced motion must keep a picture's own scale

    def test_editor_loads_and_saves_framing(self):
        studio.write_project(self.folder, {
            "title": "Sample", "cover": "one.png", "hover": "hover.mp4", "focus": "20% 80%",
            "framing": json.dumps({"one.png": [30, 60, 1.5]})}, "Body.")
        editor = studio.edit_page("projects", "sample")
        self.assertIn('frames={"one.png": [30.0, 60.0, 1.5]}', editor)
        self.assertIn("fallback=[20.0, 80.0, 1]", editor)
        self.assertIn('name="framing"', editor)
        self.assertNotIn('name="focus"', editor)

        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        server = studio.StudioServer(("127.0.0.1", port), studio.Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            form = {"title": "Sample", "cover": "one.png", "hover": "hover.mp4", "cover_mode": "clip", "slides": "[]",
                    "body": "Body.", "framing": json.dumps({
                        "one.png": [45, 55, 2.25],      # changed
                        "hover.mp4": [20, 80, 1],       # same as the project-wide default: not written
                        "two.png": [50, 50, 1],         # centered on purpose, which differs from the default
                        "gone.png": [1, 2, 3]})}        # no such file
            req = urllib.request.Request(f"http://127.0.0.1:{port}/save/projects/sample",
                                         data=urllib.parse.urlencode(form).encode(), method="POST")
            with urllib.request.urlopen(req, timeout=10) as answer:
                self.assertIn("Saved here", answer.read().decode("utf-8"))
            saved, body = studio.read_project(self.folder)
            self.assertEqual(json.loads(saved["framing"]), {"one.png": [45.0, 55.0, 2.25], "two.png": [50.0, 50.0, 1.0]})
            self.assertEqual(saved["focus"], "20% 80%")  # the project-wide line is left alone
            self.assertEqual(body, "Body.")

            # A form without the framing field (a tab opened before this feature) changes nothing stored.
            del form["framing"]
            req = urllib.request.Request(f"http://127.0.0.1:{port}/save/projects/sample",
                                         data=urllib.parse.urlencode(form).encode(), method="POST")
            with urllib.request.urlopen(req, timeout=10) as answer:
                answer.read()
            again, _ = studio.read_project(self.folder)
            self.assertEqual(again["framing"], saved["framing"])
            self.assertEqual(again["focus"], "20% 80%")
        finally:
            server.shutdown()
            thread.join(timeout=10)
            server.server_close()


if __name__ == "__main__":
    unittest.main()
