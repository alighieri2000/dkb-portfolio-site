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


class SlideshowTests(unittest.TestCase):
    def test_build_editor_and_roundtrip(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            content = root / 'content'
            folder = content / 'projects' / 'sample'
            folder.mkdir(parents=True)
            for name, color in [('one.png', 'red'), ('two.png', 'blue')]:
                Image.new('RGB', (40, 30), color).save(folder / name)
            (folder / 'hover.mp4').write_bytes(b'')
            (content / 'site.json').write_text(json.dumps({'name': 'Test', 'sections': [
                {'dir': 'projects', 'path': '', 'title': 'Work'}]}))
            meta = {'title': 'Sample', 'cover': 'one.png', 'hover': 'hover.mp4',
                    'cover_mode': 'slideshow', 'slides': '["two.png", "one.png"]',
                    'slide_hold': '2.5', 'slide_fade': '0.7'}
            studio.write_project(folder, meta, 'Body stays intact.')
            with patch.object(build, 'CONTENT', content), patch.object(build, 'SITE', root / 'site'), patch.object(studio, 'CONTENT', content):
                build.build()
                page = (root / 'site' / 'index.html').read_text()
                self.assertIn('has-slideshow', page)
                self.assertNotIn('<video', page)
                self.assertIn('data-hold="2.5" data-fade="0.7"', page)
                self.assertIn('data-src="sample/_img/two-40.webp"', page)
                editor = studio.edit_page('projects', 'sample')
                self.assertIn('value="slideshow" selected', editor)
                self.assertIn('name="slide_hold"', editor)
                saved, body = studio.read_project(folder)
                self.assertEqual(json.loads(saved['slides']), ['two.png', 'one.png'])
                self.assertEqual(body, 'Body stays intact.')
                # Existing projects keep hover video behavior; explicit still mode suppresses it.
                for mode, video in [('clip', True), ('still', False)]:
                    meta['cover_mode'] = mode
                    studio.write_project(folder, meta, body)
                    build.build()
                    page = (root / 'site' / 'index.html').read_text()
                    self.assertEqual('<video' in page, video)
                    self.assertNotIn('has-slideshow', page)
                # A deleted selection degrades to the cover, without breaking a build.
                meta['cover_mode'] = 'slideshow'
                (folder / 'two.png').unlink()
                studio.write_project(folder, meta, body)
                build.build()
                self.assertNotIn('has-slideshow', (root / 'site' / 'index.html').read_text())

    def test_invalid_settings(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            Image.new('RGB', (2, 2)).save(folder / 'one.png')
            paths, hold, fade = build.slideshow_settings({
                'slides': '["../one.png", "one.png", "one.png", "missing.png", 12]',
                'slide_hold': 'nan', 'slide_fade': '-1'}, folder)
            self.assertEqual(paths, [folder / 'one.png'])
            self.assertEqual((hold, fade), (3, 0))
            self.assertEqual(build.slideshow_settings({'slides': '{broken'}, folder)[0], [])


if __name__ == '__main__':
    unittest.main()
