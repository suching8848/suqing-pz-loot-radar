"""Room membership, saved building metadata and conservative survivor-house clues."""

import math
import struct
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from catalog import room_name
from version import FORMATS


def metadata(data, needed):
    """B42 map_meta.bin grid. Ignore the unrelated tail (zones and other state)."""
    magic, version, x0, y0, x1, y1 = struct.unpack_from(">4sI4i", data)
    if (
        magic != b"META"
        or version not in FORMATS
        or min(x1 - x0, y1 - y0) < 0
        or (x1 - x0 + 1) * (y1 - y0 + 1) > 1000000
    ):
        raise ValueError("建筑元数据格式不支持")
    pos = 24
    cells = {}
    integer = struct.Struct(">I").unpack_from
    for cx in range(x0, x1 + 1):
        for cy in range(y0, y1 + 1):
            nr = integer(data, pos)[0]
            rooms = pos + 4
            pos = rooms + nr * 10
            nb = integer(data, pos)[0]
            buildings = pos + 4
            pos = buildings + nb * 23
            if max(nr, nb) > 150000 or pos > len(data):
                raise ValueError("建筑元数据不完整")
            if (cx, cy) not in needed or not nb:
                continue
            states = {}
            for k in range(buildings, pos, 23):
                key, seen, visited = struct.unpack_from(">q5xBB8x", data, k)
                if seen > 1 or visited > 1:
                    raise ValueError("建筑标记异常")
                states[key] = bool(visited) if key not in states else None
            flags = {}
            for k in range(rooms, buildings - 4, 10):
                key, r = struct.unpack_from(">qH", data, k)
                flags[key] = bool(r & 1) if key not in flags else None
            cells[cx, cy] = states, flags
    return cells


def meta_id(cell, rects):
    # Match the original ordered rectangle iteration, including ties.
    x = y = z = 2**31 - 1
    for u, v, _, _, lev, _ in rects:
        if lev < z:
            x = y = 2**31 - 1
            z = lev
        if lev == z and u <= x and v < y:
            x, y = u, v
    return z << 32 | (y - cell[1] * 256) << 16 | (x - cell[0] * 256)


def residential(names):
    return "bedroom" in names and "bathroom" in names and ("kitchen" in names or "livingroom" in names)


def house_type(names):
    if residential(names):
        return "住宅"
    for name in (
        "hospitalroom",
        "pharmacy",
        "medical",
        "library",
        "bookstore",
        "classroom",
        "generalstore",
        "grocerystore",
        "conveniencestore",
        "restaurant",
        "gasstore",
        "electronicsstore",
        "warehouse",
        "storageunit",
        "mechanic",
        "factory",
        "office",
        "motelroom",
        "garagestorage",
        "garage",
        "shed",
    ):
        if name in names:
            return room_name(name)
    if "bedroom" in names:
        return "居住建筑"
    return room_name(max(names, key=lambda n: (names[n], n))) if names else "建筑"


def evidence(names, room_count, wood, metal, visited, explored):
    if not residential(names) or room_count > 20 or {"derelict", "empty"} & names:
        return 0
    # Server chunks may contain newer barricades than the flags in map_meta.bin.
    # Only use those flags to promote a wood-based candidate to high confidence.
    if wood < 2:
        return 0
    if visited is True and explored is True and wood >= 3 and not metal:
        return 2
    return 1


@dataclass(eq=False, slots=True)
class Building:
    key: str
    title: str
    x: int
    y: int
    rects: list
    rooms: int
    visited: bool | None
    explored: bool | None
    partial: bool
    places: list = field(default_factory=list)
    counts: Counter = field(default_factory=Counter)
    wood: set = field(default_factory=set)
    metal: set = field(default_factory=set)
    signal: int = 0
    grade: int = 0
    points: int = 0
    premium: int = 0
    total: int = 0
    distance: float = math.inf

    @property
    def coords(self):
        return f"{self.x}, {self.y}"

    def assess(self):
        names = {r[5] for r in self.rects if r[4] >= 0}
        self.signal = evidence(
            names, self.rooms, len(self.wood), len(self.metal), self.visited, self.explored
        )

    def reason(self):
        def status(v):
            return "缺数据" if v is None else "是" if v else "否"

        return f"一楼外墙附近木板 {len(self.wood)} 处、金属 {len(self.metal)} 处。存档到访标记 {status(self.visited)}，房间均已探索 {status(self.explored)}。"

    def score(self, items):
        self.total = sum(self.counts.values())
        self.grade = max((items[k].rank for k in self.counts), default=0)
        self.premium = sum(n for k, n in self.counts.items() if items[k].rank >= 3)
        self.points = sum(
            (1, 3, 9, 30, 90, 270)[items[k].rank] * min(n, 5) for k, n in self.counts.items()
        )


def rect_cells(row, size):
    x, y, w, h, *_ = row
    for i in range(x // size, (x + w - 1) // size + 1):
        for j in range(y // size, (y + h - 1) // size + 1):
            yield i, j


class Town:
    def __init__(self):
        self.houses = {}
        self.grid = defaultdict(list)
        self.clues = []
        self.cellars = defaultdict(list)

    def find(self, x, y, z=None):
        if x is None or y is None:
            return None
        found = None
        for b, (u, v, w, h, lev, _) in self.grid.get((x // 32, y // 32), ()):
            if (z is None or z == lev) and u <= x < u + w and v <= y < v + h:
                if found is not None and found is not b:
                    return None
                found = b
        return found

    def add_rects(self, b, rows):
        for r in rows:
            for c in rect_cells(r, 32):
                self.grid[c].append((b, r))

    def add(self, cell, rooms, meta, chunks):
        rects = [row for room in rooms for row in room]
        if not rects:
            return
        footprint = {c for r in rects for c in rect_cells(r, 8)}
        if footprint.isdisjoint(chunks):
            return
        mid = meta_id(cell, rects)
        states, flags = meta.get(cell, ({}, {}))
        visited = states.get(mid)
        marks = [flags.get(meta_id(cell, r)) for r in rooms]
        explored = None if None in marks else all(marks)
        main = max(rects, key=lambda r: (r[4] == 0, r[2] * r[3]))
        x, y = main[0] + main[2] // 2, main[1] + main[3] // 2
        names = Counter(r[0][5] for r in rooms)
        key = f"{cell[0]}_{cell[1]}_{mid}_{x}_{y}"
        if key in self.houses or self.find(x, y, main[4]):
            return
        b = Building(
            key,
            house_type(names),
            x,
            y,
            rects,
            len(rooms),
            visited,
            explored,
            not footprint.issubset(chunks),
        )
        self.houses[key] = b
        self.add_rects(b, rects)

    def basements(self, entries, groups):
        # An entrance marker is adjacent to a basement and may lie outside
        # both its rooms and its house. Require a unique spatial association.
        nearby = defaultdict(list)
        for e in entries:
            nearby[e[0] // 32, e[1] // 32].append(e)
        for rows in groups:
            underground = [r for r in rows if r[4] < 0]
            match = set()
            for u, v, w, h, z, _ in underground:
                if z != -1:
                    continue
                for cell in rect_cells((u - 2, v - 2, w + 4, h + 4), 32):
                    for e in nearby.get(cell, ()):
                        x, y, _ = e
                        if u - 2 <= x < u + w + 2 and v - 2 <= y < v + h + 2:
                            match.add(e)
            if len(match) != 1:
                continue
            entry = next(iter(match))
            for r in underground:
                for cell in rect_cells(r, 32):
                    self.cellars[cell].append((entry, r))
            if b := self.find(*entry[:2], 0):
                b.rects.extend(underground)
                self.add_rects(b, underground)

    def entrance(self, x, y, z):
        if x is None or y is None or z is None or z >= 0:
            return None
        matches = {
            entry
            for entry, (u, v, w, h, lev, _) in self.cellars.get((x // 32, y // 32), ())
            if lev == z and u <= x < u + w and v <= y < v + h
        }
        return next(iter(matches)) if len(matches) == 1 else None

    def board(self, x, y, z, kind):
        if z != 0 or x is None:
            return
        inside = self.find(x, y, 0)
        near = {self.find(x + dx, y + dy, 0) for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))}
        if inside:
            if None not in near:
                return
            near.add(inside)
        near.discard(None)
        if len(near) != 1:
            return
        b = next(iter(near))
        (b.wood if kind == "木板" else b.metal).add((x, y))

    def assign(self, world):
        for p in world.places:
            if p.vehicle or p.x is None:
                continue
            b = self.find(p.x, p.y, p.z)
            if not b:
                continue
            p.building = b.key
            b.places.append(p)
            for h in world.records[p]:
                b.counts[h.rid] += h.count
        for board in world.barricades:
            self.board(*board)
        for b in self.houses.values():
            b.assess()
            b.score(world.items)
            if b.signal:
                self.clues.append(b)

    def center(self, origin):
        for b in self.houses.values():
            b.distance = math.hypot(b.x + 0.5 - origin[1], b.y + 0.5 - origin[2]) if origin else math.inf
