from PySide6.QtCore import QAbstractListModel, QModelIndex, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QToolTip,
    QWidget,
)

from cartography import INK, Scene, font, label, panel, pen
from catalog import GRADES, level_name
from look import btn, col, grade_color, row, txt


def distance(b):
    if b.distance == float("inf"):
        return ""
    return ("约 " if b.x is None else "") + f"{b.distance:,.0f} 格"


def shorten(widget, s, n):
    widget.setText(widget.fontMetrics().elidedText(str(s), Qt.TextElideMode.ElideRight, n))
    widget.setToolTip(str(s))


class Selector(QComboBox):
    """Keep the disclosure visible on Windows with either Qt color scheme."""

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#b3d3c7" if QApplication.instance().property("darkTheme") else "#365f57")
        color.setAlpha(182 if self.isEnabled() else 90)
        p.setPen(pen(color.name(QColor.NameFormat.HexArgb), 1.6))
        x, y = self.width() - 13, self.height() // 2
        p.drawLine(x - 4, y - 2, x, y + 2)
        p.drawLine(x, y + 2, x + 4, y - 2)
        p.end()


def combo(options, default=0):
    c = Selector()
    c.setCursor(Qt.CursorShape.PointingHandCursor)
    c.currentTextChanged.connect(c.setToolTip)
    c.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    c.setMinimumContentsLength(4)
    c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    c.setMaxVisibleItems(16)
    for s, v in options:
        c.addItem(s, v)
    if options:
        c.setCurrentIndex(default)
    return c


class Model(QAbstractListModel):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.stars = set()
        self.w = None
        self.groups = {}
        self.order = []
        self.grouped = True
        self.dark = True
        self.size = 15

    def replace(self, w, result, stars, grouped=True, indices=None):
        self.beginResetModel()
        self.w = w
        self.rows = result.rows
        self.groups = result.groups
        self.stars = set(stars)
        self.grouped = grouped and indices is None
        self.order = result.list_rows(self.grouped) if indices is None else indices
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.order)

    def which(self, index):
        k = self.order[index]
        return self.groups[k][1] if self.grouped else k

    def display_index(self, n):
        if self.grouped:
            return self.order.index(self.rows[n].rid)
        return self.order.index(n)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.order):
            return
        h = self.rows[self.which(index.row())]
        i = self.w.items[h.rid]
        b = h.at
        if role == Qt.ItemDataRole.DisplayRole:
            return i.name
        if role == Qt.ItemDataRole.ToolTipRole:
            group = self.groups[h.rid]
            detail = (
                f"共 {group[0]} 件，分布在 {group[2]} 处。点击查看位置。"
                if self.grouped
                else f"{b.room} · {b.kind} · {b.coords}\n{b.status}"
            )
            return f"{i.name}\n{i.code}   ·   {i.mod}\n{detail}"


class ResultDelegate(QStyledItemDelegate):
    def sizeHint(self, o, index):
        return QSize(272, 76 + (index.model().size - 15) * 3)

    def paint(self, p, o, index):
        m = index.model()
        h = m.rows[m.which(index.row())]
        item = m.w.items[h.rid]
        b = h.at
        active = bool(o.state & QStyle.StateFlag.State_Selected)
        hover = bool(o.state & QStyle.StateFlag.State_MouseOver)
        d = m.dark
        size = m.size
        p.save()
        p.translate(o.rect.topLeft())
        w = o.rect.width()
        height = o.rect.height()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        bg = (
            ("#244b40" if d else "#dbf1e9")
            if active
            else (("#1d3933" if d else "#f2f7f6") if hover else ("#152a27" if d else "white"))
        )
        p.fillRect(0, 0, w, height, QColor(bg))
        if active:
            p.fillRect(0, 0, 4, height, QColor("#6cd7ac" if d else "#117768"))
        c = grade_color(item.rank, d)
        mid = height / 2
        panel(p, 15, mid - 22, 44, 44, "#243e37" if d else "#eff3ef", None, 9)
        if m.w.art:
            pix = m.w.art.item(item)
            if not pix.isNull():
                fit = pix.size().scaled(32, 32, Qt.AspectRatioMode.KeepAspectRatio)
                p.drawPixmap(
                    QRectF(37 - fit.width() / 2, mid - fit.height() / 2, fit.width(), fit.height()),
                    pix,
                    QRectF(pix.rect()),
                )
        else:
            label(p, 37, mid, GRADES[item.rank], 12, c, True)
        mark = "★ " if item.code in m.stars else ""
        total, _, bins = m.groups[h.rid]
        dist = distance(b)
        title = mark + item.name
        line = f"{b.room} · {b.kind} · {level_name(b.z) if b.x != None else '仅区块'}"
        if m.grouped:
            title += f"  ×{total}" if total > 1 else ""
            if bins > 1:
                line = f"{bins:,} 处   ·   最近在{b.room}" if dist else f"{bins:,} 处可查看"
        else:
            title += f"  ×{h.count}" if h.count > 1 else ""
        if b.z is None and (not m.grouped or bins == 1):
            line = "待定位 · " + b.kind
        p.setFont(font(size - 2))
        p.setPen(QColor("#aec2bb" if d else "#586e69"))
        rw = p.fontMetrics().horizontalAdvance(dist)
        p.drawText(w - rw - 14, int(mid - 6), dist)
        p.setFont(font(size, True))
        p.setPen(QColor("#edf5ee" if d else "#17372f"))
        p.drawText(
            71, int(mid - 6), p.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, w - rw - 96)
        )
        panel(p, 71, mid + 4, 35, 20, "#26" + c[1:], None, 5)
        label(p, 88, mid + 13, GRADES[item.rank], 12, c, True, item.rank != 0)
        p.setFont(font(size - 2))
        p.setPen(QColor("#afc3bb" if d else "#526964"))
        p.drawText(
            114, int(mid + 19), p.fontMetrics().elidedText(line, Qt.TextElideMode.ElideRight, w - 136)
        )
        p.setPen(pen("#243e39" if d else "#e4eeeb"))
        p.drawLine(15, height - 1, w - 13, height - 1)
        p.restore()


class Canvas(QWidget):
    changed = Signal(int)
    navigate = Signal(str, object)
    viewportChanged = Signal()
    menuPoint = Signal(float, float)
    floorStep = Signal(int)
    moved = Signal(str)

    def __init__(self):
        super().__init__()
        self.scene = None
        self.bg = None
        self.cache_key = None
        self.down = None
        self.drag = False
        self.setMouseTracking(True)
        self.setMinimumSize(265, 150)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.pad = QFrame(self)
        self.pad.setObjectName("float")
        controls = col(self.pad, 4, 1)
        for sym, tip, fn in [
            ("plus", "放大", lambda: self.zoom(1.45)),
            ("minus", "缩小", lambda: self.zoom(1 / 1.45)),
            ("locate", "回到参照角色", self.player),
            ("fit", "查看所有已保存区块", self.fit),
        ]:
            b = btn("", sym, tip, "pad")
            b.clicked.connect(fn)
            controls.addWidget(b)
        self.pad.adjustSize()
        self.floors = QFrame(self)
        self.floors.setObjectName("float")
        floorbox = col(self.floors, 4, 1)
        up = btn("", "up", "上一层 · Alt+↑", "pad")
        up.clicked.connect(lambda: self.floorStep.emit(1))
        dn = btn("", "down", "下一层 · Alt+↓", "pad")
        dn.clicked.connect(lambda: self.floorStep.emit(-1))
        self.level = txt("全部", "sub")
        self.level.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.level.setFixedWidth(38)
        floorbox.addWidget(up, 0, Qt.AlignmentFlag.AlignCenter)
        floorbox.addWidget(self.level)
        floorbox.addWidget(dn, 0, Qt.AlignmentFlag.AlignCenter)
        self.floors.adjustSize()
        self.overlay = None
        self.legend = QFrame(self)
        self.legend.setObjectName("float")
        self.swatches = []
        self.leglayout = row(gap=11)
        self.leglayout.setContentsMargins(11, 7, 11, 7)
        self.legend.setLayout(self.leglayout)
        for j in range(5, -1, -1):
            lbl = txt("● " + GRADES[j])
            lbl.setStyleSheet(f"color:{grade_color(j, False)};font-size:12px;font-weight:600;")
            self.swatches.append((j, lbl))
            self.leglayout.addWidget(lbl)
        self.legend.adjustSize()
        self.legend.setToolTip(
            "标记按当前筛选结果的最高评级着色，数字是聚合的物资点数。蓝色箭头为参照角色。"
        )
        self.north = txt("▲  北")
        self.north.setParent(self)
        self.north.setStyleSheet(
            "font-weight:600;color:#193c3d;background:#f9fbf8;border-radius:6px;padding:5px 9px;"
        )
        self.north.adjustSize()

    def bind(self, w):
        self.scene = Scene(w)
        self.scene.resize(self.width(), self.height())
        self.scene.start()
        self.bg = None
        self.down = None
        self.update()

    def set_appearance(self, dark):
        for j, lbl in self.swatches:
            lbl.setStyleSheet(f"color:{grade_color(j, dark)};font-size:12px;font-weight:600;")
        for w in (self.legend, self.pad, self.floors, self.north):
            if w.layout():
                w.layout().invalidate()
            w.adjustSize()
        self.arrange()

    def resizeEvent(self, e):
        self.arrange()
        if self.scene:
            self.viewportChanged.emit()

    def arrange(self):
        self.pad.move(self.width() - self.pad.width() - 15, 61)
        self.legend.move(
            self.width() - self.legend.width() - 14, self.height() - self.legend.height() - 11
        )
        self.legend.setVisible(
            (not self.scene or self.scene.mode in ("loot", "house"))
            and self.width() > self.legend.width() + 220
        )
        self.north.move(self.width() - self.north.width() - 15, 16)
        if self.scene:
            self.scene.resize(self.width(), self.height())
        self.floors.move(self.width() - self.floors.width() - 13, self.pad.y() + self.pad.height() + 12)
        self.floors.setVisible(
            (not self.scene or self.scene.mode == "loot")
            and self.height() > self.floors.y() + self.floors.height() + 55
        )
        self.position_card()
        self.bg = None

    def position_card(self):
        if self.overlay is None or self.overlay.isHidden() or not self.scene:
            return
        card = self.overlay
        card.setFixedWidth(min(467, max(360, self.width() - 86)))
        card.layout().activate()
        card.adjustSize()
        s = self.scene
        x, y = s.pixel(s.selected.at.u, s.selected.at.v) if s.selected else (0, 0)
        left = 14
        top = self.height() - card.height() - 55
        if x < card.width() + 45 and y > top - 24:
            if self.width() > card.width() + x + 100:
                left = self.width() - card.width() - 80
            elif y > card.height() + 35:
                top = 14
        card.move(max(6, left), max(6, top))
        card.raise_()

    def contextMenuEvent(self, e):
        if self.scene:
            self.menuPoint.emit(*self.scene.tile(e.pos().x(), e.pos().y()))
            e.accept()

    def paintEvent(self, e):
        s = self.scene
        if not s:
            return
        p = QPainter(self)
        dpr = self.devicePixelRatioF()
        key = (
            s.cx,
            s.cy,
            s.scale,
            s.width,
            s.height,
            s.floor,
            tuple(s.options.values()),
            s.floor_z(),
            dpr,
        )
        if self.bg is None or key != self.cache_key:
            self.bg = QPixmap(round(self.width() * dpr), round(self.height() * dpr))
            self.bg.setDevicePixelRatio(dpr)
            q = QPainter(self.bg)
            s.background(q)
            q.end()
            self.cache_key = key
        p.drawPixmap(0, 0, self.bg)
        s.markers(p)
        s.hud(p)
        if s.mode != "loot":
            p.end()
            return
        if not s.hits:
            panel(p, 14, 14, min(self.width() - 100, 226), 34)
            label(
                p,
                115,
                30,
                "数据不全，请查看上方提示" if s.world.gaps else "没有匹配物资，试试重置筛选",
                12,
                INK,
            )
        elif not s.targets and self.width() > 345:
            panel(p, 14, 14, 240, 35)
            label(p, 134, 31, "标记在视野外，可点「定位结果」", 12, INK)
        p.end()

    def zoom(self, factor):
        if self.scene:
            self.scene.zoom(factor)
            self.position_card()
            self.viewportChanged.emit()
            self.update()

    def fit(self):
        if self.scene:
            self.scene.fit()
            self.position_card()
            self.viewportChanged.emit()
            self.update()

    def player(self):
        s = self.scene
        if s and s.world.origin:
            s.cx, s.cy = s.world.origin[1:3]
            s.scale = max(s.scale, 4)
            self.position_card()
            self.viewportChanged.emit()
            self.update()
        elif s:
            self.fit()

    def target(self, index, focus):
        s = self.scene
        s.selected = s.hits[index] if 0 <= index < len(s.hits) else None
        if focus and s.selected:
            b = s.selected.at
            s.cx = b.u
            s.cy = b.v
            s.scale = max(s.scale, 11 if b.x is not None else 4)
        self.update()

    def wheelEvent(self, e):
        if self.scene:
            n = e.angleDelta().y() / 120 or e.pixelDelta().y() / 120
            self.scene.zoom(1.23 ** max(-5, min(5, n)), e.position().x(), e.position().y())
            self.position_card()
            self.viewportChanged.emit()
            self.update()

    def mousePressEvent(self, e):
        if not self.scene:
            return
        if e.button() == Qt.MouseButton.LeftButton:
            self.down = e.position()
            self.old = self.scene.cx, self.scene.cy
            self.drag = False
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        s = self.scene
        if not s:
            return
        pt = e.position()
        x = pt.x()
        y = pt.y()
        u, v = s.tile(x, y)
        self.moved.emit(f"X {math_floor(u)}    Y {math_floor(v)}")
        if self.down is not None:
            delta = pt - self.down
            self.drag = self.drag or delta.manhattanLength() > 4
            if self.drag:
                s.cx = self.old[0] - delta.x() / s.scale
                s.cy = self.old[1] - delta.y() / s.scale
                self.update()
            return
        places = s.lookup(x, y)
        tip = ""
        nav = s.overlay_at(x, y)
        home = None
        if nav:
            tip = nav[2]
        elif places:
            data = [s.hits[n] for b in places[:8] for n in s.marker_rows[b][:5]]
            tip = (
                "  ·  ".join((str(len(places)) + " 处物资", "点击放大"))
                if any((b.u, b.v) != (places[0].u, places[0].v) for b in places)
                else f"{places[0].room} · {places[0].kind}   {places[0].coords}"
            )
            ranks = sorted(data, key=lambda hit: -s.world.items[hit.rid].rank)[:4]
            for h in ranks:
                tip += "\n" + s.world.items[h.rid].name + f"  ×{h.count}"
            if len(places) == 1 and len(s.marker_rows[places[0]]) > 1:
                tip += "\n点击查看此处全部匹配物资"
        else:
            tip = next((v for xx, yy, v in s.special if (xx - x) ** 2 + (yy - y) ** 2 < 130), "")
            if not tip and s.scale > 0.35:
                home = s.building_at(x, y)
                if home:
                    tip = f"{home.title} · {home.total:,} 件 · S 及以上 {home.premium:,} 件\n点击查看整栋物资"
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if places or nav or home else Qt.CursorShape.OpenHandCursor
        )
        if tip:
            QToolTip.showText(e.globalPosition().toPoint(), tip, self)
        else:
            QToolTip.hideText()

    def mouseReleaseEvent(self, e):
        if self.down is None:
            return
        self.down = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if self.drag:
            self.viewportChanged.emit()
            self.position_card()
            return
        s = self.scene
        x, y = e.position().x(), e.position().y()
        if nav := s.overlay_at(x, y):
            self.navigate.emit(nav[0], nav[1])
            return
        places = s.lookup(x, y)
        if not places:
            home = s.building_at(x, y) if s.scale > 0.35 else None
            if home:
                self.navigate.emit("house", home.key)
                return
            self.changed.emit(-1)
            return
        if (
            len(places) > 1
            and any((b.u, b.v) != (places[0].u, places[0].v) for b in places)
            and s.scale < 84
        ):
            s.cx = sum(b.u for b in places) / len(places)
            s.cy = sum(b.v for b in places) / len(places)
            s.zoom(2.5)
            self.position_card()
            self.viewportChanged.emit()
            self.update()
            return
        rows = sorted(i for b in places for i in s.marker_rows[b])
        self.changed.emit(rows[0])


def math_floor(v):
    return int(v // 1)
