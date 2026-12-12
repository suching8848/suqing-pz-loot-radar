"""Small synthetic tests. No save, game install or desktop required."""

from pathlib import Path
from tempfile import TemporaryDirectory
import struct
import tarfile
import unittest
import zipfile
import zlib
from unittest.mock import patch
from sources import InvalidSave, NoDictionary, ChooseWorld, key_of
from chunks import decode
from catalog import grade_of
from radar import Query, analyze, export_csv

DICT = b'items = {\n{registryID=13, fulltype="Base.ElectronicsMag4", modID="pz-vanilla"},\n}\n--[[ ---- ENTITIES ---- --]]\nentities={registryID=14,fulltype="Base.Table"}'


def named(name=b"shelves", quantity=3):
    stack = struct.pack(">IIHBIB", quantity, 8, 13, 255, 300, 0) + b"\x00" * 4 * (quantity - 1)
    return bytes([1, 0, len(name)]) + name + b"\1\0\1" + stack + struct.pack(">BI", 0, 30)


def chunk(version=251, index=27, quantity=3):
    header = b"\0\x0f\0\1\x1f\0\0" + struct.pack(">iii", 0, 0, 0)
    payload = bytearray(header)
    for j in range(64):
        payload.extend(struct.pack(">Q", 1 << 32) + bytes.fromhex("03120413310001000000541000"))
        if j == index:
            payload.extend(named(quantity=quantity))
        payload.append(0)
    payload.extend(bytes(24))
    return struct.pack(">BIIQ", 0, version, 17 + len(payload), zlib.crc32(payload)) + payload


def silent(*a):
    pass


class Cases(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.world = self.base / "First"
        self.map = self.world / "map"
        (self.map / "13").mkdir(parents=True)
        self.f = self.map / "13/8.bin"
        self.f.write_bytes(chunk())
        self.di = self.world / "WorldDictionaryReadable.lua"
        self.di.write_bytes(DICT)
        guard = patch("radar.atlas.assets", return_value=({"CN": {}, "EN": {}}, []))
        guard.start()
        self.addCleanup(guard.stop)

    def test_source(self):
        for folder in (self.world, self.map):
            w = analyze(folder)
            self.assertEqual(len(w.ids), 1)
            self.assertEqual(w.stats["quantity"], 3)
            h = Query("发电机").run(w, {})[0]
            self.assertEqual((h.at.x, h.at.y, h.at.z), (107, 67, 0))
            self.assertIsNone(w.origin)
            self.assertEqual(len(Query("ElectronicsMag4", rank=0).run(w, {})), 1)
            self.assertEqual(len(Query(rank=0, radius=100).run(w, {})), 0)
            self.assertEqual(len(Query(starred=True).run(w, {"favorites": ["Base.ElectronicsMag4"]})), 1)
            self.assertEqual(Query().run(w, {"checked": {w.uid: [h.at.key]}}), [])
            export_csv(self.base / "test.csv", w, [h])
            self.assertIn("107,67,0", (self.base / "test.csv").read_text("utf-8-sig"))

    def test_zip(self):
        z = self.base / "save.zip"
        with zipfile.ZipFile(z, "w") as out:
            for name in ("First", "Second"):
                out.writestr(name + "/map/13/8.bin", chunk())
                out.writestr(name + "/WorldDictionaryReadable.lua", DICT)
        with self.assertRaises(ChooseWorld):
            analyze(z)
        self.assertEqual(analyze(z, world="First").stats["quantity"], 3)

    def test_dictionary(self):
        stripped = self.base / "map.zip"
        with zipfile.ZipFile(stripped, "w") as z:
            z.writestr("map/13/8.bin", chunk())
        with self.assertRaises(NoDictionary):
            analyze(stripped)
        self.assertEqual(analyze(stripped, dictionary=self.di).stats["quantity"], 3)
        self.assertEqual(key_of("remote/save/map/13/-8.bin"), ("remote/save", (13, -8)))
        self.assertEqual(key_of("./13/-8.bin"), ("", (13, -8)))

    def test_tar(self):
        f = self.base / "save.tar.gz"
        with tarfile.open(f, "w:gz") as t:
            t.add(self.world, arcname="server/Saves/My world")
        w = analyze(f)
        self.assertEqual(w.name, "My world")
        self.assertEqual(w.stats["quantity"], 3)

    def test_bad_paths(self):
        for bad in ("../x", "D:/tmp", "\\abs\\f", "a/../../b"):
            z = self.base / "foo.zip"
            with zipfile.ZipFile(z, "w") as out:
                out.writestr(bad, b"hi")
            with self.assertRaises(InvalidSave):
                analyze(z)
        self.assertFalse((self.base / "x").exists())

    def test_checks(self):
        ids = {13: None}
        d = chunk()
        self.assertTrue(decode(d[:-1], (0, 0), ids)[2])
        self.assertTrue(decode(d[:-1] + b"\1", (0, 0), ids)[2])
        self.assertTrue(decode(chunk(252), (0, 0), ids)[2])
        self.assertFalse(decode(chunk(249), (0, 0), ids)[2])
        self.assertEqual(decode(d, (0, 0), {})[1], [])
        broken = d[:36] + b"\0" * 8 + d[44:]
        broken = broken[:9] + struct.pack(">Q", zlib.crc32(broken[17:])) + broken[17:]
        b = decode(broken, (0, 0), ids)[1][0]
        self.assertIsNone(b.x)
        self.assertIsNone(b.z)

    def test_cache(self):
        folder = self.base / "cache"
        w = analyze(self.world, cache=folder)
        self.assertEqual(w.cached, 0)
        self.assertEqual(analyze(self.world, cache=folder).cached, 1)
        self.f.write_bytes(chunk(quantity=9))
        w = analyze(self.world, cache=folder)
        self.assertEqual((w.cached, w.stats["quantity"]), (0, 9))
        self.assertEqual(analyze(self.world, cache=folder, reset=True).cached, 0)
        self.di.write_bytes(DICT.replace(b"ElectronicsMag4", b"BookFishing5"))
        self.assertEqual(analyze(self.world, cache=folder).cached, 0)

    def test_priority(self):
        w = analyze(self.world, {"keywords": [["发电机", 4]], "ratings": {"Base.ElectronicsMag4": 5}})
        self.assertEqual(w.items[13].rank, 5)
        self.assertEqual(grade_of("LB.LBMagLegendary", "制作指南")[0], 4)
        self.assertEqual(grade_of("LB.Bag_LegendaryBackpack_Black", "传奇背包")[0], 5)

    def test_compare(self):
        from comparison import compare, increases

        old = analyze(self.world)
        self.f.write_bytes(chunk(quantity=7))
        (self.map / "13/9.bin").write_bytes(chunk(quantity=4))
        new = analyze(self.world)
        delta = compare(old, new)
        self.assertEqual((delta.new_chunks, delta.absent_chunks), (1, 0))
        self.assertEqual(delta.counts, {"增加": 4, "新覆盖": 4})
        self.assertEqual(len(list(increases(delta, new, Query().run(new, {})))), 2)
        self.assertEqual(compare(new, old).counts, {"减少": 4, "未覆盖": 4})
        self.assertEqual(compare(new, new).rows, [])
        delta.export(self.base / "diff.csv")
        old.uid = "different"
        with self.assertRaises(InvalidSave):
            compare(old, new)


if __name__ == "__main__":
    unittest.main()
