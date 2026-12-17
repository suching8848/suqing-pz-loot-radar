"""Synthetic regression cases. No real world, Steam install or desktop is needed."""

import csv
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from atlas import header_rooms
from buildings import Town, evidence, meta_id, metadata
from planning import allocations, book, export_buildings, plan, set_done, status
from radar import Query, analyze
from test_radar import DICT, chunk


class BuildingTests(unittest.TestCase):
    def test_room_index_alignment(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "1_2.lotheader"
            blob = b"LOTH" + struct.pack("<ii4ii", 1, 0, 256, 256, 0, 1, 3)
            for i, name in enumerate([b"bedroom", b"emptyoutside", b"kitchen"]):
                blob += name + b"\n" + struct.pack("<7i", 0, 1, 10 + i * 4, 7, 4, 4, 0)
            blob += struct.pack("<5i", 1, 3, 0, 1, 2)
            path.write_bytes(blob)
            buildings = []
            self.assertEqual(len(header_rooms(path, buildings)), 2)
            self.assertEqual(len(buildings), 1)
            self.assertEqual([r[0][5] for r in buildings[0]], ["bedroom", "kitchen"])
            self.assertEqual(meta_id((1, 2), buildings[0][0]), 7 << 16 | 10)

    def test_grid_reader(self):
        blob = struct.pack(">4sI4i", b"META", 251, -1, 1, -1, 1) + struct.pack(
            ">IqHIqBiBBii", 1, 9, 1, 1, 7, 0, 1, 1, 0, 1, 0
        )
        self.assertEqual(metadata(blob, {(-1, 1)})[(-1, 1)], ({7: False}, {9: True}))
        with self.assertRaises((ValueError, struct.error)):
            metadata(blob[:-1], {(-1, 1)})
        with self.assertRaises(ValueError):
            metadata(b"????" + blob[4:], set())

    def test_exclusions_and_uncertainty(self):
        names = {"livingroom", "bathroom", "bedroom"}
        self.assertEqual(evidence(names, 3, 3, 0, True, True), 2)
        self.assertEqual(evidence(names, 3, 3, 0, None, None), 1)
        self.assertEqual(evidence(names, 3, 2, 0, True, True), 1)
        self.assertEqual(evidence(names, 3, 4, 1, True, True), 1)
        for other, n, wood, visited in [
            (names, 3, 1, True),
            (names, 21, 9, True),
            (names, 4, 0, False),
            (names | {"derelict"}, 4, 7, False),
            ({"garage"}, 2, 4, True),
            (names | {"empty"}, 4, 8, True),
        ]:
            self.assertFalse(evidence(other, n, wood, 0, visited, True))

    def test_wood_candidates_with_missing_or_negative_metadata(self):
        names = {"bedroom", "bathroom", "kitchen"}
        for visited in (False, None, True):
            for explored in (False, None, True):
                with self.subTest(visited=visited, explored=explored):
                    self.assertEqual(evidence(names, 8, 1, 2, visited, explored), 0)
                    self.assertEqual(evidence(names, 8, 2, 0, visited, explored), 1)
                    self.assertEqual(evidence(names, 8, 3, 1, visited, explored), 1)
                    expected = 2 if visited and explored else 1
                    for wood in (3, 4, 8, 9):
                        self.assertEqual(evidence(names, 8, wood, 0, visited, explored), expected)

    def test_boarded_home_with_older_building_state(self):
        # The chunk contains boards but map_meta still has negative flags.
        rooms = [
            [(1, 1, 2, 4, 0, "livingroom")],
            [(3, 1, 2, 4, 0, "bathroom")],
            [(1, 1, 4, 4, 1, "bedroom")],
        ]
        cell = (0, 0)
        key = meta_id(cell, [r[0] for r in rooms])
        flags = {meta_id(cell, r): False for r in rooms}
        town = Town()
        town.add(cell, rooms, {cell: ({key: False}, flags)}, {cell})
        house = town.find(2, 2, 0)
        boards = [(1, 0, 0, "木板"), (1, 0, 0, "木板"), (5, 2, 0, "木板"), (4, 5, 0, "木板")]
        town.assign(SimpleNamespace(places=[], barricades=boards, items={}))
        self.assertEqual((house.visited, house.explored, len(house.wood)), (False, False, 3))
        self.assertEqual(town.clues, [house])
        self.assertEqual(house.signal, 1)
        page = book({}, "test")
        page["reviews"][house.key] = "no"
        self.assertEqual(status(house, page), -1)
        page["reviews"][house.key] = "yes"
        self.assertEqual(status(house, page), 3)
        del page["reviews"][house.key]
        self.assertEqual(status(house, page), 1)

    def test_adjacency_and_duplicate_planks(self):
        town = Town()
        for x in (1, 6):
            town.add((0, 0), [[(x, 0, 4, 4, 0, "bedroom")]], {}, {(0, 0)})
        a = town.find(2, 2, 0)
        b = town.find(6, 1, 0)
        self.assertIsNotNone(a)
        self.assertIsNot(a, b)
        self.assertIsNone(town.find(5, 0, 0))
        town.board(5, 1, 0, "木板")
        town.board(2, 2, 0, "木板")
        town.board(2, 0, 1, "木板")
        self.assertFalse(a.wood or b.wood)
        town.board(1, 1, 0, "木板")
        town.board(1, 1, 0, "木板")
        self.assertEqual(len(a.wood), 1)
        town.basements([(2, 2, "test")], [[(1, 1, 3, 3, -1, "storage")]])
        self.assertIs(town.find(2, 2, -1), a)


class PlanTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        folder = self.root / "world"
        m = folder / "map" / "13"
        m.mkdir(parents=True)
        (m / "8.bin").write_bytes(chunk(quantity=2))
        (m / "9.bin").write_bytes(chunk(quantity=4))
        (m / "24.bin").write_bytes(chunk(quantity=9))
        (folder / "WorldDictionaryReadable.lua").write_bytes(DICT)
        with patch("radar.atlas.assets", return_value=({"CN": {}, "EN": {}}, [])):
            self.w = analyze(folder)
        self.w.players = [("A", 107.5, 67.5, 0)]
        town = self.w.atlas.town
        town.add((0, 0), [[(104, 64, 8, 12, 0, "livingroom")]], {}, {(13, 8), (13, 9)})
        town.assign(self.w)
        self.w.center(0)
        self.b = town.find(107, 67, 0)
        self.prefs = {}
        self.page = book(self.prefs, self.w.uid)
        self.code = self.w.items[13].code
        self.page["wanted"][self.code] = 5

    def test_aggregate_and_clip(self):
        self.assertEqual((self.b.total, len(self.b.counts), len(self.b.places)), (6, 1, 2))
        j = plan(self.w, self.prefs)
        self.assertFalse(j.remaining)
        self.assertEqual(len(j.stops), 1)
        self.assertEqual(j.stops[0].building, self.b.key)
        self.assertEqual(sorted(n for _, n in allocations(j.stops[0])), [2, 3])

    def test_independent_done_and_checked(self):
        p = self.b.places[0]
        self.prefs["checked"] = {self.w.uid: [p.key]}
        set_done(self.page, self.b.key, True)
        self.assertEqual(len(Query().run(self.w, self.prefs)), 1)
        self.assertEqual(plan(self.w, self.prefs).available[self.code], 9)
        self.assertEqual(len(Query(hide=False).run(self.w, self.prefs)), 3)
        set_done(self.page, self.b.key, False)
        self.assertEqual(len(Query().run(self.w, self.prefs)), 2)
        self.assertEqual(self.prefs["checked"][self.w.uid], [p.key])

    def test_missing_and_unknown(self):
        self.page["wanted"][self.code] = 16
        self.assertEqual(plan(self.w, self.prefs).remaining, {self.code: 1})
        outside = next(p for p in self.w.places if not p.building)
        outside.x = outside.y = None
        j = plan(self.w, self.prefs)
        self.assertEqual((j.remaining[self.code], j.unknown[self.code]), (10, 9))

    def test_pin_and_paused(self):
        self.page["pins"] = [dict(id="x", x=113, y=67, name="test", visit=True)]
        self.page["paused"] = [self.code]
        j = plan(self.w, self.prefs)
        self.assertEqual(len(j.stops), 1)
        self.assertTrue(j.stops[0].pin)
        self.assertEqual(j.distance, 6)
        self.assertFalse(book(self.prefs, "other")["pins"])
        self.assertFalse(book(self.prefs, "other")["wanted"])

    def test_reviews_and_export(self):
        self.b.signal = 2
        f = self.root / "report.csv"
        self.assertEqual(export_buildings(f, self.w, self.page, True), 1)
        self.page["reviews"][self.b.key] = "no"
        self.assertEqual(export_buildings(f, self.w, self.page, True), 0)
        self.page["reviews"][self.b.key] = "yes"
        self.assertEqual(status(self.b, self.page), 3)
        self.assertEqual(export_buildings(f, self.w, self.page, True), 1)
        with f.open(encoding="utf-8-sig") as file:
            rows = list(csv.reader(file))
        self.assertEqual(rows[1][1], "手动确认")
        self.assertEqual(len(rows[0]), len(rows[1]))


if __name__ == "__main__":
    unittest.main()
