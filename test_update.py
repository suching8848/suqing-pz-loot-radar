"""Synthetic saves for the v0.4.0 reader and automatic refresh policy."""

import csv
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile
import zlib

from buildings import Town
from chunks import Box, decode, world_items
from comparison import compare
from planning import allocations, book, plan
from radar import Query, analyze, export_csv
from sources import InvalidSave, Revision, revision
from test_radar import DICT, chunk, named, silent
from watch import PendingWrite, Watch, refresh_snapshot


def dropped(uid=77, rid=13, content=b"", flags=0, tail=b"", x=0.4):
    item = struct.pack(">HBIB", rid, 255, uid, 0) + content
    return (
        b"\x04\x01\x06"
        + struct.pack(">5fI", x, 0.55, 0.375, 0, 0, len(item))
        + item
        + struct.pack(">dB", 1250.5, flags)
        + tail
    )


def square(z, objects=(), sprite=0x5411, erosion=b"\x03\xfb\x02\x00", visible=1):
    # A terrain object, optional placed items, then the seen mask.
    terrain = b"\x00\x01\x00" + struct.pack(">IB", sprite, 16)
    n = len(objects) + 1
    head = bytes([16 + (1, 3, 5, 9)[min(n, 4) - 1]]) + (struct.pack(">H", n) if n >= 4 else b"")
    return (erosion if z == 0 else b"\0") + head + terrain + b"".join(objects) + bytes([visible])


def fixture(levels, version=251, attachments=False):
    payload = bytearray(b"\0\x0f\0\1\x1f" + struct.pack(">H", int(attachments)))
    if attachments:
        payload.extend(struct.pack(">iii", 107, 67, 0))
    payload.extend(struct.pack(">iii", max(levels), min(levels), 0))
    for i in range(64):
        col = levels if i == 27 else {0: square(0)}
        payload.extend(struct.pack(">Q", sum(1 << (32 + z) for z in col)))
        for z in sorted(col):
            payload.extend(col[z])
    payload.extend(bytes(24))
    return struct.pack(">BIIQ", 0, version, 17 + len(payload), zlib.crc32(payload)) + payload


def single(*drops):
    return fixture({0: square(0, drops)})


class GroundTests(unittest.TestCase):
    def test_world_entity_and_nested_payload(self):
        inner = dropped(85)
        tail = b"\x01" + struct.pack(">IH", 4, 2) + b"ok"
        d = single(dropped(content=named() + inner, flags=3, tail=tail), dropped(78, flags=4))
        _, boxes, issue = decode(d, (13, 8), {13: 1})
        self.assertFalse(issue)
        self.assertEqual(
            [(b.kind, b.extra, b.x, b.y, b.z) for b in boxes],
            [("地面散落", "77", 107, 67, 0), ("地面散落", "78", 107, 67, 0)],
        )
        self.assertEqual(boxes[0].end, boxes[1].start)
        for b in boxes:
            self.assertEqual(b.items, [(13, 1, b.start + 23)])

    def test_reject_invalid_or_contained(self):
        valid = dropped()
        for bad in [
            valid[:-1],
            valid[:23] + b"\xff" * 4 + valid[27:],
            dropped(rid=999),
            dropped(x=float("nan")),
            dropped(flags=8),
            dropped(flags=2, tail=b"\x01\xff\xff\xff\xff"),
        ]:
            self.assertEqual(world_items(bad, {13: 1}, []), [])
        parent = Box("crate", 0, len(valid) + 1, False, False, 30, [])
        self.assertEqual(world_items(b"\x01" + valid, {13: 1}, [parent]), [])

    def test_noncontiguous_mask_roof_and_partial_attachments(self):
        for version in (249, 250, 251, 253):
            layers = {
                z: square(z, [dropped(z + 10)], sprite=s)
                for z, s in [(-2, 0x5411), (-1, 0x5411), (0, 0x600D), (2, 0x34481009), (8, 0x76FC28F1)]
            }
            _, boxes, issue = decode(fixture(layers, version, True), (13, 8), {13: 1})
            self.assertFalse(issue)
            self.assertEqual([(b.x, b.y, b.z) for b in boxes], [(107, 67, z) for z in layers])

    def test_erosion_regions_and_basement(self):
        data = bytes.fromhex("052802b6020004000102002200102e3700")
        d = fixture(
            {
                -2: square(-2, [dropped(1)]),
                -1: square(-1, [dropped(2)]),
                0: square(0, [dropped(3)], erosion=data),
            }
        )
        self.assertEqual([b.z for b in decode(d, (0, 0), {13: 1})[1]], [-2, -1, 0])

    def test_floor_like_item_bytes_do_not_create_a_level(self):
        fake = b"\x00" + square(1) + b"\x00" + square(0)
        d = fixture(
            {-1: square(-1, [dropped(2, content=fake)]), 0: square(0, [dropped(3)]), 1: square(1)}
        )
        self.assertEqual([b.z for b in decode(d, (0, 0), {13: 1})[1]], [-1, 0])

    def test_ambiguous_roof_keeps_basement_and_unknown(self):
        d = fixture({-1: square(-1, [dropped(1)]), 0: square(0, [dropped(2)]), 1: b"\x00" * 12})
        boxes = decode(d, (0, 0), {13: 1})[1]
        self.assertEqual([b.z for b in boxes], [-1, None])

    def test_extra_mask_must_pass_terrain_check(self):
        fake = bytes.fromhex("0000000100000000070000000100000072195eff19948d28")
        d = fixture({0: square(0, [dropped()], visible=0) + fake + b"\0"})
        self.assertEqual(decode(d, (13, 8), {13: 1})[1][0].z, 0)

    def test_one_entrance_only(self):
        rows = [(105, 66, 5, 5, -1, "storage"), (107, 66, 4, 4, -2, "garage")]
        entry = (105, 65, "entrance")
        t = Town()
        t.basements([entry], [rows])
        self.assertEqual(t.entrance(107, 67, -2), entry)
        self.assertIsNone(t.entrance(107, 67, 0))
        self.assertIsNone(t.entrance(107, 67, None))
        t = Town()
        t.basements([entry, (106, 65, "other")], [rows])
        self.assertIsNone(t.entrance(107, 67, -1))


class RefreshTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.world = self.base / "Test"
        self.folder = self.world / "map" / "13"
        self.folder.mkdir(parents=True)
        self.path = self.folder / "8.bin"
        self.path.write_bytes(single(dropped(), dropped(78)))
        self.di = self.world / "WorldDictionaryReadable.lua"
        self.di.write_bytes(DICT)
        self.cache = self.base / "cache"
        stub = patch("radar.atlas.assets", return_value=({"CN": {}, "EN": {}}, []))
        stub.start()
        self.addCleanup(stub.stop)

    def test_filter_mark_route_and_export(self):
        (self.folder / "9.bin").write_bytes(chunk())
        w = analyze(self.world)
        self.assertEqual((w.stats["stacks"], w.stats["ground"], w.stats["quantity"]), (1, 2, 5))
        d = Query(rank=0, origin="ground").run(w, {})
        self.assertEqual(len(d), 2)
        self.assertEqual(len(Query(rank=0, origin="map").run(w, {})), 1)
        self.assertFalse(Query(rank=0, origin="cars").run(w, {}))
        prefs = {"checked": {w.uid: [d[0].at.key]}}
        self.assertEqual(Query(rank=0, origin="ground").run(w, prefs), [d[1]])
        book(prefs, w.uid)["wanted"][w.items[13].code] = 4
        trip = plan(w, prefs)
        self.assertFalse(trip.remaining)
        self.assertEqual(sum(n for stop in trip.stops for h, n in allocations(stop) if h.at.ground), 1)
        d[1].at.entry = (4, 5, "header")
        export_csv(self.base / "items.csv", w, d)
        with (self.base / "items.csv").open(encoding="utf-8-sig") as fp:
            rows = list(csv.DictReader(fp))
        self.assertEqual(rows[1]["物资来源"], "地面散落")
        self.assertEqual(rows[1]["入口线索 X"], "4")

    def test_real_directory_change_cache_and_diff(self):
        (self.folder / "9.bin").write_bytes(chunk())
        w = analyze(self.world, cache=self.cache)
        watch = Watch()
        self.assertEqual(watch.observe(w.revision, revision(self.world)), "same")
        self.path.write_bytes(single(dropped(78)))
        seen = revision(self.world)
        self.assertEqual(watch.observe(w.revision, seen), "settle")
        self.assertEqual(watch.observe(w.revision, seen), "scan")
        new = refresh_snapshot(w, seen, {}, self.cache, silent)
        self.assertEqual(new.cached, 1)
        self.assertEqual(new.stats["quantity"], 4)
        self.assertEqual(compare(w, new).counts, {"减少": 1})
        self.assertEqual(
            [h.at.key for h in new.hits[13] if h.at.ground],
            [h.at.key for h in w.hits[13] if h.at.ground][1:],
        )
        self.assertEqual(w.stats["quantity"], 5)

    def test_unchanged_directory_and_journal(self):
        w = analyze(self.world / "map")
        (self.world / "notes.txt").write_text("ignored")
        self.assertEqual(w.revision, revision(self.world))
        j = self.world / "vehicles.db-wal"
        j.write_bytes(b"busy")
        watch = Watch()
        self.assertEqual(watch.observe(w.revision, revision(self.world)), "busy")
        self.assertIsNone(watch.pending)
        j.unlink()
        self.assertEqual(watch.observe(w.revision, revision(self.world)), "same")

    def test_debounce_and_recheck(self):
        a, b, c = [Revision(bytes([i])) for i in range(3)]
        watch = Watch()
        self.assertEqual(
            [watch.observe(a, k) for k in (b, c, a, c, c)],
            ["settle", "settle", "same", "settle", "scan"],
        )
        w = analyze(self.world)
        with self.assertRaises(PendingWrite):
            Watch(w.revision).validate(w, w, c)
        with self.assertRaises(InvalidSave):
            other = analyze(self.world)
            other.uid = "another"
            Watch(w.revision).validate(w, other, w.revision)

    def test_writes_during_scan_and_broken_chunk(self):
        w = analyze(self.world, cache=self.cache)
        self.path.write_bytes(single(dropped(88)))
        rev = revision(self.world)

        def progress(percent, _):
            if percent == 73:
                (self.folder / "9.bin").write_bytes(chunk())

        with self.assertRaises(PendingWrite):
            refresh_snapshot(w, rev, {}, self.cache, progress)
        (self.folder / "9.bin").write_bytes(b"incomplete")
        with self.assertRaises(PendingWrite):
            refresh_snapshot(w, revision(self.world), {}, self.cache, silent)
        self.assertEqual(w.stats["ground"], 2)

    def test_archive_and_external_dictionary(self):
        arc = self.base / "world.zip"

        def save(content):
            with zipfile.ZipFile(arc, "w") as z:
                z.writestr("first/map/13/8.bin", content)

        save(single(dropped()))
        w = analyze(arc, dictionary=self.di)
        self.assertEqual(w.revision, revision(arc, self.di))
        self.di.write_bytes(DICT + b"\n")
        self.assertNotEqual(w.revision, revision(arc, self.di))
        # In a bare map with no world seed the dictionary is part of identity.
        with self.assertRaises(InvalidSave):
            refresh_snapshot(w, revision(arc, self.di), {}, self.cache, silent)
        self.di.write_bytes(DICT)
        save(single(dropped(), dropped(80)))
        n = refresh_snapshot(w, revision(arc, self.di), {}, self.cache, silent)
        self.assertEqual(n.stats["ground"], 2)
        self.assertEqual(w.root, n.root)

    def test_added_removed_chunk(self):
        base = revision(self.world)
        another = self.folder / "9.bin"
        another.write_bytes(chunk())
        self.assertNotEqual(revision(self.world), base)
        another.unlink()
        self.assertEqual(revision(self.world), base)
