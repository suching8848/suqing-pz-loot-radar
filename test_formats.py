"""Offline world upgrade fixtures. All coordinates and item records are synthetic."""

import sqlite3
import struct
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from atlas import basement_data
from buildings import metadata
from chunks import decode
from coverage_info import guidance
from dialogs import report
from radar import Query, analyze
from sources import InvalidSave, revision
from test_radar import DICT, chunk, named, silent
from version import CURRENT, LEGACY
from watch import PendingWrite, refresh_snapshot


def map_version(version):
    name = "Muldraugh, KY"
    return struct.pack(">II", version, len(name)) + name.encode("utf-16-be")


def meta(version):
    return struct.pack(">4sI4iIqHIqBiBBii", b"META", version, 0, 0, 0, 0, 1, 9, 1, 1, 7, 0, 1, 1, 0, 1, 0)


def basement(version):
    return (
        struct.pack(">4sIIIiiihhH", b"BSMT", version, 1, 1, 107, 67, 0, 2, 3, 4)
        + b"demo"
        + struct.pack(">IHH", 1, 1, 4)
        + b"room"
        + struct.pack(">bHhhhh", -1, 1, 107, 67, 2, 3)
    )


def vehicles(rows):
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE vehicles(id,x,y,worldversion,data,inMeta)")
        raw = bytes(10) + struct.pack(">fff", 107.5, 67.5, 0) + bytes(25) + named(b"trunk", 2)
        for i, (v, x) in enumerate(rows):
            db.execute("INSERT INTO vehicles VALUES(?,?,67.5,?,?,0)", (i, x, v, raw))
        return db.serialize()


class WorldFormats(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.world = self.base / "Sandbox"
        self.folder = self.world / "map/13"
        self.folder.mkdir(parents=True)
        self.cache = self.base / "cache"
        self.game = self.base / "game"
        self.prefs = {"game": str(self.game)}
        (self.game / "media/maps/Muldraugh, KY").mkdir(parents=True)
        (self.folder / "8.bin").write_bytes(chunk(251))
        (self.world / "WorldDictionaryReadable.lua").write_bytes(DICT)
        (self.world / "mods.txt").write_bytes(b"mods {mod=Demo,}")
        (self.world / "map_worldgen.bin").write_bytes(b"WGEN" + bytes(22))
        (self.world / "map_ver.bin").write_bytes(map_version(253))
        (self.world / "map_meta.bin").write_bytes(meta(253))
        (self.world / "map_basements.bin").write_bytes(basement(253))
        (self.world / "vehicles.db").write_bytes(vehicles([(251, 107.5), (253, 107.5)]))
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE localPlayers(id,name,x,y,z,isDead)")
            db.execute("INSERT INTO localPlayers VALUES(1,'demo',107,67,0,0)")
            (self.world / "players.db").write_bytes(db.serialize())
        for branch in ("42.22", "42.23", "42.24"):
            mod = self.base / "Zomboid/mods/Demo" / branch
            mod.mkdir(parents=True)
            (mod / "mod.info").write_text(f"id=Demo\nversionMin={branch}\nversionMax={branch}\n")
        self.enterContext(patch("modmatch.Path.home", return_value=self.base))
        self.enterContext(patch("modmatch.libraries", return_value=[]))

    def scan(self):
        return analyze(self.world, self.prefs, cache=self.cache)

    def test_mixed_full_save_and_cache(self):
        (self.folder / "9.bin").write_bytes(chunk(253, quantity=5))
        (self.folder / "10.bin").write_bytes(chunk(249))
        w = self.scan()
        self.assertEqual(w.versions, {249: 1, 251: 1, 253: 1})
        self.assertEqual(w.gaps, {})
        self.assertFalse(w.skipped)
        self.assertEqual(w.cached, 0)
        self.assertEqual(w.profile.rows[0].selected.branch, "42.23")
        self.assertEqual(w.stats["vehicle_stacks"], 2)
        self.assertEqual(w.stats["quantity"], 15)
        self.assertEqual(len(w.players), 1)
        self.assertIn("B42.23.0", report(w))
        hits = Query("ElectronicsMag4", rank=0).run(w, {})
        self.assertIn((107, 75, 0, 5), [(h.at.x, h.at.y, h.at.z, h.count) for h in hits])
        cached = self.scan()
        self.assertEqual(cached.cached, 3)
        self.assertEqual(cached.stats, w.stats)
        self.assertEqual(cached.profile.target, CURRENT)
        self.assertFalse(cached.gaps)

    def test_header_or_meta_can_upgrade_untouched_chunks(self):
        self.assertEqual(self.scan().profile.target, CURRENT)
        (self.world / "map_ver.bin").unlink()
        (self.world / "map_basements.bin").write_bytes(basement(249))
        self.assertEqual(self.scan().profile.target, CURRENT)
        (self.world / "map_meta.bin").unlink()
        (self.world / "map_basements.bin").write_bytes(basement(251))
        (self.world / "vehicles.db").write_bytes(vehicles([(251, 107.5)]))
        self.assertEqual(self.scan().profile.target, LEGACY)
        (self.folder / "9.bin").write_bytes(chunk(253))
        self.assertEqual(self.scan().profile.target, CURRENT)

    def test_partial_server_uses_worldgen_or_basement_header(self):
        (self.world / "map_ver.bin").unlink()
        (self.world / "map_meta.bin").unlink()
        self.assertEqual(self.scan().profile.target, CURRENT)
        (self.world / "map_basements.bin").write_bytes(basement(249))
        path = self.world / "map_worldgen.bin"
        path.write_bytes(struct.pack(">4sI", b"WGEN", 253) + bytes(18))
        w = self.scan()
        self.assertEqual(w.profile.target, CURRENT)
        self.assertIn("map_meta.bin", w.gaps)
        self.assertIn("map_ver.bin", w.gaps)
        path.write_bytes(struct.pack(">4sI", b"WGEN", 253))
        self.assertEqual(self.scan().profile.target, LEGACY)
        self.assertIn("map_worldgen.bin", self.scan().gaps)

    def test_mixed_archive_and_old_snapshot_are_isolated(self):
        (self.folder / "9.bin").write_bytes(chunk(253, quantity=6))
        archive = self.base / "world.zip"
        with zipfile.ZipFile(archive, "w") as z:
            for f in self.world.rglob("*"):
                if f.is_file():
                    z.write(f, f.relative_to(self.base))
        (self.folder / "9.bin").unlink()
        (self.world / "map_meta.bin").write_bytes(meta(251))
        (self.world / "map_ver.bin").write_bytes(map_version(251))
        (self.world / "map_basements.bin").write_bytes(basement(249))
        (self.world / "vehicles.db").write_bytes(vehicles([(251, 107.5)]))
        old = self.scan()
        new = analyze(archive, self.prefs, cache=self.cache)
        self.assertEqual(new.profile.target, CURRENT)
        self.assertEqual(new.stats["quantity"], 13)
        self.assertFalse(new.gaps)
        self.assertEqual(old.uid, new.uid)
        self.assertEqual(old.profile.rows[0].selected.branch, "42.22")
        self.assertEqual(self.scan().profile.target, LEGACY)
        self.assertFalse(old.gaps)
        self.assertIn("B42.22.2", report(old))

    def test_vehicle_rejects_mismatched_positions_and_future_versions(self):
        (self.world / "vehicles.db").write_bytes(
            vehicles([(253, 1000), (253, None), (254, 107.5), (253, 107.5)])
        )
        w = self.scan()
        self.assertEqual(len(w.cars), 1)
        self.assertEqual(w.stats["vehicle_stacks"], 1)
        self.assertIn("3 条", w.gaps["vehicles.db"])
        self.assertIn("254", w.gaps["vehicles.db"])

    def test_metadata_and_basement_layout(self):
        self.assertEqual(metadata(meta(253), {(0, 0)})[0, 0], ({7: False}, {9: True}))
        self.assertEqual(
            basement_data(basement(253)),
            ([(107, 67, "demo")], [(107, 67, 2, 3, -1, "room")]),
        )
        for broken in (basement(253) + b"x", basement(253)[:-2], basement(254)):
            with self.assertRaises((ValueError, struct.error)):
                basement_data(broken)
        for broken in (meta(253)[:-2], meta(254)):
            with self.assertRaises((ValueError, struct.error)):
                metadata(broken, {(0, 0)})

    def test_unknown_format_is_not_hidden(self):
        (self.folder / "9.bin").write_bytes(chunk(254))
        (self.world / "map_meta.bin").write_bytes(meta(254))
        (self.world / "map_basements.bin").write_bytes(basement(254))
        w = self.scan()
        self.assertEqual(set(w.gaps), {"map", "map_meta.bin", "map_basements.bin"})
        self.assertTrue(all("254" in v for v in w.gaps.values()))
        self.assertIn("重新选择同一目录无法补齐", "\n".join(guidance(w.gaps)))
        (self.folder / "8.bin").unlink()
        with self.assertRaisesRegex(InvalidSave, "254"):
            self.scan()

    def test_crc_debug_length_and_refresh_protection(self):
        good = chunk(253)
        for d in (good[:-1], good[:-1] + b"\x01", b"\x01" + good[1:], chunk(252), chunk(254)):
            self.assertTrue(decode(d, (0, 0), {13: 1})[2])
        previous = self.scan()
        (self.folder / "9.bin").write_bytes(good)
        w = refresh_snapshot(previous, revision(self.world), self.prefs, self.cache, silent)
        self.assertEqual(w.cached, 1)
        self.assertEqual(w.stats["quantity"], 10)
        (self.folder / "9.bin").write_bytes(good[:-1])
        with self.assertRaises(PendingWrite):
            refresh_snapshot(w, revision(self.world), self.prefs, self.cache, silent)
        self.assertEqual(len(w.chunks), 2)
