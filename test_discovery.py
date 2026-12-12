"""Regression tests for filter semantics, grouping, spatial queries and icon metadata."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from discovery import collect, heading, matches, pronunciation, stamp, terms
from localicons import scripts
from radar import Query, analyze
from test_radar import DICT, chunk


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.world = self.base / "World"
        m = self.world / "map/13"
        m.mkdir(parents=True)
        (m / "8.bin").write_bytes(chunk(quantity=2))
        (m / "9.bin").write_bytes(chunk(quantity=5))
        (m / "10.bin").write_bytes(chunk(quantity=7))
        (self.world / "WorldDictionaryReadable.lua").write_bytes(DICT)
        with patch("radar.atlas.assets", return_value=({"CN": {}, "EN": {}}, [])):
            self.w = analyze(self.world)
        self.w.players = [("A", 107.5, 84.5, 0)]
        self.w.center(0)

    def test_phonetic_and_tokens(self):
        m = SimpleNamespace(name="传奇背包制作指南", text="传奇背包制作指南 lb.lbmaglegendary lbb42")
        for query in (
            "传奇 背包",
            "CQBB",
            "chuanqibeibao",
            "扎带，cqbb",
            "鞋子、背包 LBB42",
            "LB.LBMAGLEGENDARY",
        ):
            self.assertTrue(matches(m, terms(query)), query)
        self.assertFalse(matches(m, terms("背包 罐头")))
        self.assertEqual(pronunciation("LCD"), ("", ""))
        self.assertEqual(len(Query("fdj").run(self.w, {})), 3)

    def test_nearest_and_exact_rows(self):
        for mode in ("grade", "name", "distance"):
            result = collect(self.w, Query(order=mode), {})
            self.assertEqual(result.count, 14)
            self.assertEqual(len(result.rows), 3)
            self.assertEqual(result.list_rows(True), [13])
            q, n, bins = result.groups[13]
            self.assertEqual((q, bins), (14, 3))
            self.assertEqual(result.rows[n].at.y, 83)
            self.assertEqual([result.rows[i].count for i in result.positions(13)], [7, 5, 2])
            self.assertEqual(heading(self.w, result.rows[n].at), "北")

    def test_window_and_radius_and_mark(self):
        q = Query(radius=12)
        rect = (107.5, 75.5, 108, 83.5)
        hits = q.run(self.w, {}, bounds=rect)
        self.assertEqual([h.at.y for h in hits], [75])
        grid = self.w.grid
        self.w.grid = {}
        self.assertEqual(q.run(self.w, {}, bounds=rect), hits)
        self.w.grid = grid
        marks = {"checked": {self.w.uid: [hits[0].at.key]}}
        self.assertFalse(q.run(self.w, marks, bounds=rect))
        self.assertEqual(q.run(self.w, {}, bounds=(100, 0, 105, 400)), [])
        self.assertEqual(stamp(self.w, hits[0])[2:], (107, 75, 0))

    def test_manual_reference_is_separate(self):
        self.w.anchor = ("临时点", 107.5, 67.5, 0)
        self.w.center(len(self.w.players))
        self.assertEqual(self.w.origin, self.w.anchor)
        self.assertEqual(len(self.w.players), 1)
        self.assertEqual(collect(self.w, Query(radius=2), {}).count, 2)
        self.w.center(0)
        self.assertEqual(collect(self.w, Query(radius=2), {}).count, 7)

    def test_filters_compose(self):
        prefs = {"favorites": ["Base.ElectronicsMag4"]}
        self.assertEqual(len(Query("发电机", starred=True, floor=0).run(self.w, prefs)), 3)
        self.assertFalse(Query("发电机", floor=-1).run(self.w, prefs))
        self.assertFalse(Query("发电机", rank=5).run(self.w, prefs))
        self.assertFalse(Query("发电机", starred=True).run(self.w, {}))

    def test_texture_list_and_fallback(self):
        root = self.base / "media"
        (root / "scripts").mkdir(parents=True)
        (root / "scripts/a.txt").write_text(
            """
            module Demo {
                item Satchel { IconsForTexture = Pack_Sage;Pack_Ivory, }
                item Book { Icon = TextBook, }
                // item Ignore { Icon = Test, }
            }
        """,
            "utf8",
        )
        self.assertEqual(dict(scripts(root)), {"Demo.Satchel": "pack_sage", "Demo.Book": "textbook"})

    def test_superseded_request(self):
        def cancelled():
            raise InterruptedError()

        with self.assertRaises(InterruptedError):
            collect(self.w, Query(), {}, checkpoint=cancelled)


if __name__ == "__main__":
    unittest.main()
