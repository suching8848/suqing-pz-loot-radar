"""Local fixtures only. These tests never start the game, scan a user profile, or show a window."""

import csv
from pathlib import Path
import sqlite3
import struct
import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

from chunks import Box, decode
from coverage_info import guidance, inspect_source, summary
from dialogs import report
from machines import export_machines, filtered, record
from radar import analyze
from sources import NoDictionary, revision
from test_radar import DICT, silent
from test_update import dropped, fixture, single, square
from watch import PendingWrite, refresh_snapshot


def machine(sheet, tile, code):
    gen = code.startswith("Generator")
    raw = ("Base." + code).encode()
    return (
        struct.pack(">BBBI B", 2, 1, 22 if gen else 18, (sheet - 1) * 1024 + tile, 64)
        + (b"\x00\x11generatorFullType\x00" if gen else b"\x00\x09\x00\x01")
        + struct.pack(">H", len(raw))
        + raw
    )


def demo():
    return {
        8: single(machine(178, 0, "Generator"), dropped()),
        9: single(machine(7, 16, "Smelting_Furnace")),
        10: fixture({-1: square(-1, [machine(290, 72, "Loom")]), 0: square(0)}),
    }


def make_demo(path):
    with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as arc:
        arc.writestr("Demo/WorldDictionaryReadable.lua", DICT)
        for y, chunk in demo().items():
            arc.writestr(f"Demo/map/13/{y}.bin", chunk)


class MachineTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.save = self.base / "World"
        self.folder = self.save / "map" / "13"
        self.folder.mkdir(parents=True)
        for y, chunk in demo().items():
            (self.folder / f"{y}.bin").write_bytes(chunk)
        self.di = self.save / "WorldDictionaryReadable.lua"
        self.di.write_bytes(DICT)
        self.cache = self.base / "cache"
        stub = patch("radar.atlas.assets", return_value=({"CN": {}, "EN": {}}, []))
        stub.start()
        self.addCleanup(stub.stop)

    def test_placed_floor_cache_and_csv(self):
        w = analyze(self.save, cache=self.cache)
        self.assertEqual((w.stats["boxes"], w.stats["quantity"], w.stats["ground"]), (0, 1, 1))
        self.assertEqual(len(w.machines), 3)
        loom = filtered(w, "织布机 107，83")[0]
        self.assertEqual(loom.z, -1)
        self.assertEqual(filtered(w, "base.loom", "织布机"), [loom])
        self.assertFalse(filtered(w, "织布机", "熔炉"))
        w.origin = ("自选", 107, 82, 0)
        self.assertIs(filtered(w)[0], loom)
        other = analyze(self.save / "map", cache=self.cache)
        self.assertEqual(other.cached, 3)
        self.assertEqual(w.machines, other.machines)
        csvfile = self.base / "sample.csv"
        export_machines(csvfile, [loom], None)
        with csvfile.open(encoding="utf-8-sig", newline="") as f:
            row = next(csv.DictReader(f))
        self.assertEqual((row["Z"], row["位置精度"]), ("-1", "XYZ"))
        self.assertTrue(row["来源"].startswith("map/13/10.bin"))

    def test_false_positive_and_version(self):
        gen = machine(178, 0, "Generator")
        wrong = machine(178, 0, "Generator_Old")
        for v in (249, 250, 251, 253):
            for item in (gen[:10], gen[10:], dropped(content=gen), wrong, gen[:2] + b"\x12" + gen[3:]):
                data = fixture({0: square(0, [item])}, v)
                self.assertFalse([b for b in decode(data, (0, 0), {13: 1})[1] if b.group == "地图设备"])
            self.assertEqual(
                decode(fixture({0: square(0, [gen])}, v), (0, 0), {})[1][0].kind, "Generator"
            )

    def test_parts_merge_across_chunks_and_floors(self):
        w = SimpleNamespace(machines={}, atlas=SimpleNamespace(room=lambda *_: ""))

        def add(sheet, tile, x, y, z):
            record(
                w,
                (x // 8, y // 8),
                Box("", 2, 5, False, False, 0, [], x, y, z, "地图设备", str((sheet - 1) * 1024 + tile)),
            )

        for tile, x, y in [(10, 8, 8), (8, 7, 8), (9, 8, 7), (11, 7, 7)]:
            add(282, tile, x, y, 0)
        self.assertEqual(len(w.machines), 1)
        m = next(iter(w.machines.values()))
        self.assertEqual((m.x, m.y, len(m.parts), m.expected), (7, 7, 4, 4))
        add(282, 10, 8, 8, 1)
        add(290, 83, 7, 7, 1)
        add(290, 84, 8, 7, 1)
        add(290, 80, 7, 8, 2)
        add(290, 81, 7, 7, 2)
        self.assertEqual(len(w.machines), 4)
        partial = next(m for m in w.machines.values() if m.expected > len(m.parts))
        self.assertEqual((partial.x, partial.y, partial.z), (8, 8, 1))
        self.assertIn("1/4", partial.state)
        add(290, 80, 7, 8, None)
        add(290, 81, 7, 7, None)
        self.assertEqual(len(w.machines), 6)

    def test_only_map_and_dictionary(self):
        arc = self.base / "demo.zip"
        make_demo(arc)
        w = analyze(arc)
        self.assertEqual(len(w.gaps), 6)
        self.assertIn("数据不全", summary(w.gaps))
        result = report(w)
        for name in w.gaps:
            self.assertIn(name, result)
        self.assertIn("车辆位置与车内物资未读取", result)
        self.assertNotIn("车辆  ·  0 辆", result)
        self.assertIn("F5", result)
        self.assertIn("入口数据未读取", result)
        self.di.unlink()
        with self.assertRaises(NoDictionary):
            analyze(self.save / "map")

    def test_file_loss_and_recovery(self):
        vehicle = self.save / "vehicles.db"
        db = sqlite3.connect(":memory:")
        try:
            db.execute("create table vehicles(id,x,y,worldversion,data,inMeta)")
            raw = db.serialize()
        finally:
            db.close()
        vehicle.write_bytes(raw)
        w = analyze(self.save / "map", cache=self.cache)
        self.assertNotIn("vehicles.db", w.gaps)
        self.assertIn("车辆  ·  0 辆", report(w))
        vehicle.unlink()
        with self.assertRaises(PendingWrite) as e:
            refresh_snapshot(w, revision(self.save), {}, self.cache, silent)
        self.assertIn("vehicles.db", e.exception.gaps)
        self.assertTrue(w.has_vehicles)
        partial = analyze(self.save / "map", cache=self.cache)
        self.assertFalse(partial.has_vehicles)
        vehicle.write_bytes(raw)
        fixed = refresh_snapshot(partial, revision(self.save), {}, self.cache, silent)
        self.assertNotIn("vehicles.db", fixed.gaps)
        self.assertEqual(fixed.cached, 3)
        self.assertEqual(fixed.machines, partial.machines)

    def test_unreadable_journal_and_missing_chunk(self):
        w = analyze(self.save)
        (self.folder / "9.bin").unlink()
        with self.assertRaises(PendingWrite) as problem:
            refresh_snapshot(w, revision(self.save), {}, self.cache, silent)
        self.assertIn("map", problem.exception.gaps)
        for k in (
            "players.db",
            "map_meta.bin",
            "map_basements.bin",
            "vehicles.db",
            "map_ver.bin",
            "map_worldgen.bin",
        ):
            (self.save / k).write_bytes(b"bad")
        (self.folder / "9.bin").write_bytes(b"broken")
        w = analyze(self.save)
        self.assertIn("map", w.gaps)
        self.assertEqual(w.gaps["vehicles.db"], "车辆表不可用")
        self.assertEqual(w.gaps["players.db"], "角色表不可用")
        self.assertEqual(w.gaps["map_meta.bin"], "格式异常")
        self.assertEqual(w.gaps["map_basements.bin"], "格式异常")
        (self.save / "vehicles.db-wal").write_bytes(b"busy")
        self.assertEqual(analyze(self.save).gaps["vehicles.db"], "写入日志未合并")

    def test_complete_header_hides_banner(self):
        files = {
            "players.db": b"x",
            "vehicles.db": b"x",
            "map_meta.bin": b"x",
            "map_worldgen.bin": b"WGEN" + bytes(22),
            "map_basements.bin": b"x",
            "map_ver.bin": struct.pack(">II", 251, 1) + b"\0X",
        }
        gaps = inspect_source(SimpleNamespace(aux=files))
        self.assertFalse(gaps)
        self.assertEqual(summary(gaps), "")
        self.assertEqual(guidance(gaps), [])
