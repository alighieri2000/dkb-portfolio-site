"""A note left in a write-up as an HTML comment never reaches the built page."""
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


class NoteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.content, self.site = root / "content", root / "site"
        self.folder = self.content / "projects" / "sample"
        self.folder.mkdir(parents=True)
        Image.new("RGB", (40, 30), "red").save(self.folder / "one.png")
        (self.content / "site.json").write_text(json.dumps({"name": "Test", "sections": [
            {"dir": "projects", "path": "", "title": "Work"}]}))
        for target, name, value in [(build, "CONTENT", self.content), (studio, "CONTENT", self.content),
                                    (build, "SITE", self.site)]:
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch("builtins.print")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_comment_in_the_write_up_is_left_out_of_the_page(self):
        body = ("First line.\n\n<!-- note: check this fact -->\n\n![](one.png)\n\n"
                "<!-- a note\nover two lines -->\n\nLast line.")
        studio.write_project(self.folder, {"title": "Sample", "cover": "one.png"}, body)
        build.build()
        page = (self.site / "sample" / "index.html").read_text(encoding="utf-8")
        self.assertIn("First line.", page)
        self.assertIn("Last line.", page)
        self.assertIn("<figure>", page)
        self.assertNotIn("check this fact", page)
        self.assertNotIn("over two lines", page)


if __name__ == "__main__":
    unittest.main()
