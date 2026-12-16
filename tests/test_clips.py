"""Clips placed in a write-up are copied as they are and never drawn larger than their own size."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build
import studio
from PIL import Image


class ClipTests(unittest.TestCase):
    def test_gif_and_video_in_a_write_up(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        content, site = root / "content", root / "site"
        folder = content / "projects" / "sample"
        folder.mkdir(parents=True)
        Image.new("RGB", (40, 30), "red").save(folder / "one.png")
        frames = [Image.new("RGB", (60, 40), c) for c in ("red", "blue")]
        frames[0].save(folder / "loop.gif", save_all=True, append_images=frames[1:], duration=100, loop=0)
        (folder / "film.mp4").write_bytes(b"")   # too short to read a size from: it still has to be placed
        (content / "site.json").write_text(json.dumps({"name": "Test", "sections": [
            {"dir": "projects", "path": "", "title": "Work"}]}))
        with patch.object(build, "CONTENT", content), patch.object(studio, "CONTENT", content), \
                patch.object(build, "SITE", site), patch("builtins.print"):
            studio.write_project(folder, {"title": "Sample", "cover": "one.png"}, "Text.\n\n![](loop.gif)\n\n![](film.mp4)\n")
            build.build()
        page = (site / "sample" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<img class="clip" src="_img/loop.gif" alt="" width="60" height="40" style="max-width:60px"', page)
        self.assertIn('<video class="clip" muted loop playsinline controls preload="metadata" src="_img/film.mp4"></video>', page)
        self.assertEqual((site / "sample" / "_img" / "loop.gif").read_bytes(), (folder / "loop.gif").read_bytes())
        self.assertTrue((site / "sample" / "_img" / "film.mp4").exists())


if __name__ == "__main__":
    unittest.main()
