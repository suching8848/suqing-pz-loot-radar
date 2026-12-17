"""B42 placed machines. Use both the serialized object and the matching entity ID."""

from __future__ import annotations

import csv
import math
import re
import struct
from dataclasses import dataclass, field

from catalog import level_name, room_name

# Sprite sheet ID, tile index and offset relative to the NW tile for each orientation.
SPRITES = {}
NAMES = {}


def register(code, family, title, sheet, *layouts):
    NAMES[code] = (family, title)
    raw = ("Base." + code).encode("ascii")
    marker = (
        (b"generatorFullType\x00" if family == "发电机" else b"\x00\x09\x00\x01")
        + struct.pack(">H", len(raw))
        + raw
    )
    for orientation, rows in enumerate(layouts):
        for dy, row in enumerate(rows):
            for dx, tile in enumerate(row):
                SPRITES[(sheet - 1) * 1024 + tile] = (
                    code,
                    orientation,
                    dx,
                    dy,
                    sum(map(len, rows)),
                    marker,
                )


def single(*tiles):
    return [[[t]] for t in tiles]


for i, (code, brand) in enumerate(
    [
        ("Generator", "极电制造"),
        ("Generator_Old", "老式"),
        ("Generator_Yellow", "昂科牌"),
        ("Generator_Blue", "廉科牌"),
    ]
):
    register(
        code,
        "发电机",
        "老式发电机" if i == 1 else f"发电机（{brand}）",
        178,
        *single(*range(i * 4, i * 4 + 4)),
    )
register("Primitive_Furnace", "熔炉", "原始熔炉", 7, *single(112, 113))
register("Smelting_Furnace", "熔炉", "熔炉", 7, *single(16, 33))
register("Blast_Furnace", "熔炉", "高炉", 282, [[11, 9], [8, 10]])
register("Loom", "织布机", "织布机", 290, *single(72, 73, 74, 75))
register("SimpleLoom", "织布机", "简易织布机", 290, [[81], [80]], [[83, 84]])

HEADER = re.compile(
    rb"[\x00\x02]\x01(?:"
    + b"|".join(
        re.escape(struct.pack(">BI", cls, sprite))
        for sprite, (code, *_) in SPRITES.items()
        for cls in ((22,) if code.startswith("Generator") else (0, 18))
    )
    + rb")[\x40-\x7f]"
)


def placed(data, boxes):
    if not (
        b"generatorFullType" in data
        or b"Base.Loom" in data
        or b"Base.SimpleLoom" in data
        or b"_Furnace" in data
    ):
        return
    starts = [
        m.start() for m in HEADER.finditer(data) if not any(b.start <= m.start() < b.end for b in boxes)
    ]
    for i, p in enumerate(starts):
        sprite = struct.unpack_from(">I", data, p + 3)[0]
        code, *_, marker = SPRITES[sprite]
        stop = starts[i + 1] if i + 1 < len(starts) else len(data)
        offset = data.find(marker, p + 8, min(p + 1536, stop))
        if offset >= 0:
            yield code, p, offset + len(marker), str(sprite)


@dataclass
class Machine:
    key: str
    code: str
    family: str
    name: str
    x: int | None
    y: int | None
    z: int | None
    cx: int
    cy: int
    room: str
    source: str
    expected: int
    parts: set = field(default_factory=set)
    mod: str = ""

    @property
    def full_id(self):
        return self.code if self.mod else "Base." + self.code

    @property
    def position(self):
        return (self.x, self.y) if self.x is not None else (self.cx * 8 + 3.5, self.cy * 8 + 3.5)

    @property
    def coords(self):
        if self.x is None:
            return f"仅区块 {self.cx}, {self.cy}"
        z = level_name(self.z) if self.z is not None else "楼层未知"
        return f"{self.x}, {self.y}  ·  {z}"

    @property
    def state(self):
        if len(self.parts) < self.expected:
            return f"仅识别 {len(self.parts)}/{self.expected} 格"
        return self.room

    def distance(self, origin):
        if origin is None or self.x is None:
            return math.inf
        return math.hypot(self.x - origin[1], self.y - origin[2])

    @property
    def tooltip(self):
        return f"{self.name}    {self.coords}\n{self.state}  ·  {self.full_id}\n{self.source}"


def record(world, xy, b):
    cx, cy = xy
    sprite = int(b.extra)
    owner = ""
    if sprite in SPRITES:
        code, orientation, dx, dy, expected, _ = SPRITES[sprite]
        family, name = NAMES[code]
    else:
        devices = world.profile.devices
        if sprite not in devices.parts:
            return
        code, orientation, dx, dy, expected, _ = devices.parts[sprite]
        if code != b.kind:
            return
        family, name = "模组设备", devices.titles[code]
        owner = devices.owners[code]
    # Never join uncertain floors. The displayed point is always an observed tile.
    if b.z is None:
        key = f"{code}/{cx}/{cy}@{b.start}"
    else:
        key = f"{code}/{orientation}/{b.x - dx}/{b.y - dy}/{b.z}"
    m = world.machines.get(key)
    if m is None or (dy, dx) < min(m.parts):
        label = room_name(world.atlas.room(b.x, b.y, b.z)) if b.z is not None else "位置待确认"
        world.machines[key] = Machine(
            key,
            code,
            family,
            name,
            b.x,
            b.y,
            b.z,
            cx,
            cy,
            label,
            f"map/{cx}/{cy}.bin @ {b.start}",
            expected,
            m.parts if m else set(),
            owner,
        )
    world.machines[key].parts.add((dy, dx))


def filtered(world, query="", family=""):
    words = query.replace("，", " ").replace(",", " ").casefold().split()

    def match(m):
        if family and m.family != family:
            return False
        label = f"{m.family} {m.name} {m.full_id} {m.mod} {m.room} {m.coords}".casefold()
        return all(word in label for word in words)

    return sorted(
        filter(match, world.machines.values()),
        key=lambda m: (m.distance(world.origin), m.family, m.name, m.key),
    )


def export_machines(path, devices, origin):
    from radar import safe

    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        out = csv.writer(f)
        out.writerow(
            [
                "分类",
                "设备",
                "实体 ID",
                "模组 ID",
                "X",
                "Y",
                "Z",
                "位置精度",
                "距离（格）",
                "位置",
                "已识别格数",
                "预期格数",
                "来源",
            ]
        )
        for m in devices:
            d = m.distance(origin)
            out.writerow(
                [
                    m.family,
                    safe(m.name),
                    safe(m.full_id),
                    safe(m.mod or "pz-vanilla"),
                    m.x,
                    m.y,
                    m.z,
                    "XYZ" if m.z is not None else "仅 XY" if m.x is not None else "仅区块",
                    round(d) if math.isfinite(d) else "",
                    safe(m.room),
                    len(m.parts),
                    m.expected,
                    m.source,
                ]
            )
