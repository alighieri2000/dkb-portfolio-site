"""Gallery rows: three sizes, rows that always fill, and the auto-play switch."""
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


class PackRowsTests(unittest.TestCase):
    def test_rows_that_fit_are_kept(self):
        self.assertEqual(build.pack_rows(["third"] * 3 + ["half"] * 2 + ["full"]),
                         [["third"] * 3, ["half"] * 2, ["full"]])

    def test_short_rows_are_widened_so_nothing_is_left_empty(self):
        self.assertEqual(build.pack_rows(["third", "third", "half", "half"]), [["half", "half"], ["half", "half"]])
        self.assertEqual(build.pack_rows(["half", "third", "full"]), [["half", "half"], ["full"]])
        self.assertEqual(build.pack_rows(["third", "full", "half"]), [["full"], ["full"], ["full"]])
        self.assertEqual(build.pack_rows(["third"] * 4), [["third"] * 3, ["full"]])
        self.assertEqual(build.pack_rows([]), [])

    def test_every_row_fills_six_units_whatever_the_order(self):
        import itertools
        for sizes in itertools.product(("third", "half", "full"), repeat=6):
            rows = build.pack_rows(list(sizes))
            self.assertEqual(sum(len(r) for r in rows), 6)
            for row in rows:
                self.assertEqual(sum(build.UNITS[s] for s in row), 6, (sizes, rows))

    def test_size_names(self):
        for value, want in [("third", "third"), ("Half", "half"), ("square", "half"), ("small", "half"),
                            ("", "full"), ("full", "full"), ("anything", "full")]:
            self.assertEqual(build.cover_size({"size": value}), want)
        self.assertEqual(build.cover_size({}), "full")


class GalleryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.content, self.site = root / "content", root / "site"
        (self.content / "projects").mkdir(parents=True)
        self.site_json = {"name": "Test", "sections": [{"dir": "projects", "path": "", "title": "Work"}]}
        for target, name, value in [(build, "CONTENT", self.content), (studio, "CONTENT", self.content), (build, "SITE", self.site)]:
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch("builtins.print")
        patcher.start()
        self.addCleanup(patcher.stop)

    def add(self, slug, order, size, **more):
        folder = self.content / "projects" / slug
        folder.mkdir()
        Image.new("RGB", (40, 30), "red").save(folder / "one.png")
        studio.write_project(folder, dict({"title": slug, "cover": "one.png", "order": str(order), "size": size}, **more), "Body.")
        return folder

    def built(self):
        (self.content / "site.json").write_text(json.dumps(self.site_json))
        build.build()
        return (self.site / "index.html").read_text(encoding="utf-8")

    def classes(self, page):
        return re.findall(r'<a class="cover (third|half|full)[^"]*" href="([^"]+)/"', page)

    def test_covers_are_drawn_at_their_row_sizes(self):
        for i, size in enumerate(["third", "third", "third", "half", "half", "full", "third", "third"]):
            self.add(f"p{i}", i + 1, size)
        page = self.built()
        self.assertEqual(self.classes(page), [("third", "p0"), ("third", "p1"), ("third", "p2"), ("half", "p3"), ("half", "p4"),
                                              ("full", "p5"), ("half", "p6"), ("half", "p7")])   # the last two thirds fill their row
        third = re.search(r'href="p0/".*?<img class="still"[^>]*>', page, re.S).group(0)
        self.assertIn('sizes="(max-width:640px) 100vw, (max-width:900px) 50vw, 34vw"', third)
        half = re.search(r'href="p3/".*?<img class="still"[^>]*>', page, re.S).group(0)
        self.assertIn('sizes="(max-width:640px) 100vw, 50vw"', half)
        full = re.search(r'href="p5/".*?<img class="still"[^>]*>', page, re.S).group(0)
        self.assertIn('sizes="100vw"', full)

    def test_hidden_projects_do_not_take_a_place_on_the_live_site(self):
        self.add("a", 1, "third")
        self.add("b", 2, "third", draft="true")
        self.add("c", 3, "third")
        self.assertEqual(self.classes(self.built()), [("half", "a"), ("half", "c")])

    def test_autoplay_is_off_unless_the_site_asks_for_it(self):
        self.add("a", 1, "full")
        self.assertIn('<main class="covers">', self.built())
        self.site_json["autoplay"] = True
        self.assertIn('<main class="covers" data-autoplay>', self.built())

    def test_site_form_turns_autoplay_on_and_off(self):
        site = dict(self.site_json)
        form = {"name": "Test", "links": ""}
        studio.apply_site_fields(site, dict(form, autoplay="on"))
        self.assertIs(site["autoplay"], True)
        self.assertIn('name="autoplay" checked', studio.site_page(site=site))
        studio.apply_site_fields(site, form)   # an unticked box is simply absent from the form
        self.assertNotIn("autoplay", site)
        self.assertIn('name="autoplay" >', studio.site_page(site=site))

    def test_small_line_can_be_a_link(self):
        self.add("a", 1, "full")
        sec = self.site_json["sections"][0]
        sec["where"] = "Write to me & say hello"
        self.assertIn('<div class="where">Write to me &amp; say hello</div>', self.built())
        sec["where_link"] = "mailto:me@example.com"
        self.assertIn('<div class="where"><a href="mailto:me@example.com">Write to me &amp; say hello</a></div>', self.built())
        sec["where_link"] = "https://example.com/contact"
        self.assertIn('<a href="https://example.com/contact" target="_blank" rel="noopener">', self.built())

    def test_site_form_sets_and_clears_the_small_line_link(self):
        site = json.loads(json.dumps(self.site_json))
        form = {"name": "Test", "links": "", "sec0_where": "Write to me"}
        self.assertEqual(studio.apply_site_fields(site, dict(form, sec0_where_link="me@example.com")), [])
        self.assertEqual(site["sections"][0]["where_link"], "mailto:me@example.com")   # a bare address becomes a mail link
        self.assertIn('name="sec0_where_link" value="mailto:me@example.com"', studio.site_page(site=site))
        studio.apply_site_fields(site, form)                                # a form without the field leaves it alone
        self.assertEqual(site["sections"][0]["where_link"], "mailto:me@example.com")
        self.assertEqual(studio.apply_site_fields(site, dict(form, sec0_where_link="not a link")), ["small line link: not a link"])
        studio.apply_site_fields(site, dict(form, sec0_where_link=""))      # emptied on purpose
        self.assertNotIn("where_link", site["sections"][0])

    def test_editor_offers_three_sizes_and_lists_the_rows(self):
        self.add("a", 1, "third")
        self.add("b", 2, "half")
        self.add("c", 3, "full")
        self.add("d", 4, "third", draft="true")
        (self.content / "site.json").write_text(json.dumps(self.site_json))
        editor = studio.edit_page("projects", "a")
        self.assertIn('<option value="third" selected>', editor)
        self.assertIn('<option value="half">', editor)
        self.assertIn('<option value="full">', editor)
        places = studio.gallery_rows(studio.projects("projects"))
        self.assertEqual(places, {"a": (1, "half", "third"), "b": (1, "half", "half"), "c": (2, "full", "full")})
        listing = studio.index_page()
        self.assertIn("Row 1 · half", listing)
        self.assertIn("widened from third to fill the row", listing)
        self.assertIn("not shown", listing)   # the hidden project


if __name__ == "__main__":
    unittest.main()
