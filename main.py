"""SuQing PZ Loot Radar. Portable GUI and a noninteractive verification entry point."""

import json
import os
import sys
import traceback
from pathlib import Path

from version import TITLE, VERSION


def setup(offscreen=False):
    if offscreen:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication

    from look import STYLE

    app = QApplication([sys.argv[0]])
    app.setApplicationName(TITLE)
    app.setApplicationVersion(VERSION)
    app.setStyle("Fusion")
    if offscreen:
        for name in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf", "seguisb.ttf"):
            QFontDatabase.addApplicationFont(
                str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / name)
            )
    app.setStyleSheet(STYLE)
    return app


def check(path, out):
    # Render map data directly to an image. Does not open a native window.
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    try:
        _app = setup(True)
        from cartography import Scene
        from desktop import Scanner, Window
        from dialogs import report
        from mod_panel import export_lines, lines_for
        from radar import Query, export_csv
        from machines import filtered, export_machines
        from collections import Counter

        wdw = Window(out / "private", offline=True)
        job = Scanner(path, wdw.prefs, None, None, False, out / "private")
        job.start()
        job.wait()
        if job.error:
            raise job.error
        w = job.result
        wdw.bind(w)
        from atlas import game_root
        from discovery import pronunciation
        from localicons import LocalArt

        assert pronunciation("传奇背包")[0] == "cqbb"
        hits = wdw.model.rows
        ranked_ids = {h.rid for h in hits}
        icons = LocalArt()
        icons.prepare(
            game_root(wdw.prefs.get("game")),
            [w.items[r] for r in ranked_ids],
            lambda *a: None,
            w.profile,
        )
        for rid in ranked_ids:
            icons.item(w.items[rid])
        if hits:
            wdw.select(0, False)
        scene = Scene(w)
        scene.resize(1520, 1000)
        scene.start()
        scene.set_hits(hits)
        scene.page = wdw.planner.page
        scene.shelters = wdw.planner.scene.shelters
        from planning import export_buildings

        buildings = export_buildings(out / "buildings.csv", w, scene.page)
        clues = export_buildings(out / "survivors.csv", w, scene.page, True)
        if not scene.image(1520, 1000).save(str(out / "map.png")):
            raise RuntimeError("PNG 写入失败")
        export_csv(out / "loot.csv", w, hits)
        export_lines(out / "mods.csv", lines_for(w))
        devices = filtered(w)
        export_machines(out / "machines.csv", devices, w.origin)
        if devices:
            scene.mode = "machine"
            scene.devices = devices
            scene.fit_points([m.position for m in devices])
            if not scene.image(1520, 1000).save(str(out / "machines.png")):
                raise RuntimeError("设备图写入失败")
        (out / "summary.txt").write_text(report(w), "utf-8-sig")
        info = dict(
            version=VERSION,
            name=w.name,
            chunks=len(w.chunks),
            formats=w.versions,
            stats=w.stats,
            skipped=w.skipped,
            gaps=w.gaps,
            compatibility=w.profile.counts(),
            preset_map_count=len(w.preset_order),
            machines=len(devices),
            machine_types=Counter(m.family for m in devices),
            partial_machines=sum(len(m.parts) != m.expected for m in devices),
            machine_xyz=sum(m.z is not None for m in devices),
            reused=w.cached,
            map_cells=len(w.atlas.geo),
            players=len(w.players),
            vehicles=len(w.cars),
            dictionary=len(w.ids),
            ranked=len(hits),
            buildings=buildings,
            buildings_with_loot=sum(bool(b.places) for b in w.atlas.town.houses.values()),
            survivor_candidates=clues,
            high_confidence=sum(b.signal == 2 for b in w.atlas.town.clues),
            groups=wdw.model.rowCount(),
            icons_decoded=len(ranked_ids) - sum(w.items[r].code in icons.failed for r in ranked_ids),
            initials_hits=len(Query("cqbb", rank=0).run(w, {})),
            elapsed=w.elapsed,
        )
        (out / "ok.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), "utf8")
        return 0
    except Exception:
        (out / "failed.txt").write_text(traceback.format_exc(), "utf8")
        return 1


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--check":
        return check(*sys.argv[2:])
    app = setup()
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QMessageBox

    from desktop import Window
    from radar import data_home

    def unexpected(kind, value, tb):
        try:
            home = data_home()
            home.mkdir(exist_ok=True, parents=True)
            (home / "last-error.txt").write_text(
                "".join(traceback.format_exception(kind, value, tb)), "utf8"
            )
        except OSError:
            pass
        QMessageBox.warning(None, TITLE, "发生错误，请检查导入数据或重新打开应用。\n" + str(value))

    sys.excepthook = unexpected
    win = Window()
    screen = app.primaryScreen().availableGeometry()
    win.resize(min(1400, int(screen.width() * 0.91)), min(920, int(screen.height() * 0.90)))
    win.show()
    if len(sys.argv) > 1:
        QTimer.singleShot(0, lambda: win.start_scan(sys.argv[1]))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
