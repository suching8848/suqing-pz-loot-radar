import json
import os
from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
)

import device_rules
from modmatch import workshop_path
from mod_panel import diagnostics, show_mods
from atlas import game_root
from catalog import GRADES
from coverage_info import guidance, can_ignore_preset, preset_ignored, preset_notes
from look import btn, col, row, txt
from radar import data_home
from version import VERSION
from views import combo


def load_prefs(home=None):
    try:
        p = json.loads(((home or data_home()) / "preferences.json").read_text("utf8"))
        if isinstance(p, dict) and p.get("format") == 1:
            return p
    except (OSError, ValueError):
        pass
    return {"format": 1, "ratings": {}, "keywords": [], "favorites": [], "checked": {}, "recent": []}


def save_prefs(p, home=None):
    target = home or data_home()
    target.mkdir(exist_ok=True, parents=True)
    f = target / f"preferences-{os.getpid()}.tmp"
    f.write_text(json.dumps(p, ensure_ascii=False, indent=2), "utf8")
    f.replace(target / "preferences.json")


class Settings(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("偏好设置与价值规则")
        self.setMinimumWidth(550)
        self.resize(590, 585)
        layout = col(self, 22, 10)
        p = parent.prefs
        self.scale = combo([("紧凑 · 13", 13), ("标准 · 15", 15), ("大号 · 16", 16), ("特大 · 18", 18)])
        self.scale.setCurrentIndex(max(0, self.scale.findData(p.get("size", 15))))
        layout.addLayout(row(txt("界面字号", "title"), 1, self.scale))
        layout.addWidget(txt("本机资源", "title"))
        self.root = QLineEdit(p.get("game", ""))
        self.root.setPlaceholderText(str(game_root() or "自动查找 ProjectZomboid 游戏目录"))
        self.workshop = QLineEdit(p.get("workshop", ""))
        self.workshop.setPlaceholderText("自动查找 Steam 库 · 可选 108600 目录")
        self.devices = QLineEdit(p.get("device_rules", ""))
        self.devices.setPlaceholderText("内置设备规则 · 可选扩展 JSON")
        for title, field in (("游戏", self.root), ("工坊", self.workshop), ("设备", self.devices)):
            field.setClearButtonEnabled(True)
            browse = btn("浏览")
            browse.clicked.connect(lambda _, edit=field: self.browse(edit))
            layout.addLayout(row(txt(title, "data"), field, browse))
        layout.addWidget(
            txt("清空路径可恢复自动识别和内置规则。保存资源变更后会重新读取当前存档。", "sub", True)
        )
        layout.addSpacing(8)
        layout.addWidget(txt("关键词评级", "title"))
        layout.addWidget(
            txt(
                "每行一条，写成“关键词 = 等级”。支持名称、物品 ID、模组 ID，忽略英文大小写。按从上到下首条命中，单品手动评级优先。",
                "sub",
                True,
            )
        )
        self.rules = QPlainTextEdit()
        self.rules.setPlainText("\n".join(k + " = " + GRADES[g] for k, g in p.get("keywords", [])))
        self.rules.setPlaceholderText("传奇 = SS\nBase.ElectronicsMag4 = SSS\nSHDEquipment = A")
        self.rules.setMinimumHeight(78)
        self.rules.setMaximumHeight(132)
        layout.addWidget(self.rules)
        layout.addWidget(
            txt(
                "可用等级    SSS    SS    S    A    B    普通      ·      评级是搜刮偏好，不代表生成概率。",
                "sub",
                True,
            )
        )
        layout.addSpacing(6)
        layout.addWidget(txt(f"版本 {VERSION}    ·    本地缓存与个人标记\n{data_home()}", "sub", True))
        save = btn("保存", "", "", "teal")
        save.clicked.connect(self.apply)
        cancel = btn("取消")
        cancel.clicked.connect(self.reject)
        layout.addLayout(row(1, cancel, save))

    def browse(self, field):
        if field is self.devices:
            d, _ = QFileDialog.getOpenFileName(self, "选择设备规则", field.text(), "设备规则 (*.json)")
        else:
            d = QFileDialog.getExistingDirectory(
                self,
                "选择游戏目录" if field is self.root else "选择 Steam 库或工坊 108600 目录",
                field.text(),
            )
        if d:
            field.setText(d)

    def apply(self):
        root = self.root.text().strip()
        if root and not (Path(root) / "media/maps").is_dir():
            QMessageBox.warning(self, "路径无效", "请选择包含 media/maps 的游戏根目录。")
            return
        workshop = self.workshop.text().strip()
        if workshop and not workshop_path(workshop):
            QMessageBox.warning(
                self,
                "工坊路径无效",
                "请选择包含 workshop/content/108600 的 Steam 库，或直接选择 108600 目录。",
            )
            return
        devices = self.devices.text().strip()
        if devices:
            try:
                world = self.parent().w
                device_rules.compile_rules(
                    world.profile.active if world else set(), device_rules.read_rules(devices)
                )
            except (OSError, ValueError, RecursionError) as e:
                QMessageBox.warning(self, "设备规则无效", str(e)[:240])
                return
        rules = []
        for n, s in enumerate(self.rules.toPlainText().splitlines(), 1):
            if not s.strip():
                continue
            pattern, sep, grade = s.rpartition("=")
            grade = grade.strip().upper()
            if not sep or not pattern.strip() or grade not in GRADES:
                QMessageBox.warning(self, "规则格式有误", f"请检查第 {n} 行。示例  传奇 = SS")
                return
            rules.append([pattern.strip(), GRADES.index(grade)])
        self.parent().prefs.update(
            game=root,
            workshop=workshop,
            device_rules=devices,
            keywords=rules,
            size=self.scale.currentData(),
        )
        self.accept()


def report(w):
    s = w.stats
    rows = [
        w.name,
        *guidance(w.gaps),
        *preset_notes(w),
        *diagnostics(w),
        f"模组匹配分支 {w.profile.branch_label}   /   存档区块格式  "
        + "、".join(f"{v} × {n:,}" for v, n in sorted(w.versions.items())),
        f"共解析 {len(w.chunks):,} 个区块，复用 {w.cached:,} 个，跳过 {sum(w.skipped.values()):,} 个。用时 {w.elapsed:.1f} 秒。",
        f"字典共 {len(w.ids):,} 种物品，实际匹配 {len(w.hits):,} 种。",
        "",
        f"地图容器  ·  {s['boxes']:,} 个，其中 {s['full']:,} 个非空，{s['stacks']:,} 条物品记录",
        f"已推算 XYZ 的非空容器 {s['tile']:,} 个，仅 XY {s['xy']:,} 个，仅区块 {s['chunk']:,} 个。",
        f"地面散落  ·  {s['ground']:,} 件，已推算 XYZ {s['ground_tile']:,} 件，仅 XY {s['ground_xy']:,} 件，仅区块 {s['ground_chunk']:,} 件。",
        f"已放置设备  ·  {len(w.machines):,} 个点位，{sum(m.z is not None for m in w.machines.values()):,} 个已推算 XYZ。设备单列，不计入物资件数。",
        f"地下物资  ·  {s['below']:,} 处，"
        + (
            "入口数据未读取。"
            if "map_basements.bin" in w.gaps
            else f"其中 {s['entrances']:,} 处有唯一匹配的入口线索。"
        ),
        f"车辆  ·  {len(w.cars):,} 辆，{s['vehicle_full']:,} 个非空容器，{s['vehicle_stacks']:,} 条记录"
        if w.has_vehicles
        else "车辆位置与车内物资未读取。",
        f"已读取物资  ·  {s['quantity']:,} 件    角色  ·  "
        + ("位置未读取" if "players.db" in w.gaps else f"{len(w.players)} 名"),
        ("" if "map_basements.bin" in w.gaps else f"已覆盖的地下室入口线索 {len(w.atlas.entries)} 处，")
        + f"定位到封板 {len(w.barricades)} 处。",
        "",
        f"建筑汇总  ·  {len(w.atlas.town.houses):,} 栋，{sum(bool(b.places) for b in w.atlas.town.houses.values()):,} 栋有物资。",
        f"自动幸存者屋候选  ·  高度疑似 {sum(b.signal == 2 for b in w.atlas.town.clues)} 栋，可能 {sum(b.signal == 1 for b in w.atlas.town.clues)} 栋。此处不含手动修改。",
        "符合住宅条件且一楼外墙有至少 2 处木板封挡，就会列入候选。到访与探索标记仅用于提高置信度。可在建筑页确认或排除。",
        "建筑使用能归属到具体房间的物资。清单按需选点，包含可定位的车内与室外物资，虚线不判断通行条件。",
        "",
        "地图来源",
        "、".join(w.atlas.maps) or "无本机地图，使用坐标网格",
        "",
        "读取提示",
        *[f"· {v}" for v in w.warnings],
        "· 深色区域表示缺少已解析区块，无法判断那里有什么物品。地图资源只在存档覆盖区域周边加载。",
        "· 地图按容器结构与楼层位掩码推算位置。车辆使用车辆中心格。楼层 Z=0 为一楼，负数是地下室。问号表示位置不完整。",
        "· 地面散落含桌面摆放的独立物品。未展开角色、尸体或包内物资。封板可能由玩家放置。",
        "· 翻译与房间来自本机资源，可能跟服务器版本不同。模组 ID 取自存档字典。等级可在设置和物品详情中调整。",
        "· 点击色点或标签查看物资，点击数量放大，滚轮缩放，左键拖动，右键设参照点。",
        "· 勾选底栏的自动刷新后，后台只检查当前来源。写入中、对比中或校验失败时保留原结果。",
        "· Ctrl+F 搜索，空格组合关键词，逗号查多种物品。回车保存搜索词。Ctrl+B 收起侧栏，Esc 返回，Ctrl+Z 撤销标记，F5 刷新。",
    ]
    return "\n".join(rows)


def show_report(parent):
    d = QDialog(parent)
    d.setWindowTitle("扫描详情与数据范围")
    d.resize(575, 600)
    box = col(d, 18, 12)
    mods = btn("模组兼容")
    mods.clicked.connect(lambda: d.done(4))
    box.addLayout(row(txt("本次扫描", "title"), 1, mods))
    msg = QPlainTextEdit()
    msg.setReadOnly(True)
    pending = parent.pending_gaps
    prefix = (
        "\n".join(["自动刷新未完成", *guidance(pending), "", "上次读取的结果", ""]) if pending else ""
    )
    msg.setPlainText(prefix + report(parent.w))
    box.addWidget(msg, 1)
    close = btn("关闭", "", "", "teal")
    close.clicked.connect(d.accept)
    choose = btn("打开完整存档目录", "folder")
    choose.setVisible(bool(parent.w.gaps or pending))
    choose.clicked.connect(lambda: d.done(2))
    world = parent.w
    ignored = preset_ignored(world, parent.prefs)
    toggle = btn("恢复地图顺序提醒" if ignored else "忽略地图顺序提醒")
    toggle.setVisible(can_ignore_preset(world, pending))
    toggle.clicked.connect(lambda: d.done(3))
    box.addLayout(row(choose, toggle, 1, close))
    result = d.exec()
    if result == 2:
        parent.choose_dir()
    elif result == 3 and parent.w is world:
        parent.set_map_notice_ignored(not ignored)
    elif result == 4 and parent.w is world:
        show_mods(parent)
