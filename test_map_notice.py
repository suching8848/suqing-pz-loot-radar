"""Exercise reminder logic with a synthetic server snapshot, without a window."""

from contextlib import closing
from dataclasses import replace
from pathlib import Path
import sqlite3
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from coverage_info import can_ignore_preset, preset_ignored, set_preset_ignored
from desktop import Window
from dialogs import load_prefs, report, save_prefs
from radar import analyze
from test_radar import DICT, chunk
from watch import Watch, PendingWrite


class MapNoticeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.profile = self.base / "settings"
        self.world = self.base / "TestServer"
        (self.world / "map/13").mkdir(parents=True)
        (self.world / "map/13/8.bin").write_bytes(chunk())
        (self.world / "WorldDictionaryReadable.lua").write_bytes(DICT)
        (self.world / "map_worldgen.bin").write_bytes(b"WGEN" + bytes(22))
        (self.world / "map_basements.bin").write_bytes(struct.pack(">4sIIII", b"BSMT", 251, 1, 0, 0))
        (self.world / "map_meta.bin").write_bytes(
            struct.pack(">4sI4iII", b"META", 251, 0, 0, 0, 0, 0, 0)
        )
        for db_name, table in (
            ("players", "localPlayers(id,name,x,y,z,isDead)"),
            ("vehicles", "vehicles(id,x,y,worldversion,data,inMeta)"),
        ):
            with closing(sqlite3.connect(":memory:")) as db:
                db.execute("CREATE TABLE " + table)
                (self.world / (db_name + ".db")).write_bytes(db.serialize())
        for name in ("River", "Muldraugh, KY"):
            directory = self.base / "media/maps" / name
            directory.mkdir(parents=True)
            (directory / "worldmap.xml").write_bytes(b"<world/>")
        self.ini = self.base / "Zomboid/Server/TestServer.ini"
        self.ini.parent.mkdir(parents=True)
        self.ini.write_text("Map=River;Muldraugh, KY", "utf8")

    def scan(self):
        with patch("atlas.Path.home", return_value=self.base), patch("atlas.mod_dirs", return_value=[]):
            return analyze(self.world, {"game": str(self.base)}, cache=self.base / "cache")

    def host(self, w):
        host = SimpleNamespace(
            w=w,
            prefs=load_prefs(self.profile),
            home=self.profile,
            gap_bar=Mock(),
            gap_text=Mock(),
            gap_action=Mock(),
            gap_ignore=Mock(),
            toast=Mock(),
        )
        host.show_gaps = lambda pending=None: Window.show_gaps(host, pending)
        host.remember = lambda: Window.remember(host)
        host.show_gaps()
        return host

    def test_ignore_reload_and_restore(self):
        w = self.scan()
        self.assertEqual(w.preset_order, ("River", "Muldraugh, KY"))
        self.assertFalse(w.gaps)
        self.assertIn("TestServer.ini", report(w))
        self.assertNotIn("数据不全", report(w))
        host = self.host(w)
        host.gap_ignore.setVisible.assert_called_with(True)
        host.gap_bar.setVisible.assert_called_with(True)
        Window.set_map_notice_ignored(host, True)
        host.gap_bar.setVisible.assert_called_with(False)
        reopened = self.host(self.scan())
        self.assertEqual(reopened.w.cached, 1)
        reopened.gap_bar.setVisible.assert_called_with(False)
        self.assertEqual(report(w).splitlines()[1:3], report(reopened.w).splitlines()[1:3])
        Window.set_map_notice_ignored(reopened, False)
        reopened.gap_bar.setVisible.assert_called_with(True)
        self.assertFalse(preset_ignored(w, load_prefs(self.profile)))

    def test_order_name_world_scope_and_new_archive_path(self):
        w = self.scan()
        p = load_prefs(self.profile)
        set_preset_ignored(w, p, True)
        save_prefs(p, self.profile)
        self.assertTrue(preset_ignored(replace(w, path=self.base / "other.zip"), p))
        self.ini.write_text("Map=Muldraugh, KY;River", "utf8")
        for changed in (self.scan(), replace(w, uid="other"), replace(w, name="OtherServer")):
            self.assertTrue(can_ignore_preset(changed))
            self.assertFalse(preset_ignored(changed, p))
            self.host(changed).gap_ignore.setVisible.assert_called_with(True)

    def test_fresh_gap_or_stale_snapshot_always_warns(self):
        w = self.scan()
        host = self.host(w)
        Window.set_map_notice_ignored(host, True)
        (self.world / "vehicles.db").unlink()
        new = self.scan()
        self.assertEqual(new.gaps, {"vehicles.db": "未提供"})
        with self.assertRaises(PendingWrite) as e:
            Watch(new.revision).validate(w, new, new.revision)
        host.show_gaps(e.exception.gaps)
        host.gap_bar.setVisible.assert_called_with(True)
        host.gap_ignore.setVisible.assert_called_with(False)
        self.assertIn("上次结果", host.gap_text.setText.call_args.args[0])
        host.show_gaps()
        host.gap_bar.setVisible.assert_called_with(False)
        host = self.host(new)
        host.gap_bar.setVisible.assert_called_with(True)
        host.gap_ignore.setVisible.assert_called_with(False)
        self.assertIn("车内物资", host.gap_text.setText.call_args.args[0])

    def test_absent_preset_and_unavailable_assets_are_not_dismissible(self):
        self.ini.write_text("Map=Nonexistent;Muldraugh, KY", "utf8")
        w = self.scan()
        self.assertIn("assets", w.gaps)
        self.assertFalse(can_ignore_preset(w))
        self.ini.unlink()
        w = self.scan()
        self.assertEqual(w.gaps, {"map_ver.bin": "未提供"})
        host = self.host(w)
        Window.set_map_notice_ignored(host, True)
        host.gap_bar.setVisible.assert_called_with(True)
        host.gap_ignore.setVisible.assert_called_with(False)
        self.assertNotIn("ignored_map_orders", host.prefs)

    def test_invalid_map_ver_must_still_warn(self):
        for payload in (b"", b"broken"):
            (self.world / "map_ver.bin").write_bytes(payload)
            w = self.scan()
            self.assertIn("map_ver.bin", w.gaps)
            self.assertFalse(can_ignore_preset(w))
            self.assertIn("数据不全", report(w))

    def test_saved_order_has_priority(self):
        name = "Muldraugh, KY"
        (self.world / "map_ver.bin").write_bytes(
            struct.pack(">II", 251, len(name)) + name.encode("utf-16-be")
        )
        w = self.scan()
        self.assertEqual(w.atlas.maps, [name])
        self.assertFalse(w.preset_order)
        self.assertFalse(w.gaps)
        self.host(w).gap_bar.setVisible.assert_called_with(False)
