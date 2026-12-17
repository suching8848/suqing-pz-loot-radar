"""Analysis pipeline and queries, independent of the desktop frontend."""

from __future__ import annotations

import csv
import math
import os
import re
import sqlite3
import struct
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from operator import attrgetter
from pathlib import Path

import atlas
import device_rules
import modmatch
from cache import scan_map, store
from catalog import GRADES, KINDS, box_name, catalog, room_name
from chunks import boxes_in
from coverage_info import inspect_source
from discovery import in_bounds, location_index, matches, nearby, terms
from machines import record
from sources import Revision, database, dictionary_of, identity, open_save, players_of
from version import FORMATS, matching_target


def data_home():
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SuQingLootRadar"


@dataclass(eq=False, slots=True)
class Place:
    x: int | None
    y: int | None
    z: int | None
    cx: int
    cy: int
    room: str
    kind: str
    key: str
    source: str
    offset: int
    taken: bool
    seen: bool
    vehicle: str = ""
    building: str = ""
    distance: float = math.inf
    ground: bool = False
    entry: tuple | None = None

    @property
    def entrance(self):
        return f"  ·  入口线索 {self.entry[0]}, {self.entry[1]}" if self.entry else ""

    @property
    def source_type(self):
        return "cars" if self.vehicle else "ground" if self.ground else "map"

    @property
    def u(self):
        return self.x + 0.5 if self.x is not None else self.cx * 8 + 4

    @property
    def v(self):
        return self.y + 0.5 if self.y is not None else self.cy * 8 + 4

    @property
    def coords(self):
        if self.x is None:
            return f"区块 {self.cx}, {self.cy}"
        return f"{self.x}, {self.y}, " + (str(self.z) if self.z is not None else "?")

    @property
    def status(self):
        if self.x is None:
            return "仅定位到区块"
        if self.z is None:
            return "楼层待确认"
        return "车辆保存位置" if self.vehicle else "存档推算位置"


@dataclass(slots=True, eq=False)
class Hit:
    rid: int
    count: int
    at: Place
    off: int


@dataclass
class World:
    name: str
    uid: str
    path: Path
    root: str
    dictionary: str
    ids: dict
    players: list
    atlas: atlas.Atlas
    chunks: set
    versions: Counter
    skipped: Counter
    warnings: list
    cached: int
    items: dict
    hits: dict = field(default_factory=lambda: defaultdict(list))
    places: list = field(default_factory=list)
    cars: list = field(default_factory=list)
    barricades: list = field(default_factory=list)
    stats: Counter = field(default_factory=Counter)
    elapsed: float = 0
    origin: tuple | None = None
    has_vehicles: bool = False
    grid: dict = field(default_factory=dict)
    art: object = None
    records: dict = field(default_factory=lambda: defaultdict(list))
    anchor: tuple | None = None
    revision: Revision | None = None
    gaps: dict = field(default_factory=dict)
    preset_order: tuple[str, ...] = ()
    machines: dict = field(default_factory=dict)
    profile: modmatch.Profile = field(default_factory=modmatch.Profile)

    def center(self, index):
        self.origin = (
            self.players[index]
            if 0 <= index < len(self.players)
            else (self.anchor if index == len(self.players) else None)
        )
        self.atlas.town.center(self.origin)
        for p in self.places:
            p.distance = (
                math.hypot(p.u - self.origin[1], p.v - self.origin[2]) if self.origin else math.inf
            )

    def add_boxes(self, xy, boxes, vehicle=None):
        cx, cy = xy
        dup = Counter()
        for b in boxes:
            if b.group == "地图设备":
                record(self, xy, b)
                continue
            if b.group == "封板线索":
                if b.z is not None:
                    self.barricades.append((b.x, b.y, b.z, b.kind))
                continue
            ground = b.group == "地面散落"
            if not ground:
                self.stats["vehicle_boxes" if vehicle else "boxes"] += 1
            items = b.items
            if self.profile.removed and items:
                for rid, count, _ in items:
                    if rid in self.profile.removed:
                        self.profile.history[rid] += count
                items = [v for v in items if v[0] not in self.profile.removed]
            if not items:
                continue
            if not ground:
                self.stats["vehicle_full" if vehicle else "full"] += 1
            if not vehicle:
                precision = "tile" if b.z is not None else "xy" if b.x is not None else "chunk"
                self.stats[("ground_" if ground else "") + precision] += 1
                self.stats["ground" if ground else "stacks"] += len(items)
                room = self.atlas.room(b.x, b.y, b.z)
                label = room_name(room) if b.z != None else "位置待确认"
                if not room and b.kind in ("postbox", "barbecue", "bin", "barbecuepropane", "doghouse"):
                    label = "室外设施"
                src = f"map/{cx}/{cy}.bin"
                key = (
                    (f"{b.x}_{b.y}_{b.z}" if b.z is not None else f"{cx}_{cy}@{b.start}") + "_" + b.kind
                )
                if ground:
                    key = f"drop/{cx}/{cy}/{items[0][0]}/{b.extra or b.start}"
                car = ""
            else:
                vid, x, y, z, car = vehicle
                b.x, b.y, b.z = x, y, z
                key = f"v{vid}_{b.kind}"
                src = f"vehicles.db #{vid}"
                label = car.removeprefix("Base.")
                self.stats["vehicle_stacks"] += len(items)
            dup[key] += 1
            place = Place(
                b.x,
                b.y,
                b.z,
                cx,
                cy,
                label,
                box_name(b.kind),
                key + "_" + str(dup[key]),
                src,
                b.start,
                b.taken,
                b.seen,
                car,
                ground=ground,
                entry=None if vehicle else self.atlas.town.entrance(b.x, b.y, b.z),
            )
            if place.entry:
                self.stats["entrances"] += 1
            if not vehicle and place.z is not None and place.z < 0:
                self.stats["below"] += 1
            self.places.append(place)
            for rid, count, off in items:
                h = Hit(rid, count, place, off)
                self.hits[rid].append(h)
                self.records[place].append(h)
                self.stats["quantity"] += count


def vehicles(w, aux):
    if aux.get("vehicles.db-wal") or aux.get("vehicles.db-journal"):
        w.warnings.append("车辆库存在未合并日志，已跳过。")
        return
    if not aux.get("vehicles.db"):
        return
    try:
        with database(aux["vehicles.db"]) as db:
            if not db.execute(
                "select 1 from sqlite_master where type='table' and name='vehicles'"
            ).fetchone():
                return
            skipped_cars = 0
            unsupported = Counter()
            for i, (vid, x, y, ver, d) in enumerate(
                db.execute(
                    "select id,x,y,worldversion,data from vehicles where coalesce(inMeta,0)=0 limit 100001"
                )
            ):
                if i == 100000:
                    w.gaps["vehicles.db"] = "超过车辆读取上限"
                    break
                if ver not in FORMATS:
                    unsupported[ver if isinstance(ver, int) else "未知"] += 1
                    skipped_cars += 1
                    continue
                if (
                    not isinstance(d, bytes)
                    or len(d) < 50
                    or not isinstance(x, (int, float))
                    or not isinstance(y, (int, float))
                ):
                    skipped_cars += 1
                    continue
                xx, yy, z = struct.unpack_from(">fff", d, 10)
                if (
                    not all(math.isfinite(k) for k in (xx, yy, z, x, y))
                    or abs(xx - x) > 2
                    or abs(yy - y) > 2
                    or abs(z) > 32
                ):
                    skipped_cars += 1
                    continue
                # Optional modData precedes the rotation and vehicle script name.
                car = "车辆"
                for m in re.finditer(rb"\x00(.)([\w-]+\.[\w-]+)\x00", d[47:16431], re.S):
                    if m[1][0] == len(m[2]) and m[2].startswith(b"Base."):
                        car = m[2].decode("ascii")
                        break
                v = (vid, math.floor(x), math.floor(y), math.floor(z), car)
                w.cars.append(v)
                w.add_boxes((v[1] // 8, v[2] // 8), boxes_in(d, w.ids), v)
            if skipped_cars:
                reason = f"{skipped_cars:,} 条车辆记录无法读取"
                if unsupported:
                    reason += "，暂不支持格式 " + "、".join(
                        f"{v} × {n}" for v, n in unsupported.most_common(4)
                    )
                w.gaps.setdefault("vehicles.db", reason)
            w.has_vehicles = True
    except (sqlite3.Error, ValueError, TypeError, struct.error, OverflowError) as e:
        w.warnings.append("车辆数据未能完整解析 · " + str(e))


def analyze(
    path, prefs=None, progress=lambda *args: None, world=None, dictionary=None, cache=None, reset=False
):
    start = time.monotonic()
    prefs = prefs or {}
    progress(1, "检查存档结构")
    warnings = []
    if dictionary:
        warnings.append("使用手动指定的字典，请确认该文件来自同一世界。")
    with open_save(path, progress, world, dictionary) as src:
        progress(5, "核对物品字典与角色")
        removed = set()
        ids = dictionary_of(src.aux, warnings, removed)
        uid = identity(src)
        src.gaps = inspect_source(src)
        src.profile = modmatch.bind(src, uid, ids, removed, prefs, atlas.map_list(src.aux))
        players = players_of(src.aux, warnings, src.gaps)
        for name, v in src.aux.items():
            if v is None and not dictionary:
                warnings.append(name + " 太大，未读取。")
        src.profile.devices = device_rules.prepare(src.profile, prefs, src.gaps)
        with store(cache, uid, ids, reset, src.profile.devices.key) as db:
            boxes, chunks, versions, skipped, cached = scan_map(src, ids, progress, db)
        src.profile.target = matching_target(src.aux, versions)
        if skipped:
            reason = f"跳过 {sum(skipped.values()):,} 个区块"
            unsupported = [r for r in skipped if r.startswith("不支持的区块格式")]
            if unsupported:
                reason += "，" + "、".join(unsupported[:4])
            src.gaps["map"] = reason
            warnings.append("有区块未计入 · " + "、".join(f"{r} × {n}" for r, n in skipped.items()))
        progress(73, "读取本地翻译")
        tr, dirs = atlas.assets(atlas.game_root(prefs.get("game")), src, ids, warnings, progress)
        a = atlas.load_atlas(src, dirs, chunks, warnings, progress)
        progress(94, "匹配物品与房间")
        w = World(
            src.name,
            uid,
            Path(path),
            src.root,
            str(dictionary or ""),
            ids,
            players,
            a,
            chunks,
            versions,
            skipped,
            warnings,
            cached,
            catalog(ids, tr, prefs),
        )
        w.revision = src.revision
        w.gaps = src.gaps
        w.profile = src.profile
        w.preset_order = src.preset_order
        for i, (xy, bb) in enumerate(boxes):
            w.add_boxes(xy, bb)
            boxes[i] = None
            if i % 3000 == 0:
                progress(94 + int(4 * i / len(boxes)), f"定位容器 · {i:,} / {len(boxes):,}")
        progress(98, "读取车辆与计算距离")
        vehicles(w, src.aux)
        if not w.has_vehicles:
            w.gaps.setdefault("vehicles.db", "车辆表不可用")
        progress(99, "按建筑汇总物品与幸存者屋线索")
        w.atlas.town.assign(w)
        w.center(0)
        w.grid = location_index(w)
        w.elapsed = time.monotonic() - start
        progress(100, "扫描完成")
        return w


@dataclass
class Query:
    text: str = ""
    rank: int = 3
    category: int = -1
    origin: str = ""
    floor: object = "all"
    mod: str = ""
    radius: int = 0
    starred: bool = False
    hide: bool = True
    order: str = "grade"

    def run(self, w, prefs, bounds=None, only=None, checkpoint=None):
        tokens = terms(self.text)
        rect = bounds
        if self.radius and w.origin:
            x, y = w.origin[1:3]
            r = self.radius + 0.001
            rect = (
                (x - r, y - r, x + r, y + r)
                if rect is None
                else (max(rect[0], x - r), max(rect[1], y - r), min(rect[2], x + r), min(rect[3], y + r))
            )
        region = nearby(w, rect) if rect else None
        source = w.hits
        if region is not None:
            source = defaultdict(list)
            for b in region:
                for h in w.records[b]:
                    source[h.rid].append(h)
        fav = set(prefs.get("favorites", []))
        marks = set(prefs.get("checked", {}).get(w.uid, ())) if self.hide else set()
        done = set(prefs.get("plans", {}).get(w.uid, {}).get("done", ())) if self.hide else set()
        lists = [[] for _ in GRADES]
        for counter, (rid, entries) in enumerate(source.items()):
            if checkpoint and not counter % 128:
                checkpoint()
            if only is not None and rid != only:
                continue
            m = w.items[rid]
            if m.rank < self.rank or (self.starred and m.code not in fav):
                continue
            if self.category != -1 and not (m.kind == self.category or self.category == 1 and m.book):
                continue
            if self.mod and self.mod != m.mod:
                continue
            if not matches(m, tokens):
                continue
            out = lists[m.rank]
            if not (
                marks
                or done
                or self.radius
                or self.origin
                or self.floor != "all"
                or (bounds and region is None)
            ):
                out.extend(entries)
                continue
            for hit in entries:
                p = hit.at
                if region is None and bounds and not in_bounds(p, bounds):
                    continue
                if p.building in done or p.key in marks or (self.radius and p.distance > self.radius):
                    continue
                if self.origin and p.source_type != self.origin:
                    continue
                if self.floor == "underground" and (p.z is None or p.z >= 0):
                    continue
                if self.floor == "unknown" and p.z is not None:
                    continue
                if isinstance(self.floor, int) and p.z != self.floor:
                    continue
                out.append(hit)
        key = attrgetter("at.distance")
        if self.order == "grade":
            if w.origin:
                for ls in lists:
                    if checkpoint:
                        checkpoint()
                    ls.sort(key=key)
            return [h for group in reversed(lists) for h in group]
        result = [h for group in reversed(lists) for h in group]
        if self.order == "distance":
            result.sort(key=key)
        else:
            result.sort(key=lambda h: w.items[h.rid].name)
        return result


def safe(v):
    if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + v
    return v


def export_csv(path, w, rows):
    with Path(path).open("w", newline="", encoding="utf-8-sig") as f:
        wr = csv.writer(f)
        wr.writerow(
            [
                "物品名称",
                "物品 ID",
                "英文名",
                "模组 ID",
                "评级",
                "分类",
                "数量",
                "X",
                "Y",
                "Z (0 为一楼)",
                "位置依据",
                "房间或车辆",
                "容器或散落物",
                "距离（格）",
                "参照角色",
                "区块 X",
                "区块 Y",
                "源文件",
                "物资对象偏移",
                "物品偏移",
                "存档已取用标记",
                "物资来源",
                "入口线索 X",
                "入口线索 Y",
            ]
        )
        for h in rows:
            p = h.at
            i = w.items[h.rid]
            wr.writerow(
                map(
                    safe,
                    (
                        i.name,
                        i.code,
                        i.en,
                        i.mod,
                        GRADES[i.rank],
                        KINDS[i.kind],
                        h.count,
                        p.x,
                        p.y,
                        p.z,
                        p.status,
                        p.room,
                        p.kind,
                        round(p.distance, 1) if w.origin else "",
                        w.origin[0] if w.origin else "",
                        p.cx,
                        p.cy,
                        p.source,
                        p.offset,
                        h.off,
                        "" if p.ground else int(p.taken),
                        "地面散落" if p.ground else "车辆" if p.vehicle else "地图容器",
                        p.entry[0] if p.entry else "",
                        p.entry[1] if p.entry else "",
                    ),
                )
            )
