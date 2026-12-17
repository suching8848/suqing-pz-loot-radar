"""Per-world fixtures. Never consult the player's home, Workshop or Steam settings."""

from pathlib import Path
import json
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

import device_rules
import modmatch
from chunks import decode
from coverage_info import summary
from comparison import compare
from localicons import LocalArt
from machines import filtered
from mod_panel import export_lines, lines_for, link_server
from radar import analyze, Query, export_csv
from sources import dictionary_of, server_fields
from test_radar import chunk, silent
from test_update import single, dropped

TABLE = b'items = {\n{registryID=13,fulltype="Orchard.Apple",modID="Fruit"},\n}\n'
REMOVED = TABLE.replace(b'"Fruit"', b'"Fruit",removed=true')
SAMPLE = {
    "mod": "DemoCraft",
    "entity": "DemoCraft.LinenPress",
    "name": "亚麻压机",
    "tiledef": 6111,
    "sheet": 1,
    "layouts": [[[0, 1]], [[3], [2]]],
}


def tile(code="DemoCraft.LinenPress", tiledef=6111, n=0):
    raw = code.encode("ascii")
    return (
        struct.pack(">BBBIB", 2, 1, 18, ((tiledef + 2) << 18) + n, 64)
        + b"\x00\x09\x00\x01"
        + struct.pack(">H", len(raw))
        + raw
    )


class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.game = self.base / "steamapps/common/ProjectZomboid"
        (self.game / "media/maps/Muldraugh, KY").mkdir(parents=True)
        self.mods = self.base / "Zomboid/mods"
        self.world = self.base / "Demo"
        self.data = self.world / "map/13/8.bin"
        self.data.parent.mkdir(parents=True)
        self.data.write_bytes(chunk())
        self.dictionary = self.world / "WorldDictionaryReadable.lua"
        self.dictionary.write_bytes(TABLE)
        (self.world / "map_worldgen.bin").write_bytes(b"WGEN" + bytes(22))
        self.list = self.world / "mods.txt"
        self.ini = self.base / "Zomboid/Server/Demo.ini"
        self.ini.parent.mkdir(parents=True)
        for p in (
            patch("modmatch.Path.home", return_value=self.base),
            patch("modmatch.libraries", return_value=[self.base]),
        ):
            p.start()
            self.addCleanup(p.stop)

    def scan(self, prefs=None):
        return analyze(self.world, dict(game=str(self.game), **(prefs or {})), cache=self.base / "cache")

    def add(self, mod, name="", workshop="", branch="42", info="", folder=None, lib=None):
        root = (
            (lib or self.base) / "steamapps/workshop/content/108600" / workshop / "mods"
            if workshop
            else self.mods
        ) / (folder or mod)
        media = root / branch / "media"
        tr = media / "lua/shared/Translate/CN"
        tr.mkdir(parents=True)
        (media.parent / "mod.info").write_text(f"id={mod}\nname={mod} mod\n{info}", "utf-8")
        if name:
            (tr / "ItemName.json").write_text(json.dumps({"ItemName_Orchard.Apple": name}), "utf-8")
        return media

    def test_order_overlays_only_selected_mods(self):
        self.add("Fruit", "苹果", branch="common")
        self.add("Fruit", "青苹果", branch="42")
        self.add("Locale", "译名")
        self.add("Inactive", "串档")
        self.add("Fruit", "新分支", branch="42.23")
        self.list.write_bytes(b"mods {mod=\\Fruit,mod=Locale,}")
        w = self.scan()
        self.assertEqual(w.profile.order, ("Fruit", "Locale"))
        self.assertEqual(w.items[13].name, "译名")
        self.assertEqual(len(w.profile.media), 3)
        self.list.write_bytes(b"mods\n{\n mod = Locale,\n mod = Fruit,\n}")
        self.assertEqual(self.scan().items[13].name, "青苹果")

    def test_missing_items_stay_searchable_and_stable(self):
        w = self.scan()
        self.assertIn("mods", w.gaps)
        self.assertEqual(w.profile.source, "世界字典推断")
        self.assertEqual(w.profile.missing, 1)
        hits = Query("Orchard.Apple", rank=0).run(w, {})
        export_csv(self.base / "items.csv", w, hits)
        data = (self.base / "items.csv").read_text("utf-8-sig")
        self.assertIn("107,67,0", data)
        self.assertIn("Orchard.Apple", data)
        self.add("Fruit", "传奇背包")
        other = self.scan()
        self.assertEqual(w.items[13].rank, other.items[13].rank)
        self.assertEqual(w.items[13].kind, other.items[13].kind)
        self.assertEqual(other.items[13].name, "传奇背包")
        self.assertEqual(self.scan({"keywords": [["传奇", 5]]}).items[13].rank, 5)
        self.assertEqual(self.scan({"ratings": {"Orchard.Apple": 4}}).items[13].rank, 4)

    def test_absent_from_save_allowlist(self):
        self.list.write_bytes(b"mods {}")
        self.add("Fruit", "不应载入")
        w = self.scan()
        self.assertEqual(w.profile.rows[0].status, "名单外物品")
        self.assertEqual(w.stats["quantity"], 3)
        self.assertNotEqual(w.items[13].name, "不应载入")
        self.assertIn("mods", w.gaps)

    def test_server_whitelist_and_duplicates(self):
        self.add("Fruit", "个人")
        self.add("Fruit", "其他作者", workshop="200")
        self.add("Fruit", "指定", workshop="201")
        self.ini.write_bytes(b"Mods=\\Fruit;\nWorkshopItems=201;200\nMap=Muldraugh, KY\n")
        w = self.scan()
        self.assertEqual(w.items[13].name, "指定")
        self.assertEqual(w.profile.duplicate_count, 1)
        self.assertEqual(w.profile.selected, 1)
        self.assertEqual(w.profile.rows[0].selected.workshop, "201")
        self.assertIn("201", list(lines_for(w))[0].detail)
        self.ini.write_bytes(b"Mods=Fruit\nWorkshopItems=202\n")
        self.assertEqual(self.scan().profile.rows[0].status, "来源不符")
        self.list.write_bytes(b"mods { mod=Fruit, }")
        self.assertEqual(self.scan().items[13].name, "个人")

    def test_version_gate_and_manual_library(self):
        self.add("Fruit", branch="42.23")
        self.add("Old", info="versionMax=42.21")
        self.add("Future", info="versionMin=42.22.3")
        self.list.write_bytes(b"mods {mod=Fruit,mod=Old,mod=Future,}")
        self.assertEqual([row.status for row in self.scan().profile.rows], ["版本不符"] * 3)
        lib = self.base / "other"
        self.add("Fruit", "另一库", "300", branch="42.22", info="versionMax=42.22", lib=lib)
        w = self.scan({"workshop": str(lib)})
        self.assertEqual(w.items[13].name, "另一库")
        self.assertEqual(w.profile.missing, 2)
        self.assertEqual(w.profile.rows[0].selected.branch, "42.22")
        self.assertEqual(modmatch.workshop_path(lib), modmatch.workshop_path(lib / "steamapps/workshop"))

    def test_unrelated_ini_and_per_world_link(self):
        self.ini.write_bytes(b"Mods=Another\nMap=NotThisWorld")
        w = self.scan()
        self.assertEqual(w.profile.order, ("Fruit",))
        self.assertFalse(w.preset_order)
        self.assertIn("不匹配", w.gaps["mods"])
        manual = self.base / "server.ini"
        manual.write_bytes(b"Mods=Fruit;Locale\nMap=Muldraugh, KY\n")
        prefs = {}
        link_server(prefs, "other", str(manual))
        self.assertFalse(self.scan(prefs).preset_order)
        link_server(prefs, w.uid, str(manual))
        self.assertEqual(self.scan(prefs).profile.source, "手动关联")
        link_server(prefs, w.uid, "-")
        self.assertEqual(self.scan(prefs).profile.source, "世界字典推断")
        link_server(prefs, w.uid, "")
        self.assertEqual(list(prefs["server_files"]), ["other"])
        link_server(prefs, w.uid, str(self.base / "gone.ini"))
        self.assertIn("不可用", self.scan(prefs).gaps["mods"])

    def test_archive_server_fields_and_selection(self):
        arc = self.base / "bundle.zip"
        config = b"Mods=Fruit;Support\nMap=Muldraugh, KY\nPassword=do-not-copy\n"
        self.assertEqual(set(server_fields(config)), {"mods", "map"})
        with zipfile.ZipFile(arc, "w") as z:
            z.writestr("Zomboid/Server/Other.ini", b"Mods=Another")
            z.writestr("Zomboid/Server/Demo.ini", config)
            z.writestr("Zomboid/Saves/Multiplayer/Demo/WorldDictionaryReadable.lua", TABLE)
            z.writestr("Zomboid/Saves/Multiplayer/Demo/map/13/8.bin", chunk())
        w = analyze(arc, {"game": str(self.game)})
        self.assertEqual(w.profile.order, ("Fruit", "Support"))
        self.assertEqual(w.profile.source, "包内配置")
        path = self.base / "rows.csv"
        export_lines(path, lines_for(w))
        result = path.read_text("utf-8-sig")
        self.assertNotIn("do-not-copy", result + str(w.profile))
        self.assertNotIn(str(self.base), result)

    def test_no_icon_collision(self):
        self.list.write_bytes(b"mods {mod=Fruit, mod=Other,}")

        def draw(mod):
            media = self.add(mod)
            (media / "scripts").mkdir()
            (media / "scripts/fruit.txt").write_bytes(b"module Orchard {item Apple {Icon=Shared,}}")
            (media / "textures").mkdir()
            icon = media / "textures/item_shared.png"
            icon.write_bytes(b"test")
            return icon

        def icon_ref():
            art = LocalArt()
            w = self.scan()
            art.prepare(self.game, w.items.values(), silent, w.profile)
            return art.resolve("Orchard.Apple")

        draw("Other")
        self.assertIsNone(icon_ref())
        path = draw("Fruit")
        self.assertEqual(icon_ref()[0], path)

    def test_history_not_loot_or_false_difference(self):
        a = self.scan()
        self.dictionary.write_bytes(REMOVED)
        b = self.scan()
        self.assertEqual(b.profile.history, {13: 3})
        self.assertFalse(b.hits)
        self.assertEqual(b.stats["quantity"], 0)
        self.assertEqual(b.profile.removed, {13})
        self.assertFalse(compare(a, b).rows)
        self.assertIn("3 件", next(lines_for(b)).fields)

    def test_binary_history_has_priority(self):
        def name(raw):
            return struct.pack(">H", len(raw)) + raw

        start = struct.pack(">I7xI", 1, 1) + name(b"Fruit") + struct.pack(">I", 1) + name(b"Orchard")
        record = struct.pack(">IHB", 1, 13, 0) + name(b"Apple")
        for byte, expected in [(1, set()), (9, {13})]:
            removed = set()
            aux = {
                "worlddictionary.bin": start + record + bytes([byte, 0, 0]),
                "worlddictionaryreadable.lua": REMOVED,
            }
            self.assertEqual(dictionary_of(aux, [], removed)[13], ("Orchard.Apple", "Fruit"))
            self.assertEqual(removed, expected)

    def test_device_gate_and_cache(self):
        path = self.base / "devices.json"
        path.write_text(json.dumps([SAMPLE]), "utf-8")
        prefs = {"device_rules": str(path)}
        self.data.write_bytes(single(tile()))
        self.assertFalse(self.scan(prefs).machines)
        self.list.write_bytes(b"mods {mod=Fruit,mod=DemoCraft,}")
        w = self.scan(prefs)
        self.assertEqual(w.cached, 0)
        m = filtered(w, "亚麻 DemoCraft", "模组设备")[0]
        self.assertEqual((m.full_id, m.x, m.y, m.z), ("DemoCraft.LinenPress", 107, 67, 0))
        self.assertEqual(self.scan(prefs).cached, 1)
        self.assertFalse(self.scan().machines)
        path.write_text("{}", "utf-8")
        self.assertIn("rules", self.scan(prefs).gaps)

    def test_mod_device_requires_sprite_and_marker(self):
        rules = device_rules.compile_rules({"waterpipes"})
        obj = tile("Base.WaterSprinkler", 2282, 7)
        for item in (
            obj[:8],
            obj[8:],
            dropped(content=obj),
            tile("Base.Other", 2282, 7),
            tile("Base.WaterSprinkler", 2282, 3),
        ):
            self.assertFalse(
                [p for p in decode(single(item), (13, 8), {13: 1}, rules)[1] if p.group == "地图设备"]
            )
        self.assertEqual(
            [p.kind for p in decode(single(obj), (13, 8), {13: 1}, rules)[1]], ["Base.WaterSprinkler"]
        )

    def test_resource_only_warning(self):
        self.list.write_bytes(b"mods { mod=Fruit, }")
        w = self.scan()
        self.assertIn("本机资源", summary({"mods": w.gaps["mods"]}))
        self.assertIn("数据不全", summary(w.gaps))
        self.assertIn("本机资源", summary({"rules": "缺少文件", "assets": "缺少地图"}))

    def test_no_unverified_local_preset_on_vanilla(self):
        self.dictionary.write_bytes(TABLE.replace(b"Fruit", b"pz-vanilla"))
        self.ini.write_bytes(b"Mods=Fruit;DifferentMap\nMap=Another")
        w = self.scan()
        self.assertEqual(w.profile.order, ())
        self.assertFalse(w.preset_order)
        self.assertTrue(any("手动关联" in note for note in w.profile.notes))

    def test_reject_invalid_or_conflicting_rules(self):
        for change in (
            {"layouts": [[[1, 1]]]},
            {"tiledef": False},
            {"entity": "invalid"},
            {"layouts": [[[1], [2, 3]]]},
            {"script": "unsupported"},
        ):
            with self.assertRaises(ValueError):
                device_rules.compile_rules({"democraft"}, [dict(SAMPLE, **change)])
        with self.assertRaises(ValueError):
            device_rules.compile_rules({"democraft"}, [SAMPLE, SAMPLE])
        self.assertEqual(
            len(device_rules.compile_rules({modmatch.norm(d["mod"]) for d in device_rules.standard()})),
            21,
        )


class LibraryTests(unittest.TestCase):
    def test_libraryfolders_and_escaped_windows_paths(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            game = root / "steamapps/common/ProjectZomboid"
            game.mkdir(parents=True)
            other = root / "Library 2"
            other.mkdir()
            vdf = root / "steamapps/libraryfolders.vdf"
            vdf.write_text('"path"  ' + json.dumps(str(other)) + "\n", "utf8")
            real = modmatch.limited

            def read(path, limit):
                if path != vdf:
                    raise OSError
                return real(path, limit)

            with (
                patch("modmatch.limited", read),
                patch("modmatch.os", new=SimpleNamespace(name="test", environ={})),
            ):
                self.assertIn(other, modmatch.libraries(game))
