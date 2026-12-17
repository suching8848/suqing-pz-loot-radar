"""Offline vector map. The widget and the PNG exporter share this renderer."""

from __future__ import annotations

import math
from collections import defaultdict

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)

from catalog import GRADES, PINS, room_name

INK = "#203940"


def font(size, bold=False, latin=False):
    f = QFont("Segoe UI" if latin else "Microsoft YaHei UI")
    f.setPixelSize(int(size))
    if bold:
        f.setWeight(QFont.Weight.DemiBold)
    return f


def pen(c, w=1):
    v = QPen(QColor(c))
    v.setWidthF(w)
    v.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    v.setCapStyle(Qt.PenCapStyle.RoundCap)
    v.setCosmetic(True)
    return v


def disk(p, x, y, r, c, edge=None, width=1):
    p.setPen(pen(edge, width) if edge else Qt.PenStyle.NoPen)
    p.setBrush(QColor(c))
    p.drawEllipse(QPointF(x, y), r, r)


def label(p, x, y, s, n, c, bold=False, latin=False):
    p.setFont(font(n, bold, latin))
    p.setPen(QColor(c))
    p.drawText(QRectF(x - 155, y - n, 310, n * 2), Qt.AlignmentFlag.AlignCenter, s)


def panel(p, x, y, w, h, bg="#faffffff", outline="#cad5d4", r=8):
    p.setPen(pen(outline) if outline else Qt.PenStyle.NoPen)
    p.setBrush(QColor(bg))
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def diamond(p, x, y, c):
    p.setPen(pen("white", 1.6))
    p.setBrush(QColor(c))
    p.drawPolygon(
        QPolygonF([QPointF(x, y - 8), QPointF(x + 8, y), QPointF(x, y + 8), QPointF(x - 8, y)])
    )


def player(p, x, y, active):
    if active:
        disk(p, x, y, 20, "#382776ea", "#6c2679db", 1.2)
    disk(p, x, y, 10 if active else 7, "#126be4" if active else "#557ca4", "white", 2.5)
    if active:
        p.setBrush(QColor("#ffffff"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon(
            QPolygonF(
                [QPointF(x, y - 6), QPointF(x + 4, y + 4), QPointF(x, y + 2), QPointF(x - 4, y + 4)]
            )
        )


def runs(chunks):
    rows = defaultdict(list)
    for x, y in chunks:
        rows[y].append(x)
    for y, xx in rows.items():
        xx.sort()
        start = last = xx[0]
        for x in xx[1:]:
            if x > last + 1:
                yield (start * 8, y * 8, (last - start + 1) * 8, 8)
                start = x
            last = x
        yield (start * 8, y * 8, (last - start + 1) * 8, 8)


def map_color(k, v, scale):
    if k == "natural":
        return "#c2d7ba"
    if k == "water":
        return "#93c9da"
    if k == "railway":
        return "#acac9d"
    if k == "highway":
        return {"primary": "#f5cf84", "secondary": "#fffdf4", "trail": "#d1c3a8"}.get(v, "#fffcf4")
    return {
        "Industrial": "#a7b7bf",
        "RetailAndCommercial": "#cba29b",
        "CommunityServices": "#adaac3",
        "RestaurantsAndEntertainment": "#d9b79b",
    }.get(v, "#b4b9b8")


class Scene:
    def __init__(self, w):
        self.world = w
        self.mode = "loot"
        self.focus_house = None
        self.focus_tile = None
        self.page = None
        self.journey = None
        self.shelters = []
        self.devices = []
        self.active_machine = None
        self.badges = []
        self.active_stop = -1
        self.cx = self.cy = 0.0
        self.scale = 1.0
        self.width = 900
        self.height = 650
        self.options = {
            "coverage": True,
            "rooms": True,
            "cars": False,
            "basement": False,
            "barricade": False,
            "heat": False,
            "shelters": True,
            "pins": True,
            "route": True,
            "labels": True,
            "names": True,
        }
        self.floor = "all"
        self.selected = None
        self.hits = []
        self.by_cell = {}
        self.targets = []
        self.labels = []
        self.special = []
        self._paths = {}
        self._runs = list(runs(w.chunks))
        self.marker_rows = {}
        self._overview = {}
        self.fit()

    def resize(self, w, h):
        self.width = max(w, 1)
        self.height = max(h, 1)

    def fit(self, results=False):
        if results and self.marker_rows:
            xs = [b.u for b in self.marker_rows]
            ys = [b.v for b in self.marker_rows]
            if self.world.origin:
                xs.append(self.world.origin[1])
                ys.append(self.world.origin[2])
            l, t, r, b = min(xs) - 9, min(ys) - 9, max(xs) + 9, max(ys) + 9
        else:
            l = min(x for x, y, w, h in self._runs)
            r = max(x + w for x, y, w, h in self._runs)
            t = min(y for x, y, w, h in self._runs)
            b = max(y + h for x, y, w, h in self._runs)
        self.cx = (l + r) / 2
        self.cy = (t + b) / 2
        self.scale = max(
            0.005, min(18, max(100, self.width - 104) / (r - l), max(100, self.height - 104) / (b - t))
        )

    def start(self):
        self.fit()
        if self.scale < 0.7 and self.world.origin:
            self.cx, self.cy = self.world.origin[1:3]
            self.scale = 2.5

    def pixel(self, x, y):
        return (
            (x - self.cx) * self.scale + self.width / 2,
            (y - self.cy) * self.scale + self.height / 2,
        )

    def tile(self, x, y):
        return (
            self.cx + (x - self.width / 2) / self.scale,
            self.cy + (y - self.height / 2) / self.scale,
        )

    def zoom(self, k, x=None, y=None):
        if x is None:
            x, y = self.width / 2, self.height / 2
        u, v = self.tile(x, y)
        self.scale = max(0.005, min(85.0, self.scale * k))
        newx, newy = self.tile(x, y)
        self.cx += u - newx
        self.cy += v - newy

    def set_hits(self, rows, indexed=None):
        from discovery import index_map

        self.hits = rows
        self.same_tile = (None, [])
        self._overview.clear()
        self.marker_rows, self.by_cell = (
            indexed if indexed is not None else index_map(rows, self.world.items)
        )
        self.targets = []
        self.labels = []

    def bounds(self):
        return (*self.tile(0, 0), *self.tile(self.width, self.height))

    def visible(self, cells, size, margin=1):
        l, t = self.tile(-40, -40)
        r, b = self.tile(self.width + 40, self.height + 40)
        if (r - l) * (b - t) / size**2 > len(cells):
            for (x, y), a in cells.items():
                if (
                    x * size <= r + margin * size
                    and (x + 1) * size >= l - margin * size
                    and y * size <= b + margin * size
                    and (y + 1) * size >= t - margin * size
                ):
                    yield (x, y), a
        else:
            for x in range(int(l // size) - margin, int(r // size) + margin + 1):
                for y in range(int(t // size) - margin, int(b // size) + margin + 1):
                    if (x, y) in cells:
                        yield (x, y), cells[x, y]

    def path_for(self, cell, shapes):
        if cell in self._paths:
            return self._paths[cell]
        grouped = defaultdict(QPainterPath)
        for k, v, line, rings in shapes:
            path = grouped[k, v, line]
            for ring in rings:
                path.moveTo(*ring[0])
                for pt in ring[1:]:
                    path.lineTo(*pt)
                if not line:
                    path.closeSubpath()
        self._paths[cell] = grouped
        return grouped

    def background(self, p):
        w, h, s = self.width, self.height, self.scale
        l, t = self.tile(0, 0)
        r, b = self.tile(w, h)
        p.fillRect(QRectF(0, 0, w, h), QColor("#e5e8d7"))
        p.save()
        p.translate(w / 2, h / 2)
        p.scale(s, s)
        p.translate(-self.cx, -self.cy)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, s > 0.45)
        visible = list(self.visible(self.world.atlas.geo, 300, 0))
        for k in ("natural", "water", "railway", "highway", "building"):
            if s < 0.12 and k == "building":
                continue
            for cell, shapes in visible:
                for (kind, v, line), path in self.path_for(cell, shapes).items():
                    if k != kind:
                        continue
                    c = map_color(k, v, s)
                    if line:
                        p.setPen(pen(c, max(1.2, s * 3)))
                        p.setBrush(Qt.BrushStyle.NoBrush)
                    else:
                        outline = {
                            "building": "#848e90",
                            "highway": "#cabfa7",
                            "railway": "#8e9089",
                        }.get(k)
                        p.setPen(pen(outline, 1.0) if outline and s > 1.3 else Qt.PenStyle.NoPen)
                        p.setBrush(QColor(c))
                    p.drawPath(path)
        # Rooms are derived from lot headers and saved basement definitions.
        z = self.floor_z()
        texts = []
        if self.options["rooms"] and s >= 0.45:
            for _, rows in self.visible(self.world.atlas.rooms, 256, 0):
                for x, y, rw, rh, lev, name in rows:
                    if z != lev or x > r or y > b or x + rw < l or y + rh < t:
                        continue
                    p.setPen(pen("#8b9897", 1 if s < 6 else 1.4) if s > 3 else Qt.PenStyle.NoPen)
                    indoor = (
                        "#d0cebf"
                        if name not in ("garage", "garagestorage", "warehouse", "factory")
                        else "#bcc9ca"
                    )
                    p.setBrush(QColor(indoor if s >= 3 else "#99a7b2b2"))
                    p.drawRect(QRectF(x, y, rw, rh))
                    if s > 9 and self.options["labels"] and rw * s > 45 and rh * s > 25:
                        name = room_name(name)
                        if len(name) * 12 < rw * s:
                            texts.append((*self.pixel(x + rw / 2, y + rh / 2), name))
        if self.options["coverage"]:
            mask = QPainterPath()
            mask.addRect(QRectF(l - 2, t - 2, r - l + 4, b - t + 4))
            for x, y, dx, dy in self._runs:
                if x < r and y < b and x + dx > l and y + dy > t:
                    mask.addRect(QRectF(x, y, dx, dy))
            p.fillPath(mask, QColor("#8433464a"))
        if s > 2.5:
            step = 1 if s >= 15 else 8 if s > 5 else 32
            p.setPen(pen("#23254244", 0.7))
            for x in range(math.floor(l / step) * step, math.ceil(r), step):
                p.drawLine(QPointF(x, t), QPointF(x, b))
            for y in range(math.floor(t / step) * step, math.ceil(b), step):
                p.drawLine(QPointF(l, y), QPointF(r, y))
        p.restore()
        for x, y, name in texts:
            label(p, x, y, name, 11, "#50605c")

    def weight(self, place):
        return sum(1 << self.world.items[self.hits[k].rid].rank for k in self.marker_rows[place])

    def pin_groups(self, cell, markers):
        # Fold dense cells only when their full diagonal fits inside a cluster.
        # Edge cells stay exact, so an off-screen container cannot inflate the count.
        heat = self.options["heat"]
        if self.scale * 256 <= 22 and len(markers) >= 4:
            x, y = self.pixel(cell[0] * 256, cell[1] * 256)
            d = self.scale * 256
            if x + d < -15 or x > self.width + 15 or y + d < -15 or y > self.height + 15:
                return
            if x >= -15 and x + d <= self.width + 15 and y >= -15 and y + d <= self.height + 15:
                key = cell, heat
                if key not in self._overview:
                    places = [b for b, _ in markers]
                    u = sum(b.u for b in places) / len(places)
                    v = sum(b.v for b in places) / len(places)
                    best = max(rank for _, rank in markers)
                    weight = sum(self.weight(b) for b in places) if heat else 0
                    self._overview[key] = u, v, places, best, weight
                yield self._overview[key]
                return
        for b, rank in markers:
            yield b.u, b.v, (b,), rank, self.weight(b) if heat else 0

    def floor_z(self):
        if self.mode != "loot":
            return self.focus_tile[2] if self.focus_tile and self.focus_tile[2] is not None else 0
        z = self.floor if isinstance(self.floor, int) else (-1 if self.floor == "underground" else 0)
        if self.floor in ("all", "underground") and self.selected and self.selected.at.z is not None:
            z = self.selected.at.z
        return z

    def overlay_at(self, x, y):
        return next(
            (
                (kind, key, tip)
                for rect, kind, key, tip in reversed(self.badges)
                if rect.contains(QPointF(x, y))
            ),
            None,
        )

    def building_at(self, x, y):
        u, v = self.tile(x, y)
        return self.world.atlas.town.find(math.floor(u), math.floor(v), self.floor_z())

    def fit_points(self, points):
        if not points:
            return
        xx, yy = zip(*points)
        self.cx = (max(xx) + min(xx)) / 2
        self.cy = (max(yy) + min(yy)) / 2
        self.scale = max(
            0.005,
            min(
                22,
                (self.width - 120) / max(14, max(xx) - min(xx)),
                (self.height - 112) / max(14, max(yy) - min(yy)),
            ),
        )

    def planning_layer(self, p):
        from planning import label_for, status

        self.badges = []
        if not self.page:
            return
        page = self.page
        town = self.world.atlas.town
        done = set(page["done"])

        def onscreen(x, y):
            return -14 < x < self.width + 14 and -14 < y < self.height + 14

        def badge(x, y, value, kind, key, tip, color, r=12):
            if not onscreen(x, y):
                return
            disk(p, x, y + 1.6, r + 1, "#402a403e")
            disk(p, x, y, r, color, "#f8f9ed", 1.8)
            label(p, x, y, value, 12, "#ffffff", True)
            self.badges.append((QRectF(x - r - 2, y - r - 2, 2 * r + 4, 2 * r + 4), kind, key, tip))

        if self.mode == "house" and self.scale > 0.45:
            used = set()
            for _, rows in self.visible(town.grid, 32, 0):
                for b, _ in rows:
                    if b.key in used:
                        continue
                    used.add(b.key)
                    if b is self.focus_house:
                        continue
                    if b.key in done:
                        c = "#727d78"
                    elif status(b, page) > 0:
                        c = "#ca6a28"
                    elif b.total:
                        c = PINS[b.grade]
                    else:
                        continue
                    for x, y, w, h, z, _ in b.rects:
                        if z != self.floor_z():
                            continue
                        px, py = self.pixel(x, y)
                        p.setPen(pen(c, 1))
                        p.setBrush(QColor("#45" + c[1:]))
                        p.drawRect(QRectF(px, py, w * self.scale, h * self.scale))
        if self.focus_house:
            for x, y, w, h, z, name in self.focus_house.rects:
                if z != self.floor_z():
                    continue
                px, py = self.pixel(x, y)
                p.setPen(pen("#087867", 2))
                p.setBrush(QColor("#3b20bfa2"))
                p.drawRect(QRectF(px, py, w * self.scale, h * self.scale))
        if self.options["shelters"]:
            for b in self.shelters:
                if b.key in done and self.focus_house is not b:
                    continue
                x, y = self.pixel(b.x + 0.5, b.y + 0.5)
                if not onscreen(x, y) and not onscreen(x, y - 17):
                    continue
                confidence = status(b, page)
                if confidence < 1:
                    continue
                color = {3: "#107864", 2: "#b74b17", 1: "#93672c"}[confidence]
                offset = 29 if self.mode == "loot" or self.journey else 0
                if y < offset + 13:
                    offset = -offset
                if offset:
                    p.setPen(pen(color, 1.8))
                    p.drawLine(QPointF(x, y - offset), QPointF(x, y))
                    disk(p, x, y, 2.6, color, "white", 1)
                badge(
                    x,
                    y - offset,
                    "幸" if confidence != 1 else "疑",
                    "house",
                    b.key,
                    f"{label_for(b, page)} · 幸存者屋  {b.coords}\n{b.reason()}",
                    color,
                )
        if self.options["pins"]:
            for pin in page["pins"]:
                x, y = self.pixel(pin["x"] + 0.5, pin["y"] + 0.5)
                if not onscreen(x, y):
                    continue
                color = {"基地": "#156888", "车辆": "#4f639a", "目标": "#b05320", "备注": "#89599b"}.get(
                    pin["kind"], INK
                )
                tip = pin["kind"] + " · " + pin["name"] + f"  {pin['x']}, {pin['y']}"
                badge(x, y, pin["kind"][0], "pin", pin["id"], tip, color)
                if self.scale > 1.3 and self.mode != "plan":
                    p.setFont(font(12, True))
                    title = p.fontMetrics().elidedText(pin["name"], Qt.TextElideMode.ElideRight, 134)
                    w = p.fontMetrics().horizontalAdvance(title) + 18
                    panel(p, x + 15, y - 12, w, 24, "#faffffff", color, 6)
                    label(p, x + 15 + w / 2, y, title, 12, color, True)
                    self.badges.append((QRectF(x + 15, y - 12, w, 24), "pin", pin["id"], tip))
        if self.journey and self.options["route"]:
            coords = [self.pixel(t.x + 0.5, t.y + 0.5) for t in self.journey.stops]
            line = ([self.pixel(*self.journey.start)] if self.journey.start else []) + coords
            if len(line) > 1:
                path = QPolygonF([QPointF(x, y) for x, y in line])
                p.setPen(pen("#dcf6fffc", 5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPolyline(path)
                dashed = pen("#126d60", 2.8)
                dashed.setStyle(Qt.PenStyle.DashLine)
                p.setPen(dashed)
                p.drawPolyline(path)
            for i, (x, y) in enumerate(coords):
                t = self.journey.stops[i]
                badge(
                    x,
                    y,
                    str(i + 1),
                    "stop",
                    i,
                    f"第 {i + 1} 站 · {t.title}  {t.x}, {t.y}",
                    "#0b655c" if self.active_stop != i else "#b45521",
                    14,
                )
        if self.mode == "machine":
            styles = {
                "发电机": ("电", "#2b659e"),
                "熔炉": ("炉", "#b35021"),
                "织布机": ("织", "#7960ad"),
                "模组设备": ("机", "#08766d"),
            }
            for m in sorted(self.devices, key=lambda d: d.key == self.active_machine):
                active = m.key == self.active_machine
                u, v = m.position
                x, y = self.pixel(u + 0.5, v + 0.5)
                symbol, c = styles[m.family]
                if active:
                    disk(p, x, y, 19, "#21247d63", "#0b655c", 2.5)
                badge(
                    x,
                    y,
                    symbol if m.x is not None else "?",
                    "machine",
                    m.key,
                    m.tooltip,
                    c,
                    14 if active else 11,
                )
        elif self.focus_tile:
            x, y = self.pixel(self.focus_tile[0] + 0.5, self.focus_tile[1] + 0.5)
            disk(p, x, y, 15, "#21247d63", "#0b655c", 2.5)
            disk(p, x, y, 5, "#0c6d62", "#ffffff", 1.5)

    def markers(self, p):
        self.labels = []
        self.targets = []
        self.special = []
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        def point(x, y, text, color):
            x, y = self.pixel(x + 0.5, y + 0.5)
            if -12 <= x <= self.width + 12 and -12 <= y <= self.height + 12:
                diamond(p, x, y, color)
                self.special.append((x, y, text))

        def shown(z):
            return self.floor == "all" or self.floor == z or (self.floor == "underground" and z < 0)

        if self.options["basement"] and (shown(0) or shown(-1) or self.floor_z() < 0):
            for x, y, title in self.world.atlas.entries:
                point(x, y, f"地下室入口线索 · {x}, {y}\n{title}", "#267981")
        elif self.selected and self.selected.at.entry and self.mode == "loot":
            x, y, title = self.selected.at.entry
            point(x, y, f"所选物资的入口线索 · {x}, {y}\n{title}", "#267981")
        if self.options["cars"]:
            for vid, x, y, z, name in self.world.cars:
                if shown(z):
                    point(x, y, f"{name}  #{vid} · {x}, {y}, {z}", "#4279a2")
        if self.options["barricade"]:
            for x, y, z, name in self.world.barricades:
                if shown(z):
                    point(x, y, f"{name}封板线索 · {x}, {y}, {z}\n无法据此确认幸存者屋。", "#a0543d")
        # Search adjacent buckets as well. Pins on either side of a cell edge
        # should merge when their drawn circles would overlap.
        groups = defaultdict(list)
        index = defaultdict(list)
        step = 35 if self.scale < 10 else 26
        for cell, markers in self.visible(self.by_cell, 256, 0) if self.mode == "loot" else ():
            for u, v, places, rank, weight in self.pin_groups(cell, markers):
                x, y = self.pixel(u, v)
                if -15 <= x <= self.width + 15 and -15 <= y <= self.height + 15:
                    a, d = math.floor(x / step), math.floor(y / step)
                    candidates = [
                        ((u - x) ** 2 + (v - y) ** 2, key)
                        for i in (a - 1, a, a + 1)
                        for j in (d - 1, d, d + 1)
                        for u, v, key in index.get((i, j), ())
                    ]
                    dist, key = min(candidates, default=(float("inf"), -1))
                    if dist > step**2:
                        key = len(groups)
                        index[a, d].append((x, y, key))
                    groups[key].append((x, y, places, rank, weight))
        pins = []
        for pts in groups.values():
            places = []
            for t in pts:
                places.extend(t[2])
            n = len(places)
            x = sum(t[0] * len(t[2]) for t in pts) / n
            y = sum(t[1] * len(t[2]) for t in pts) / n
            pins.append((x, y, places, max(t[3] for t in pts), sum(t[4] for t in pts)))
        if self.options["heat"]:
            for x, y, places, best, weight in pins:
                r = 20 + min(80, 8 * math.log2(weight + 1))
                grad = QRadialGradient(QPointF(x, y), r)
                grad.setColorAt(0, QColor("#dbdd5438"))
                grad.setColorAt(0.45, QColor("#72f9ae37"))
                grad.setColorAt(1, QColor("#00ffc049"))
                p.setBrush(grad)
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(QPointF(x, y), r, r)
        chosen = self.selected.at if self.selected and self.mode == "loot" else None
        for x, y, places, best, _ in pins:
            n = len(places)
            if n == 1 and places[0] is chosen:
                continue
            c = PINS[best]
            if n > 1:
                radius = 13 if n < 100 else 16 if n < 1000 else 19
                disk(p, x, y + 2, radius + 1, "#3827383c")
                disk(p, x, y, radius, c, "#ffffff", 2.4)
                label(
                    p,
                    x,
                    y,
                    str(n) if n < 10000 else f"{n // 1000}k",
                    12,
                    INK if best == 4 else "white",
                    True,
                    True,
                )
            else:
                radius = 9
                disk(p, x, y + 1.4, 10, "#3f203749")
                disk(p, x, y, 9, c, "white", 2)
                if places[0].z is None:
                    label(p, x, y, "?", 12, "white", True, True)
                else:
                    disk(p, x, y, 3, "#fffefa")
            self.targets.append((x, y, radius + 3, places))
        for user in self.world.players + ([self.world.anchor] if self.world.anchor else []):
            x, y = self.pixel(*user[1:3])
            if -25 < x < self.width + 25 and -25 < y < self.height + 25:
                player(p, x, y, user == self.world.origin)
                self.special.append((x, y, f"{user[0]} · {user[1]:.1f}, {user[2]:.1f}, {user[3]}"))
        if chosen is not None:
            x, y = self.pixel(chosen.u, chosen.v)
            c = PINS[self.world.items[self.selected.rid].rank]
            disk(p, x, y, 20, "#36ffffff", INK, 2)
            disk(p, x, y, 12, c, "white", 3)
            disk(p, x, y, 4, INK)
            self.targets.append((x, y, 16, [chosen]))
        self.planning_layer(p)
        if self.options["names"]:
            self.callouts(p)

    def callouts(self, p):
        busy = [QRectF(x - r - 3, y - r - 3, 2 * r + 6, 2 * r + 6) for x, y, r, _ in self.targets]
        busy += [r for r, *_ in self.badges]
        busy += [QRectF(x - 18, y - 18, 36, 36) for x, y, _ in self.special]
        busy += [
            QRectF(0, 0, 390, 155 if self.shelters else 110),
            QRectF(0, self.height - 52, self.width, 52),
            QRectF(self.width - 70, 0, 70, 340),
        ]
        border = QRectF(6, 6, self.width - 12, self.height - 12)
        focus = self.selected
        for x, y, r, places in reversed(self.targets):
            active = focus and len(places) == 1 and focus.at is places[0]
            if len(self.targets) > 22 and not active:
                continue
            if len(places) > 100 or len(places) > 1 and len(self.targets) > 12:
                continue
            ids = [i for b in places for i in self.marker_rows[b]]
            h = (
                focus
                if active
                else self.hits[max(ids, key=lambda i: self.world.items[self.hits[i].rid].rank)]
            )
            item = self.world.items[h.rid]
            p.setFont(font(12, True))
            name = p.fontMetrics().elidedText(item.name, Qt.TextElideMode.ElideRight, 143)
            if len(ids) > 1 and not active:
                name += f" +{len(ids) - 1}"
            if not active and len(places) == 1 and h.at.z not in (None, 0):
                name += f"  {h.at.z + 1}F" if h.at.z > 0 else f"  B{-h.at.z}"
            if active:
                name += "   " + h.at.coords
            width = p.fontMetrics().horizontalAdvance(name) + 21
            pad = r + 5
            for dx, dy in (
                (pad, -14),
                (-pad - width, -14),
                (-width / 2, -pad - 28),
                (-width / 2, pad),
                (pad, -45),
                (-pad - width, -45),
                (pad, 17),
                (-pad - width, 17),
            ):
                rect = QRectF(x + dx, y + dy, width, 28)
                if not border.contains(rect) or any(rect.intersects(b) for b in busy):
                    continue
                busy.append(rect.adjusted(-3, -3, 3, 3))
                self.labels.append((rect, places))
                p.setPen(pen("#738383", 1.2))
                origin = QPointF(x, y)
                delta = rect.center() - origin
                mag = max(1, math.hypot(delta.x(), delta.y()))
                p.drawLine(origin + delta * ((r - 2) / mag), rect.center())
                panel(p, rect.x(), rect.y(), width, 28, INK if active else "#faffffff", "#b6c2bd", 6)
                p.setPen(QColor("white" if active else "#293f41"))
                p.drawText(rect, Qt.AlignmentFlag.AlignCenter, name)
                break

    def lookup(self, x, y):
        for rect, places in reversed(self.labels):
            if rect.contains(QPointF(x, y)):
                return places
        for u, v, r, places in reversed(self.targets):
            if (x - u) ** 2 + (y - v) ** 2 < r * r:
                return places
        return []

    def hud(self, p, export=False):
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        h, w = self.height, self.width
        n = max(
            1,
            max(
                (
                    v
                    for v in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000, 2000, 5000, 10000)
                    if v * self.scale < 104
                ),
                default=1,
            ),
        )
        line = n * self.scale
        x = 17
        y = h - 25
        panel(p, x - 6, y - 17, line + 66, 30)
        p.setPen(pen(INK, 2))
        p.drawPolyline(
            QPolygonF(
                [
                    QPointF(x + 5, y - 4),
                    QPointF(x + 5, y + 1),
                    QPointF(x + line + 5, y + 1),
                    QPointF(x + line + 5, y - 4),
                ]
            )
        )
        label(p, x + line + 31, y - 2, f"{n} 格", 11, INK, True)
        if export:
            panel(p, 20, 20, 352, 83)
            p.setPen(QColor(INK))
            p.setFont(font(18, True))
            p.drawText(35, 48, "蘇清 · 僵毁物资雷达")
            p.setFont(font(13))
            p.drawText(
                35,
                69,
                (
                    f"{len(self.world.chunks):,} 个已保存区块   /   {len(self.hits):,} 条匹配记录"
                    if self.mode == "loot"
                    else {
                        "plan": "搜刮路线   /   直线估算",
                        "house": "建筑物资与幸存者屋候选",
                        "pins": "个人地标",
                        "machine": f"已放置设备  {len(self.devices)} 处   /   电 · 炉 · 织 · 机",
                    }[self.mode]
                ),
            )
            p.setFont(font(11))
            p.drawText(
                35,
                89,
                "北向上    虚线按直线估算    不代表可以直接通行"
                if self.journey
                else "北向上    深色区域没有存档覆盖",
            )
            if self.options["shelters"] and self.shelters:
                panel(p, 20, 112, 352, 36)
                for i, (symbol, title, c) in enumerate(
                    [
                        ("幸", "高度疑似", "#b74b17"),
                        ("疑", "可能", "#93672c"),
                        ("幸", "手动确认", "#107864"),
                    ]
                ):
                    x = 44 + i * 112
                    disk(p, x, 130, 10, c)
                    label(p, x, 130, symbol, 11, "#ffffff", True)
                    p.setPen(QColor(INK))
                    p.setFont(font(12))
                    p.drawText(x + 17, 135, title)
            if self.mode in ("plan", "pins", "machine"):
                return
            panel(p, w - 379, h - 47, 365, 36)
            for j in range(6):
                disk(p, w - 361 + 57 * j, h - 29, 5, PINS[5 - j])
                label(p, w - 336 + 57 * j, h - 29, GRADES[5 - j], 11, INK, True)

    def image(self, width, height, export=True):
        before = (
            self.width,
            self.height,
            self.scale,
            self.targets,
            self.labels,
            self.special,
            self.badges,
        )
        self.scale *= min(width / self.width, height / self.height)
        self.resize(width, height)
        img = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
        p = QPainter(img)
        try:
            self.background(p)
            self.markers(p)
            self.hud(p, export)
        finally:
            p.end()
            self.width, self.height, self.scale, self.targets, self.labels, self.special, self.badges = (
                before
            )
        return img
