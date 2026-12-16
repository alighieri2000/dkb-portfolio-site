"""Pages link the styles and the script with a stamp that follows their contents."""
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build
import studio
from PIL import Image


class AssetStampTests(unittest.TestCase):
    def test_every_page_links_the_current_styles_and_script(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        content, site = root / "content", root / "site"
        folder = content / "projects" / "sample"
        folder.mkdir(parents=True)
        Image.new("RGB", (40, 30), "red").save(folder / "one.png")
        (content / "site.json").write_text(json.dumps({"name": "Test", "sections": [
            {"dir": "projects", "path": "", "title": "Work"}]}))
        assets = build.ROOT / "assets"
        want = hashlib.sha1((assets / "site.css").read_bytes() + (assets / "site.js").read_bytes()).hexdigest()[:8]
        with patch.object(build, "CONTENT", content), patch.object(studio, "CONTENT", content), \
                patch.object(build, "SITE", site), patch("builtins.print"):
            studio.write_project(folder, {"title": "Sample", "cover": "one.png"}, "Body.")
            build.build()
        for page in ("index.html", "sample/index.html", "404.html"):
            text = (site / page).read_text(encoding="utf-8")
            self.assertEqual(re.findall(r"assets/site\.css\?v=(\w+)", text), [want], page)
            if page != "404.html":
                self.assertEqual(re.findall(r"assets/site\.js\?v=(\w+)", text), [want], page)
            self.assertNotIn("{{v}}", text)


if __name__ == "__main__":
    unittest.main()
