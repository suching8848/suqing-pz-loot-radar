"""Building browser, personal pins and shopping list. All persistence goes through host.remember()."""

from __future__ import annotations

import math
from functools import partial
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QAbstractListModel, QModelIndex, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QInputDialog,
    QLineEdit,
    QListView,
    QMessageBox,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QWidget,
)

from cartography import label, panel
from catalog import GRADES, level_name
from discovery import matches, terms
from machines import filtered, export_machines
from look import btn, col, grade_color, row, txt
from planning import active, allocations, book, label_for, plan, set_done, status
from views import combo, shorten


class Lines(QAbstractListModel):
    """Each entry holds a stable key, title, caption, badge, grade and optional tooltip."""

    def __init__(self):
        super().__init__()
        self.rows = []

    def replace(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self.rows):
            return
        key, title, sub, *details = self.rows[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return title
        if role == Qt.ItemDataRole.ToolTipRole:
            return title + "\n" + sub + ("\n" + details[2] if len(details) > 2 and details[2] else "")
        if role == Qt.ItemDataRole.UserRole:
            return key


class LinePaint(QStyledItemDelegate):
    def sizeHint(self, opt, index):
        return QSize(210, max(57, opt.fontMetrics.height() * 2 + 17))

    def paint(self, p, opt, index):
        key, title, sub, badge, rank, *_ = index.model().rows[index.row()]
        dark = QApplication.instance().property("darkTheme")
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        hover = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        bg = (
            ("#244b40" if dark else "#d8f0e8")
            if selected
            else (("#203d36" if dark else "#edf6f4") if hover else ("#152a27" if dark else "#ffffff"))
        )
        dim = "#abc4bc" if dark else "#536d66"
        accent = grade_color(rank, dark) if rank >= 0 else ("#83e6c1" if dark else "#0e7060")
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.translate(opt.rect.topLeft())
        width = opt.rect.width()
        height = opt.rect.height()
        p.fillRect(0, 0, width, height, QColor(bg))
        p.fillRect(14, height - 1, width - 25, 1, QColor("#28423c" if dark else "#e2eeea"))
        if selected:
            p.fillRect(0, 0, 3, height, QColor(accent))
        f = opt.font
        f.setBold(True)
        p.setFont(f)
        space = 0
        if badge:
            space = p.fontMetrics().horizontalAdvance(badge) + 18
            panel(p, width - space - 12, 9, space, 22, "#26" + accent[1:], None, 5)
            label(p, width - 12 - space / 2, 19, badge, 12, accent, True)
        p.setFont(f)
        p.setPen(QColor("#f3faf7" if dark else "#17372f"))
        p.drawText(
            14,
            int(height / 2 - 4),
            p.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, max(15, width - space - 36)),
        )
        f.setBold(False)
        f.setPixelSize(max(12, opt.fontMetrics.height() * 2 // 3))
        p.setFont(f)
        p.setPen(QColor(dim))
        p.drawText(
            14, height - 11, p.fontMetrics().elidedText(sub, Qt.TextElideMode.ElideRight, width - 26)
        )
        p.restore()


class ListBox(QListView):
    def __init__(self, fn):
        super().__init__()
        self.lines = Lines()
        self.setModel(self.lines)
        self.setItemDelegate(LinePaint(self))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setMouseTracking(True)
        self.setUniformItemSizes(True)
        self.setMinimumHeight(65)
        self.clicked.connect(lambda i: fn(i.data(Qt.ItemDataRole.UserRole)))
        self.activated.connect(lambda i: fn(i.data(Qt.ItemDataRole.UserRole)))

    def mouseReleaseEvent(self, event):
        if (
            hasattr(self, "toggle")
            and event.position().x() < 46
            and event.button() == Qt.MouseButton.LeftButton
        ):
            index = self.indexAt(event.position().toPoint())
            if index.isValid():
                self.toggle(index.data(Qt.ItemDataRole.UserRole))
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if hasattr(self, "toggle") and event.key() == Qt.Key.Key_Space:
            self.toggle(self.key())
            return
        super().keyPressEvent(event)

    def key(self):
        return self.currentIndex().data(Qt.ItemDataRole.UserRole)

    def update_rows(self, rows, select=None):
        self.lines.replace(rows)
        if select is not None:
            for n, r in enumerate(rows):
                if r[0] == select:
                    index = self.lines.index(n)
                    self.setCurrentIndex(index)
                    self.scrollTo(index)
                    break


def action(name, fn, sym="", role="chip", tip=""):
    button = btn(name, sym, tip, role)
    button.clicked.connect(lambda: fn())
    return button


class Planner:
    def __init__(self, host, parent):
        self.host = host
        self.w = None
        self.home = None
        self.page = None
        self.journey = None
        self.mode = "loot"
        self.detail_hit = None
        outer = col(parent)
        strip = QFrame()
        strip.setObjectName("bar")
        buttons = row(gap=4)
        buttons.setContentsMargins(10, 9, 10, 8)
        strip.setLayout(buttons)
        self.tabs = QButtonGroup(parent)
        self.nav = {}
        self.stack = QStackedWidget()
        self.sections = {}
        for key, title in (
            ("loot", "物资"),
            ("house", "建筑"),
            ("machine", "设备"),
            ("plan", "清单"),
            ("pins", "地标"),
        ):
            tab = action(title, partial(self.switch, key), role="round")
            tab.setCheckable(True)
            tab.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.tabs.addButton(tab)
            buttons.addWidget(tab, 1)
            self.nav[key] = tab
            page = QWidget()
            self.sections[key] = page
            self.stack.addWidget(page)
        self.nav["loot"].setChecked(True)
        outer.addWidget(strip)
        outer.addWidget(self.stack, 1)
        self.houses_page()
        self.devices_page()
        self.plan_page()
        self.pins_page()
        host.canvas.navigate.connect(self.navigate)

    def bind(self, w, keep=False):
        mode = self.mode if keep else "loot"
        house = self.home.key if keep and self.home else None
        device = self.scene.active_machine if keep and hasattr(self, "scene") else None
        routed = bool(keep and self.journey)
        self.w = w
        self.home = None
        self.journey = None
        self.detail_hit = None
        self.scene = self.host.canvas.scene
        self.page = book(self.host.prefs, w.uid)
        self.scene.page = self.page
        self.scene.active_machine = device
        self.codes = {w.items[r].code: r for r in w.hits}
        self.update_clues()
        if not keep:
            self.machine_query.clear()
            self.machine_type.setCurrentIndex(0)
            self.build_query.clear()
            self.build_mode.setCurrentIndex(0)
            self.want_search.clear()
        self.switch(mode)
        if house and mode == "house" and house in w.atlas.town.houses:
            self.open_house(house, False)
        if routed:
            self.generate(False)

    def switch(self, mode):
        if self.w is None:
            return
        host = self.host
        s = self.scene
        if self.mode != mode:
            host.clear_selection()
        s.mode = mode
        self.mode = mode
        self.nav[mode].setChecked(True)
        self.stack.setCurrentWidget(self.sections[mode])
        s.focus_tile = None
        s.focus_house = None
        s.active_stop = -1
        self.home = None
        self.detail_hit = None
        s.targets = []
        s.labels = []
        s.badges = []
        host.floor.setVisible(mode == "loot")
        host.place_title.setVisible(mode != "loot")
        self.update_level()
        host.canvas.legend.setVisible(
            mode in ("loot", "house") and host.canvas.width() > host.canvas.legend.width() + 220
        )
        host.canvas.floors.setVisible(
            mode == "loot"
            and host.canvas.height() > host.canvas.floors.y() + host.canvas.floors.height() + 55
        )
        host.show_results.setText(
            dict(
                loot="定位结果", house="定位建筑", machine="定位设备", plan="查看路线", pins="定位地标"
            )[mode]
        )
        host.show_results.setToolTip(
            dict(
                loot="缩放到匹配结果与角色",
                house="查看当前列表的全部建筑",
                machine="查看筛选出的全部设备",
                plan="查看各站与起点",
                pins="查看全部个人地标",
            )[mode]
        )
        if mode == "house":
            self.build_stack.setCurrentIndex(0)
            self.list_houses()
        if mode == "plan":
            self.list_wants()
            if self.journey:
                self.steps.clearSelection()
                self.details_b.setEnabled(False)
                self.enter_b.setEnabled(False)
                self.at_stop.setText("选择站点可查看取物位置和应取数量。")
        if mode == "machine":
            self.list_devices()
        if mode == "pins":
            self.list_pins()
        if mode == "loot" and host.view_only.isChecked():
            host.schedule()
        host.canvas.update()

    def reveal(self, mode):
        if self.host.side.isHidden():
            self.host.collapse()
        if self.mode != mode:
            self.switch(mode)

    def navigate(self, kind, key):
        if kind == "house":
            self.open_house(key)
        elif kind == "machine":
            self.reveal("machine")
            self.open_device(key)
        elif kind == "pin":
            self.reveal("pins")
            self.list_pins(key)
            self.focus_pin(key)
        elif kind == "stop" and self.journey:
            self.reveal("plan")
            self.show_stop(key)

    def fit(self):
        if self.mode == "house":
            points = (
                [(b.x + 0.5, b.y + 0.5) for b in self.filtered]
                if not self.home
                else [(x + 0.5, y + 0.5) for x, y, *_ in self.home.rects]
            )
            if self.home:
                return self.focus_home(self.home)
        elif self.mode == "machine":
            points = [(m.position[0] + 0.5, m.position[1] + 0.5) for m in self.scene.devices]
        elif self.mode == "pins":
            points = [(k["x"] + 0.5, k["y"] + 0.5) for k in self.page["pins"]]
        else:
            if not self.journey:
                return self.generate()
            points = [(t.x + 0.5, t.y + 0.5) for t in self.journey.stops]
            if self.journey.start:
                points.append(self.journey.start)
        if points:
            self.scene.fit_points(points)
            self.host.canvas.update()

    def update_level(self):
        if self.mode == "loot":
            return
        if self.mode == "machine":
            m = self.w.machines.get(self.scene.active_machine)
            self.host.place_title.setText("设备 · " + (level_name(m.z) if m else "全部楼层"))
            return
        title = {"house": "建筑", "plan": "路线", "pins": "地标"}[self.mode]
        self.host.place_title.setText(title + " · " + level_name(self.scene.floor_z()))

    def focus(self, x, y, z=None):
        if x is None:
            return
        s = self.scene
        s.cx = x + 0.5
        s.cy = y + 0.5
        s.scale = max(14, s.scale)
        s.focus_tile = (x, y, z)
        self.update_level()
        self.host.canvas.update()

    def save(self):
        self.host.remember()
        self.host.canvas.update()

    def update_clues(self):
        self.scene.shelters = [b for b in self.w.atlas.town.houses.values() if status(b, self.page) > 0]
        self.scene.shelters.sort(key=lambda b: status(b, self.page))
        self.nav["house"].setToolTip(f"整栋物资 · {len(self.scene.shelters)} 栋幸存者屋候选及确认")
        self.nav["plan"].setToolTip(f"购物清单 · {len(active(self.page))} 项已选")

    def devices_page(self):
        layout = col(self.sections["machine"], 12, 8)
        self.machine_type = combo(
            [
                ("全部设备", ""),
                ("发电机", "发电机"),
                ("熔炉与高炉", "熔炉"),
                ("织布机", "织布机"),
                ("模组设备", "模组设备"),
            ]
        )
        self.machine_query = QLineEdit()
        self.machine_query.setClearButtonEnabled(True)
        self.machine_query.setPlaceholderText("名称、坐标、房间或 ID")
        self.machine_query.setAccessibleName("搜索已放置的设备")
        layout.addLayout(row(self.machine_type, self.machine_query))
        self.machine_count = txt("", "title", True)
        layout.addWidget(self.machine_count)
        self.device_list = ListBox(self.open_device)
        layout.addWidget(self.device_list, 1)
        self.device_desc = txt("", "sub", True)
        self.device_desc.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.device_desc)
        self.device_copy = action("复制坐标", self.copy_device)
        self.device_pin = action("设为地标", self.pin_device)
        self.device_export = action("导出列表", self.export_devices, tip="导出当前筛选的设备坐标 CSV")
        layout.addLayout(row(self.device_copy, self.device_pin, self.device_export, gap=5))
        layout.addWidget(
            txt(
                "只查已保存区块中有识别规则的设备。收在容器或车辆里的发电机可在物资页查找。", "sub", True
            )
        )
        self.machine_type.currentIndexChanged.connect(self.list_devices)
        self.machine_query.textChanged.connect(self.list_devices)
        self.machine_query.returnPressed.connect(self.first_device)

    def list_devices(self, *_):
        if not self.w or self.mode != "machine":
            return
        s = self.scene
        s.devices = filtered(self.w, self.machine_query.text(), self.machine_type.currentData())
        rows = []
        for m in s.devices:
            dist = m.distance(self.w.origin)
            tag = f"{round(dist):,} 格" if math.isfinite(dist) else ""
            if m.expected != len(m.parts):
                tag = "待核实"
            rows.append((m.key, m.name, m.coords + "  ·  " + m.state, tag, -1, m.tooltip))
        if s.active_machine not in {m.key for m in s.devices}:
            s.active_machine = None
        self.device_list.update_rows(rows, s.active_machine)
        suffix = "按距离" if self.w.origin else "按类型"
        self.machine_count.setText(f"已放置  ·  {len(rows)} / {len(self.w.machines)} 处    {suffix}")
        self.device_export.setEnabled(bool(rows))
        self.open_device(s.active_machine, False)

    def first_device(self):
        if self.scene.devices:
            self.open_device(self.scene.devices[0].key)

    def open_device(self, key, move=True):
        s = self.scene
        m = self.w.machines.get(key)
        s.active_machine = key if m else None
        s.focus_tile = None
        self.device_copy.setEnabled(bool(m and m.x is not None))
        self.device_pin.setEnabled(bool(m and m.x is not None))
        if m:
            if self.device_list.key() != key:
                for i, row_data in enumerate(self.device_list.lines.rows):
                    if row_data[0] == key:
                        self.device_list.setCurrentIndex(self.device_list.lines.index(i))
                        break
            self.device_desc.setText(
                m.name
                + "    "
                + m.coords
                + "\n"
                + m.state
                + "  ·  "
                + m.full_id
                + ("  ·  " + m.mod if m.mod else "")
            )
            if m.x is not None:
                s.focus_tile = (m.x, m.y, m.z)
            if move:
                x, y = m.position
                s.cx, s.cy = x + 0.5, y + 0.5
                s.scale = max(14, s.scale)
        else:
            self.device_desc.setText(
                "选择设备查看位置。点位标有“待核实”时，只识别到部分占地。"
                if s.devices
                else "当前范围未找到匹配设备。请检查关键词和存档覆盖范围。"
            )
        self.update_level()
        self.host.canvas.update()

    def copy_device(self):
        m = self.w.machines.get(self.scene.active_machine)
        if m and m.x is not None:
            QApplication.clipboard().setText(f"{m.x}, {m.y}" + (f", {m.z}" if m.z is not None else ""))
            self.host.toast("已复制 XYZ 坐标" if m.z is not None else "楼层未知，仅复制 XY")

    def pin_device(self):
        m = self.w.machines.get(self.scene.active_machine)
        if m and m.x is not None:
            self.edit_pin(m.x, m.y, suggestion=m.name + " · " + level_name(m.z))

    def export_devices(self):
        path, _ = QFileDialog.getSaveFileName(
            self.host, "导出筛选的设备", "已放置设备.csv", "CSV (*.csv)"
        )
        if path:
            try:
                export_machines(path, self.scene.devices, self.w.origin)
                self.host.toast(f"已导出 {len(self.scene.devices)} 处设备")
            except OSError as exc:
                QMessageBox.warning(self.host, "导出失败", str(exc))

    def houses_page(self):
        layout = col(self.sections["house"])
        self.build_stack = QStackedWidget()
        layout.addWidget(self.build_stack)
        browse = QWidget()
        self.build_stack.addWidget(browse)
        pane = col(browse)
        head = col(None, 12, 8)
        self.clue_b = action("幸存者屋", self.toggle_clues, "pin", "chip")
        self.clue_b.setCheckable(True)
        self.build_order = combo([("价值优先", "score"), ("距离优先", "near"), ("物资数量", "count")])
        self.build_mode = combo(
            [
                ("有物资", "loot"),
                ("所有建筑", "all"),
                ("幸存者屋", "clues"),
                ("高度疑似", "high"),
                ("手动确认", "yes"),
                ("手动排除", "no"),
                ("已搜刮", "done"),
            ]
        )
        self.build_query = QLineEdit()
        self.build_query.setClearButtonEnabled(True)
        self.build_query.setPlaceholderText("建筑名称、坐标或内含物品")
        self.build_count = txt("", "data")
        head.addLayout(row(self.clue_b, 1, self.build_count))
        head.addWidget(self.build_query)
        head.addLayout(row(self.build_mode, self.build_order))
        pane.addLayout(head)
        self.build_list = ListBox(self.open_house)
        pane.addWidget(self.build_list, 1)
        self.build_guide = txt("", "sub", True)
        self.build_guide.setContentsMargins(13, 7, 13, 10)
        pane.addWidget(self.build_guide)
        self.build_delay = QTimer(browse)
        self.build_delay.setSingleShot(True)
        self.build_delay.timeout.connect(self.list_houses)
        self.build_query.textChanged.connect(lambda: self.build_delay.start(180))
        for f in (self.build_order, self.build_mode):
            f.currentIndexChanged.connect(self.list_houses)
        detail = QWidget()
        self.build_stack.addWidget(detail)
        pane = col(detail)
        head = col(None, 12, 7)
        self.btitle = txt("", "title")
        self.btitle.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        head.addLayout(row(action("返回", partial(self.switch, "house"), "prev", "flat"), self.btitle))
        self.bstats = txt("", "data", True)
        head.addWidget(self.bstats)
        self.bproof = txt("", "sub", True)
        head.addWidget(self.bproof)
        self.review = combo([("自动判断", "auto"), ("确认幸存者屋", "yes"), ("排除误报", "no")])
        self.review.activated.connect(self.set_review)
        self.complete_b = action("整栋已搜", self.toggle_done, "check", "chip")
        head.addLayout(
            row(
                self.review,
                self.complete_b,
                action("", self.pin_home, "pin", "pad", "为这栋建筑添加地标"),
            )
        )
        self.inside = QLineEdit()
        self.inside.setPlaceholderText("搜索物品、房间、容器或地面散落")
        self.inside.setClearButtonEnabled(True)
        self.inside.textChanged.connect(self.house_items)
        head.addWidget(self.inside)
        pane.addLayout(head)
        self.contents = ListBox(self.focus_item)
        pane.addWidget(self.contents, 1)
        bottom = col(None, 11, 6)
        self.spot = txt("选中物品可定位并加入清单", "sub", True)
        bottom.addWidget(self.spot)
        self.item_add = action("加入清单", self.add_inside, "plus", "teal")
        bottom.addLayout(row(action("看整栋", self.recenter, "fit"), 1, self.item_add))
        pane.addLayout(bottom)

    def toggle_clues(self):
        self.build_mode.setCurrentIndex(2 if self.clue_b.isChecked() else 0)
        if self.clue_b.isChecked():
            self.host.layer_actions["shelters"].setChecked(True)

    def list_houses(self, *args):
        if self.w is None or self.mode != "house":
            return
        q = self.build_query.text().strip().casefold()
        tokens = terms(q)
        ids = {rid for rid in self.w.hits if matches(self.w.items[rid], tokens)} if q else set()
        mode = self.build_mode.currentData()
        order = self.build_order.currentData()
        self.clue_b.setChecked(mode in ("clues", "high", "yes"))
        done = set(self.page["done"])
        buildings = []
        for b in self.w.atlas.town.houses.values():
            st = status(b, self.page)
            if mode == "loot" and (not b.places or b.key in done):
                continue
            if mode == "done" and b.key not in done:
                continue
            if mode == "no" and st != -1 or mode == "yes" and st != 3:
                continue
            if mode == "high" and st != 2 or mode == "clues" and st < 1:
                continue
            if (
                q
                and q.replace(" ", "") not in (b.title + b.coords).replace(" ", "").casefold()
                and ids.isdisjoint(b.counts)
            ):
                continue
            buildings.append(b)

        def priority(b):
            if order == "near":
                return b.distance, -b.points, b.key
            if order == "count":
                return -b.total, b.distance, b.key
            return -b.grade, -b.points, b.distance, b.key

        self.filtered = sorted(buildings, key=priority)
        rows = []
        for b in self.filtered:
            st = status(b, self.page)
            tag = (
                "已搜"
                if b.key in done
                else label_for(b, self.page) or (GRADES[b.grade] if b.total else "空")
            )
            d = f"  ·  {b.distance:,.0f} 格" if self.w.origin else ""
            title = f"{b.title}  {b.coords}"
            boards = f"木板 {len(b.wood)} 处  ·  " if self.clue_b.isChecked() else ""
            note = f"{boards}{b.total:,} 件  ·  S+ {b.premium} 件{d}" + (
                "  ·  部分" if b.partial else ""
            )
            rows.append(
                (
                    b.key,
                    title,
                    note,
                    tag,
                    4 if st > 0 else b.grade,
                    b.reason() if st > 0 else f"价值分 {b.points:,}，按整栋最高评级优先",
                )
            )
        self.build_list.update_rows(rows)
        self.build_count.setText(f"{len(rows):,} 栋 · 幸存者屋 {len(self.scene.shelters)}")
        self.build_guide.setText(
            (
                "没有匹配的建筑。请检查关键词与本机地图。"
                if not rows
                else "按整栋统计，含散落物、全部评级和已标记物资。"
            )
            if not self.clue_b.isChecked()
            else "橙色“幸”为高度疑似，“疑”为可能，绿色“幸”为手动确认。玩家基地也可能命中。"
        )

    def open_house(self, key, move=True):
        b = self.w.atlas.town.houses.get(key)
        if b is None:
            return
        self.reveal("house")
        self.home = b
        self.scene.focus_house = b
        self.scene.focus_tile = None
        self.build_stack.setCurrentIndex(1)
        if move:
            self.focus_home(b)
        self.inside.clear()
        self.house_header()
        self.house_items()
        self.host.canvas.update()

    def focus_home(self, b):
        points = [(x, y) for x, y, _, _, _, _ in b.rects] + [
            (x + w, y + h) for x, y, w, h, _, _ in b.rects
        ]
        self.scene.fit_points(points)
        self.scene.focus_tile = None
        self.update_level()
        self.host.canvas.update()

    def recenter(self):
        if self.home:
            self.focus_home(self.home)

    def house_header(self):
        b = self.home
        if not b:
            return
        shorten(self.btitle, f"{b.title}  ·  {b.coords}", max(190, self.host.side.width() - 118))
        grade = GRADES[b.grade] if b.total else "无记录"
        self.bstats.setText(
            f"最高 {grade}  ·  {len(b.places)} 处物资  ·  {b.total:,} 件  ·  S+ {b.premium} 件"
            + ("  ·  部分覆盖" if b.partial else "")
        )
        self.bstats.setToolTip(
            f"{len(b.counts)} 种物品，地面散落 {sum(p.ground for p in b.places)} 件，价值分 {b.points:,}。显示房间可归属的全部记录，含已标记物资。"
        )
        tag = label_for(b, self.page)
        title = tag + " · 幸存者屋" if status(b, self.page) > 0 else tag or "没有足够的幸存者屋线索"
        self.bproof.setText(title + "\n" + b.reason())
        self.bproof.setToolTip(
            "符合住宅条件且一楼外墙至少有 2 处木板封挡就列为候选。至少 3 处、无金属封板且到访与全部房间探索标记均为“是”时，标为高度疑似。"
        )
        self.review.setCurrentIndex(
            max(0, self.review.findData(self.page["reviews"].get(b.key, "auto")))
        )
        self.complete_b.setText("撤销整栋" if b.key in self.page["done"] else "整栋已搜")

    def house_items(self):
        if not self.home:
            return
        q = self.inside.text().strip().casefold()
        tokens = terms(q)
        hits = []
        marked = set(self.host.prefs.get("checked", {}).get(self.w.uid, ()))
        done = self.home.key in self.page["done"]
        for p in self.home.places:
            for h in self.w.records[p]:
                if (
                    not q
                    or q in (p.kind + p.room + p.coords).casefold()
                    or matches(self.w.items[h.rid], tokens)
                ):
                    hits.append(h)
        hits.sort(key=lambda h: (-self.w.items[h.rid].rank, self.w.items[h.rid].name, h.at.distance))
        lines = []
        for i, h in enumerate(hits):
            item = self.w.items[h.rid]
            p = h.at
            desc = f"{level_name(p.z)} · {p.room} / {p.kind} · {p.coords}"
            lines.append(
                (
                    i,
                    f"{item.name}  ×{h.count}",
                    desc,
                    "已搜" if done or p.key in marked else GRADES[item.rank],
                    item.rank,
                    item.code,
                )
            )
        self.inside_hits = hits
        self.contents.update_rows(lines)
        self.item_add.setEnabled(False)
        self.spot.setText("选中物品查看位置，或加入购物清单。" if hits else "当前没有匹配的物品记录。")

    def focus_item(self, i):
        if i is None or not 0 <= i < len(self.inside_hits):
            return
        h = self.inside_hits[i]
        p = h.at
        self.focus(p.x, p.y, p.z)
        self.spot.setText(f"{p.coords}{p.entrance}  ·  {p.room} / {p.kind}  ·  {level_name(p.z)}")
        self.item_add.setEnabled(True)

    def add_inside(self):
        i = self.contents.key()
        if i is not None:
            self.ask_quantity(self.inside_hits[i].rid)

    def set_review(self, *_):
        if not self.home:
            return
        chosen = self.review.currentData()
        if chosen == "auto":
            self.page["reviews"].pop(self.home.key, None)
        else:
            self.page["reviews"][self.home.key] = chosen
        self.update_clues()
        self.house_header()
        self.list_houses()
        self.save()

    def toggle_done(self):
        if not self.home:
            return
        k = self.home.key
        before = k in self.page["done"]
        self.host.last_mark = ("building", k, before)
        self.host.undo_b.show()
        self.finish_mark(k, not before)

    def finish_mark(self, key, flag):
        set_done(self.page, key, flag)
        self.invalidate()
        self.save()
        self.host.filter()
        self.house_header()
        self.house_items()
        self.list_houses()

    def pin_home(self):
        if self.home:
            self.edit_pin(self.home.x, self.home.y)

    def plan_page(self):
        pane = col(self.sections["plan"])
        top = col(None, 12, 7)
        self.want_search = QLineEdit()
        self.want_search.setPlaceholderText("搜索物品加入清单 · 支持拼音")
        self.want_search.setClearButtonEnabled(True)
        self.want_search.returnPressed.connect(self.lookup)
        top.addLayout(row(self.want_search, action("添加", self.lookup, "plus", "teal")))
        self.cart_count = txt("", "data")
        top.addLayout(
            row(
                self.cart_count,
                1,
                action("改数量", self.edit_quantity),
                action("移除", self.remove_want),
            )
        )
        pane.addLayout(top)
        self.wants = ListBox(lambda k: None)
        self.wants.toggle = self.toggle_want
        pane.addWidget(self.wants, 3)
        tools = col(None, 12, 6)
        self.generate_b = action("规划路线", self.generate, "pin", "teal")
        self.export_b = action("导出", self.export_route, "export")
        tools.addLayout(row(self.generate_b, action("看全程", self.fit, "fit"), self.export_b))
        self.summary = txt("", "sub", True)
        self.summary.setMaximumHeight(68)
        tools.addWidget(self.summary)
        pane.addLayout(tools)
        self.steps = ListBox(self.show_stop)
        pane.addWidget(self.steps, 4)
        tail = col(None, 12, 6)
        self.at_stop = txt("", "data", True)
        self.at_stop.setMaximumHeight(66)
        tail.addWidget(self.at_stop)
        self.details_b = action("本站明细", self.stop_details, "list")
        self.enter_b = action("查看整栋", self.stop_house, "grid")
        tail.addLayout(row(self.details_b, self.enter_b, 1))
        pane.addLayout(tail)

    def csv(self, clues):
        from planning import export_buildings

        title = "幸存者屋候选" if clues else "全部建筑"
        path, _ = QFileDialog.getSaveFileName(self.host, "导出" + title, title + ".csv", "CSV (*.csv)")
        if not path:
            return
        try:
            count = export_buildings(path, self.w, self.page, clues)
            self.host.toast(f"已导出 {count} 栋建筑")
        except OSError as error:
            QMessageBox.warning(self.host, "导出失败", str(error))

    def lookup(self):
        q = self.want_search.text().strip()
        if not q:
            return self.want_search.setFocus()
        tokens = terms(q)
        ids = [r for r in self.w.hits if matches(self.w.items[r], tokens)]
        ids.sort(key=lambda r: (self.w.items[r].name != q, -self.w.items[r].rank, self.w.items[r].name))
        if not ids:
            self.host.toast("当前存档找不到该物品，请换个关键词。")
            return
        rid = ids[0]
        if len(ids) > 1:
            options = [f"{self.w.items[r].name}   ·   {self.w.items[r].code}" for r in ids]
            val, ok = QInputDialog.getItem(
                self.host, "选择物品", f"匹配 {len(ids)} 种物品", options, 0, False
            )
            if not ok:
                return
            rid = ids[options.index(val)]
        if self.ask_quantity(rid):
            self.want_search.clear()

    def ask_quantity(self, rid):
        item = self.w.items[rid]
        code = item.code
        n, ok = QInputDialog.getInt(
            self.host,
            "购物清单",
            item.name + "\n本次需要的总件数",
            self.page["wanted"].get(code, 1),
            1,
            99999,
        )
        if ok:
            self.set_quantity(code, n)
        return ok

    def set_quantity(self, code, n):
        if n > 0:
            self.page["wanted"][code] = n
        else:
            self.page["wanted"].pop(code, None)
        if code in self.page["paused"]:
            self.page["paused"].remove(code)
        self.invalidate()
        self.update_clues()
        self.list_wants(code)
        self.save()
        if n and self.mode != "plan":
            self.host.toast(f"已加入清单 · {self.name(code)} ×{n}")

    def name(self, code):
        rid = self.codes.get(code)
        return self.w.items[rid].name if rid is not None else code

    def list_wants(self, selected=None):
        rows = []
        for code, n in self.page["wanted"].items():
            paused = code in self.page["paused"]
            info = code
            if self.journey and not paused:
                unresolved = self.journey.remaining.get(code, 0)
                info = f"拟取 {n - unresolved} 件 · 还差 {unresolved} 件 · 可定位 {self.journey.available[code]} 件"
                if self.journey.unknown[code]:
                    info += f" · 仅区块 {self.journey.unknown[code]} 件"
            rows.append(
                (
                    code,
                    f"{'☐' if paused else '☑'}  {self.name(code)}  ×{n}",
                    info,
                    "暂停" if paused else "已选",
                    0 if paused else -1,
                    "点左侧符号切换勾选，选中行后可改数量。",
                )
            )
        self.wants.update_rows(rows, selected)
        self.cart_count.setText(f"已选 {len(active(self.page))} / {len(rows)} 种")
        self.export_b.setEnabled(bool(self.journey and self.journey.stops))
        if not self.journey:
            self.steps.update_rows([])
            self.summary.setText(
                "点左侧勾选框或按空格切换。按全档可定位物资规划，跳过已标记的建筑和物资。"
            )
            self.at_stop.setText("可在物品详情点“加入清单”，或在地标中选择途经点。")
            self.details_b.setEnabled(False)
            self.enter_b.setEnabled(False)

    def edit_quantity(self):
        code = self.wants.key()
        if code in self.codes:
            self.ask_quantity(self.codes[code])
        elif code:
            self.host.toast("本档已没有此种物品，可以移除。")
        else:
            self.host.toast("请先选择一件物品。")

    def remove_want(self):
        if code := self.wants.key():
            self.set_quantity(code, 0)

    def toggle_want(self, code):
        if not code:
            return
        paused = self.page["paused"]
        if code in paused:
            paused.remove(code)
        else:
            paused.append(code)
        self.invalidate()
        self.list_wants(code)
        self.update_clues()
        self.save()

    def invalidate(self):
        if not self.w:
            return
        self.journey = None
        self.scene.journey = None
        self.scene.active_stop = -1
        if self.mode == "plan":
            self.scene.focus_house = None
            self.scene.focus_tile = None
            self.update_level()
            self.list_wants()
        self.host.canvas.update()

    def generate(self, move=True):
        if not active(self.page) and not any(p.get("visit") for p in self.page["pins"]):
            self.invalidate()
            self.host.toast("请先勾选需要的物品或途经地标。")
            return
        origin = None if self.w.origin else (self.scene.cx, self.scene.cy)
        self.journey = journey = plan(self.w, self.host.prefs, origin)
        self.scene.journey = journey
        self.scene.active_stop = -1
        self.scene.focus_tile = None
        self.scene.focus_house = None
        self.update_level()
        self.host.layer_actions["route"].setChecked(True)
        self.list_wants()
        missing = sum(journey.remaining.values())
        msg = f"{len(journey.stops)} 站 · 直线约 {journey.distance:,.0f} 格 · " + (
            f"{missing} 件未安排" if missing else "需求已覆盖"
        )
        if len(journey.stops) >= 60:
            msg += " · 最多 60 站"
        self.summary.setText(
            msg + "\n" + ("从地图中心出发" if origin else "从参照点出发") + "，未计算路网和障碍。"
        )
        self.summary.setToolTip(self.summary.text())
        self.steps.update_rows(
            [
                (
                    i,
                    f"{i + 1:02}  {t.title}  ·  {t.x}, {t.y}",
                    self.description(t),
                    f"{t.leg:,.0f} 格",
                    -1,
                )
                for i, t in enumerate(journey.stops)
            ]
        )
        self.at_stop.setText(
            "选择站点可查看取物位置和应取数量。"
            if journey.stops
            else "当前没有可定位且未标记的匹配地点。"
        )
        self.details_b.setEnabled(False)
        self.enter_b.setEnabled(False)
        if move and journey.stops:
            self.fit()
        self.host.canvas.update()

    def description(self, t):
        return "自定途经地标" if t.pin else "、".join(f"{self.name(c)} ×{n}" for c, n in t.take.items())

    def show_stop(self, i):
        if not self.journey or i is None or not 0 <= i < len(self.journey.stops):
            return
        t = self.journey.stops[i]
        self.scene.active_stop = i
        self.steps.setCurrentIndex(self.steps.lines.index(i))
        self.scene.focus_house = self.w.atlas.town.houses.get(t.building)
        self.focus(t.x, t.y)
        self.details_b.setEnabled(True)
        self.enter_b.setEnabled(bool(t.building))
        lines = self.stop_text(i, t)
        self.at_stop.setText(f"第 {i + 1} 站 · " + self.description(t)[:42])
        self.at_stop.setToolTip(lines)

    def stop_house(self):
        if self.scene.active_stop >= 0:
            self.open_house(self.journey.stops[self.scene.active_stop].building)

    def stop_text(self, i, t):
        lines = [f"{i + 1:02}   {t.title}   {t.x}, {t.y}   本段约 {t.leg:,.0f} 格"]
        if t.pin:
            lines.append("自定途经地标")
        for h, n in allocations(t):
            lines.append(
                f"  {self.w.items[h.rid].name} ×{n}  ·  {h.at.coords}{h.at.entrance}  ·  {level_name(h.at.z)}  ·  {h.at.room} / {h.at.kind}"
            )
        return "\n".join(lines)

    def stop_details(self):
        i = self.scene.active_stop
        if not self.journey or i < 0:
            return
        t = self.journey.stops[i]
        dlg = QDialog(self.host)
        dlg.setWindowTitle(f"第 {i + 1} 站 · {t.title}")
        dlg.resize(520, 400)
        lay = col(dlg, 16, 10)
        lay.addWidget(txt(f"{t.title}   ·   {t.x}, {t.y}", "title"))
        lay.addWidget(
            txt("点击某行定位到取物处。问号表示楼层未确定。" if not t.pin else "自定义途经点", "sub")
        )
        spots = list(allocations(t))

        def locate(k):
            p = spots[k][0].at
            self.focus(p.x, p.y, p.z)
            dlg.accept()

        lines = ListBox(locate)
        lines.update_rows(
            [
                (
                    k,
                    f"{self.w.items[h.rid].name} ×{n}",
                    f"{h.at.coords}{h.at.entrance} · {level_name(h.at.z)} · {h.at.room} / {h.at.kind}",
                    GRADES[self.w.items[h.rid].rank],
                    self.w.items[h.rid].rank,
                )
                for k, (h, n) in enumerate(spots)
            ]
        )
        lay.addWidget(lines, 1)
        lay.addLayout(row(1, action("关闭", dlg.accept, role="teal")))
        dlg.exec()

    def route_text(self):
        j = self.journey
        sections = ["蘇清 · 搜刮清单", self.summary.text()]
        if j.start:
            sections.append(f"起点  {int(j.start[0])}, {int(j.start[1])}")
        for i, t in enumerate(j.stops):
            sections.append(self.stop_text(i, t))
        if j.remaining:
            sections.append(
                "未安排\n" + "\n".join(f"{self.name(c)} ×{v}" for c, v in j.remaining.items())
            )
        return "\n\n".join(sections)

    def export_route(self):
        if not self.journey:
            return
        path, _ = QFileDialog.getSaveFileName(
            self.host, "保存路线与数量", "搜刮路线.txt", "文本文件 (*.txt)"
        )
        if path:
            try:
                Path(path).write_text(self.route_text(), "utf-8-sig")
                self.host.toast("路线已保存")
            except OSError as err:
                QMessageBox.warning(self.host, "写入失败", str(err))

    def pins_page(self):
        pane = col(self.sections["pins"])
        info = col(None, 12, 9)
        info.addLayout(
            row(txt("我的地标", "title"), 1, action("添加地标", self.add_center, "plus", "teal"))
        )
        info.addWidget(
            txt("右键地图可在指定坐标添加地标。选中地标可设为起点，或加入清单作为途经点。", "sub", True)
        )
        pane.addLayout(info)
        self.pin_list = ListBox(self.focus_pin)
        pane.addWidget(self.pin_list, 1)
        bottom = col(None, 12, 7)
        bottom.addLayout(row(action("设为参照点", self.use_pin), action("切换途经", self.toggle_pin)))
        bottom.addLayout(
            row(
                action("编辑", self.change_pin),
                action("移除", self.remove_pin),
                1,
                action("查看清单", partial(self.switch, "plan"), "list"),
            )
        )
        pane.addLayout(bottom)

    def add_center(self):
        self.edit_pin(math.floor(self.scene.cx), math.floor(self.scene.cy))

    def list_pins(self, key=None):
        rows = []
        for p in self.page["pins"]:
            dist = (
                f"  ·  {math.hypot(p['x'] + 0.5 - self.w.origin[1], p['y'] + 0.5 - self.w.origin[2]):,.0f} 格"
                if self.w.origin
                else ""
            )
            rows.append(
                (
                    p["id"],
                    p["name"],
                    f"{p['kind']}  ·  {p['x']}, {p['y']}" + dist,
                    "途经" if p["visit"] else p["kind"],
                    -1 if p["visit"] else 2,
                )
            )
        self.pin_list.update_rows(rows, key)

    def pin(self, key):
        return next((p for p in self.page["pins"] if p["id"] == key), None)

    def selected_pin(self):
        p = self.pin(self.pin_list.key())
        if not p:
            self.host.toast("先选择一个地标。")
        return p

    def focus_pin(self, key):
        if p := self.pin(key):
            self.focus(p["x"], p["y"])

    def use_pin(self):
        if p := self.selected_pin():
            self.host.anchor_point(p["x"], p["y"], 0)
            self.list_pins(p["id"])

    def change_pin(self):
        if p := self.selected_pin():
            self.edit_pin(p["x"], p["y"], p)

    def edit_pin(self, x, y, pin=None, suggestion=""):
        dlg = QDialog(self.host)
        dlg.setWindowTitle("编辑地标" if pin else "新建地标")
        dlg.setMinimumWidth(355)
        outer = col(dlg, 19, 11)
        title = QLineEdit()
        title.setMaxLength(50)
        title.setText(suggestion)
        title.setPlaceholderText("例如  河边仓库")
        kinds = combo([(k, k) for k in ("目标", "基地", "车辆", "备注")])
        coords = []
        for v in (x, y):
            box = QSpinBox()
            box.setRange(-99999, 99999)
            box.setValue(int(v))
            coords.append(box)
        visit = QCheckBox("规划路线时经过这里")
        if pin:
            title.setText(pin["name"])
            visit.setChecked(pin["visit"])
            kinds.setCurrentIndex(kinds.findData(pin["kind"]))
        outer.addWidget(txt("地标名称", "title"))
        outer.addWidget(title)
        outer.addLayout(row(txt("类型"), kinds))
        outer.addLayout(row(txt("X"), coords[0], txt("Y"), coords[1]))
        outer.addWidget(visit)
        outer.addLayout(row(1, action("取消", dlg.reject), action("保存", dlg.accept, role="teal")))
        if not dlg.exec():
            return
        data = dict(
            name=title.text().strip()
            or kinds.currentText() + f" {coords[0].value()}, {coords[1].value()}",
            kind=kinds.currentText(),
            x=coords[0].value(),
            y=coords[1].value(),
            visit=visit.isChecked(),
        )
        if pin:
            pin.update(data)
        else:
            pin = dict(id=uuid4().hex, **data)
            self.page["pins"].append(pin)
        self.host.layer_actions["pins"].setChecked(True)
        self.invalidate()
        self.save()
        self.navigate("pin", pin["id"])

    def toggle_pin(self):
        if p := self.selected_pin():
            p["visit"] = not p["visit"]
            self.invalidate()
            self.list_pins(p["id"])
            self.save()

    def remove_pin(self):
        if p := self.selected_pin():
            if (
                QMessageBox.question(self.host, "移除地标", "确定移除这个本机地标？")
                != QMessageBox.StandardButton.Yes
            ):
                return
            self.page["pins"].remove(p)
            self.scene.focus_tile = None
            self.invalidate()
            self.list_pins()
            self.save()
